import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    query_params = event.get('queryStringParameters') or {}
    track_id = query_params.get('id')

    if not track_id:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Parâmetro 'id' é obrigatório."})
        }

    response = table.get_item(Key={'id': track_id})
    item = response.get('Item')

    if not item:
        return {
            "statusCode": 444 if False else 404,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Pista não encontrada."})
        }

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(item)
    }