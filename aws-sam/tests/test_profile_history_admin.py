from decimal import Decimal

from helpers import LambdaTestCase, client_error, make_event, parse


class PostProfileTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_profile")
        self.mod.table.update_item.return_value = {"Attributes": {"id": "user-1", "name": "Ana"}}

    def call(self, body=None, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def values(self):
        return self.mod.table.update_item.call_args.kwargs["ExpressionAttributeValues"]

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"name": "Ana"}, authenticated=False)[0], 401)

    def test_nome_obrigatorio_e_deve_ser_texto(self):
        for body in ({}, {"name": ""}, {"name": "   "}, {"name": 123}, {"name": None}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body)[0], 400)

    def test_city_precisa_ser_texto(self):
        self.assertEqual(self.call({"name": "Ana", "city": 5})[0], 400)

    def test_stance_invalida_da_400(self):
        self.assertEqual(self.call({"name": "Ana", "stance": "switch"})[0], 400)

    def test_stance_e_normalizada(self):
        self.call({"name": "Ana", "stance": "  REGULAR "})
        self.assertEqual(self.values()[":stance"], "regular")

    def test_stance_padrao_e_goofy(self):
        self.call({"name": "Ana"})
        self.assertEqual(self.values()[":stance"], "goofy")

    def test_city_nula_vira_texto_vazio(self):
        self.call({"name": "Ana", "city": None})
        self.assertEqual(self.values()[":city"], "")

    def test_atualiza_o_perfil_do_proprio_usuario_autenticado(self):
        status, body = self.call({"name": " Ana ", "city": " Itajaí ", "id": "outro-usuario", "role": "admin"},
                                 user_id="user-1")
        self.assertEqual(status, 200)
        kwargs = self.mod.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["Key"], {"id": "user-1"})
        self.assertEqual((self.values()[":name"], self.values()[":city"]), ("Ana", "Itajaí"))
        self.assertNotIn("role", kwargs["UpdateExpression"])  # não permite escalar privilégio

    def test_so_atualiza_perfil_ja_existente(self):
        self.call({"name": "Ana"})
        self.assertEqual(self.mod.table.update_item.call_args.kwargs["ConditionExpression"], "attribute_exists(id)")

    def test_perfil_inexistente_da_404(self):
        self.mod.table.update_item.side_effect = client_error()
        self.assertEqual(self.call({"name": "Ana"})[0], 404)

    def test_json_invalido_da_400(self):
        self.assertEqual(parse(self.mod.lambda_handler(make_event(raw_body="{x"), None))[0], 400)


class GetProfileTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_profile")

    def call(self, **kwargs):
        return parse(self.mod.lambda_handler(make_event(**kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(authenticated=False)[0], 401)

    def test_perfil_inexistente_da_404(self):
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call()[0], 404)

    def test_devolve_o_perfil_do_usuario_autenticado(self):
        self.mod.table.get_item.return_value = {"Item": {"id": "u7", "name": "Ana", "created_at": Decimal("1700000000")}}
        status, body = self.call(user_id="u7")
        self.assertEqual((status, body["name"], body["created_at"]), (200, "Ana", 1700000000))
        self.mod.table.get_item.assert_called_once_with(Key={"id": "u7"})

    def test_erro_do_banco_da_500(self):
        self.mod.table.get_item.side_effect = RuntimeError("boom")
        self.assertEqual(self.call()[0], 500)


class GetUserHistoryTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_user_history")
        self.users, self.events = self.tables["users"], self.tables["events"]
        self.events.scan.return_value = {"Items": []}

    def call(self, **kwargs):
        return parse(self.mod.lambda_handler(make_event(**kwargs), None))

    def test_preflight_options(self):
        self.assertEqual(self.mod.lambda_handler({"httpMethod": "OPTIONS"}, None)["statusCode"], 200)

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(authenticated=False)[0], 401)

    def test_usuario_inexistente_da_404(self):
        self.users.get_item.return_value = {}
        self.assertEqual(self.call()[0], 404)

    def test_historico_padrao_e_lista_vazia(self):
        self.users.get_item.return_value = {"Item": {"id": "user-1"}}
        _, body = self.call()
        self.assertEqual(body, {"history": [], "interestedEvents": []})

    def test_junta_historico_e_eventos_de_interesse_de_todas_as_paginas(self):
        self.users.get_item.return_value = {"Item": {"id": "user-1", "history": [{"a": 1}]}}
        self.events.scan.side_effect = [
            {"Items": [{"id": "e1"}], "LastEvaluatedKey": {"id": "e1"}},
            {"Items": [{"id": "e2"}]},
        ]
        status, body = self.call()
        self.assertEqual(status, 200)
        self.assertEqual([e["id"] for e in body["interestedEvents"]], ["e1", "e2"])
        self.assertEqual(body["history"], [{"a": 1}])
        first, second = [c.kwargs for c in self.events.scan.call_args_list]
        self.assertEqual(first["ExpressionAttributeValues"], {":uid": "user-1"})
        self.assertEqual(second["ExclusiveStartKey"], {"id": "e1"})

    def test_erro_do_banco_da_500(self):
        self.users.get_item.side_effect = RuntimeError("boom")
        self.assertEqual(self.call()[0], 500)


class GetAdminModerationTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("get_admin_moderation")

    def call(self, **kwargs):
        return parse(self.mod.lambda_handler(make_event(**kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call(authenticated=False)[0], 401)

    def test_usuario_comum_recebe_403(self):
        self.assertEqual(self.call(role="user")[0], 403)
        self.mod.table.scan.assert_not_called()

    def test_admin_lista_pistas_pendentes_de_todas_as_paginas(self):
        self.mod.table.scan.side_effect = [
            {"Items": [{"id": "t1"}], "LastEvaluatedKey": {"id": "t1"}},
            {"Items": [{"id": "t2", "lat": Decimal("-27.5")}]},
        ]
        status, body = self.call(role="admin")
        self.assertEqual((status, [t["id"] for t in body]), (200, ["t1", "t2"]))
        filter_expr = self.mod.table.scan.call_args_list[0].kwargs["FilterExpression"]
        self.assertIn("attribute_not_exists(approved)", filter_expr)

    def test_erro_do_banco_da_500(self):
        self.mod.table.scan.side_effect = RuntimeError("boom")
        self.assertEqual(self.call(role="admin")[0], 500)


class PostAdminModerationTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_admin_moderation")
        self.mod.table.update_item.return_value = {"Attributes": {"id": "t1", "approved": True}}

    def call(self, body=None, **kwargs):
        kwargs.setdefault("role", "admin")
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def values(self):
        return self.mod.table.update_item.call_args.kwargs["ExpressionAttributeValues"]

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"track_id": "t1"}, authenticated=False)[0], 401)

    def test_usuario_comum_recebe_403(self):
        self.assertEqual(self.call({"track_id": "t1"}, role="user")[0], 403)
        self.mod.table.update_item.assert_not_called()

    def test_track_id_obrigatorio(self):
        for body in ({}, {"track_id": "  "}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body)[0], 400)

    def test_approved_precisa_ser_booleano(self):
        for value in ("true", 1, 0, None, "false"):
            with self.subTest(approved=value):
                self.assertEqual(self.call({"track_id": "t1", "approved": value})[0], 400)

    def test_aprova_por_padrao_e_registra_o_moderador(self):
        status, body = self.call({"track_id": "t1"}, user_id="adm-1")
        self.assertEqual((status, body["track"]["id"]), (200, "t1"))
        self.assertTrue(self.values()[":a"])
        self.assertEqual(self.values()[":admin"], "adm-1")
        self.assertIn(":ts", self.values())

    def test_pode_reprovar_e_aceita_id_como_alias(self):
        self.call({"id": "t1", "approved": False})
        self.assertFalse(self.values()[":a"])
        self.assertEqual(self.mod.table.update_item.call_args.kwargs["Key"], {"id": "t1"})

    def test_pista_inexistente_da_404(self):
        self.mod.table.update_item.side_effect = client_error()
        self.assertEqual(self.call({"track_id": "x"})[0], 404)

    def test_json_invalido_da_400(self):
        status, _ = parse(self.mod.lambda_handler(make_event(raw_body="{x", role="admin"), None))
        self.assertEqual(status, 400)
