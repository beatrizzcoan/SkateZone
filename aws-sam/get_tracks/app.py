from decimal import Decimal
import json
import os
import boto3


def _json_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Tipo não serializável: {type(obj)}")


def _load_tracks_from_db():
    table_name = os.environ.get("TABLE_NAME")
    if not table_name:
        return None

    endpoint = os.environ.get("DYNAMODB_ENDPOINT") or None
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"

    kwargs = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")

    table = boto3.resource("dynamodb", **kwargs).Table(table_name)
    items = table.scan().get("Items", [])
    if not items:
        return []

    normalized = []
    for item in items:
        normalized.append({
            "id": item.get("id"),
            "name": item.get("name") or item.get("nome"),
            "address": item.get("address") or item.get("endereco"),
            "lat": float(item["latitude"]) if "latitude" in item else float(item.get("lat", 0)),
            "lng": float(item["longitude"]) if "longitude" in item else float(item.get("lng", 0)),
            "type": item.get("type") or item.get("tipo", "Street"),
        })
    return normalized


def lambda_handler(event, context):
    try:
        tracks = _load_tracks_from_db()
        if not tracks:
            tracks = [
                {"id": "track-1", "name": "Pista de Skate Beira-Mar de São José", "lat": -27.5956, "lng": -48.6191, "type": "Street/Bowl"},
                {"id": "track-2", "name": "Pista de Skate Trindade", "lat": -27.5852, "lng": -48.5173, "type": "Street"},
            ]

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"tracks": tracks, "count": len(tracks)}, default=_json_default),
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao carregar mapa de pistas", "error": str(e)}),
        }