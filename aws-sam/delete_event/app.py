import uuid
import time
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
table_name = os.environ.get('TABLE_NAME', 'events')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "DELETE,OPTIONS"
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


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    event_id = None
    try:
        # Obtém os dados do usuário autenticado via Authorizer
        authorizer = _auth_context(event)
        user_id = authorizer.get('userId')
        user_role = authorizer.get('role', 'user')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        query_params = event.get('queryStringParameters') or {}
        body = json.loads(event.get('body') or '{}')

        # Prioriza o {id} da URL (/events/{id}), mantendo fallback para query/body
        event_id = path_params.get('id') or query_params.get('id') or body.get('id')

        if not event_id:
            return _response(400, {"message": "O identificador 'id' do evento é obrigatório."})

        # Regra de autorização: apenas o criador do evento ou um admin pode excluir
        delete_kwargs = {'Key': {'id': event_id}}
        if user_role == 'admin':
            delete_kwargs['ConditionExpression'] = "attribute_exists(id)"
        else:
            delete_kwargs['ConditionExpression'] = "attribute_exists(id) AND created_by = :uid"
            delete_kwargs['ExpressionAttributeValues'] = {':uid': user_id}

        deleted = table.delete_item(ReturnValues="ALL_OLD", **delete_kwargs).get('Attributes') or {}
        _log_activity(user_id, 'event_deleted', deleted.get('name') or event_id,
                      f"Data: {deleted.get('date', '')} • Local: {deleted.get('location', '')}")

        return _response(200, {"message": "Evento removido com sucesso."})

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            # Diferencia entre evento inexistente (404) e evento de outro usuário (403)
            existing = table.get_item(Key={'id': event_id}).get('Item')
            if not existing:
                return _response(404, {"message": "Evento não encontrado."})
            return _response(403, {"message": "Você não tem permissão para remover este evento."})

        print(f"Erro DynamoDB ao remover evento: {str(err)}")
        return _response(500, {"message": "Erro interno ao remover evento."})
    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao remover evento: {str(e)}")
        return _response(500, {"message": "Erro interno ao remover evento."})