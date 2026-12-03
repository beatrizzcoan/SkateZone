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


def lambda_handler(event, context):
    if not JWT_SECRET:
        raise Exception("Unauthorized")

    auth_header = event.get('authorizationToken') or ''
    method_arn = event.get('methodArn', '')

    # Espera o formato: "Bearer <token>"
    if not auth_header.startswith('Bearer '):
        raise Exception("Unauthorized")  # Retorna 401 no API Gateway

    token = auth_header.split(' ', 1)[1].strip()
    payload = verify_jwt(token, JWT_SECRET)

    if not payload or not payload.get('sub'):
        raise Exception("Unauthorized")  # Retorna 401 no API Gateway

    user_id = payload['sub']
    user_role = payload.get('role', 'user')

    # Controle de acesso (RBAC): bloqueia rotas /admin/* se o usuário não for admin
    if '/admin/' in method_arn and user_role != 'admin':
        return generate_policy(user_id, 'Deny', method_arn)  # Retorna 403 Forbidden

    # Injeta os dados do usuário no contexto para as próximas Lambdas lerem
    auth_context = {
        "userId": str(user_id),
        "email": str(payload.get('email', '')),
        "role": str(user_role)
    }

    return generate_policy(user_id, 'Allow', method_arn, auth_context)