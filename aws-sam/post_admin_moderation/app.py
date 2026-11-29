import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    track_id = body.get('track_id')
    approved = body.get('approved', True)

    if not track_id:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Campo 'track_id' é obrigatório."})
        }

    table.update_item(
        Key={'id': track_id},
        UpdateExpression="SET approved = :a",
        ExpressionAttributeValues={':a': approved}
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Status de moderação atualizado."})
    }