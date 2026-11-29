import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    response = table.scan(FilterExpression="attribute_not_exists(approved) OR approved = :false", ExpressionAttributeValues={':false': False})
    
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(response.get('Items', []))
    }