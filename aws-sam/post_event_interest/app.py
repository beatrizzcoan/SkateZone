import uuid
import time
import json
import os
import boto3

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
}


def _table():
    kwargs = {"region_name": os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"}
    endpoint = os.environ.get("DYNAMODB_ENDPOINT") or None
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID") or "local"
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY") or "local"
    return boto3.resource("dynamodb", **kwargs).Table(os.environ.get("TABLE_NAME", "events"))


def _response(status: int, payload: dict) -> dict:
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(payload)}

ACTIVITY_TABLE = os.environ.get('ACTIVITY_TABLE', '')


def _log_activity(user_id, action, title, details=''):
    """RF07: grava a operação no histórico do usuário (tabela de atividades).

    É best-effort: se o log falhar, a operação principal continua valendo.
    """
    if not ACTIVITY_TABLE or not user_id:
        return
    try:
        now = int(time.time())
        resource = boto3.resource('dynamodb', endpoint_url=os.environ.get('DYNAMODB_ENDPOINT') or None)
        resource.Table(ACTIVITY_TABLE).put_item(Item={
            'user_id': str(user_id),
            'sk': f"{now:011d}#{uuid.uuid4()}",
            'action': action,
            'title': str(title or '')[:200],
            'details': str(details or '')[:500],
            'created_at': now,
        })
    except Exception as e:
        print(f"Falha ao registrar atividade '{action}': {e}")


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = _auth_context(event)
        user_id = authorizer.get("userId")

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get("pathParameters") or {}
        body = json.loads(event.get("body") or "{}")

        # Aceita o {id} da rota (/events/{id}/interest) ou event_id no body
        event_id = path_params.get("id") or body.get("event_id") or body.get("id")

        if not event_id:
            return _response(400, {"message": "O identificador do evento ('id' ou 'event_id') é obrigatório."})

        table = _table()
        item = table.get_item(Key={"id": str(event_id)}).get("Item")
        if item is None:
            return _response(404, {"message": "Evento não encontrado."})

        user_id = str(user_id)
        raw = item.get("interested_users")
        current = {str(u.get("id") if isinstance(u, dict) else u) for u in (raw or [])}
        already = user_id in current

        # Mantém a sua lógica original de compatibilidade entre list e StringSet (SS) no DynamoDB
        if isinstance(raw, list):
            current.discard(user_id) if already else current.add(user_id)
            if current:
                table.update_item(
                    Key={"id": str(event_id)},
                    UpdateExpression="SET interested_users = :s",
                    ExpressionAttributeValues={":s": current},
                )
            else:
                table.update_item(
                    Key={"id": str(event_id)},
                    UpdateExpression="REMOVE interested_users",
                )
        else:
            table.update_item(
                Key={"id": str(event_id)},
                UpdateExpression="DELETE interested_users :u" if already else "ADD interested_users :u",
                ExpressionAttributeValues={":u": {user_id}},
            )

        _log_activity(user_id, 'interest_removed' if already else 'interest_added',
                      item.get("name") or item.get("titulo") or "Evento",
                      f"Data: {item.get('date', '')} • Local: {item.get('location', '')}")

        message = "Interesse removido." if already else "Interesse registrado."
        return _response(200, {"message": message, "interested": not already})

    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao registrar interesse: {str(e)}")
        return _response(500, {"message": "Erro interno ao registrar interesse."})