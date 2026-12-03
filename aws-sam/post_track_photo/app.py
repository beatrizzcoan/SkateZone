import json
import os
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


def _response(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": HEADERS,
        "body": json.dumps(payload, default=str)
    }


def _is_valid_photo_url(url: str) -> bool:
    """Aceita URLs HTTP/HTTPS ou Data URIs de imagem, bloqueando esquemas inseguros."""
    lower = url.lower()
    return (
        lower.startswith('https://')
        or lower.startswith('http://')
        or lower.startswith('data:image/')
    )


def lambda_handler(event, context):
    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
        user_id = authorizer.get('userId')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        body = json.loads(event.get('body') or '{}')

        # Prioriza o {id} da rota (/tracks/{id}/photos), mantendo fallback para body.track_id
        track_id = path_params.get('id') or body.get('track_id') or body.get('id')
        photo_url = str(body.get('photo_url') or '').strip()

        if not track_id or not photo_url:
            return _response(400, {"message": "Os campos 'track_id' (ou 'id' na URL) e 'photo_url' são obrigatórios."})

        if not _is_valid_photo_url(photo_url):
            return _response(400, {"message": "A URL da foto ('photo_url') deve iniciar com http://, https:// ou data:image/."})

        response = table.update_item(
            Key={'id': str(track_id)},
            UpdateExpression="SET photos = list_append(if_not_exists(photos, :empty_list), :p)",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeValues={
                ':p': [photo_url],
                ':empty_list': []
            },
            ReturnValues="ALL_NEW"
        )

        updated_track = response.get('Attributes', {})

        return _response(200, {
            "message": "Foto adicionada com sucesso.",
            "photosCount": len(updated_track.get('photos', []))
        })

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            return _response(404, {"message": "Pista não encontrada."})
        print(f"Erro DynamoDB ao adicionar foto: {str(err)}")
        return _response(500, {"message": "Erro interno ao adicionar foto."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao adicionar foto: {str(e)}")
        return _response(500, {"message": "Erro interno ao adicionar foto."})