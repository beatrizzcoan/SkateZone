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


def lambda_handler(event, context):
    event_id = None
    try:
        # Obtém os dados do usuário autenticado via Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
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

        table.delete_item(**delete_kwargs)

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