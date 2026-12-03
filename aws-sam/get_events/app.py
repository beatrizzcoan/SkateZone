import json
import os
import boto3


def _scan_table(table_name):
    """Lê todos os itens da tabela (com paginação)."""
    endpoint = os.environ.get("DYNAMODB_ENDPOINT") or None
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"
    kwargs = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")

    table = boto3.resource("dynamodb", **kwargs).Table(table_name)
    items, scan_kwargs = [], {}
    while True:
        response = table.scan(**scan_kwargs)
        items.extend(response.get("Items", []))
        last_key = response.get("LastEvaluatedKey")
        if not last_key:
            return items
        scan_kwargs["ExclusiveStartKey"] = last_key


def _load_events():
    table_name = os.environ.get("TABLE_NAME")
    if table_name:
        items = _scan_table(table_name)
        if items:
            return [
                {
                    "id": item.get("id"),
                    "name": item.get("name") or item.get("titulo"),
                    "location": item.get("location") or item.get("local"),
                    "date": item.get("date") or item.get("data"),
                    "description": item.get("description") or item.get("descricao", ""),
                }
                for item in items
            ]

    # Sem tabela configurada (ou tabela vazia): dados de exemplo
    return [
        {"id": "event-1", "name": "Campeonato Amador SkateZone SJ", "date": "2026-12-10", "location": "Pista Beira-Mar de São José"},
    ]


def lambda_handler(event, context):
    try:
        params = event.get("queryStringParameters") or {}
        location_filter = params.get("location") or params.get("city")
        date_filter = params.get("date")

        events = _load_events()
        if location_filter:
            events = [e for e in events if location_filter.lower() in str(e.get("location", "")).lower()]
        if date_filter:
            events = [e for e in events if str(e.get("date", "")).lower() == date_filter.lower()]

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"events": events, "count": len(events)}),
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao buscar eventos", "error": str(e)}),
        }