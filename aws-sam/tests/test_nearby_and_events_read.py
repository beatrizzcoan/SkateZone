from unittest import mock
import os
from decimal import Decimal

from helpers import LambdaTestCase, parse

# ~1 grau de latitude = 111,19 km; Beira-Mar de São José -> Trindade ≈ 10 km
BEIRA_MAR = (-27.5956, -48.6191)
TRINDADE = (-27.5852, -48.5173)


class CalculateDistanceTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_nearby_tracks")

    def test_mesmo_ponto_tem_distancia_zero(self):
        self.assertEqual(self.mod.calculate_distance(*BEIRA_MAR, *BEIRA_MAR), 0)

    def test_um_grau_de_latitude(self):
        self.assertAlmostEqual(self.mod.calculate_distance(0, 0, 1, 0), 111.19, delta=0.05)

    def test_pistas_de_florianopolis(self):
        self.assertAlmostEqual(self.mod.calculate_distance(*BEIRA_MAR, *TRINDADE), 10.1, delta=0.3)

    def test_distancia_e_simetrica(self):
        ida = self.mod.calculate_distance(*BEIRA_MAR, *TRINDADE)
        volta = self.mod.calculate_distance(*TRINDADE, *BEIRA_MAR)
        self.assertAlmostEqual(ida, volta)


