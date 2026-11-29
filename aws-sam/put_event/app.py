import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-events')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    event_id = body.get('id')

    if not event_id:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "O campo 'id' do evento é obrigatório."})
        }

    table.update_item(
        Key={'id': event_id},
        UpdateExpression="SET title = :t, description = :d, #dt = :date",
        ExpressionAttributeNames={'#dt': 'date'},
        ExpressionAttributeValues={
            ':t': body.get('title', ''),
            ':d': body.get('description', ''),
            ':date': body.get('date', '')
        }
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Evento atualizado com sucesso."})
    }