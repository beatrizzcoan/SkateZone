from decimal import Decimal, InvalidOperation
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
table = dynamodb.Table(os.environ.get('TABLE_NAME', 'tracks'))

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "PUT,OPTIONS"
}


def _decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def _response(status: int, payload: dict) -> dict:
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(payload, default=_decimal_default)}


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


def _coordinate(value, min_val: float, max_val: float):
    """None se ausente; False se inválida; Decimal se válida."""
    if value is None or value == '':
        return None
    try:
        coord = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False
    if not coord.is_finite() or not (Decimal(str(min_val)) <= coord <= Decimal(str(max_val))):
        return False
    return coord


# RF19: estruturas aceitas (mesma lista do front em src/utils/options.js)
TRACK_STRUCTURES = (
    "Corrimão", "Escada", "Caixote", "Banco", "Gap", "Funbox", "Mini ramp", "Half-pipe",
    "Bowl", "Quarter", "Iluminação", "Cobertura", "Banheiro", "Bebedouro", "Estacionamento",
)


def _structures(value):
    """Lista canônica e sem repetição, na ordem de TRACK_STRUCTURES; None se houver item inválido."""
    if value is None or value == '':
        return []
    if not isinstance(value, list):
        return None
    by_key = {option.lower(): option for option in TRACK_STRUCTURES}
    chosen = set()
    for item in value:
        option = by_key.get(str(item or '').strip().lower())
        if option is None:
            return None
        chosen.add(option)
    return [option for option in TRACK_STRUCTURES if option in chosen]


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    """PUT /tracks/{id}: edita nome, tipo, endereço e (opcional) coordenadas da pista."""
    track_id = None
    try:
        auth = _auth_context(event)
        user_id = auth.get('userId')
        user_role = auth.get('role', 'user')
        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        body = json.loads(event.get('body') or '{}')
        track_id = str(path_params.get('id') or body.get('id') or '').strip()
        if not track_id:
            return _response(400, {"message": "O 'id' da pista é obrigatório na URL."})

        name = str(body.get('name') or '').strip()
        if not name:
            return _response(400, {"message": "O campo 'name' é obrigatório."})

        structures = _structures(body.get('structures'))
        if structures is None:
            return _response(400, {"message": f"Estrutura inválida. Use itens de: {', '.join(TRACK_STRUCTURES)}."})

        update_parts = ["#n = :name", "#t = :type", "address = :address", "structures = :structures",
                        "updated_at = :updated_at"]
        names = {'#n': 'name', '#t': 'type'}
        values = {
            ':name': name,
            ':type': str(body.get('type') or 'Street').strip(),
            ':address': str(body.get('address') or '').strip(),
            ':structures': structures,
            ':updated_at': int(time.time()),
        }

        for field, (lo, hi) in (('lat', (-90.0, 90.0)), ('lng', (-180.0, 180.0))):
            coord = _coordinate(body.get(field), lo, hi)
            if coord is False:
                return _response(400, {"message": f"Coordenada '{field}' inválida."})
            if coord is not None:
                update_parts.append(f"{field} = :{field}")
                values[f":{field}"] = coord

        # Regra de autorização: apenas quem cadastrou a pista ou um admin pode editá-la
        if user_role == 'admin':
            condition = "attribute_exists(id)"
        else:
            condition = "attribute_exists(id) AND created_by = :uid"
            values[':uid'] = str(user_id)

        response = table.update_item(
            Key={'id': track_id},
            UpdateExpression="SET " + ", ".join(update_parts),
            ConditionExpression=condition,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )

        _log_activity(user_id, 'track_updated', name, f"{values[':type']} • {values[':address']}")
        return _response(200, {"message": "Pista atualizada com sucesso.", "track": response.get('Attributes', {})})

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            existing = table.get_item(Key={'id': track_id}).get('Item')
            if not existing:
                return _response(404, {"message": "Pista não encontrada."})
            return _response(403, {"message": "Você não tem permissão para editar esta pista."})
        print(f"Erro DynamoDB ao atualizar pista: {str(err)}")
        return _response(500, {"message": "Erro interno ao atualizar pista."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao atualizar pista: {str(e)}")
        return _response(500, {"message": "Erro interno ao atualizar pista."})
