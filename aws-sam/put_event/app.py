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
table_name = os.environ.get('TABLE_NAME', 'events')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "PUT,OPTIONS"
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
    if value is None or value == '':
        return None
    try:
        number = Decimal(str(value))
    except Exception:
        return None
    return number if number.is_finite() else None


def lambda_handler(event, context):
    try:
        # Obtém os dados do usuário autenticado via Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
        user_id = authorizer.get('userId')
        user_role = authorizer.get('role', 'user')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        body = json.loads(event.get('body') or '{}')

        # Prioriza o {id} da URL (/events/{id}), mantendo fallback para body.id
        event_id = path_params.get('id') or body.get('id')
        if not event_id:
            return _response(400, {"message": "O identificador 'id' do evento é obrigatório."})

        name = (body.get('name') or body.get('title') or '').strip()
        if not name:
            return _response(400, {"message": "O campo 'name' é obrigatório."})

        # Monta a expressão de atualização de forma dinâmica e segura
        update_parts = [
            "#n = :name",
            "description = :desc",
            "#dt = :date",
            "#loc = :location",
            "track_id = :track_id",
            "updated_at = :updated_at"
        ]
        expr_names = {
            '#n': 'name',
            '#dt': 'date',
            '#loc': 'location'
        }
        expr_values = {
            ':name': name,
            ':desc': str(body.get('description') or '').strip(),
            ':date': str(body.get('date') or '').strip(),
            ':location': str(body.get('location') or '').strip(),
            ':track_id': str(body.get('track_id') or '').strip(),
            ':updated_at': int(time.time())
        }

        for field in ('lat', 'lng'):
            number = _decimal(body.get(field))
            if number is not None:
                update_parts.append(f"{field} = :{field}")
                expr_values[f":{field}"] = number

        # Regra de autorização: apenas o criador do evento ou um admin pode editar
        if user_role == 'admin':
            condition_expr = "attribute_exists(id)"
        else:
            condition_expr = "attribute_exists(id) AND created_by = :uid"
            expr_values[':uid'] = user_id

        response = table.update_item(
            Key={'id': event_id},
            UpdateExpression="SET " + ", ".join(update_parts),
            ConditionExpression=condition_expr,
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
            ReturnValues="ALL_NEW"
        )

        return _response(200, {
            "message": "Evento atualizado com sucesso.",
            "event": response.get('Attributes', {})
        })

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            # Verifica se o evento não existe (404) ou se pertence a outro usuário (403)
            existing = table.get_item(Key={'id': event_id}).get('Item')
            if not existing:
                return _response(404, {"message": "Evento não encontrado."})
            return _response(403, {"message": "Você não tem permissão para editar este evento."})

        print(f"Erro DynamoDB ao atualizar evento: {str(err)}")
        return _response(500, {"message": "Erro interno ao atualizar evento."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao atualizar evento: {str(e)}")
        return _response(500, {"message": "Erro interno ao atualizar evento."})