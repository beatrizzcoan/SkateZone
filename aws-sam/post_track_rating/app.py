import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-tracks')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    track_id = body.get('track_id')
    rating = body.get('rating')

    if not track_id or rating is None:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Campos 'track_id' e 'rating' são obrigatórios."})
        }

    rating_entry = {
        'user_id': body.get('user_id', 'anonymous'),
        'rating': int(rating),
        'comment': body.get('comment', '')
    }

    table.update_item(
        Key={'id': track_id},
        UpdateExpression="SET ratings = list_append(if_not_exists(ratings, :empty_list), :r)",
        ExpressionAttributeValues={':r': [rating_entry], ':empty_list': []}
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"message": "Avaliação registrada com sucesso."})
    }