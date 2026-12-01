import json
import os
import uuid
from decimal import Decimal
import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ.get('TABLE_NAME', 'skatezone-tracks'))

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "POST,OPTIONS"
}

def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name') or body.get('nome')
        
        if not name:
            return {
                "statusCode": 400,
                "headers": HEADERS,
                "body": json.dumps({"message": "O campo 'name' é obrigatório."})
            }

        track_id = str(uuid.uuid4())
        item = {
            'id': track_id,
            'name': name,
            'type': body.get('type', 'Street'),
            'address': body.get('address', 'Grande Florianópolis'),
            'lat': Decimal(str(body.get('lat', -27.5956))),
            'lng': Decimal(str(body.get('lng', -48.6191))),
            'created_by': body.get('user_id') or body.get('userId', 'anonymous')
        }

        table.put_item(Item=item)

        return {
            "statusCode": 201,
            "headers": HEADERS,
            "body": json.dumps({"message": "Pista cadastrada com sucesso!", "track": item}, default=str)
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": HEADERS,
            "body": json.dumps({"message": "Erro ao cadastrar pista.", "error": str(e)})
        }