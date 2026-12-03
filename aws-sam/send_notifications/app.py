import json
import logging
import os
import smtplib
import ssl
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

EVENTS_TABLE = os.environ.get("EVENTS_TABLE", "events")
USERS_TABLE = os.environ.get("USERS_TABLE", "users")
NOTIFICATIONS_TABLE = os.environ.get("NOTIFICATIONS_TABLE", "notifications")

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))  # 465 = SSL
SMTP_USER = os.environ.get("SMTP_USER", "")          # endereço @gmail.com completo
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")  # senha de app (16 caracteres)
FROM_NAME = os.environ.get("SMTP_FROM_NAME", "SkateZone")

DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
REMINDER_DAYS = {
    int(d) for d in os.environ.get("REMINDER_DAYS_BEFORE", "7,1").split(",") if d.strip()
}
REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"

# Horário de Brasília (UTC-3). O Brasil não tem horário de verão desde 2019.
BRT = timezone(timedelta(hours=-3))


def _log(action, **fields):
    logger.info(json.dumps({"action": action, **fields}, ensure_ascii=False, default=str))


def _dynamodb():
    kwargs = {"region_name": REGION}
    endpoint = os.environ.get("DYNAMODB_ENDPOINT") or None
    if endpoint:  # DynamoDB local (docker compose)
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")
    return boto3.resource("dynamodb", **kwargs)


def _today(event):
    # "today" no payload só serve para testes manuais (ex.: {"today": "2026-12-03"}).
    override = (event or {}).get("today") if isinstance(event, dict) else None
    if override:
        return date.fromisoformat(override)
    return datetime.now(BRT).date()


def _scan_all(table):
    items, kwargs = [], {}
    while True:
        resp = table.scan(**kwargs)
        items.extend(resp.get("Items", []))
        if "LastEvaluatedKey" not in resp:
            return items
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def _event_date(item):
    raw = item.get("date") or item.get("data")  # o projeto usa os dois nomes
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _interested_ids(item):
    ids = set()
    for entry in item.get("interested_users") or []:
        user_id = entry.get("id") if isinstance(entry, dict) else entry
        if user_id:
            ids.add(str(user_id))
    return ids


def _build_email(item, event_date, days_before, user_name):
    title = item.get("title") or item.get("name") or item.get("titulo") or "Evento de skate"
    location = item.get("location") or item.get("local") or ""
    when = "amanhã" if days_before == 1 else f"em {days_before} dias"

    subject = f"SkateZone: {title} acontece {when}"
    lines = [
        f"Fala, {user_name or 'skatista'}!",
        "",
        f"O evento \"{title}\" acontece {when}, em {event_date:%d/%m/%Y}.",
    ]
    if location:
        lines.append(f"Local: {location}")
    lines += [
        "",
        "Te vemos na pista!",
        "Equipe SkateZone",
        "",
        "Para deixar de receber esse lembrete, desmarque \"Tenho Interesse\" no evento, no site.",
    ]
    return subject, "\n".join(lines)


def _send_email(to, subject, body):
    """Envia um e-mail pelo SMTP do Gmail. Levanta exceção se o envio falhar."""
    if DRY_RUN:
        return "dry-run"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((FROM_NAME, SMTP_USER))
    msg["To"] = to
    message_id = make_msgid(domain=SMTP_USER.split("@")[-1])
    msg["Message-ID"] = message_id
    msg.set_content(body)  # UTF-8 (acentos) é tratado automaticamente

    # Uma conexão por e-mail: simples e sem risco de conexão velha no próximo dia.
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context(), timeout=20) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)
    return message_id


def _claim(table, notification_id, record):
    """Reserva o envio. Retorna False se já foi enviado (ou está em andamento)."""
    try:
        table.put_item(
            Item={"id": notification_id, "status": "pending", **record},
            ConditionExpression="attribute_not_exists(id) OR #s = :failed",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":failed": "failed"},  # falhas podem ser retentadas
        )
        return True
    except ClientError as err:
        if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def _mark(table, notification_id, status, **extra):
    names = {"#s": "status"}
    values = {":s": status}
    sets = ["#s = :s"]
    for i, (key, value) in enumerate(extra.items()):
        names[f"#k{i}"] = key
        values[f":v{i}"] = value
        sets.append(f"#k{i} = :v{i}")
    table.update_item(
        Key={"id": notification_id},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def lambda_handler(event, context):
    if not DRY_RUN and not (SMTP_USER and SMTP_PASSWORD):
        raise RuntimeError("Configure SMTP_USER e SMTP_PASSWORD (ou use DRY_RUN=true para testar).")

    today = _today(event)
    db = _dynamodb()
    events_table = db.Table(EVENTS_TABLE)
    users_table = db.Table(USERS_TABLE)
    notifications_table = db.Table(NOTIFICATIONS_TABLE)

    summary = {"sent": 0, "skipped": 0, "failed": 0}

    for item in _scan_all(events_table):
        event_date = _event_date(item)
        if event_date is None:
            continue
        days_before = (event_date - today).days
        if days_before not in REMINDER_DAYS:
            continue

        for user_id in _interested_ids(item):
            user = users_table.get_item(Key={"id": user_id}).get("Item") or {}
            email = user.get("email")
            if not email:
                summary["skipped"] += 1
                _log("notification_skipped", reason="user_without_email",
                     event_id=item["id"], user_id=user_id)
                continue

            notification_id = f"{item['id']}#{user_id}#{days_before}"
            record = {
                "event_id": item["id"],
                "user_id": user_id,
                "days_before": days_before,
                "channel": "email",
                "created_at": datetime.now(BRT).isoformat(),
            }
            if not _claim(notifications_table, notification_id, record):
                summary["skipped"] += 1  # já notificado
                continue

            subject, body = _build_email(item, event_date, days_before, user.get("name"))
            try:
                message_id = _send_email(email, subject, body)
            except Exception as err:  # registra e segue para os próximos usuários
                error = str(err)[:300]
                _mark(notifications_table, notification_id, "failed", error=error)
                summary["failed"] += 1
                _log("notification_failed", event_id=item["id"], user_id=user_id,
                     days_before=days_before, error=error)
                continue

            _mark(notifications_table, notification_id, "sent",
                  sent_at=datetime.now(BRT).isoformat(), message_id=message_id)
            summary["sent"] += 1
            # O e-mail do usuário não vai para o log (LGPD / RNF06).
            _log("notification_sent", event_id=item["id"], user_id=user_id,
                 days_before=days_before, dry_run=DRY_RUN)

    _log("run_finished", today=today.isoformat(), dry_run=DRY_RUN, **summary)
    return summary