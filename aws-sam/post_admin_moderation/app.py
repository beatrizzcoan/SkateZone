import uuid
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
        # Defesa em profundidade: valida autenticação e perfil 'admin'
        authorizer = _auth_context(event)
        admin_id = authorizer.get('userId')
        user_role = authorizer.get('role')

        if not admin_id:
            return _response(401, {"message": "Usuário não autenticado."})

        if user_role != 'admin':
            return _response(403, {"message": "Acesso restrito a administradores."})

        body = json.loads(event.get('body') or '{}')
        track_id = str(body.get('track_id') or body.get('id') or '').strip()
        approved = body.get('approved', True)

        if not track_id:
            return _response(400, {"message": "O campo 'track_id' é obrigatório."})

        if not isinstance(approved, bool):
            return _response(400, {"message": "O campo 'approved' deve ser um valor booleano (true ou false)."})

        response = table.update_item(
            Key={'id': track_id},
            UpdateExpression="SET approved = :a, moderated_by = :admin, moderated_at = :ts",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeValues={
                ':a': approved,
                ':admin': admin_id,
                ':ts': int(time.time())
            },
            ReturnValues="ALL_NEW"
        )

        track = response.get('Attributes', {})
        _log_activity(admin_id, 'track_moderated', track.get('name') or track_id,
                      "Aprovada" if approved else "Reprovada")

        return _response(200, {
            "message": "Status de moderação atualizado.",
            "track": track
        })

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            return _response(404, {"message": "Pista não encontrada."})
        print(f"Erro DynamoDB ao atualizar moderação: {str(err)}")
        return _response(500, {"message": "Erro interno ao atualizar status de moderação."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao atualizar moderação: {str(e)}")
        return _response(500, {"message": "Erro interno ao atualizar status de moderação."})