from decimal import Decimal, InvalidOperation
import json
import os
import time
import uuid
import boto3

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


def _parse_coordinate(value, default_val: str, min_val: float, max_val: float) -> Decimal | None:
    """Valida e converte coordenada geográfica para Decimal dentro dos limites válidos."""
    raw = default_val if (value is None or value == '') else str(value).strip()
    try:
        coord = Decimal(raw)
        if not coord.is_finite() or not (Decimal(str(min_val)) <= coord <= Decimal(str(max_val))):
            return None
        return coord
    except (InvalidOperation, ValueError):
        return None


def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = event.get('requestContext', {}).get('authorizer', {})
        user_id = authorizer.get('userId')

        if not user_id:
            return _response(401, {"message": "Usuário não autenticado."})

        body = json.loads(event.get('body') or '{}')
        name = str(body.get('name') or body.get('nome') or '').strip()

        if not name:
            return _response(400, {"message": "O campo 'name' é obrigatório."})

        lat = _parse_coordinate(body.get('lat'), '-27.5956', -90.0, 90.0)
        lng = _parse_coordinate(body.get('lng'), '-48.6191', -180.0, 180.0)

        if lat is None or lng is None:
            return _response(400, {"message": "Coordenadas 'lat' ou 'lng' inválidas."})

        track_id = str(uuid.uuid4())
        item = {
            'id': track_id,
            'name': name,
            'type': str(body.get('type') or 'Street').strip(),
            'address': str(body.get('address') or 'Grande Florianópolis').strip(),
            'lat': lat,
            'lng': lng,
            'created_by': user_id,
            'created_at': int(time.time())
        }

        table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(id)"
        )

        return _response(201, {
            "message": "Pista cadastrada com sucesso!",
            "track": item
        })

    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao cadastrar pista: {str(e)}")
        return _response(500, {"message": "Erro interno ao cadastrar pista."})