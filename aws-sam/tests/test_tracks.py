from unittest import mock
import base64
import copy
import re
from decimal import Decimal

from helpers import LambdaTestCase, client_error, make_event, parse


class PostTrackTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_track")

    def call(self, body=None, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def test_preflight_options(self):
        response = self.mod.lambda_handler({"httpMethod": "OPTIONS"}, None)
        self.assertEqual(response["statusCode"], 200)

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"name": "Pista"}, authenticated=False)[0], 401)

    def test_nome_obrigatorio(self):
        for body in ({}, {"name": ""}, {"name": "   "}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body)[0], 400)

    def test_cria_pista_com_defaults(self):
        status, body = self.call({"name": "  Pista Nova  "})
        self.assertEqual(status, 201)
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["name"], "Pista Nova")
        self.assertEqual(item["type"], "Street")
        self.assertEqual(item["address"], "Grande Florianópolis")
        self.assertEqual(item["created_by"], "user-1")
        self.assertEqual((item["lat"], item["lng"]), (Decimal("-27.5956"), Decimal("-48.6191")))
        self.assertEqual(body["track"]["id"], item["id"])

    def test_aceita_alias_nome_em_portugues(self):
        self.assertEqual(self.call({"nome": "Pista BR"})[0], 201)

    def test_id_e_gerado_no_servidor(self):
        self.call({"name": "A", "id": "forjado"})
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        self.assertNotEqual(item["id"], "forjado")

    def test_put_nao_sobrescreve_pista_existente(self):
        self.call({"name": "A"})
        condition = self.mod.table.put_item.call_args.kwargs["ConditionExpression"]
        self.assertEqual(condition, "attribute_not_exists(id)")

    def test_coordenadas_invalidas_da_400(self):
        cases = [{"lat": "abc"}, {"lat": 91}, {"lat": -90.01}, {"lng": 181}, {"lng": "NaN"},
                 {"lat": "Infinity"}, {"lng": "x"}]
        for extra in cases:
            with self.subTest(extra=extra):
                self.assertEqual(self.call({"name": "A", **extra})[0], 400)
        self.mod.table.put_item.assert_not_called()

    def test_coordenadas_nos_limites_sao_validas(self):
        for lat, lng in [(90, 180), (-90, -180), (0, 0)]:
            with self.subTest(lat=lat, lng=lng):
                self.assertEqual(self.call({"name": "A", "lat": lat, "lng": lng})[0], 201)

    def test_coordenadas_em_texto_sao_convertidas(self):
        self.call({"name": "A", "lat": " -23.55 ", "lng": "-46.63"})
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        self.assertEqual((item["lat"], item["lng"]), (Decimal("-23.55"), Decimal("-46.63")))

    def test_json_invalido_da_400(self):
        status, _ = parse(self.mod.lambda_handler(make_event(raw_body="{ruim"), None))
        self.assertEqual(status, 400)

    def test_erro_do_banco_da_500(self):
        self.mod.table.put_item.side_effect = client_error("ProvisionedThroughputExceededException", "PutItem")
        self.assertEqual(self.call({"name": "A"})[0], 500)


class FakeTracksTable:
    """Tabela em memória que entende só as duas escritas de avaliação feitas pela Lambda
    (substituir ratings[i] ou list_append), com as mesmas condições do DynamoDB."""

    def __init__(self, items):
        self.items = {i["id"]: copy.deepcopy(i) for i in items}
        self.on_update = None          # hook chamado antes de cada update (simula concorrência)
        self.update_calls = 0
        self.conditions = []

    def get_item(self, Key):
        item = self.items.get(Key["id"])
        return {"Item": copy.deepcopy(item)} if item else {}

    def update_item(self, Key, UpdateExpression, ConditionExpression, ExpressionAttributeValues, **_):
        self.update_calls += 1
        self.conditions.append(ConditionExpression)
        if self.on_update:
            self.on_update(self)
        item = self.items.get(Key["id"])
        ratings = item.get("ratings") if item else None
        values = ExpressionAttributeValues
        match = re.match(r"SET ratings\[(\d+)\] = :r", UpdateExpression)
        if match:
            i = int(match.group(1))
            if not (ratings and i < len(ratings) and ratings[i]["user_id"] == values[":uid"]):
                raise client_error()
            ratings[i] = copy.deepcopy(values[":r"])
        else:
            assert "list_append" in UpdateExpression, UpdateExpression
            if item is None or (ratings is not None and len(ratings) != values[":n"]):
                raise client_error()
            item.setdefault("ratings", []).extend(copy.deepcopy(values[":r"]))
        return {"Attributes": copy.deepcopy(item)}


class PostTrackRatingTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_track_rating")
        self.fake = FakeTracksTable([{"id": "t1", "name": "Pista"}, {"id": "t2", "name": "Outra"}])
        self.mod.table = self.fake

    def call(self, body=None, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def rate(self, rating, user_id="u1", track="t1", **extra):
        return self.call({"rating": rating, **extra}, path={"id": track}, user_id=user_id)

    def ratings(self, track="t1"):
        return self.fake.items[track].get("ratings", [])

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"rating": 5}, path={"id": "t1"}, authenticated=False)[0], 401)

    def test_campos_obrigatorios(self):
        self.assertEqual(self.call({"rating": 5})[0], 400)                 # sem id da pista
        self.assertEqual(self.call({}, path={"id": "t1"})[0], 400)          # sem rating

    def test_rating_precisa_ser_inteiro(self):
        for value in ("abc", [], {}, "4.5"):
            with self.subTest(rating=value):
                self.assertEqual(self.rate(value)[0], 400)

    def test_rating_fora_de_1_a_5(self):
        for value in (0, 6, -1, 100):
            with self.subTest(rating=value):
                self.assertEqual(self.rate(value)[0], 400)
        self.assertEqual(self.fake.update_calls, 0)

    def test_ratings_validos_de_1_a_5(self):
        for i, value in enumerate((1, 2, 3, 4, 5, "3")):
            with self.subTest(rating=value):
                self.assertEqual(self.rate(value, user_id=f"user-{i}")[0], 200)

    def test_primeira_avaliacao_e_registrada(self):
        status, body = self.rate(4, user_id="u9", comment="  boa  ")
        self.assertEqual(status, 200)
        self.assertFalse(body["updated"])
        self.assertEqual((body["ratingsCount"], body["average"]), (1, 4.0))
        entry = self.ratings()[0]
        self.assertEqual((entry["user_id"], entry["rating"], entry["comment"]), ("u9", 4, "boa"))

    def test_mesmo_usuario_atualiza_a_avaliacao_em_vez_de_duplicar(self):
        """Regra de negócio §5: uma avaliação ativa por usuário por pista."""
        first = self.rate(2, comment="ruim")[1]
        status, body = self.rate(5, comment="melhorou")
        self.assertEqual(status, 200)
        self.assertTrue(body["updated"])
        self.assertEqual(len(self.ratings()), 1)
        self.assertEqual((self.ratings()[0]["rating"], self.ratings()[0]["comment"]), (5, "melhorou"))
        self.assertEqual(self.ratings()[0]["created_at"], first["rating"]["created_at"])
        self.assertIn("updated_at", self.ratings()[0])
        self.assertEqual((body["ratingsCount"], body["average"]), (1, 5.0))

    def test_usuarios_diferentes_somam_e_a_media_considera_so_avaliacoes_ativas(self):
        self.rate(5, user_id="a")
        self.rate(2, user_id="b")
        self.rate(3, user_id="b")          # b troca a nota: continua 2 avaliações ativas
        _, body = self.rate(4, user_id="c")
        self.assertEqual(body["ratingsCount"], 3)
        self.assertEqual(body["average"], 4.0)   # (5 + 3 + 4) / 3

    def test_escritas_sao_condicionais_para_proteger_contra_concorrencia(self):
        self.rate(5)
        self.rate(4)
        self.assertEqual(self.fake.conditions, [
            "attribute_exists(id) AND (attribute_not_exists(ratings) OR size(ratings) = :n)",
            "attribute_exists(id) AND ratings[0].user_id = :uid",
        ])

    def test_avaliar_nao_mexe_em_outra_pista(self):
        self.rate(5, track="t1")
        self.assertEqual(self.ratings("t2"), [])

    def test_atualizar_nao_altera_a_avaliacao_de_outro_usuario(self):
        self.rate(5, user_id="a")
        self.rate(1, user_id="b")
        self.rate(3, user_id="b")
        self.assertEqual({r["user_id"]: r["rating"] for r in self.ratings()}, {"a": 5, "b": 3})

    def test_avaliacao_concorrente_de_outro_usuario_nao_e_perdida(self):
        def other_user_rates_first(table):
            table.on_update = None
            table.items["t1"].setdefault("ratings", []).append(
                {"user_id": "concorrente", "rating": 1, "comment": "", "created_at": 1})

        self.fake.on_update = other_user_rates_first
        status, body = self.rate(5, user_id="u1")
        self.assertEqual(status, 200)
        self.assertEqual({r["user_id"] for r in self.ratings()}, {"concorrente", "u1"})
        self.assertEqual(body["ratingsCount"], 2)

    def test_conflito_persistente_da_409(self):
        counter = iter(range(100))

        def always_conflicts(table):
            table.items["t1"].setdefault("ratings", []).append(
                {"user_id": f"x{next(counter)}", "rating": 3, "comment": "", "created_at": 1})

        self.fake.on_update = always_conflicts
        self.assertEqual(self.rate(5)[0], 409)
        self.assertNotIn("u1", {r["user_id"] for r in self.ratings()})

    def test_id_da_rota_tem_prioridade_sobre_o_do_body(self):
        self.call({"rating": 5, "track_id": "t2"}, path={"id": "t1"})
        self.assertEqual((len(self.ratings("t1")), len(self.ratings("t2"))), (1, 0))

    def test_fallback_para_track_id_no_body(self):
        self.call({"rating": 5, "track_id": "t2"})
        self.assertEqual(len(self.ratings("t2")), 1)

    def test_pista_inexistente_da_404_sem_escrever(self):
        self.assertEqual(self.rate(5, track="nao-existe")[0], 404)
        self.assertEqual(self.fake.update_calls, 0)

    def test_outro_erro_do_dynamodb_da_500(self):
        self.fake.update_item = lambda **kwargs: (_ for _ in ()).throw(client_error("InternalServerError"))
        self.assertEqual(self.rate(5)[0], 500)

    def test_json_invalido_da_400(self):
        status, _ = parse(self.mod.lambda_handler(make_event(raw_body="{x", path={"id": "t1"}), None))
        self.assertEqual(status, 400)


