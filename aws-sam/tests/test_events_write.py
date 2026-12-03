import json
import uuid
from decimal import Decimal

from helpers import LambdaTestCase, client_error, make_event, parse


class PostEventTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_event")

    def call(self, body=None, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"name": "E"}, authenticated=False)[0], 401)

    def test_nome_obrigatorio(self):
        for body in ({}, {"name": "  "}, {"title": ""}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body)[0], 400)

    def test_cria_evento_completo(self):
        status, body = self.call({"name": " Campeonato ", "description": "d", "date": "2026-12-10",
                                  "location": "Pista", "track_id": "t1", "lat": "-27.5", "lng": -48.6})
        self.assertEqual(status, 201)
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["name"], "Campeonato")
        self.assertEqual(item["created_by"], "user-1")
        self.assertEqual(item["interested_users"], [])
        self.assertEqual((item["lat"], item["lng"]), (Decimal("-27.5"), Decimal("-48.6")))
        self.assertEqual(body["id"], item["id"])

    def test_title_funciona_como_alias_de_name(self):
        self.assertEqual(self.call({"title": "Via title"})[0], 201)
        self.assertEqual(self.mod.table.put_item.call_args.kwargs["Item"]["name"], "Via title")

    def test_id_e_um_uuid_gerado_no_servidor(self):
        self.call({"name": "E", "id": "forjado", "created_by": "outro"})
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        uuid.UUID(item["id"])
        self.assertEqual(item["created_by"], "user-1")

    def test_lat_lng_invalidos_sao_ignorados(self):
        self.call({"name": "E", "lat": "abc", "lng": ""})
        item = self.mod.table.put_item.call_args.kwargs["Item"]
        self.assertNotIn("lat", item)
        self.assertNotIn("lng", item)

    def test_colisao_de_id_da_409(self):
        self.mod.table.put_item.side_effect = client_error()
        self.assertEqual(self.call({"name": "E"})[0], 409)

    def test_erro_do_banco_da_500(self):
        self.mod.table.put_item.side_effect = client_error("InternalServerError", "PutItem")
        self.assertEqual(self.call({"name": "E"})[0], 500)

    def test_json_invalido_da_400(self):
        status, _ = parse(self.mod.lambda_handler(make_event(raw_body="{x"), None))
        self.assertEqual(status, 400)


class PutEventTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("put_event")
        self.mod.table.update_item.return_value = {"Attributes": {"id": "e1", "name": "Novo"}}

    def call(self, body=None, path=None, **kwargs):
        path = {"id": "e1"} if path is None else path
        return parse(self.mod.lambda_handler(make_event(body=body, path=path, **kwargs), None))

    def update_kwargs(self):
        return self.mod.table.update_item.call_args.kwargs

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"name": "N"}, authenticated=False)[0], 401)

    def test_id_e_nome_obrigatorios(self):
        self.assertEqual(self.call({"name": "N"}, path={})[0], 400)
        self.assertEqual(self.call({"name": " "})[0], 400)

    def test_dono_so_edita_o_proprio_evento(self):
        status, body = self.call({"name": "Novo"}, user_id="dono")
        self.assertEqual((status, body["event"]["name"]), (200, "Novo"))
        kwargs = self.update_kwargs()
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id) AND created_by = :uid")
        self.assertEqual(kwargs["ExpressionAttributeValues"][":uid"], "dono")

    def test_admin_edita_qualquer_evento(self):
        self.call({"name": "Novo"}, user_id="adm", role="admin")
        kwargs = self.update_kwargs()
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id)")
        self.assertNotIn(":uid", kwargs["ExpressionAttributeValues"])

    def test_evento_de_outro_usuario_da_403(self):
        self.mod.table.update_item.side_effect = client_error()
        self.mod.table.get_item.return_value = {"Item": {"id": "e1", "created_by": "outro"}}
        self.assertEqual(self.call({"name": "Novo"})[0], 403)

    def test_evento_inexistente_da_404(self):
        self.mod.table.update_item.side_effect = client_error()
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call({"name": "Novo"})[0], 404)

    def test_lat_lng_so_entram_no_update_quando_validos(self):
        self.call({"name": "N", "lat": "-27.5", "lng": "abc"})
        kwargs = self.update_kwargs()
        self.assertIn("lat = :lat", kwargs["UpdateExpression"])
        self.assertNotIn("lng = :lng", kwargs["UpdateExpression"])
        self.assertEqual(kwargs["ExpressionAttributeValues"][":lat"], Decimal("-27.5"))

    def test_id_da_rota_tem_prioridade_sobre_o_body(self):
        self.call({"name": "N", "id": "do-body"}, path={"id": "da-rota"})
        self.assertEqual(self.update_kwargs()["Key"], {"id": "da-rota"})

    def test_registra_updated_at(self):
        self.call({"name": "N"})
        self.assertIn(":updated_at", self.update_kwargs()["ExpressionAttributeValues"])

    def test_outro_erro_do_dynamodb_da_500(self):
        self.mod.table.update_item.side_effect = client_error("InternalServerError")
        self.assertEqual(self.call({"name": "N"})[0], 500)


class DeleteEventTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("delete_event")

    def call(self, path=None, **kwargs):
        path = {"id": "e1"} if path is None else path
        return parse(self.mod.lambda_handler(make_event(path=path, **kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(authenticated=False)[0], 401)

    def test_id_obrigatorio(self):
        self.assertEqual(self.call(path={})[0], 400)

    def test_dono_remove_o_proprio_evento(self):
        self.assertEqual(self.call(user_id="dono")[0], 200)
        kwargs = self.mod.table.delete_item.call_args.kwargs
        self.assertEqual(kwargs["Key"], {"id": "e1"})
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id) AND created_by = :uid")
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":uid": "dono"})

    def test_admin_remove_qualquer_evento(self):
        self.assertEqual(self.call(user_id="adm", role="admin")[0], 200)
        kwargs = self.mod.table.delete_item.call_args.kwargs
        self.assertEqual(kwargs["ConditionExpression"], "attribute_exists(id)")
        self.assertNotIn("ExpressionAttributeValues", kwargs)

    def test_evento_de_outro_usuario_da_403(self):
        self.mod.table.delete_item.side_effect = client_error("ConditionalCheckFailedException", "DeleteItem")
        self.mod.table.get_item.return_value = {"Item": {"id": "e1", "created_by": "outro"}}
        self.assertEqual(self.call()[0], 403)

    def test_evento_inexistente_da_404(self):
        self.mod.table.delete_item.side_effect = client_error("ConditionalCheckFailedException", "DeleteItem")
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call()[0], 404)

    def test_aceita_id_por_query_string(self):
        event = make_event(query={"id": "e9"})
        self.assertEqual(self.mod.lambda_handler(event, None)["statusCode"], 200)
        self.assertEqual(self.mod.table.delete_item.call_args.kwargs["Key"], {"id": "e9"})

    def test_erro_do_banco_da_500(self):
        self.mod.table.delete_item.side_effect = client_error("InternalServerError", "DeleteItem")
        self.assertEqual(self.call()[0], 500)


class PostEventInterestTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_event_interest")
        self.table = self.tables["events"]

    def call(self, path=None, **kwargs):
        path = {"id": "e1"} if path is None else path
        return parse(self.mod.lambda_handler(make_event(path=path, **kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(authenticated=False)[0], 401)

    def test_id_obrigatorio(self):
        self.assertEqual(self.call(path={})[0], 400)

    def test_evento_inexistente_da_404(self):
        self.table.get_item.return_value = {}
        self.assertEqual(self.call()[0], 404)

    def test_primeiro_interesse_com_lista_vazia(self):
        self.table.get_item.return_value = {"Item": {"id": "e1", "interested_users": []}}
        status, body = self.call(user_id="u1")
        self.assertEqual((status, body["interested"]), (200, True))
        kwargs = self.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["UpdateExpression"], "SET interested_users = :s")
        self.assertEqual(kwargs["ExpressionAttributeValues"][":s"], {"u1"})

    def test_remover_ultimo_interesse_de_uma_lista_apaga_o_atributo(self):
        self.table.get_item.return_value = {"Item": {"id": "e1", "interested_users": ["u1"]}}
        _, body = self.call(user_id="u1")
        self.assertFalse(body["interested"])
        self.assertEqual(self.table.update_item.call_args.kwargs["UpdateExpression"], "REMOVE interested_users")

    def test_lista_com_outros_usuarios_mantem_os_demais(self):
        self.table.get_item.return_value = {"Item": {"id": "e1", "interested_users": ["u1", "u2"]}}
        self.call(user_id="u1")
        self.assertEqual(self.table.update_item.call_args.kwargs["ExpressionAttributeValues"][":s"], {"u2"})

    def test_conjunto_existente_adiciona_com_ADD(self):
        self.table.get_item.return_value = {"Item": {"id": "e1", "interested_users": {"u2"}}}
        _, body = self.call(user_id="u1")
        self.assertTrue(body["interested"])
        kwargs = self.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["UpdateExpression"], "ADD interested_users :u")
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":u": {"u1"}})

    def test_conjunto_existente_remove_com_DELETE(self):
        self.table.get_item.return_value = {"Item": {"id": "e1", "interested_users": {"u1", "u2"}}}
        _, body = self.call(user_id="u1")
        self.assertFalse(body["interested"])
        self.assertEqual(self.table.update_item.call_args.kwargs["UpdateExpression"], "DELETE interested_users :u")

    def test_evento_sem_o_atributo_usa_ADD(self):
        self.table.get_item.return_value = {"Item": {"id": "e1"}}
        _, body = self.call(user_id="u1")
        self.assertTrue(body["interested"])
        self.assertEqual(self.table.update_item.call_args.kwargs["UpdateExpression"], "ADD interested_users :u")

    def test_aceita_event_id_no_body(self):
        self.table.get_item.return_value = {"Item": {"id": "e7"}}
        self.call(path={}, body={"event_id": "e7"})
        self.table.get_item.assert_called_once_with(Key={"id": "e7"})

    def test_erro_inesperado_da_500(self):
        self.table.get_item.side_effect = RuntimeError("boom")
        self.assertEqual(self.call()[0], 500)
