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
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    if http_method == "OPTIONS":
        return {"statusCode": 200, "headers": HEADERS, "body": ""}

    try:
        # Obtém o ID do usuário autenticado diretamente do Authorizer
        authorizer = _auth_context(event)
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

        structures = _structures(body.get('structures'))
        if structures is None:
            return _response(400, {"message": f"Estrutura inválida. Use itens de: {', '.join(TRACK_STRUCTURES)}."})

        track_id = str(uuid.uuid4())
        item = {
            'id': track_id,
            'name': name,
            'type': str(body.get('type') or 'Street').strip(),
            'address': str(body.get('address') or 'Grande Florianópolis').strip(),
            'lat': lat,
            'lng': lng,
            'structures': structures,
            'created_by': user_id,
            'created_at': int(time.time())
        }

        table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(id)"
        )

        _log_activity(user_id, 'track_created', name, f"{item['type']} • {item['address']}")

        return _response(201, {
            "message": "Pista cadastrada com sucesso!",
            "track": item
        })

    except json.JSONDecodeError:
        return _response(400, {"message": "Corpo da requisição JSON inválido."})
    except Exception as e:
        print(f"Erro interno ao cadastrar pista: {str(e)}")
        return _response(500, {"message": "Erro interno ao cadastrar pista."})