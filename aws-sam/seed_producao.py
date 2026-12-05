"""Coloca pistas e eventos de exemplo no DynamoDB (produção ou local).

Uso (na raiz do projeto, com as credenciais da AWS no terminal):

    pip install boto3
    python aws-sam/seed_producao.py --dono-email seu-email@gmail.com

* Encontra sozinho as tabelas criadas pelo Pulumi (skatezone-tracks-xxxx, ...).
  Se houver mais de um stack na conta (dev e prod), peça as tabelas pelo nome:
  --tabela-pistas, --tabela-eventos e --tabela-usuarios (veja os Outputs do deploy).
* --dono-email deixa os itens no nome dessa conta, que então pode editá-los e
  excluí-los no site. A conta precisa ter entrado no site pelo menos uma vez.
* Pode rodar de novo: itens que já existem (mesmo id) são mantidos como estão.
* --simular mostra o que seria gravado sem gravar nada.
* --local grava no DynamoDB Local do docker-compose (tabelas tracks, events, users).
"""
import argparse
import sys
import time
from datetime import date, timedelta
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

REGION = "sa-east-1"

# Coordenadas aproximadas: ajuste no site (Editar) se o pino não cair no lugar exato.
PISTAS = [
    {
        "id": "exemplo-pista-beira-mar-sj",
        "name": "Pista de Skate Beira-Mar de São José",
        "type": "Park",
        "address": "Av. Acioni Souza Filho, São José - SC",
        "lat": "-27.5956",
        "lng": "-48.6191",
    },
    {
        "id": "exemplo-pista-trindade",
        "name": "Pista de Skate Trindade",
        "type": "Street",
        "address": "Praça Bento Silvério, Trindade, Florianópolis - SC",
        "lat": "-27.5852",
        "lng": "-48.5173",
    },
    {
        "id": "exemplo-pista-coqueiros",
        "name": "Skatepark Parque de Coqueiros",
        "type": "Park",
        "address": "Parque de Coqueiros, Florianópolis - SC",
        "lat": "-27.6105",
        "lng": "-48.5800",
    },
]

# Datas relativas a hoje, para os eventos sempre aparecerem como próximos.
EVENTOS = [
    {
        "id": "exemplo-evento-campeonato-sj",
        "name": "Campeonato Amador SkateZone SJ",
        "type": "Campeonato",
        "location": "Pista de Skate Beira-Mar de São José",
        "track_id": "exemplo-pista-beira-mar-sj",
        "days_ahead": 14,
        "description": "Competição de street amador com premiação por categoria.",
        "lat": "-27.5956",
        "lng": "-48.6191",
    },
    {
        "id": "exemplo-evento-best-trick-trindade",
        "name": "Best Trick Sessions Trindade",
        "type": "Best Trick",
        "location": "Pista de Skate Trindade",
        "track_id": "exemplo-pista-trindade",
        "days_ahead": 21,
        "description": "Sessão aberta de best trick no corrimão. Traga o seu skate e o capacete.",
        "lat": "-27.5852",
        "lng": "-48.5173",
    },
]


def find_table(client, prefix, explicit):
    """Nome dado pelo usuário ou a única tabela que começa com o prefixo do Pulumi."""
    if explicit:
        return explicit
    names, kwargs = [], {}
    while True:
        page = client.list_tables(**kwargs)
        names += [n for n in page.get("TableNames", []) if n.startswith(prefix)]
        if not page.get("LastEvaluatedTableName"):
            break
        kwargs["ExclusiveStartTableName"] = page["LastEvaluatedTableName"]
    if len(names) == 1:
        return names[0]
    if not names:
        sys.exit(f"Nenhuma tabela começando com '{prefix}' na região {REGION}. "
                 "Confira as credenciais ou passe o nome da tabela.")
    sys.exit(f"Mais de uma tabela começa com '{prefix}' (provavelmente dev e prod): {', '.join(names)}.\n"
             "Passe os nomes de produção (veja os Outputs do deploy), por exemplo:\n"
             "  --tabela-pistas <tracks_table_name> --tabela-eventos <events_table_name> "
             "--tabela-usuarios <users_table_name>")


