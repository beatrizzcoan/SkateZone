import base64
import hashlib
import hmac
import json
import os
import time
from decimal import Decimal

import boto3


JWT_SECRET = os.environ.get("JWT_SECRET", "")


def _b64decode(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _verify_jwt(token):
    """Mesma validação do authorizer (HS256 + exp). Devolve o payload ou None."""
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        expected = hmac.new(JWT_SECRET.encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64decode(signature_b64)):
            return None
        payload = json.loads(_b64decode(payload_b64))
        if payload.get("exp", 0) < int(time.time()) or not payload.get("sub"):
            return None
        return payload
    except Exception:
        return None


def _viewer_id(event):
    """RNF06: a rota é pública, mas quem manda um JWT válido vê os interessados.

    Sem token (ou com token inválido) a resposta traz só a contagem.
    """
    context = (event.get("requestContext") or {}).get("authorizer") or {}
    context = context.get("lambda") or context
    if context.get("userId"):
        return str(context["userId"])
    if not JWT_SECRET:
        return None
    headers = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    auth = str(headers.get("authorization") or "")
    if not auth.startswith("Bearer "):
        return None
    payload = _verify_jwt(auth[7:].strip())
    return str(payload["sub"]) if payload else None


def _resource():
    endpoint = os.environ.get("DYNAMODB_ENDPOINT") or None
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"
    kwargs = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")
    return boto3.resource("dynamodb", **kwargs)


def _scan_table(table_name):
    """Lê todos os itens da tabela (com paginação)."""
    table = _resource().Table(table_name)
    items, scan_kwargs = [], {}
    while True:
        response = table.scan(**scan_kwargs)
        items.extend(response.get("Items", []))
        last_key = response.get("LastEvaluatedKey")
        if not last_key:
            return items
        scan_kwargs["ExclusiveStartKey"] = last_key


def _number(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _interested_ids(raw):
    """interested_users pode ser StringSet, lista de ids ou lista de objetos {id, ...}."""
    ids = []
    for u in raw or []:
        uid = u.get("id") if isinstance(u, dict) else u
        if uid is not None and str(uid) not in ids:
            ids.append(str(uid))
    return sorted(ids)


def _load_profiles(user_ids):
    """Nome e foto dos interessados (BatchGetItem em lotes de 100). Falha aqui não derruba a listagem."""
    users_table = os.environ.get("USERS_TABLE")
    if not users_table or not user_ids:
        return {}
    profiles = {}
    try:
        resource = _resource()
        ids = list(user_ids)
        for start in range(0, len(ids), 100):
            keys = [{"id": uid} for uid in ids[start:start + 100]]
            request = {users_table: {"Keys": keys, "ProjectionExpression": "id, #n, picture",
                                     "ExpressionAttributeNames": {"#n": "name"}}}
            for _ in range(5):
                response = resource.batch_get_item(RequestItems=request)
                for user in response.get("Responses", {}).get(users_table, []):
                    profiles[str(user["id"])] = {"id": str(user["id"]), "name": user.get("name", ""),
                                                 "picture": user.get("picture", "")}
                request = response.get("UnprocessedKeys") or {}
                if not request:
                    break
    except Exception as e:
        print(f"Falha ao carregar perfis dos interessados: {e}")
    return profiles


def _to_event(item):
    event = {
        "id": item.get("id"),
        "name": item.get("name") or item.get("titulo"),
        "location": item.get("location") or item.get("local"),
        "date": item.get("date") or item.get("data"),
        "description": item.get("description") or item.get("descricao", ""),
        "track_id": item.get("track_id", ""),
        "type": item.get("type") or "Outro",
        "organizer": item.get("organizer", ""),
        "created_by": item.get("created_by", ""),
        "interested_users": _interested_ids(item.get("interested_users")),
    }
    for field in ("lat", "lng"):
        number = _number(item.get(field))
        if number is not None:
            event[field] = number
    return event


def _load_events():
    table_name = os.environ.get("TABLE_NAME")
    if table_name:
        return [_to_event(item) for item in _scan_table(table_name)]

    # Sem tabela configurada (execução isolada da Lambda): dados de exemplo
    return [
        {"id": "event-1", "name": "Campeonato Amador SkateZone SJ", "date": "2026-12-10",
         "location": "Pista Beira-Mar de São José", "description": "", "interested_users": []},
    ]


def lambda_handler(event, context):
    try:
        params = event.get("queryStringParameters") or {}
        location_filter = params.get("location") or params.get("city")
        date_filter = params.get("date")
        type_filter = params.get("type")

        events = _load_events()
        if location_filter:
            events = [e for e in events if location_filter.lower() in str(e.get("location", "")).lower()]
        if date_filter:
            events = [e for e in events if str(e.get("date", "")).lower() == date_filter.lower()]
        if type_filter:
            events = [e for e in events if str(e.get("type", "")).lower() == type_filter.strip().lower()]

        for e in events:
            e["interested_count"] = len(e.get("interested_users", []))

        if _viewer_id(event):
            # Logado: troca os ids por {id, name, picture} para o front montar os avatares
            profiles = _load_profiles({uid for e in events for uid in e.get("interested_users", [])})
            for e in events:
                e["interested_users"] = [profiles.get(uid, {"id": uid}) for uid in e.get("interested_users", [])]
        else:
            # Visitante: só a contagem, sem expor quem são os interessados (RNF06 / LGPD)
            for e in events:
                e["interested_users"] = []

        events.sort(key=lambda e: str(e.get("date") or ""))

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"events": events, "count": len(events)},
                               default=lambda o: float(o) if isinstance(o, Decimal) else str(o)),
        }
    except Exception as e:
        print(f"Erro ao buscar eventos: {e}")
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao buscar eventos"}),
        }
