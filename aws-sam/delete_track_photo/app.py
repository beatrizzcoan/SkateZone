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

PHOTOS_BUCKET = os.environ.get('PHOTOS_BUCKET', '')
MAX_ATTEMPTS = 3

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


def _delete_from_bucket(url: str):
    """Remove o arquivo do S3 quando a foto foi enviada para o bucket (best-effort)."""
    if not PHOTOS_BUCKET or not str(url).startswith('/photos/'):
        return
    try:
        boto3.client('s3').delete_object(Bucket=PHOTOS_BUCKET, Key=str(url).lstrip('/'))
    except Exception as e:
        print(f"Falha ao remover a foto do S3: {e}")


def _auth_context(event) -> dict:
    """Contexto do Authorizer: REST API (SAM) usa requestContext.authorizer;
    HTTP API (Pulumi, payload 2.0) usa requestContext.authorizer.lambda."""
    authorizer = (event.get('requestContext') or {}).get('authorizer') or {}
    return authorizer.get('lambda') or authorizer


def lambda_handler(event, context):
    try:
        auth = _auth_context(event)
        user_id = auth.get('userId')
        user_role = auth.get('role', 'user')
        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        path_params = event.get('pathParameters') or {}
        track_id = str(path_params.get('id') or '').strip()
        photo_id = str(path_params.get('photoId') or '').strip()
        if not track_id or not photo_id:
            return _response(400, {"message": "Informe a pista e a foto na URL: /tracks/{id}/photos/{photoId}."})

        for _ in range(MAX_ATTEMPTS):
            track = table.get_item(Key={'id': track_id}).get('Item')
            if not track:
                return _response(404, {"message": "Pista não encontrada."})

            photos = track.get('photos') or []
            index = next((i for i, p in enumerate(photos)
                          if isinstance(p, dict) and str(p.get('id')) == photo_id), None)
            if index is None:
                return _response(404, {"message": "Foto não encontrada."})

            photo = photos[index]
            # Regra: quem enviou a foto, o dono da pista ou um admin podem removê-la
            allowed = (
                user_role == 'admin'
                or str(photo.get('user_id')) == str(user_id)
                or str(track.get('created_by')) == str(user_id)
            )
            if not allowed:
                return _response(403, {"message": "Você não tem permissão para remover esta foto."})

            try:
                table.update_item(
                    Key={'id': track_id},
                    UpdateExpression=f"REMOVE photos[{index}]",
                    ConditionExpression=f"photos[{index}].id = :pid",
                    ExpressionAttributeValues={':pid': photo_id},
                )
            except ClientError as err:
                if err.response['Error']['Code'] != 'ConditionalCheckFailedException':
                    raise
                continue  # a lista mudou entre a leitura e a escrita: relê e tenta de novo

            _delete_from_bucket(photo.get('url', ''))
            _log_activity(user_id, 'photo_deleted', track.get('name') or 'Pista', track.get('address') or '')
            return _response(200, {"message": "Foto removida com sucesso.", "id": photo_id})

        return _response(409, {"message": "Conflito ao remover a foto. Tente novamente."})

    except Exception as e:
        print(f"Erro interno ao remover foto: {str(e)}")
        return _response(500, {"message": "Erro interno ao remover foto."})
