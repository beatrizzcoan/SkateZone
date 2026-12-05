import base64
import binascii
import hashlib
import hmac
import uuid
import time
from decimal import Decimal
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
table_name = os.environ.get('TABLE_NAME', 'users')
table = dynamodb.Table(table_name)

VALID_STANCES = {'regular', 'goofy'}
MAX_NAME = 80

# RF24: foto de perfil. Com bucket, vai para o S3 (servida em /photos/users/...);
# sem bucket (ambiente local), fica no próprio item, com limite menor.
PHOTOS_BUCKET = os.environ.get('PHOTOS_BUCKET', '')
JWT_SECRET = os.environ.get('JWT_SECRET', '')
TOKEN_EXPIRATION_SECONDS = 86400
MAX_PICTURE_BYTES = 2 * 1024 * 1024
MAX_INLINE_PICTURE_BYTES = 150 * 1024
PICTURE_TYPES = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp'}


class PictureError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('utf-8')


def _create_jwt(payload: dict) -> str:
    """Mesmo formato do POST /login (HS256), para o nome novo valer nas próximas ações."""
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(',', ':')).encode())
    body = _b64url(json.dumps(payload, separators=(',', ':')).encode())
    signature = hmac.new(JWT_SECRET.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()
    return f"{header}.{body}.{_b64url(signature)}"


def _store_picture(user_id: str, value: str) -> str:
    """Valida a foto enviada e devolve a URL a gravar. Lança PictureError se inválida."""
    value = value.strip()
    if value.lower().startswith(('https://', 'http://')):
        return value
    if not value.startswith('data:') or ',' not in value:
        raise PictureError(400, "A foto deve ser uma imagem em base64 (data:image/...) ou uma URL http(s).")
    header, encoded = value.split(',', 1)
    content_type = header[5:].split(';', 1)[0].lower()
    if ';base64' not in header or content_type not in PICTURE_TYPES:
        raise PictureError(400, "Foto inválida. Envie JPEG, PNG ou WEBP.")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise PictureError(400, "Foto inválida. Envie JPEG, PNG ou WEBP.")
    if not PHOTOS_BUCKET:
        if len(data) > MAX_INLINE_PICTURE_BYTES:
            raise PictureError(413, "Sem bucket de fotos configurado: a foto deve ter no máximo 150 KB.")
        return value
    if len(data) > MAX_PICTURE_BYTES:
        raise PictureError(413, "A foto deve ter no máximo 2 MB.")
    key = f"photos/users/{user_id}/{uuid.uuid4()}.{PICTURE_TYPES[content_type]}"
    boto3.client('s3').put_object(Bucket=PHOTOS_BUCKET, Key=key, Body=data, ContentType=content_type,
                                  CacheControl="public, max-age=31536000, immutable")
    return f"/{key}"


def _delete_old_picture(url: str):
    """Remove do S3 a foto anterior enviada pelo usuário (best-effort)."""
    if PHOTOS_BUCKET and str(url).startswith('/photos/users/'):
        try:
            boto3.client('s3').delete_object(Bucket=PHOTOS_BUCKET, Key=str(url).lstrip('/'))
        except Exception as e:
            print(f"Falha ao remover a foto antiga: {e}")

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "POST,OPTIONS"
}


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body, default=_decimal_default)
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


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = _auth_context(event)
        user_id = authorizer.get('userId')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        body = json.loads(event.get('body') or '{}')

        name = body.get('name')
        city = body.get('city')
        stance = str(body.get('stance', 'goofy')).lower().strip()

        if not name or not isinstance(name, str) or not name.strip():
            return _response(400, {"message": "O campo 'name' é obrigatório."})
        name = name.strip()[:MAX_NAME]

        if city is not None and not isinstance(city, str):
            return _response(400, {"message": "O campo 'city' deve ser um texto válido."})

        if stance not in VALID_STANCES:
            return _response(400, {"message": "O campo 'stance' deve ser 'regular' ou 'goofy'."})

        update_parts = ["#n = :name", "city = :city", "stance = :stance"]
        values = {':name': name, ':city': (city or '').strip(), ':stance': stance}

        # 'picture' ausente = mantém a foto; string vazia = remove; imagem/URL = troca
        picture = body.get('picture')
        old_picture = None
        if picture is not None:
            if not isinstance(picture, str):
                return _response(400, {"message": "O campo 'picture' deve ser um texto."})
            current = table.get_item(Key={'id': user_id}).get('Item')
            if not current:
                return _response(404, {"message": "Perfil de usuário não encontrado."})
            old_picture = current.get('picture', '')
            try:
                new_picture = _store_picture(user_id, picture) if picture.strip() else ''
            except PictureError as err:
                return _response(err.status, {"message": err.message})
            update_parts.append("picture = :picture")
            values[':picture'] = new_picture

        # Atualiza apenas os campos permitidos e garante que o usuário já exista no banco
        response = table.update_item(
            Key={'id': user_id},
            UpdateExpression="SET " + ", ".join(update_parts),
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeNames={'#n': 'name'},
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW"
        )

        updated_user = response.get('Attributes', {})
        if old_picture and old_picture != updated_user.get('picture'):
            _delete_old_picture(old_picture)
        _log_activity(user_id, 'profile_updated', name, f"{values[':city']} • {stance}")

        result = {"message": "Perfil atualizado com sucesso.", "user": updated_user}
        if JWT_SECRET:
            # Token novo com o nome atualizado (avaliações e eventos usam o nome do token)
            now = int(time.time())
            result["token"] = _create_jwt({
                "sub": str(updated_user.get('id', user_id)),
                "email": updated_user.get('email', ''),
                "name": updated_user.get('name', name),
                "role": updated_user.get('role', 'user'),
                "iat": now,
                "exp": now + TOKEN_EXPIRATION_SECONDS,
            })
        return _response(200, result)

    except ClientError as e:
        if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
            return _response(404, {"message": "Perfil de usuário não encontrado."})
        print(f"Erro DynamoDB ao atualizar perfil: {str(e)}")
        return _response(500, {"message": "Erro interno ao atualizar perfil."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao atualizar perfil: {str(e)}")
        return _response(500, {"message": "Erro interno ao atualizar perfil."})