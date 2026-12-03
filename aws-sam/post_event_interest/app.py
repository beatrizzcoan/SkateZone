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
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")
    return boto3.resource("dynamodb", **kwargs).Table(os.environ.get("TABLE_NAME", "skatezone-events"))


def _response(status, payload):
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(payload)}


def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
        event_id = body.get("event_id")
        user_id = body.get("user_id")

        if not event_id or not user_id:
            return _response(400, {"message": "Campos 'event_id' e 'user_id' são obrigatórios."})

        table = _table()
        item = table.get_item(Key={"id": str(event_id)}).get("Item")
        if item is None:
            return _response(404, {"message": "Evento não encontrado."})

        user_id = str(user_id)
        raw = item.get("interested_users")
        current = {str(u.get("id") if isinstance(u, dict) else u) for u in (raw or [])}
        already = user_id in current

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

        message = "Interesse removido." if already else "Interesse registrado."
        return _response(200, {"message": message, "interested": not already})
    except Exception as e:
        return _response(500, {"message": "Erro ao registrar interesse.", "error": str(e)})