class GetNearbyTracksTests(LambdaTestCase):
    TRACKS = [
        {"id": "trindade", "name": "Trindade", "lat": Decimal("-27.5852"), "lng": Decimal("-48.5173")},
        {"id": "beira-mar", "name": "Beira-Mar", "lat": Decimal("-27.5956"), "lng": Decimal("-48.6191")},
    ]

    def test_ordena_por_distancia(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": self.TRACKS}
        status, body = parse(mod.lambda_handler({"queryStringParameters": {"lat": "-27.585", "lng": "-48.518"}}, None))
        self.assertEqual(status, 200)
        tracks = body["nearbyTracks"]
        self.assertEqual(tracks[0]["id"], "trindade")
        self.assertLessEqual(tracks[0]["distanceKm"], tracks[1]["distanceKm"])

    def test_sem_parametros_usa_localizacao_padrao(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": self.TRACKS}
        status, body = parse(mod.lambda_handler({}, None))
        self.assertEqual(status, 200)
        self.assertEqual(body["nearbyTracks"][0]["id"], "beira-mar")
        self.assertEqual(body["nearbyTracks"][0]["distanceKm"], 0)

    def test_tabela_vazia_usa_pistas_de_exemplo(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": []}
        status, body = parse(mod.lambda_handler({}, None))
        self.assertEqual(status, 200)
        self.assertEqual([t["id"] for t in body["nearbyTracks"]], ["track-1", "track-2"])

    def test_sem_TABLE_NAME_usa_pistas_de_exemplo_ordenadas_por_distancia(self):
        mod = self.load("get_nearby_tracks")
        status, body = parse(mod.lambda_handler({"queryStringParameters": {"lat": "-27.585", "lng": "-48.518"}}, None))
        self.assertEqual(status, 200)
        tracks = body["nearbyTracks"]
        self.assertEqual(tracks[0]["id"], "track-2")  # Trindade é a mais próxima
        self.assertLessEqual(tracks[0]["distanceKm"], tracks[1]["distanceKm"])

    def test_le_todas_as_paginas_do_scan(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.side_effect = [
            {"Items": [self.TRACKS[0]], "LastEvaluatedKey": {"id": "trindade"}},
            {"Items": [self.TRACKS[1]]},
        ]
        _, body = parse(mod.lambda_handler({}, None))
        self.assertEqual(len(body["nearbyTracks"]), 2)

    def test_le_pistas_do_dynamodb_com_nomes_de_campos_alternativos(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": [
            {"id": "longe", "name": "Longe", "lat": Decimal("-23.55"), "lng": Decimal("-46.63")},
            {"id": "perto", "nome": "Perto", "endereco": "Rua A", "latitude": Decimal("-27.60"),
             "longitude": Decimal("-48.62"), "tipo": "Bowl"},
        ]}
        status, body = parse(mod.lambda_handler({"queryStringParameters": {"lat": "-27.5956", "lng": "-48.6191"}}, None))
        self.assertEqual(status, 200)
        first, second = body["nearbyTracks"]
        self.assertEqual((first["id"], first["name"], first["address"], first["type"]), ("perto", "Perto", "Rua A", "Bowl"))
        self.assertEqual(second["id"], "longe")
        self.assertAlmostEqual(second["distanceKm"], 492, delta=5)  # Florianópolis -> São Paulo

    def test_distancia_e_arredondada_em_2_casas(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": self.TRACKS}
        _, body = parse(mod.lambda_handler({"queryStringParameters": {"lat": "-27.0", "lng": "-48.0"}}, None))
        for track in body["nearbyTracks"]:
            self.assertEqual(track["distanceKm"], round(track["distanceKm"], 2))

    def test_resposta_tem_cors(self):
        mod = self.load("get_nearby_tracks", TABLE_NAME="tracks")
        self.tables["tracks"].scan.return_value = {"Items": []}
        self.assertEqual(mod.lambda_handler({}, None)["headers"]["Access-Control-Allow-Origin"], "*")


class GetEventsTests(LambdaTestCase):
    ITEMS = [
        {"id": "e1", "name": "Campeonato", "location": "Beira-Mar de São José", "date": "2026-12-10"},
        {"id": "e2", "titulo": "Sessão Noturna", "local": "Trindade, Florianópolis", "data": "2026-12-18",
         "descricao": "Best trick"},
        {"id": "e3", "name": "Cobertura", "location": "Praça de Itajaí", "date": "2026-12-18"},
    ]

    def setUp(self):
        super().setUp()
        self.mod = self.load("get_events", TABLE_NAME="events")
        self.tables["events"].scan.return_value = {"Items": self.ITEMS}

    def call(self, **query):
        return parse(self.mod.lambda_handler({"queryStringParameters": query or None}, None))

    def test_lista_todos_normalizando_campos_em_portugues(self):
        status, body = self.call()
        self.assertEqual((status, body["count"]), (200, 3))
        e2 = body["events"][1]
        self.assertEqual((e2["name"], e2["location"], e2["date"], e2["description"]),
                         ("Sessão Noturna", "Trindade, Florianópolis", "2026-12-18", "Best trick"))

    def test_filtro_por_local_ignora_maiusculas(self):
        _, body = self.call(location="FLORIANÓPOLIS")
        self.assertEqual([e["id"] for e in body["events"]], ["e2"])

    def test_city_funciona_como_alias_de_location(self):
        _, body = self.call(city="itajaí")
        self.assertEqual([e["id"] for e in body["events"]], ["e3"])

    def test_filtro_por_data_exata(self):
        _, body = self.call(date="2026-12-18")
        self.assertEqual([e["id"] for e in body["events"]], ["e2", "e3"])

    def test_filtros_combinados(self):
        _, body = self.call(date="2026-12-18", location="itajaí")
        self.assertEqual([e["id"] for e in body["events"]], ["e3"])

    def test_filtro_sem_resultado_devolve_lista_vazia(self):
        _, body = self.call(location="Mars")
        self.assertEqual((body["events"], body["count"]), ([], 0))

    def test_tabela_vazia_devolve_lista_vazia(self):
        """Com tabela configurada não há evento fictício (ele daria 404 ao marcar interesse)."""
        self.tables["events"].scan.return_value = {"Items": []}
        status, body = self.call()
        self.assertEqual((status, body["count"]), (200, 0))

    def test_devolve_coordenadas_dono_e_interessados(self):
        self.tables["events"].scan.return_value = {"Items": [
            {"id": "e9", "name": "Jam", "location": "SJ", "date": "2026-12-01", "created_by": "u1",
             "lat": Decimal("-27.5"), "lng": Decimal("-48.6"), "interested_users": {"u2", "u3"}},
        ]}
        _, body = self.call()
        event = body["events"][0]
        self.assertEqual((event["lat"], event["lng"], event["created_by"]), (-27.5, -48.6, "u1"))
        self.assertEqual(event["interested_users"], [{"id": "u2"}, {"id": "u3"}])

    def test_junta_nome_e_foto_dos_interessados(self):
        os.environ["USERS_TABLE"] = "users"
        self.tables["events"].scan.return_value = {"Items": [
            {"id": "e9", "name": "Jam", "location": "SJ", "date": "2026-12-01", "interested_users": ["u2"]},
        ]}
        resource = mock.MagicMock()
        resource.Table.side_effect = lambda name: self.tables[name]
        resource.batch_get_item.return_value = {"Responses": {"users": [{"id": "u2", "name": "Ana", "picture": "p"}]}}
        with mock.patch("boto3.resource", return_value=resource):
            _, body = self.call()
        self.assertEqual(body["events"][0]["interested_users"], [{"id": "u2", "name": "Ana", "picture": "p"}])

    def test_sem_TABLE_NAME_usa_evento_de_exemplo(self):
        os.environ.pop("TABLE_NAME")  # o setUp configurou a tabela; aqui ela não existe
        mod = self.load("get_events")
        status, body = parse(mod.lambda_handler({}, None))
        self.assertEqual((status, body["count"]), (200, 1))

    def test_filtros_tambem_valem_para_o_evento_de_exemplo(self):
        os.environ.pop("TABLE_NAME")
        mod = self.load("get_events")
        self.assertEqual(parse(mod.lambda_handler({"queryStringParameters": {"location": "Mars"}}, None))[1]["count"], 0)

    def test_le_todas_as_paginas_do_scan(self):
        self.tables["events"].scan.side_effect = [
            {"Items": self.ITEMS[:1], "LastEvaluatedKey": {"id": "e1"}},
            {"Items": self.ITEMS[1:]},
        ]
        self.assertEqual(self.call()[1]["count"], 3)

    def test_erro_do_banco_da_500(self):
        self.tables["events"].scan.side_effect = RuntimeError("boom")
        self.assertEqual(self.call()[0], 500)
