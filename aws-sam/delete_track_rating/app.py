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
table_name = os.environ.get('TABLE_NAME', 'tracks')
table = dynamodb.Table(table_name)

MAX_ATTEMPTS = 3

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept",
    "Access-Control-Allow-Methods": "DELETE,OPTIONS"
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


def _average(ratings):
    values = [float(r['rating']) for r in ratings if 'rating' in r]
    return round(sum(values) / len(values), 2) if values else None


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    """DELETE /tracks/{id}/ratings: remove a avaliação do próprio usuário.

    Admin pode remover a de outra pessoa com ?user_id=<id>.
    """
    try:
        auth = _auth_context(event)
        user_id = auth.get('userId')
        user_role = auth.get('role', 'user')
        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        query_params = event.get('queryStringParameters') or {}
        track_id = str(path_params.get('id') or query_params.get('track_id') or '').strip()
        if not track_id:
            return _response(400, {"message": "O 'id' da pista é obrigatório na URL."})

        target_user = str(user_id)
        requested = str(query_params.get('user_id') or '').strip()
        if requested and requested != target_user:
            if user_role != 'admin':
                return _response(403, {"message": "Você só pode remover a sua própria avaliação."})
            target_user = requested

        for _ in range(MAX_ATTEMPTS):
            track = table.get_item(Key={'id': track_id}).get('Item')
            if not track:
                return _response(404, {"message": "Pista não encontrada."})

            ratings = track.get('ratings') or []
            index = next((i for i, r in enumerate(ratings) if str(r.get('user_id')) == target_user), None)
            if index is None:
                return _response(404, {"message": "Avaliação não encontrada."})

            try:
                response = table.update_item(
                    Key={'id': track_id},
                    UpdateExpression=f"REMOVE ratings[{index}]",
                    ConditionExpression=f"ratings[{index}].user_id = :uid",
                    ExpressionAttributeValues={':uid': target_user},
                    ReturnValues="ALL_NEW",
                )
            except ClientError as err:
                if err.response['Error']['Code'] != 'ConditionalCheckFailedException':
                    raise
                continue

            remaining = response.get('Attributes', {}).get('ratings', [])
            _log_activity(user_id, 'rating_deleted', track.get('name') or 'Pista',
                          ratings[index].get('comment') or '')
            return _response(200, {
                "message": "Avaliação removida com sucesso.",
                "ratingsCount": len(remaining),
                "average": _average(remaining),
            })

        return _response(409, {"message": "Conflito ao remover avaliação. Tente novamente."})

    except Exception as e:
        print(f"Erro interno ao remover avaliação: {str(e)}")
        return _response(500, {"message": "Erro interno ao remover avaliação."})
