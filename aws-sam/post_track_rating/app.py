from decimal import Decimal
import json
import os
import time
import boto3
from botocore.exceptions import ClientError

# Configuração do DynamoDB (suporta ambiente local e AWS)
dynamodb_endpoint = os.environ.get('DYNAMODB_ENDPOINT')
dynamodb = boto3.resource(
    'dynamodb',
    endpoint_url=dynamodb_endpoint if dynamodb_endpoint else None
)
table_name = os.environ.get('TABLE_NAME', 'tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "POST,OPTIONS"
}


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": HEADERS,
        "body": json.dumps(payload, default=_decimal_default)
    }


def lambda_handler(event, context):
    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
        user_id = authorizer.get('userId')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        body = json.loads(event.get('body') or '{}')

        # Prioriza o {id} da rota (/tracks/{id}/ratings), mantendo fallback para body.track_id
        track_id = path_params.get('id') or body.get('track_id') or body.get('id')
        raw_rating = body.get('rating')

        if not track_id or raw_rating is None:
            return _response(400, {"message": "Os campos 'track_id' (ou 'id' na URL) e 'rating' são obrigatórios."})

        try:
            rating_val = int(raw_rating)
        except (ValueError, TypeError):
            return _response(400, {"message": "O campo 'rating' deve ser um número inteiro."})

        if not (1 <= rating_val <= 5):
            return _response(400, {"message": "A avaliação ('rating') deve estar entre 1 e 5."})

        rating_entry = {
            'user_id': user_id,
            'rating': rating_val,
            'comment': str(body.get('comment') or '').strip(),
            'created_at': int(time.time())
        }

        response = table.update_item(
            Key={'id': str(track_id)},
            UpdateExpression="SET ratings = list_append(if_not_exists(ratings, :empty_list), :r)",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeValues={
                ':r': [rating_entry],
                ':empty_list': []
            },
            ReturnValues="ALL_NEW"
        )

        updated_track = response.get('Attributes', {})

        return _response(200, {
            "message": "Avaliação registrada com sucesso.",
            "rating": rating_entry,
            "ratingsCount": len(updated_track.get('ratings', []))
        })

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            return _response(404, {"message": "Pista não encontrada."})
        print(f"Erro DynamoDB ao registrar avaliação: {str(err)}")
        return _response(500, {"message": "Erro interno ao registrar avaliação."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao registrar avaliação: {str(e)}")
        return _response(500, {"message": "Erro interno ao registrar avaliação."})