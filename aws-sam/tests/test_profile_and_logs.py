"""RF24 (nome e foto editáveis no perfil) e RF07 (login e moderação registrados no histórico)."""
import base64
import json
from unittest import mock

from helpers import LambdaTestCase, make_event, parse

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG foto").decode()


class ProfilePictureAndTokenTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.mod = self.load("post_profile")
        self.mod.table.get_item.return_value = {"Item": {"id": "user-1", "picture": "/photos/users/user-1/velha.jpg"}}
        self.mod.table.update_item.return_value = {"Attributes": {
            "id": "user-1", "name": "Bia Nova", "email": "b@x.com", "role": "user", "picture": "nova"}}

    def call(self, body):
        return parse(self.mod.lambda_handler(make_event(body={"name": "Bia Nova", **body}), None))

    def values(self):
        return self.mod.table.update_item.call_args.kwargs["ExpressionAttributeValues"]

    def test_sem_picture_mantem_a_foto(self):
        self.assertEqual(self.call({})[0], 200)
        self.assertNotIn(":picture", self.values())
        self.mod.table.get_item.assert_not_called()

    def test_nome_e_atualizado_e_limitado(self):
        self.call({"name": "  " + "x" * 200 + "  "})
        self.assertEqual(len(self.values()[":name"]), 80)

    def test_sem_bucket_guarda_foto_pequena_no_item(self):
        self.assertEqual(self.call({"picture": PNG})[0], 200)
        self.assertEqual(self.values()[":picture"], PNG)

    def test_sem_bucket_recusa_foto_grande(self):
        big = "data:image/jpeg;base64," + base64.b64encode(b"x" * (151 * 1024)).decode()
        self.assertEqual(self.call({"picture": big})[0], 413)
        self.mod.table.update_item.assert_not_called()

    def test_com_bucket_envia_ao_s3_e_apaga_a_antiga(self):
        self.mod.PHOTOS_BUCKET = "fotos"
        s3 = mock.MagicMock()
        with mock.patch("boto3.client", return_value=s3, create=True):
            self.assertEqual(self.call({"picture": PNG})[0], 200)
        put = s3.put_object.call_args.kwargs
        self.assertTrue(put["Key"].startswith("photos/users/user-1/") and put["Key"].endswith(".png"))
        self.assertEqual(self.values()[":picture"], "/" + put["Key"])
        s3.delete_object.assert_called_once_with(Bucket="fotos", Key="photos/users/user-1/velha.jpg")

    def test_string_vazia_remove_a_foto(self):
        self.call({"picture": ""})
        self.assertEqual(self.values()[":picture"], "")

    def test_foto_invalida_da_400(self):
        for bad in ("javascript:alert(1)", "data:image/gif;base64,R0lG", "data:image/png;base64,@@", 123):
            with self.subTest(bad=str(bad)[:20]):
                self.assertEqual(self.call({"picture": bad})[0], 400)
        self.mod.table.update_item.assert_not_called()

    def test_devolve_token_novo_com_o_nome_atualizado(self):
        self.mod.JWT_SECRET = "segredo"
        _, body = self.call({})
        payload = json.loads(base64.urlsafe_b64decode(body["token"].split(".")[1] + "=="))
        self.assertEqual((payload["sub"], payload["name"], payload["role"]), ("user-1", "Bia Nova", "user"))
        authorizer = self.load("authorizer", JWT_SECRET="segredo")
        self.assertIsNotNone(authorizer.verify_jwt(body["token"], "segredo"))

    def test_sem_jwt_secret_nao_devolve_token(self):
        self.assertNotIn("token", self.call({})[1])


class LoginAndModerationLogTests(LambdaTestCase):
    def last(self):
        return self.tables["activities"].put_item.call_args.kwargs["Item"]

    def login(self, existing):
        mod = self.load("login", ACTIVITY_TABLE="activities", JWT_SECRET="s", GOOGLE_CLIENT_ID="c")
        mod.table.get_item.return_value = {"Item": existing} if existing else {}
        google = {"sub": "g1", "email": "a@b.com", "name": "Ana", "picture": ""}
        with mock.patch.object(mod, "verify_google_token", return_value=google):
            self.assertEqual(parse(mod.lambda_handler(make_event(body={"credential": "x"}), None))[0], 200)
        return self.last()

    def test_primeiro_acesso(self):
        item = self.login(None)
        self.assertEqual((item["user_id"], item["action"]), ("g1", "account_created"))

    def test_login_de_usuario_existente(self):
        item = self.login({"id": "g1", "name": "Ana Paula", "role": "user"})
        self.assertEqual((item["action"], item["title"]), ("login", "Ana Paula"))

    def test_moderacao(self):
        mod = self.load("post_admin_moderation", ACTIVITY_TABLE="activities")
        mod.table.update_item.return_value = {"Attributes": {"id": "t1", "name": "Bowl"}}
        event = make_event(user_id="adm", role="admin", body={"track_id": "t1", "approved": False})
        self.assertEqual(parse(mod.lambda_handler(event, None))[0], 200)
        item = self.last()
        self.assertEqual((item["user_id"], item["action"], item["title"], item["details"]),
                         ("adm", "track_moderated", "Bowl", "Reprovada"))
