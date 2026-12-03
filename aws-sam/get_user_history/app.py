from decimal import Decimal
import json
import os
import boto3

# Configuração do DynamoDB (suporta ambiente local e AWS)
dynamodb_endpoint = os.environ.get('DYNAMODB_ENDPOINT')
dynamodb = boto3.resource(
    'dynamodb',
    endpoint_url=dynamodb_endpoint if dynamodb_endpoint else None
)

users_table = dynamodb.Table(os.environ.get('TABLE_NAME', 'users'))
events_table = dynamodb.Table(os.environ.get('EVENTS_TABLE', 'events'))

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept,X-Requested-With",
    "Access-Control-Allow-Methods": "GET,OPTIONS"
}


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": HEADERS,
        "body": json.dumps(body, default=_decimal_default)
    }


def lambda_handler(event, context):
    # Resposta imediata para preflight CORS do navegador
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
        user_id = authorizer.get('userId')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        # Busca dados e histórico do usuário no DynamoDB
        user_res = users_table.get_item(Key={'id': user_id})
        user = user_res.get('Item')

        if not user:
            return _response(404, {"message": "Usuário não encontrado."})

        history = user.get('history', [])

        # Busca todos os eventos marcados como interessados (com paginação)
        interested_events = []
        scan_kwargs = {
            "FilterExpression": "contains(interested_users, :uid)",
            "ExpressionAttributeValues": {':uid': user_id}
        }

        while True:
            events_res = events_table.scan(**scan_kwargs)
            interested_events.extend(events_res.get('Items', []))
            last_key = events_res.get('LastEvaluatedKey')
            if not last_key:
                break
            scan_kwargs['ExclusiveStartKey'] = last_key

        return _response(200, {
            "history": history,
            "interestedEvents": interested_events
        })

    except Exception as e:
        print(f"Erro interno ao buscar histórico: {str(e)}")
        return _response(500, {"message": "Erro interno ao buscar histórico."})