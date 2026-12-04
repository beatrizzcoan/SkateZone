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
table_name = os.environ.get('TABLE_NAME', 'tracks')
table = dynamodb.Table(table_name)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "DELETE,OPTIONS"
}


def _response(status: int, payload: dict) -> dict:
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(payload, default=str)}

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
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    track_id = None
    try:
        # Obtém os dados do usuário autenticado via Authorizer
        authorizer = _auth_context(event)
        user_id = authorizer.get('userId')
        user_role = authorizer.get('role', 'user')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        query_params = event.get('queryStringParameters') or {}
        path_params = event.get('pathParameters') or {}

        body_params = {}
        if event.get('body'):
            try:
                body_params = json.loads(event.get('body'))
            except Exception:
                body_params = {}
        if not isinstance(body_params, dict):
            body_params = {}

        track_id = (
            path_params.get('id') or
            query_params.get('id') or
            query_params.get('track_id') or
            body_params.get('id') or
            body_params.get('track_id')
        )

        if not track_id:
            return _response(400, {"message": "ID da pista é obrigatório."})

        track_id = str(track_id)

        # Regra de autorização: apenas quem cadastrou a pista ou um admin pode removê-la
        delete_kwargs = {'Key': {'id': track_id}}
        if user_role == 'admin':
            delete_kwargs['ConditionExpression'] = "attribute_exists(id)"
        else:
            delete_kwargs['ConditionExpression'] = "attribute_exists(id) AND created_by = :uid"
            delete_kwargs['ExpressionAttributeValues'] = {':uid': str(user_id)}

        deleted = table.delete_item(ReturnValues="ALL_OLD", **delete_kwargs).get('Attributes') or {}
        _log_activity(user_id, 'track_deleted', deleted.get('name') or track_id, deleted.get('address') or '')

        return _response(200, {"message": "Pista removida com sucesso!", "id": track_id})

    except ClientError as err:
        if err.response['Error']['Code'] == 'ConditionalCheckFailedException':
            # Diferencia pista inexistente (404) de pista de outro usuário (403)
            existing = table.get_item(Key={'id': track_id}).get('Item')
            if not existing:
                return _response(404, {"message": "Pista não encontrada."})
            return _response(403, {"message": "Você não tem permissão para remover esta pista."})

        print(f"Erro DynamoDB ao remover pista: {str(err)}")
        return _response(500, {"message": "Erro interno ao remover pista."})
    except Exception as e:
        print(f"Erro interno ao remover pista: {str(e)}")
        return _response(500, {"message": "Erro interno ao remover pista."})
