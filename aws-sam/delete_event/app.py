import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-events')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    query_params = event.get('queryStringParameters') or {}
    event_id = body.get('id') or query_params.get('id')

    if not event_id:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Parâmetro 'id' do evento é obrigatório."})
        }

    table.delete_item(Key={'id': event_id})

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Evento removido com sucesso."})
    }