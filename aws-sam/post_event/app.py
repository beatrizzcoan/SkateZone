from decimal import Decimal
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
table_name = os.environ.get('TABLE_NAME', 'events')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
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


def _decimal(value):
    """Converte lat/lng para Decimal (o DynamoDB não aceita float). Ignora valores inválidos."""
    if value is None or value == '':
        return None
    try:
        number = Decimal(str(value))
    except Exception:
        return None
    return number if number.is_finite() else None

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


# RF11: tipos/modalidades aceitos (mesma lista do front em src/utils/options.js)
EVENT_TYPES = ("Campeonato", "Best Trick", "Sessão / Jam", "Aula / Workshop", "Exibição", "Outro")
MAX_ORGANIZER = 120


def _event_type(value):
    """Devolve o tipo canônico (sem diferenciar maiúsculas), 'Outro' se vazio, ou None se inválido."""
    text = str(value or '').strip()
    if not text:
        return 'Outro'
    for option in EVENT_TYPES:
        if option.lower() == text.lower():
            return option
    return None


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

        name = (body.get('name') or body.get('title') or '').strip()
        if not name:
            return _response(400, {"message": "O campo 'name' é obrigatório."})

        event_type = _event_type(body.get('type'))
        if event_type is None:
            return _response(400, {"message": f"Tipo de evento inválido. Use um de: {', '.join(EVENT_TYPES)}."})
        organizer = str(body.get('organizer') or authorizer.get('name') or '').strip()[:MAX_ORGANIZER]

        # Gera o ID sempre no servidor para evitar colisões ou manipulação
        event_id = str(uuid.uuid4())

        event_item = {
            'id': event_id,
            'name': name,
            'description': str(body.get('description') or '').strip(),
            'date': str(body.get('date') or '').strip(),
            'location': str(body.get('location') or '').strip(),
            'track_id': str(body.get('track_id') or '').strip(),
            'type': event_type,
            'organizer': organizer,
            'created_by': user_id,
            'interested_users': [],
            'created_at': int(time.time())
        }

        for field in ('lat', 'lng'):
            number = _decimal(body.get(field))
            if number is not None:
                event_item[field] = number

        table.put_item(
            Item=event_item,
            ConditionExpression="attribute_not_exists(id)"
        )

        _log_activity(user_id, 'event_created', name,
                      f"Data: {event_item['date']} • Local: {event_item['location']}")

        return _response(201, event_item)

    except ClientError as err:
        if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return _response(409, {"message": "Conflito ao gerar identificador do evento."})
        print(f"Erro DynamoDB ao criar evento: {str(err)}")
        return _response(500, {"message": "Erro interno ao criar evento."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao criar evento: {str(e)}")
        return _response(500, {"message": "Erro interno ao criar evento."})