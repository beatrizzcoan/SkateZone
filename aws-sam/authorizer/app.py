import base64
import hashlib
import hmac
import json
import os
import time

JWT_SECRET = os.environ.get('JWT_SECRET', '')


def _base64url_decode(input_str: str) -> bytes:
    rem = len(input_str) % 4
    if rem > 0:
        input_str += '=' * (4 - rem)
    return base64.urlsafe_b64decode(input_str.encode('utf-8'))


def verify_jwt(token: str, secret: str) -> dict | None:
    """Valida a assinatura HMAC-SHA256 e a expiração (exp) do JWT."""
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None

        header_b64, payload_b64, signature_b64 = parts

        # Recalcula a assinatura e compara em tempo constante (evita timing attacks)
        signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
        expected_sig = hmac.new(secret.encode('utf-8'), signing_input, hashlib.sha256).digest()
        actual_sig = _base64url_decode(signature_b64)

        if not hmac.compare_digest(expected_sig, actual_sig):
            return None

        payload = json.loads(_base64url_decode(payload_b64).decode('utf-8'))

        # Verifica expiração
        now = int(time.time())
        if payload.get('exp', 0) < now:
            return None

        return payload
    except Exception:
        return None


def generate_policy(principal_id: str, effect: str, resource: str, context: dict = None) -> dict:
    """Gera a política IAM exigida pelo AWS API Gateway."""
    # Libera/bloqueia o stage inteiro para evitar problemas de cache de rota no API Gateway
    arn_parts = resource.split(':')
    api_gw_arn = ':'.join(arn_parts[:5])
    stage_wildcard = f"{arn_parts[5].split('/')[0]}/*"
    resource_arn = f"{api_gw_arn}:{stage_wildcard}"

    policy = {
        "principalId": principal_id,
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Action": "execute-api:Invoke",
                    "Effect": effect,
                    "Resource": resource_arn
                }
            ]
        }
    }

    if context:
        policy["context"] = context

    return policy


def _build_context(payload: dict) -> dict:
    """Dados do usuário repassados às Lambdas (valores precisam ser strings)."""
    return {
        "userId": str(payload['sub']),
        "email": str(payload.get('email', '')),
        "name": str(payload.get('name', '')),
        "role": str(payload.get('role', 'user')),
    }


def _authenticate(auth_header: str) -> dict | None:
    """Valida o cabeçalho 'Bearer <token>' e devolve o payload do JWT (ou None)."""
    if not JWT_SECRET or not auth_header.startswith('Bearer '):
        return None
    token = auth_header.split(' ', 1)[1].strip()
    payload = verify_jwt(token, JWT_SECRET)
    if not payload or not payload.get('sub'):
        return None
    return payload


def _http_api_handler(event: dict) -> dict:
    """HTTP API (API Gateway v2, deploy via Pulumi): payload 2.0 com resposta simples.

    O contexto chega às Lambdas em requestContext.authorizer.lambda. A checagem de
    perfil 'admin' fica nas próprias Lambdas de /admin: o resultado deste authorizer
    é cacheado por token para TODAS as rotas, então negar por rota aqui contaminaria
    o cache das demais.
    """
    headers = {str(k).lower(): v for k, v in (event.get('headers') or {}).items()}
    auth_header = headers.get('authorization') or ''
    if not auth_header:
        identity = event.get('identitySource') or []
        auth_header = identity[0] if identity else ''

    payload = _authenticate(str(auth_header).strip())
    if not payload:
        return {"isAuthorized": False}
    return {"isAuthorized": True, "context": _build_context(payload)}


def lambda_handler(event, context):
    # HTTP API (Pulumi) envia version 2.0 / routeArn; REST API (SAM) envia methodArn.
    if event.get('version') == '2.0' or 'routeArn' in event:
        return _http_api_handler(event)

    auth_header = event.get('authorizationToken') or ''
    method_arn = event.get('methodArn', '')

    payload = _authenticate(auth_header)
    if not payload:
        raise Exception("Unauthorized")  # Retorna 401 no API Gateway

    user_id = payload['sub']
    user_role = payload.get('role', 'user')

    # Controle de acesso (RBAC): bloqueia rotas /admin/* se o usuário não for admin
    if '/admin/' in method_arn and user_role != 'admin':
        return generate_policy(user_id, 'Deny', method_arn)  # Retorna 403 Forbidden

    # Injeta os dados do usuário no contexto para as próximas Lambdas lerem
    return generate_policy(user_id, 'Allow', method_arn, _build_context(payload))
