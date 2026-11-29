import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-events')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    event_id = body.get('event_id')
    user_id = body.get('user_id')

    if not event_id or not user_id:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Campos 'event_id' e 'user_id' são obrigatórios."})
        }

    table.update_item(
        Key={'id': event_id},
        UpdateExpression="SET interested_users = list_append(if_not_exists(interested_users, :empty), :u)",
        ExpressionAttributeValues={':u': [user_id], ':empty': []}
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Interesse registrado."})
    }