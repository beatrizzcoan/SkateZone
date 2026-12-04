import json
import os
from decimal import Decimal

import boto3

# Suporta o DynamoDB local (sam local) via DYNAMODB_ENDPOINT
dynamodb = boto3.resource('dynamodb', endpoint_url=os.environ.get('DYNAMODB_ENDPOINT') or None)
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "GET,OPTIONS"
}


def _decimal_default(obj):
    """Converte Decimal do DynamoDB (lat/lng, notas) para int/float na serialização JSON."""
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": HEADERS,
        "body": json.dumps(payload, default=_decimal_default)
    }


def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        path_params = event.get('pathParameters') or {}
        query_params = event.get('queryStringParameters') or {}

        # Aceita /tracks/{id} (SAM) e /tracks/details?id= (Pulumi / HTTP API)
        track_id = path_params.get('id') or query_params.get('id')

        if not track_id:
            return _response(400, {"message": "Parâmetro 'id' é obrigatório."})

        item = table.get_item(Key={'id': str(track_id)}).get('Item')

        if not item:
            return _response(404, {"message": "Pista não encontrada."})

        return _response(200, item)
    except Exception as e:
        print(f"Erro interno ao buscar pista: {str(e)}")
        return _response(500, {"message": "Erro interno ao buscar pista."})