class PostTrackPhotoTests(LambdaTestCase):
    PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode()

    def setUp(self):
        super().setUp()
        self.mod = self.load("post_track_photo")
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "name": "Pista", "created_by": "dono"}}
        self.mod.table.update_item.return_value = {"Attributes": {"photos": ["x", "y"]}}

    def call(self, body=None, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def test_urls_permitidas(self):
        for url in ("https://img.com/a.png", "http://img.com/a.png", "HTTPS://IMG.COM/A.PNG",
                    "/photos/tracks/t1/a.jpg"):
            with self.subTest(url=url):
                self.assertTrue(self.mod._is_valid_photo_url(url))

    def test_esquemas_inseguros_sao_bloqueados(self):
        for url in ("javascript:alert(1)", "ftp://x.com/a.png", "file:///etc/passwd",
                    "data:text/html,<script>alert(1)</script>", "//cdn.com/a.png", "img.png"):
            with self.subTest(url=url):
                self.assertFalse(self.mod._is_valid_photo_url(url))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"photo_url": "https://a.b/c.png"}, path={"id": "t1"}, authenticated=False)[0], 401)

    def test_aceita_contexto_do_http_api(self):
        status, _ = self.call({"photo_url": "https://a.b/c.png"}, path={"id": "t1"}, http_api=True)
        self.assertEqual(status, 201)

    def test_campos_obrigatorios(self):
        self.assertEqual(self.call({"photo_url": "https://a.b/c.png"})[0], 400)
        self.assertEqual(self.call({}, path={"id": "t1"})[0], 400)
        self.assertEqual(self.call({"photo_url": "   "}, path={"id": "t1"})[0], 400)

    def test_url_insegura_da_400_e_nao_grava(self):
        for bad in ("javascript:alert(1)", "data:text/html;base64,PHNjcmlwdD4=", "data:image/png;base64,@@@"):
            with self.subTest(bad=bad[:20]):
                self.assertEqual(self.call({"image": bad}, path={"id": "t1"})[0], 400)
        self.mod.table.update_item.assert_not_called()

    def test_adiciona_foto_com_dono_e_devolve_contagem(self):
        status, body = self.call({"photo_url": " https://a.b/c.png "}, path={"id": "t1"})
        self.assertEqual((status, body["photosCount"]), (201, 2))
        kwargs = self.mod.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["Key"], {"id": "t1"})
        [photo] = kwargs["ExpressionAttributeValues"][":p"]
        self.assertEqual((photo["url"], photo["user_id"]), ("https://a.b/c.png", "user-1"))
        self.assertEqual(body["photo"]["id"], photo["id"])

    def test_sem_bucket_guarda_imagem_pequena_embutida(self):
        status, body = self.call({"image": self.PNG}, path={"id": "t1"})
        self.assertEqual(status, 201)
        self.assertEqual(body["photo"]["url"], self.PNG)

    def test_sem_bucket_recusa_imagem_grande(self):
        big = "data:image/jpeg;base64," + base64.b64encode(b"x" * (301 * 1024)).decode()
        self.assertEqual(self.call({"image": big}, path={"id": "t1"})[0], 413)

    def test_com_bucket_envia_ao_s3_e_grava_o_caminho(self):
        self.mod.PHOTOS_BUCKET = "fotos"
        s3 = mock.MagicMock()
        with mock.patch("boto3.client", return_value=s3, create=True):
            status, body = self.call({"image": self.PNG}, path={"id": "t1"})
        self.assertEqual(status, 201)
        put = s3.put_object.call_args.kwargs
        self.assertEqual((put["Bucket"], put["ContentType"]), ("fotos", "image/png"))
        self.assertTrue(put["Key"].startswith("photos/tracks/t1/") and put["Key"].endswith(".png"))
        self.assertEqual(body["photo"]["url"], "/" + put["Key"])

    def test_pista_inexistente_da_404(self):
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call({"photo_url": "https://a.b/c.png"}, path={"id": "x"})[0], 404)
        self.mod.table.get_item.return_value = {"Item": {"id": "x"}}
        self.mod.table.update_item.side_effect = client_error()
        self.assertEqual(self.call({"photo_url": "https://a.b/c.png"}, path={"id": "x"})[0], 404)

    def test_registra_atividade_quando_configurado(self):
        self.mod.ACTIVITY_TABLE = "activities"
        self.call({"photo_url": "https://a.b/c.png"}, path={"id": "t1"})
        item = self.tables["activities"].put_item.call_args.kwargs["Item"]
        self.assertEqual((item["user_id"], item["action"], item["title"]), ("user-1", "photo_added", "Pista"))


class GetTracksTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_tracks")

    def test_preflight_options(self):
        self.assertEqual(self.mod.lambda_handler({"httpMethod": "OPTIONS"}, None)["statusCode"], 200)

    def test_lista_pistas_convertendo_decimal(self):
        self.mod.table.scan.return_value = {"Items": [{"id": "t1", "lat": Decimal("-27.5956")}]}
        status, body = parse(self.mod.lambda_handler({}, None))
        self.assertEqual(status, 200)
        self.assertEqual(body["tracks"], [{"id": "t1", "lat": -27.5956}])

    def test_tabela_vazia_devolve_lista_vazia(self):
        self.mod.table.scan.return_value = {}
        self.assertEqual(parse(self.mod.lambda_handler({}, None))[1], {"tracks": []})

    def test_erro_do_banco_da_500(self):
        self.mod.table.scan.side_effect = RuntimeError("boom")
        self.assertEqual(parse(self.mod.lambda_handler({}, None))[0], 500)


class GetTrackDetailsTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_track_details")

    def call(self, **event):
        return parse(self.mod.lambda_handler(event, None))

    def test_preflight_options(self):
        self.assertEqual(self.mod.lambda_handler({"httpMethod": "OPTIONS"}, None)["statusCode"], 200)

    def test_id_obrigatorio(self):
        self.assertEqual(self.call()[0], 400)

    def test_pista_inexistente_da_404(self):
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call(queryStringParameters={"id": "x"})[0], 404)

    def test_devolve_a_pista_via_query_string(self):
        """Rota do Pulumi: GET /tracks/details?id=..."""
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "name": "Pista"}}
        status, body = self.call(queryStringParameters={"id": "t1"})
        self.assertEqual((status, body["name"]), (200, "Pista"))

    def test_devolve_a_pista_via_parametro_de_rota(self):
        """Rota do SAM: GET /tracks/{id}"""
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "name": "Pista"}}
        status, _ = self.call(pathParameters={"id": "t1"})
        self.assertEqual(status, 200)
        self.mod.table.get_item.assert_called_once_with(Key={"id": "t1"})

    def test_parametro_de_rota_tem_prioridade(self):
        self.mod.table.get_item.return_value = {"Item": {"id": "a"}}
        self.call(pathParameters={"id": "a"}, queryStringParameters={"id": "b"})
        self.mod.table.get_item.assert_called_once_with(Key={"id": "a"})

    def test_serializa_decimal_do_dynamodb(self):
        self.mod.table.get_item.return_value = {"Item": {
            "id": "t1", "lat": Decimal("-27.5956"), "lng": Decimal("-48.6191"),
            "ratings": [{"user_id": "u1", "rating": Decimal("5")}]}}
        status, body = self.call(queryStringParameters={"id": "t1"})
        self.assertEqual(status, 200)
        self.assertEqual((body["lat"], body["lng"]), (-27.5956, -48.6191))
        self.assertEqual(body["ratings"][0]["rating"], 5)

    def test_resposta_tem_cors(self):
        self.mod.table.get_item.return_value = {}
        response = self.mod.lambda_handler({"queryStringParameters": {"id": "x"}}, None)
        self.assertEqual(response["headers"]["Access-Control-Allow-Origin"], "*")

    def test_erro_do_banco_da_500(self):
        self.mod.table.get_item.side_effect = RuntimeError("boom")
        self.assertEqual(self.call(queryStringParameters={"id": "t1"})[0], 500)


class DeleteTrackTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("delete_track")

    def call(self, **kwargs):
        return parse(self.mod.lambda_handler(make_event(**kwargs), None))

    def test_preflight_options(self):
        self.assertEqual(self.mod.lambda_handler({"httpMethod": "OPTIONS"}, None)["statusCode"], 200)

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(path={"id": "t1"}, authenticated=False)[0], 401)
        self.mod.table.delete_item.assert_not_called()

    def test_id_obrigatorio(self):
        self.assertEqual(self.call()[0], 400)

    def test_criador_remove_a_propria_pista(self):
        status, body = self.call(path={"id": "t1"}, user_id="dono")
        self.assertEqual((status, body["id"]), (200, "t1"))
        kwargs = self.mod.table.delete_item.call_args.kwargs
        self.assertEqual(kwargs["Key"], {"id": "t1"})
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id) AND created_by = :uid")
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":uid": "dono"})

    def test_admin_remove_qualquer_pista(self):
        self.assertEqual(self.call(path={"id": "t1"}, user_id="adm", role="admin")[0], 200)
        kwargs = self.mod.table.delete_item.call_args.kwargs
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id)")
        self.assertNotIn("ExpressionAttributeValues", kwargs)

    def test_pista_de_outro_usuario_da_403(self):
        self.mod.table.delete_item.side_effect = client_error("ConditionalCheckFailedException", "DeleteItem")
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "created_by": "outro"}}
        self.assertEqual(self.call(path={"id": "t1"})[0], 403)

    def test_pista_inexistente_da_404(self):
        self.mod.table.delete_item.side_effect = client_error("ConditionalCheckFailedException", "DeleteItem")
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call(path={"id": "t1"})[0], 404)

    def test_aceita_o_id_por_cada_origem(self):
        cases = [dict(path={"id": "a"}), dict(query={"id": "a"}), dict(query={"track_id": "a"}),
                 dict(body={"id": "a"}), dict(body={"track_id": "a"})]
        for case in cases:
            with self.subTest(case=case):
                self.mod.table.delete_item.reset_mock()
                self.assertEqual(self.call(**case)[0], 200)
                self.assertEqual(self.mod.table.delete_item.call_args.kwargs["Key"], {"id": "a"})

    def test_body_invalido_ou_nao_objeto_e_ignorado(self):
        for raw in ("{ruim", "[1, 2]", "null"):
            with self.subTest(raw=raw):
                self.assertEqual(self.call(raw_body=raw, query={"id": "a"})[0], 200)

    def test_nao_confia_no_user_id_enviado_no_body(self):
        """O front envia user_id no body; a identidade vem só do Authorizer."""
        self.call(body={"id": "t1", "user_id": "admin-falso"}, user_id="dono")
        kwargs = self.mod.table.delete_item.call_args.kwargs
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":uid": "dono"})

    def test_erro_do_banco_da_500(self):
        self.mod.table.delete_item.side_effect = client_error("InternalServerError", "DeleteItem")
        self.assertEqual(self.call(path={"id": "t1"})[0], 500)
