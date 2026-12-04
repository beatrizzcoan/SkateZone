import json
import os
from decimal import Decimal
import boto3

# Suporta o DynamoDB local (sam local) via DYNAMODB_ENDPOINT
dynamodb = boto3.resource('dynamodb', endpoint_url=os.environ.get('DYNAMODB_ENDPOINT') or None)
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "GET,OPTIONS"
}

class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        return super(DecimalEncoder, self).default(o)

def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        # Lê todas as páginas do scan (cada página do DynamoDB tem no máximo 1 MB)
        items, scan_kwargs = [], {}
        while True:
            response = table.scan(**scan_kwargs)
            items.extend(response.get('Items', []))
            last_key = response.get('LastEvaluatedKey')
            if not last_key:
                break
            scan_kwargs['ExclusiveStartKey'] = last_key

        return {
            "statusCode": 200,
            "headers": HEADERS,
            "body": json.dumps({"tracks": items}, cls=DecimalEncoder)
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": HEADERS,
            "body": json.dumps({"message": "Erro ao buscar pistas."})
        }