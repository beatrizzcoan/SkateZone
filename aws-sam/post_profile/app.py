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

        if city is not None and not isinstance(city, str):
            return _response(400, {"message": "O campo 'city' deve ser um texto válido."})

        if stance not in VALID_STANCES:
            return _response(400, {"message": "O campo 'stance' deve ser 'regular' ou 'goofy'."})

        # Atualiza apenas os campos permitidos e garante que o usuário já exista no banco
        response = table.update_item(
            Key={'id': user_id},
            UpdateExpression="SET #n = :name, city = :city, stance = :stance",
            ConditionExpression="attribute_exists(id)",
            ExpressionAttributeNames={'#n': 'name'},
            ExpressionAttributeValues={
                ':name': name.strip(),
                ':city': (city or '').strip(),
                ':stance': stance
            },
            ReturnValues="ALL_NEW"
        )

        updated_user = response.get('Attributes', {})
        _log_activity(user_id, 'profile_updated', name.strip(), f"{(city or '').strip()} • {stance}")

        return _response(200, {
            "message": "Perfil atualizado com sucesso.",
            "user": updated_user
        })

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