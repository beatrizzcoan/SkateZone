import json
import os
import uuid
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-users')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    user_id = body.get('id', str(uuid.uuid4()))

    user_item = {
        'id': user_id,
        'name': body.get('name', ''),
        'email': body.get('email', ''),
        'stance': body.get('stance', 'goofy'),
        'favorite_spots': body.get('favorite_spots', [])
    }

    table.put_item(Item=user_item)

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(user_item)
    }