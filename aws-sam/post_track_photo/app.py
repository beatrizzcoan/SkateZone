import base64
import binascii
import json
import os
import time
import uuid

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

# Bucket das fotos (servido pelo CloudFront em /photos/*). Sem bucket (ambiente local),
# a imagem fica embutida no item como data URI, com limite de tamanho menor.
PHOTOS_BUCKET = os.environ.get('PHOTOS_BUCKET', '')
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_INLINE_BYTES = 300 * 1024
ALLOWED_TYPES = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif'}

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


ACTIVITY_TABLE = os.environ.get('ACTIVITY_TABLE', '')


def _log_activity(user_id, action, title, details=''):
    """RF07: grava a operação no histórico do usuário (tabela de atividades).

    É best-effort: se o log falhar, a operação principal continua valendo.
    """
    if not ACTIVITY_TABLE or not user_id:
        return
    try:
        now = int(time.time())
        resource = boto3.resource('dynamodb', endpoint_url=os.environ.get('DYNAMODB_ENDPOINT') or None)
        resource.Table(ACTIVITY_TABLE).put_item(Item={
            'user_id': str(user_id),
            'sk': f"{now:011d}#{uuid.uuid4()}",
            'action': action,
            'title': str(title or '')[:200],
            'details': str(details or '')[:500],
            'created_at': now,
        })
    except Exception as e:
        print(f"Falha ao registrar atividade '{action}': {e}")


def _is_valid_photo_url(url: str) -> bool:
    """Aceita URLs HTTP/HTTPS ou caminhos do próprio site (/photos/...)."""
    lower = url.lower()
    return lower.startswith('https://') or lower.startswith('http://') or lower.startswith('/photos/')


def _decode_data_uri(data_uri: str):
    """Devolve (content_type, bytes) de um 'data:image/...;base64,...' ou None se inválido."""
    if not data_uri.startswith('data:') or ',' not in data_uri:
        return None
    header, encoded = data_uri.split(',', 1)
    if ';base64' not in header:
        return None
    content_type = header[5:].split(';', 1)[0].lower()
    if content_type not in ALLOWED_TYPES:
        return None
    try:
        return content_type, base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None


def _store_image(track_id: str, photo_id: str, content_type: str, data: bytes) -> str:
    """Envia a imagem ao S3 e devolve o caminho público (/photos/...)."""
    key = f"photos/tracks/{track_id}/{photo_id}.{ALLOWED_TYPES[content_type]}"
    boto3.client('s3').put_object(
        Bucket=PHOTOS_BUCKET,
        Key=key,
        Body=data,
        ContentType=content_type,
        CacheControl="public, max-age=31536000, immutable",
    )
    return f"/{key}"


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    try:
        user_id = _auth_context(event).get('userId')
        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        body = json.loads(event.get('body') or '{}')

        # Prioriza o {id} da rota (/tracks/{id}/photos), mantendo fallback para body.track_id
        track_id = str(path_params.get('id') or body.get('track_id') or body.get('id') or '').strip()
        image = str(body.get('image') or body.get('photo_url') or '').strip()

        if not track_id or not image:
            return _response(400, {"message": "Os campos 'id' da pista (na URL) e 'image' são obrigatórios."})

        track = table.get_item(Key={'id': track_id}).get('Item')
        if not track:
            return _response(404, {"message": "Pista não encontrada."})

        photo_id = str(uuid.uuid4())

        if image.startswith('data:'):
            decoded = _decode_data_uri(image)
            if not decoded:
                return _response(400, {"message": "Imagem inválida. Envie JPEG, PNG, WEBP ou GIF em base64."})
            content_type, data = decoded
            if PHOTOS_BUCKET:
                if len(data) > MAX_UPLOAD_BYTES:
                    return _response(413, {"message": "A imagem deve ter no máximo 5 MB."})
                photo_url = _store_image(track_id, photo_id, content_type, data)
            else:
                if len(data) > MAX_INLINE_BYTES:
                    return _response(413, {"message": "Sem bucket de fotos configurado: a imagem deve ter no máximo 300 KB."})
                photo_url = image
        elif _is_valid_photo_url(image):
            photo_url = image
        else:
            return _response(400, {"message": "A foto deve ser uma imagem em base64 (data:image/...) ou uma URL http(s)."})

        photo = {
            'id': photo_id,
            'url': photo_url,
            'user_id': str(user_id),
            'created_at': int(time.time()),
        }

        response = table.update_item(
            Key={'id': track_id},
            UpdateExpression="SET photos = list_append(if_not_exists(photos, :empty_list), :p)",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeValues={
                ':p': [photo],
                ':empty_list': []
            },
            ReturnValues="ALL_NEW"
        )

        updated_track = response.get('Attributes', {})
        _log_activity(user_id, 'photo_added', track.get('name') or track.get('nome') or 'Pista',
                      track.get('address') or '')

        return _response(201, {
            "message": "Foto adicionada com sucesso.",
            "photo": photo,
            "photosCount": len(updated_track.get('photos', []))
        })

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            return _response(404, {"message": "Pista não encontrada."})
        print(f"Erro AWS ao adicionar foto: {str(err)}")
        return _response(500, {"message": "Erro interno ao adicionar foto."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao adicionar foto: {str(e)}")
        return _response(500, {"message": "Erro interno ao adicionar foto."})
