import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "DELETE,OPTIONS"
}

def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        query_params = event.get('queryStringParameters') or {}
        path_params = event.get('pathParameters') or {}
        
        body_params = {}
        if event.get('body'):
            try:
                body_params = json.loads(event.get('body'))
            except Exception:
                body_params = {}
        
        track_id = (
            query_params.get('id') or 
            query_params.get('track_id') or 
            body_params.get('id') or 
            body_params.get('track_id') or 
            path_params.get('id')
        )

        if not track_id:
            return {
                "statusCode": 400,
                "headers": HEADERS,
                "body": json.dumps({"message": "ID da pista é obrigatório."})
            }

        table.delete_item(Key={'id': str(track_id)})

        return {
            "statusCode": 200,
            "headers": HEADERS,
            "body": json.dumps({"message": "Pista eliminada com sucesso!", "id": track_id})
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": HEADERS,
            "body": json.dumps({"message": "Erro ao eliminar pista.", "error": str(e)})
        }