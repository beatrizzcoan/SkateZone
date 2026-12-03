from decimal import Decimal
import boto3

dynamodb = boto3.resource(
    "dynamodb",
    endpoint_url="http://localhost:8000",
    region_name="sa-east-1",
    aws_access_key_id="local",
    aws_secret_access_key="local",
)

PISTAS = [
    (
        "track-1",
        "Pista de Skate Beira-Mar de São José",
        "Av. Acioni Souza Filho, São José - SC",
        "-27.5956",
        "-48.6191",
        "Street/Bowl",
    ),
    (
        "track-2",
        "Pista de Skate Trindade (Praça Bento Silvério)",
        "Trindade, Florianópolis - SC",
        "-27.5852",
        "-48.5173",
        "Street",
    ),
    (
        "track-3",
        "Skatepark Costeira",
        "Av. Prof. Henrique da Silva Fontes, Florianópolis - SC",
        "-27.6184",
        "-48.5288",
        "Flow Park",
    ),
]

EVENTOS = [
    (
        "event-1",
        "Campeonato Amador SkateZone SJ",
        "Pista Beira-Mar de São José",
        "2026-12-10",
        "Competição de Street Amador com premiações",
    ),
    (
        "event-2",
        "Best Trick Sessions Trindade",
        "Pista de Skate Trindade",
        "2026-12-18",
        "Sessão aberta de Best Trick no corrimão",
    ),
]


def populate():
    try:
        tracks_table = dynamodb.Table("tracks")
        for id_, nome, endereco, lat, lon, tipo in PISTAS:
            tracks_table.put_item(
                Item={
                    "id": id_,
                    "nome": nome,
                    "endereco": endereco,
                    "latitude": Decimal(lat),
                    "longitude": Decimal(lon),
                    "tipo": tipo,
                }
            )
        print(f"-> {len(PISTAS)} pistas de skate inseridas com sucesso.")
    except Exception as e:
        print(f"Erro ao popular pistas: {e}")

    try:
        events_table = dynamodb.Table("events")
        for id_, titulo, local, data, desc in EVENTOS:
            events_table.put_item(
                Item={
                    "id": id_,
                    "titulo": titulo,
                    "local": local,
                    "data": data,
                    "descricao": desc,
                    "interested_users": {"user-test-1"},
                }
            )
        print(f"-> {len(EVENTOS)} eventos inseridos com sucesso.")
    except Exception as e:
        print(f"Erro ao popular eventos: {e}")

    try:
        users_table = dynamodb.Table("users")
        users_table.put_item(
            Item={
                "id": "user-test-1",
                "email": "skater@example.com",
                "name": "Skatista de Teste",
                "role": "user",
            }
        )
        print("-> usuário de teste inserido com sucesso.")
    except Exception as e:
        print(f"Erro ao popular usuários: {e}")


if __name__ == "__main__":
    populate()