def find_owner(users_table, email):
    """id (sub do Google) do usuário com esse e-mail, lido da tabela de usuários."""
    wanted = email.strip().lower()
    kwargs = {"ProjectionExpression": "id, email, #n", "ExpressionAttributeNames": {"#n": "name"}}
    while True:
        page = users_table.scan(**kwargs)
        for user in page.get("Items", []):
            if str(user.get("email", "")).lower() == wanted:
                return str(user["id"]), user.get("name", "")
        if not page.get("LastEvaluatedKey"):
            return None, None
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def build_items(owner_id, owner_name):
    now = int(time.time())
    tracks = [{
        "id": p["id"], "name": p["name"], "type": p["type"], "address": p["address"],
        "lat": Decimal(p["lat"]), "lng": Decimal(p["lng"]),
        "structures": [], "photos": [], "ratings": [],
        "created_by": owner_id, "created_at": now,
    } for p in PISTAS]
    events = [{
        "id": e["id"], "name": e["name"], "type": e["type"], "organizer": owner_name or "SkateZone",
        "date": (date.today() + timedelta(days=e["days_ahead"])).isoformat(),
        "location": e["location"], "track_id": e["track_id"], "description": e["description"],
        "lat": Decimal(e["lat"]), "lng": Decimal(e["lng"]),
        "interested_users": [], "created_by": owner_id, "created_at": now,
    } for e in EVENTOS]
    return tracks, events


def put_new(table, item):
    """Grava só se o id ainda não existir. Devolve True se gravou."""
    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(id)")
        return True
    except ClientError as err:
        if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def main():
    parser = argparse.ArgumentParser(description="Pistas e eventos de exemplo para o SkateZone.")
    parser.add_argument("--dono-email", help="e-mail da conta que será dona dos itens (precisa ter entrado no site)")
    parser.add_argument("--tabela-pistas")
    parser.add_argument("--tabela-eventos")
    parser.add_argument("--tabela-usuarios")
    parser.add_argument("--simular", action="store_true", help="mostra o que seria gravado, sem gravar")
    parser.add_argument("--sim", action="store_true", help="não pede confirmação")
    parser.add_argument("--local", action="store_true", help="usa o DynamoDB Local (http://localhost:8000)")
    args = parser.parse_args()

    if args.local:
        kwargs = {"endpoint_url": "http://localhost:8000", "region_name": REGION,
                  "aws_access_key_id": "local", "aws_secret_access_key": "local"}
        names = (args.tabela_pistas or "tracks", args.tabela_eventos or "events", args.tabela_usuarios or "users")
    else:
        kwargs = {"region_name": REGION}

    try:
        resource = boto3.resource("dynamodb", **kwargs)
        if not args.local:
            client = boto3.client("dynamodb", **kwargs)
            names = (find_table(client, "skatezone-tracks-", args.tabela_pistas),
                     find_table(client, "skatezone-events-", args.tabela_eventos),
                     find_table(client, "skatezone-users-", args.tabela_usuarios))
    except NoCredentialsError:
        sys.exit("Sem credenciais da AWS. Defina AWS_ACCESS_KEY_ID e AWS_SECRET_ACCESS_KEY no terminal.")

    tracks_table, events_table, users_table = (resource.Table(n) for n in names)

    owner_id, owner_name = "exemplo", ""
    if args.dono_email:
        owner_id, owner_name = find_owner(users_table, args.dono_email)
        if not owner_id:
            sys.exit(f"Nenhum usuário com o e-mail {args.dono_email}. Entre no site com essa conta e rode de novo.")

    tracks, events = build_items(owner_id, owner_name)

    print(f"Tabelas: pistas={names[0]}  eventos={names[1]}  usuários={names[2]}")
    print(f"Dono dos itens: {owner_name or owner_id} ({owner_id})"
          + ("" if args.dono_email else "  -> só um admin poderá editá-los no site"))
    for t in tracks:
        print(f"  pista  {t['name']}  ({t['address']})")
    for e in events:
        print(f"  evento {e['name']}  em {e['date']}  ({e['location']})")

    if args.simular:
        print("Simulação: nada foi gravado.")
        return
    if not args.sim and input("Gravar esses itens? [s/N] ").strip().lower() not in ("s", "sim"):
        print("Cancelado. Nada foi gravado.")
        return

    created = skipped = 0
    for table, items in ((tracks_table, tracks), (events_table, events)):
        for item in items:
            if put_new(table, item):
                created += 1
            else:
                skipped += 1
    print(f"Pronto: {created} gravados, {skipped} já existiam e ficaram como estavam.")


if __name__ == "__main__":
    main()
