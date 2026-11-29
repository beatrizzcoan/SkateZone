import json
import os
import uuid
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    
    if not body.get('name'):
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "O campo 'name' é obrigatório."})
        }

    track_item = {
        'id': str(uuid.uuid4()),
        'name': body.get('name'),
        'description': body.get('description', ''),
        'latitude': str(body.get('latitude', '')),
        'longitude': str(body.get('longitude', '')),
        'obstacles': body.get('obstacles', []),
        'photos': body.get('photos', []),
        'ratings': []
    }

    table.put_item(Item=track_item)

    return {
        "statusCode": 201,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(track_item)
    }