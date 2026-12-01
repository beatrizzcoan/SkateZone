import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
users_table = dynamodb.Table(os.environ.get('TABLE_NAME', 'skatezone-users'))
events_table = dynamodb.Table('skatezone-events')

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept,X-Requested-With",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS"
}

def lambda_handler(event, context):
    # Resposta imediata para preflight CORS do navegador
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        query_params = event.get('queryStringParameters') or {}
        user_id = query_params.get('id')

        if not user_id:
            return {
                "statusCode": 400,
                "headers": HEADERS,
                "body": json.dumps({"message": "O parâmetro 'id' é obrigatório."})
            }

        # Busca dados do usuário no DynamoDB
        user_res = users_table.get_item(Key={'id': user_id})
        user = user_res.get('Item', {})

        history = user.get('history', [])
        
        # Busca eventos marcados como interessados
        events_res = events_table.scan(
            FilterExpression="contains(interested_users, :uid)",
            ExpressionAttributeValues={':uid': user_id}
        )
        interested_events = events_res.get('Items', [])

        return {
            "statusCode": 200,
            "headers": HEADERS,
            "body": json.dumps({
                "history": history,
                "interestedEvents": interested_events
            })
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": HEADERS,
            "body": json.dumps({"message": "Erro ao buscar histórico.", "error": str(e)})
        }