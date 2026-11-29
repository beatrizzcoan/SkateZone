import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    track_id = body.get('track_id')
    photo_url = body.get('photo_url')

    if not track_id or not photo_url:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Campos 'track_id' e 'photo_url' são obrigatórios."})
        }

    table.update_item(
        Key={'id': track_id},
        UpdateExpression="SET photos = list_append(if_not_exists(photos, :empty_list), :p)",
        ExpressionAttributeValues={':p': [photo_url], ':empty_list': []}
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Foto adicionada com sucesso."})
    }