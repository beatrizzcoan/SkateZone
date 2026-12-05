"""RF11 (tipo/modalidade e organizador do evento), RF13 (filtro por tipo) e RF19 (estrutura da pista)."""
from helpers import LambdaTestCase, make_event, parse


class EventTypeOrganizerTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.post = self.load("post_event")
        self.put = self.load("put_event")
        self.put.table.update_item.return_value = {"Attributes": {"id": "e1"}}

    def created(self, body, **kwargs):
        status, _ = parse(self.post.lambda_handler(make_event(body=body, **kwargs), None))
        return status, self.post.table.put_item.call_args.kwargs["Item"] if status == 201 else None

    def test_tipo_canonico_sem_diferenciar_maiusculas(self):
        _, item = self.created({"name": "Copa", "type": "campeonato"})
        self.assertEqual(item["type"], "Campeonato")

    def test_tipo_vazio_vira_outro(self):
        _, item = self.created({"name": "Copa"})
        self.assertEqual(item["type"], "Outro")

    def test_tipo_invalido_da_400(self):
        status, _ = self.created({"name": "Copa", "type": "Rave"})
        self.assertEqual(status, 400)
        self.post.table.put_item.assert_not_called()

    def test_organizador_padrao_e_o_nome_do_token(self):
        _, item = self.created({"name": "Copa"}, name="Bia")
        self.assertEqual(item["organizer"], "Bia")
        _, item = self.created({"name": "Copa", "organizer": "  Associação SJ  "}, name="Bia")
        self.assertEqual(item["organizer"], "Associação SJ")

    def test_organizador_e_limitado(self):
        _, item = self.created({"name": "Copa", "organizer": "x" * 500})
        self.assertEqual(len(item["organizer"]), 120)

    def test_edicao_grava_tipo_e_organizador(self):
        self.put.lambda_handler(make_event(body={"name": "Copa", "type": "Best Trick", "organizer": "Loja X"},
                                           path={"id": "e1"}), None)
        kwargs = self.put.table.update_item.call_args.kwargs
        self.assertIn("#tp = :type", kwargs["UpdateExpression"])
        self.assertEqual(kwargs["ExpressionAttributeNames"]["#tp"], "type")
        self.assertEqual(kwargs["ExpressionAttributeValues"][":type"], "Best Trick")
        self.assertEqual(kwargs["ExpressionAttributeValues"][":organizer"], "Loja X")

    def test_edicao_com_tipo_invalido_da_400(self):
        status, _ = parse(self.put.lambda_handler(make_event(body={"name": "Copa", "type": "x"}, path={"id": "e1"}), None))
        self.assertEqual(status, 400)
        self.put.table.update_item.assert_not_called()


class GetEventsTypeFilterTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_events", TABLE_NAME="events")
        self.tables["events"].scan.return_value = {"Items": [
            {"id": "1", "name": "A", "date": "2026-12-01", "type": "Campeonato", "organizer": "Loja"},
            {"id": "2", "name": "B", "date": "2026-12-02", "type": "Best Trick"},
            {"id": "3", "name": "C", "date": "2026-12-03"},
        ]}

    def call(self, **query):
        return parse(self.mod.lambda_handler({"queryStringParameters": query or None}, None))[1]

    def test_devolve_tipo_e_organizador(self):
        events = {e["id"]: e for e in self.call()["events"]}
        self.assertEqual((events["1"]["type"], events["1"]["organizer"]), ("Campeonato", "Loja"))
        self.assertEqual((events["3"]["type"], events["3"]["organizer"]), ("Outro", ""))

    def test_filtra_por_tipo(self):
        self.assertEqual([e["id"] for e in self.call(type="best trick")["events"]], ["2"])
        self.assertEqual([e["id"] for e in self.call(type="Outro")["events"]], ["3"])


class TrackStructuresTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.post = self.load("post_track")
        self.put = self.load("put_track")
        self.put.table.update_item.return_value = {"Attributes": {"id": "t1"}}

    def create(self, structures):
        body = {"name": "Pista"}
        if structures is not ...:
            body["structures"] = structures
        status, _ = parse(self.post.lambda_handler(make_event(body=body), None))
        return status, self.post.table.put_item.call_args.kwargs["Item"] if status == 201 else None

    def test_sem_estruturas_grava_lista_vazia(self):
        self.assertEqual(self.create(...)[1]["structures"], [])

    def test_normaliza_remove_repetidas_e_ordena(self):
        _, item = self.create(["bowl", "Corrimão", "BOWL", " iluminação "])
        self.assertEqual(item["structures"], ["Corrimão", "Bowl", "Iluminação"])

    def test_item_invalido_ou_formato_errado_da_400(self):
        for value in (["Corrimão", "Piscina"], "Bowl", {"a": 1}):
            with self.subTest(value=value):
                self.assertEqual(self.create(value)[0], 400)

    def test_edicao_grava_estruturas(self):
        self.put.lambda_handler(make_event(body={"name": "Pista", "structures": ["Gap", "Escada"]},
                                           path={"id": "t1"}), None)
        kwargs = self.put.table.update_item.call_args.kwargs
        self.assertIn("structures = :structures", kwargs["UpdateExpression"])
        self.assertEqual(kwargs["ExpressionAttributeValues"][":structures"], ["Escada", "Gap"])

    def test_edicao_com_estrutura_invalida_da_400(self):
        status, _ = parse(self.put.lambda_handler(
            make_event(body={"name": "Pista", "structures": ["Piscina"]}, path={"id": "t1"}), None))
        self.assertEqual(status, 400)
        self.put.table.update_item.assert_not_called()
