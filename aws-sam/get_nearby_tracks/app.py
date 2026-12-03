import json
import math
import os
import boto3


def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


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


def _load_tracks():
    table_name = os.environ.get("TABLE_NAME")
    if table_name:
        items = _scan_table(table_name)
        if items:
            return [
                {
                    "id": item.get("id"),
                    "name": item.get("name") or item.get("nome"),
                    "address": item.get("address") or item.get("endereco"),
                    "lat": float(item["latitude"]) if "latitude" in item else float(item.get("lat", 0)),
                    "lng": float(item["longitude"]) if "longitude" in item else float(item.get("lng", 0)),
                    "type": item.get("type") or item.get("tipo", "Street"),
                }
                for item in items
            ]

    # Sem tabela configurada (ou tabela vazia): dados de exemplo
    return [
        {"id": "track-1", "name": "Pista de Skate Beira-Mar de São José", "lat": -27.5956, "lng": -48.6191},
        {"id": "track-2", "name": "Pista de Skate Trindade", "lat": -27.5852, "lng": -48.5173},
    ]


def lambda_handler(event, context):
    try:
        params = event.get("queryStringParameters") or {}
        user_lat = float(params.get("lat", -27.5956))
        user_lng = float(params.get("lng", -48.6191))

        all_tracks = _load_tracks()
        for track in all_tracks:
            track["distanceKm"] = round(calculate_distance(user_lat, user_lng, track["lat"], track["lng"]), 2)

        sorted_tracks = sorted(all_tracks, key=lambda x: x["distanceKm"])

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"nearbyTracks": sorted_tracks}),
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao buscar pistas próximas", "error": str(e)}),
        }