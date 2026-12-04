"""Rotas usadas pelo front que antes não existiam no backend e o log de atividades (RF07)."""
from decimal import Decimal
from unittest import mock

from helpers import LambdaTestCase, client_error, make_event, parse


class PutTrackTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("put_track")
        self.mod.table.update_item.return_value = {"Attributes": {"id": "t1", "name": "Nova"}}

    def call(self, body=None, **kwargs):
        kwargs.setdefault("path", {"id": "t1"})
        return parse(self.mod.lambda_handler(make_event(body=body, **kwargs), None))

    def test_exige_autenticacao(self):
        self.assertEqual(self.call({"name": "x"}, authenticated=False)[0], 401)

    def test_nome_obrigatorio(self):
        self.assertEqual(self.call({"name": "  "})[0], 400)

    def test_coordenada_invalida_da_400(self):
        self.assertEqual(self.call({"name": "Pista", "lat": "200"})[0], 400)

    def test_dono_edita_com_condicao_de_autoria(self):
        status, body = self.call({"name": " Nova ", "type": "Park", "address": "Rua A", "lat": "-27.1"},
                                 http_api=True)
        self.assertEqual((status, body["track"]["name"]), (200, "Nova"))
        kwargs = self.mod.table.update_item.call_args.kwargs
        self.assertIn("created_by = :uid", kwargs["ConditionExpression"])
        self.assertEqual(kwargs["ExpressionAttributeValues"][":uid"], "user-1")
        self.assertEqual(kwargs["ExpressionAttributeValues"][":lat"], Decimal("-27.1"))

    def test_admin_edita_qualquer_pista(self):
        self.call({"name": "Nova"}, role="admin")
        self.assertEqual(self.mod.table.update_item.call_args.kwargs["ConditionExpression"], "attribute_exists(id)")

    def test_pista_de_outro_usuario_da_403_e_inexistente_404(self):
        self.mod.table.update_item.side_effect = client_error()
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "created_by": "outro"}}
        self.assertEqual(self.call({"name": "Nova"})[0], 403)
        self.mod.table.get_item.return_value = {}
        self.assertEqual(self.call({"name": "Nova"})[0], 404)


class DeleteTrackPhotoTests(LambdaTestCase):
    TRACK = {"id": "t1", "name": "Pista", "created_by": "dono",
             "photos": ["https://legado.png", {"id": "p1", "url": "/photos/tracks/t1/p1.jpg", "user_id": "autor"}]}

    def setUp(self):
        super().setUp()
        self.mod = self.load("delete_track_photo")
        self.mod.table.get_item.return_value = {"Item": self.TRACK}

    def call(self, user_id="autor", role="user", photo="p1"):
        event = make_event(user_id=user_id, role=role, path={"id": "t1", "photoId": photo})
        return parse(self.mod.lambda_handler(event, None))

    def test_exige_autenticacao(self):
        event = make_event(authenticated=False, path={"id": "t1", "photoId": "p1"})
        self.assertEqual(parse(self.mod.lambda_handler(event, None))[0], 401)

    def test_autor_da_foto_remove_pelo_indice_com_condicao(self):
        self.assertEqual(self.call()[0], 200)
        kwargs = self.mod.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["UpdateExpression"], "REMOVE photos[1]")
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":pid": "p1"})

    def test_dono_da_pista_e_admin_tambem_removem(self):
        self.assertEqual(self.call(user_id="dono")[0], 200)
        self.assertEqual(self.call(user_id="x", role="admin")[0], 200)

    def test_terceiro_recebe_403(self):
        self.assertEqual(self.call(user_id="intruso")[0], 403)
        self.mod.table.update_item.assert_not_called()

    def test_foto_inexistente_da_404(self):
        self.assertEqual(self.call(photo="nao-existe")[0], 404)

    def test_remove_o_arquivo_do_bucket(self):
        self.mod.PHOTOS_BUCKET = "fotos"
        s3 = mock.MagicMock()
        with mock.patch("boto3.client", return_value=s3, create=True):
            self.call()
        s3.delete_object.assert_called_once_with(Bucket="fotos", Key="photos/tracks/t1/p1.jpg")

    def test_concorrencia_esgotada_da_409(self):
        self.mod.table.update_item.side_effect = client_error()
        self.assertEqual(self.call()[0], 409)


class DeleteTrackRatingTests(LambdaTestCase):
    TRACK = {"id": "t1", "name": "Pista", "ratings": [
        {"user_id": "outro", "rating": 4}, {"user_id": "user-1", "rating": 2, "comment": "ruim"}]}

    def setUp(self):
        super().setUp()
        self.mod = self.load("delete_track_rating")
        self.mod.table.get_item.return_value = {"Item": self.TRACK}
        self.mod.table.update_item.return_value = {"Attributes": {"ratings": [{"user_id": "outro", "rating": 4}]}}

    def call(self, **kwargs):
        kwargs.setdefault("path", {"id": "t1"})
        return parse(self.mod.lambda_handler(make_event(**kwargs), None))

    def test_remove_a_propria_avaliacao_e_devolve_nova_media(self):
        status, body = self.call()
        self.assertEqual((status, body["ratingsCount"], body["average"]), (200, 1, 4.0))
        kwargs = self.mod.table.update_item.call_args.kwargs
        self.assertEqual(kwargs["UpdateExpression"], "REMOVE ratings[1]")
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":uid": "user-1"})

    def test_usuario_comum_nao_remove_avaliacao_alheia(self):
        self.assertEqual(self.call(query={"user_id": "outro"})[0], 403)

    def test_admin_remove_avaliacao_alheia(self):
        self.assertEqual(self.call(role="admin", query={"user_id": "outro"})[0], 200)
        self.assertEqual(self.mod.table.update_item.call_args.kwargs["UpdateExpression"], "REMOVE ratings[0]")

    def test_sem_avaliacao_da_404(self):
        self.assertEqual(self.call(user_id="ninguem")[0], 404)


class RatingAuthorAndPhotoTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_track_rating")
        self.mod.table.get_item.return_value = {"Item": {"id": "t1", "ratings": []}}
        self.mod.table.update_item.return_value = {"Attributes": {"ratings": [{"rating": 5}]}}

    def call(self, body, **kwargs):
        return parse(self.mod.lambda_handler(make_event(body=body, path={"id": "t1"}, **kwargs), None))

    def test_grava_nome_do_autor_vindo_do_token(self):
        self.call({"rating": 5}, name="Bia", http_api=True)
        [entry] = self.mod.table.update_item.call_args.kwargs["ExpressionAttributeValues"][":r"]
        self.assertEqual((entry["user_id"], entry["user_name"]), ("user-1", "Bia"))

    def test_aceita_foto_do_bucket_e_recusa_data_uri(self):
        self.assertEqual(self.call({"rating": 5, "image_url": "/photos/tracks/t1/a.jpg"})[0], 200)
        [entry] = self.mod.table.update_item.call_args.kwargs["ExpressionAttributeValues"][":r"]
        self.assertEqual(entry["image_url"], "/photos/tracks/t1/a.jpg")
        self.assertEqual(self.call({"rating": 5, "image_url": "data:image/png;base64,AA"})[0], 400)


class ActivityLogTests(LambdaTestCase):
    """RF07: cada operação de escrita deixa um registro na tabela de atividades."""

    def last_activity(self):
        return self.tables["activities"].put_item.call_args.kwargs["Item"]

    def test_cadastro_de_pista(self):
        mod = self.load("post_track", ACTIVITY_TABLE="activities")
        mod.lambda_handler(make_event(body={"name": "Bowl", "address": "Rua X"}), None)
        item = self.last_activity()
        self.assertEqual((item["user_id"], item["action"], item["title"]), ("user-1", "track_created", "Bowl"))
        self.assertTrue(item["sk"].split("#")[0].isdigit())

    def test_remocao_de_evento_usa_o_item_removido(self):
        mod = self.load("delete_event", ACTIVITY_TABLE="activities")
        mod.table.delete_item.return_value = {"Attributes": {"name": "Jam", "date": "2026-12-01", "location": "SJ"}}
        mod.lambda_handler(make_event(path={"id": "e1"}), None)
        self.assertEqual(self.last_activity()["action"], "event_deleted")
        self.assertEqual(self.last_activity()["title"], "Jam")

    def test_interesse(self):
        mod = self.load("post_event_interest", ACTIVITY_TABLE="activities", TABLE_NAME="events")
        self.tables["events"].get_item.return_value = {"Item": {"id": "e1", "name": "Jam"}}
        mod.lambda_handler(make_event(path={"id": "e1"}), None)
        self.assertEqual(self.last_activity()["action"], "interest_added")

    def test_falha_no_log_nao_derruba_a_operacao(self):
        mod = self.load("post_track", ACTIVITY_TABLE="activities")
        self.tables["activities"].put_item.side_effect = RuntimeError("boom")
        status, _ = parse(mod.lambda_handler(make_event(body={"name": "Bowl"}), None))
        self.assertEqual(status, 201)

    def test_sem_tabela_configurada_nao_grava(self):
        mod = self.load("post_track")
        mod.lambda_handler(make_event(body={"name": "Bowl"}), None)
        self.tables["activities"].put_item.assert_not_called()

    def test_historico_le_atividades_mais_recentes_primeiro(self):
        mod = self.load("get_user_history", ACTIVITY_TABLE="activities")
        self.tables["users"].get_item.return_value = {"Item": {"id": "user-1"}}
        self.tables["events"].scan.return_value = {"Items": [{"id": "e1", "interested_users": {"user-1"}}]}
        self.tables["activities"].query.return_value = {"Items": [
            {"sk": "2#b", "action": "track_created", "title": "Bowl", "details": "", "created_at": Decimal(2)}]}
        status, body = parse(mod.lambda_handler(make_event(http_api=True), None))
        self.assertEqual(status, 200)
        self.assertEqual(body["history"][0]["action"], "track_created")
        self.assertEqual(body["interestedEvents"][0]["interested_users"], ["user-1"])
        kwargs = self.tables["activities"].query.call_args.kwargs
        self.assertFalse(kwargs["ScanIndexForward"])
        self.assertEqual(kwargs["ExpressionAttributeValues"], {":uid": "user-1"})
