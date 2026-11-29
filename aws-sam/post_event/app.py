import json
import os
import uuid
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-events')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    
    if not body.get('title'):
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "O campo 'title' é obrigatório."})
        }

    event_item = {
        'id': str(uuid.uuid4()),
        'title': body.get('title'),
        'description': body.get('description', ''),
        'date': body.get('date', ''),
        'track_id': body.get('track_id', ''),
        'interested_users': []
    }

    table.put_item(Item=event_item)

    return {
        "statusCode": 201,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(event_item)
    }