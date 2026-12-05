import base64
import hashlib
import hmac
import json
import os
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import boto3

# Configuração do DynamoDB (suporta ambiente local e AWS)
dynamodb_endpoint = os.environ.get('DYNAMODB_ENDPOINT')
dynamodb = boto3.resource(
    'dynamodb',
    endpoint_url=dynamodb_endpoint if dynamodb_endpoint else None
)
table_name = os.environ.get('TABLE_NAME', 'users')
table = dynamodb.Table(table_name)

GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')
JWT_SECRET = os.environ.get('JWT_SECRET', '')
TOKEN_EXPIRATION_SECONDS = 86400  # 24 horas

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "POST,OPTIONS"
}


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body, default=str)
    }


def _base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('utf-8')


def create_jwt(payload: dict, secret: str) -> str:
    """Gera um JWT HS256 usando apenas a biblioteca padrão do Python."""
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _base64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))
    payload_b64 = _base64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))
    
    signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
    signature = hmac.new(secret.encode('utf-8'), signing_input, hashlib.sha256).digest()
    signature_b64 = _base64url_encode(signature)
    
    return f"{header_b64}.{payload_b64}.{signature_b64}"


def verify_google_token(credential: str) -> dict | None:
    """Valida o ID Token junto ao Google e verifica o Client ID (aud)."""
    query = urllib.parse.urlencode({"id_token": credential})
    google_url = f"https://oauth2.googleapis.com/tokeninfo?{query}"
    req = urllib.request.Request(google_url)

    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            user_info = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError:
        return None

    if "error" in user_info:
        return None

    # Verifica se o emissor é realmente o Google
    if user_info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        return None

    # Verifica se o token foi gerado especificamente para o seu frontend (Audience)
    if GOOGLE_CLIENT_ID and user_info.get("aud") != GOOGLE_CLIENT_ID:
        return None

    # Verifica se o e-mail foi verificado pelo Google
    if str(user_info.get("email_verified")).lower() != "true":
        return None

    return user_info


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


def lambda_handler(event, context):
    try:
        if not JWT_SECRET:
            print("ERRO CRÍTICO: Variável de ambiente JWT_SECRET não configurada.")
            return _response(500, {"message": "Erro de configuração interna do servidor."})

        body = json.loads(event.get('body') or '{}')
        credential = body.get('credential')

        if not credential or not isinstance(credential, str):
            return _response(400, {"message": "O campo 'credential' (Google ID Token) é obrigatório."})

        user_info = verify_google_token(credential)
        if not user_info:
            return _response(401, {"message": "Token do Google inválido, expirado ou não autorizado para este aplicativo."})

        user_id = user_info['sub']
        email = user_info.get('email', '')
        name = user_info.get('name', '')
        picture = user_info.get('picture', '')

        # Busca usuário no DynamoDB
        db_response = table.get_item(Key={'id': user_id})
        existing_user = db_response.get('Item')

        if not existing_user:
            user_item = {
                'id': user_id,
                'email': email,
                'name': name,
                'picture': picture,
                'city': '',
                'role': 'user',  # 'user' ou 'admin'
                'created_at': int(time.time())
            }
            table.put_item(Item=user_item)
            user_data = user_item
            _log_activity(user_id, 'account_created', name or email, "Primeiro acesso com Google")
        else:
            user_data = existing_user
            _log_activity(user_id, 'login', user_data.get('name') or email, "Entrada com Google")

        # Gera o token JWT próprio da aplicação com a role do usuário
        now = int(time.time())
        jwt_payload = {
            "sub": user_data['id'],
            "email": user_data.get('email', ''),
            "name": user_data.get('name', ''),
            "role": user_data.get('role', 'user'),
            "iat": now,
            "exp": now + TOKEN_EXPIRATION_SECONDS
        }
        app_token = create_jwt(jwt_payload, JWT_SECRET)

        return _response(200, {
            "message": "Autenticação realizada com sucesso.",
            "user": user_data,
            "token": app_token
        })

    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        # Loga o erro real no CloudWatch, mas não expõe detalhes ao cliente
        print(f"Erro interno no login: {str(e)}")
        return _response(500, {"message": "Erro interno ao processar autenticação."})