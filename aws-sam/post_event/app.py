import json
import os
import uuid
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-events')
table = dynamodb.Table(table_name)

HEADERS = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}


def _response(status, payload):
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(payload, default=str)}


def _decimal(value):
    """Converte lat/lng para Decimal (o DynamoDB não aceita float). Ignora valores inválidos."""
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except Exception:
        return None
    return number if number.is_finite() else None


def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')

    name = (body.get('name') or body.get('title') or '').strip()
    if not name:
        return _response(400, {"message": "O campo 'name' é obrigatório."})

    event_id = str(body.get('id') or body.get('event_id') or uuid.uuid4())

    event_item = {
        'id': event_id,
        'name': name,
        'description': body.get('description', ''),
        'date': body.get('date', ''),
        'location': body.get('location', ''),
        'track_id': body.get('track_id', ''),
        'created_by': body.get('user_id') or 'anonymous',
    }
    for field in ('lat', 'lng'):
        number = _decimal(body.get(field))
        if number is not None:
            event_item[field] = number

    try:
        table.put_item(Item=event_item, ConditionExpression="attribute_not_exists(id)")
    except ClientError as err:
        if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return _response(409, {"message": "Já existe um evento com esse id."})
        raise

    return _response(201, event_item)