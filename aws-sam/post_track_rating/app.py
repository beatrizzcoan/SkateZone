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


MAX_ATTEMPTS = 3


def _average(ratings):
    """Média das avaliações ativas (uma por usuário), com 2 casas decimais."""
    values = [float(r['rating']) for r in ratings if 'rating' in r]
    return round(sum(values) / len(values), 2) if values else None


def _save_rating(track_id: str, entry: dict):
    """Grava a avaliação respeitando 'uma avaliação ativa por usuário por pista'.

    Se o usuário já avaliou a pista, a avaliação existente é substituída; senão, é adicionada.
    As escritas são condicionais (otimistas): se outra requisição alterar a lista entre a leitura
    e a escrita, relê e tenta de novo, evitando duplicar ou perder avaliações concorrentes.

    Retorna (atributos_da_pista, foi_atualizacao); (None, _) se a pista não existe;
    (False, _) se esgotou as tentativas por concorrência.
    """
    for _ in range(MAX_ATTEMPTS):
        item = table.get_item(Key={'id': track_id}).get('Item')
        if not item:
            return None, False

        ratings = item.get('ratings') or []
        index = next((i for i, r in enumerate(ratings) if str(r.get('user_id')) == entry['user_id']), None)

        try:
            if index is not None:
                replacement = {**entry, 'created_at': ratings[index].get('created_at', entry['created_at']),
                               'updated_at': int(time.time())}
                response = table.update_item(
                    Key={'id': track_id},
                    UpdateExpression=f"SET ratings[{index}] = :r",
                    ConditionExpression=f"attribute_exists(id) AND ratings[{index}].user_id = :uid",
                    ExpressionAttributeValues={':r': replacement, ':uid': entry['user_id']},
                    ReturnValues="ALL_NEW"
                )
                return response.get('Attributes', {}), True

            response = table.update_item(
                Key={'id': track_id},
                UpdateExpression="SET ratings = list_append(if_not_exists(ratings, :empty_list), :r)",
                ConditionExpression="attribute_exists(id) AND (attribute_not_exists(ratings) OR size(ratings) = :n)",
                ExpressionAttributeValues={':r': [entry], ':empty_list': [], ':n': len(ratings)},
                ReturnValues="ALL_NEW"
            )
            return response.get('Attributes', {}), False
        except ClientError as err:
            if err.response['Error']['Code'] != 'ConditionalCheckFailedException':
                raise
            # A lista mudou (ou a pista sumiu) entre a leitura e a escrita: relê e tenta de novo.
    return False, False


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
            'user_id': str(user_id),
            'rating': rating_val,
            'comment': str(body.get('comment') or '').strip(),
            'created_at': int(time.time())
        }

        track_id = str(track_id)
        updated_track, was_update = _save_rating(track_id, rating_entry)
        if updated_track is None:
            return _response(404, {"message": "Pista não encontrada."})
        if updated_track is False:
            return _response(409, {"message": "Conflito ao registrar avaliação. Tente novamente."})

        ratings = updated_track.get('ratings', [])
        return _response(200, {
            "message": "Avaliação atualizada com sucesso." if was_update else "Avaliação registrada com sucesso.",
            "updated": was_update,
            "rating": rating_entry,
            "ratingsCount": len(ratings),
            "average": _average(ratings)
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