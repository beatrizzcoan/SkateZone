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
table_name = os.environ.get('TABLE_NAME', 'tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "GET,OPTIONS"
}


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status: int, payload) -> dict:
    return {
        "statusCode": status,
        "headers": HEADERS,
        "body": json.dumps(payload, default=_decimal_default)
    }

def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    try:
        # Defesa em profundidade: valida autenticação e perfil 'admin'
        authorizer = _auth_context(event)
        user_id = authorizer.get('userId')
        user_role = authorizer.get('role')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        if user_role != 'admin':
            return _response(403, {"message": "Acesso restrito a administradores."})

        # Busca todas as pistas pendentes de aprovação (com paginação)
        items = []
        scan_kwargs = {
            "FilterExpression": "attribute_not_exists(approved) OR approved = :false",
            "ExpressionAttributeValues": {':false': False}
        }

        while True:
            response = table.scan(**scan_kwargs)
            items.extend(response.get('Items', []))
            last_key = response.get('LastEvaluatedKey')
            if not last_key:
                break
            scan_kwargs['ExclusiveStartKey'] = last_key

        return _response(200, items)

    except Exception as e:
        print(f"Erro interno ao listar itens para moderação: {str(e)}")
        return _response(500, {"message": "Erro interno ao listar itens para moderação."})