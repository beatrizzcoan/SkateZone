import io
import json
import urllib.error
from unittest import mock

from helpers import LambdaTestCase, make_event, parse

SECRET = "segredo-de-teste"
CLIENT_ID = "client-id-do-app"


def google_payload(**overrides):
    payload = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "google-123",
               "email": "skater@example.com", "email_verified": "true",
               "name": "Skater", "picture": "http://img/p.png"}
    payload.update(overrides)
    return payload


def fake_urlopen(payload):
    response = mock.MagicMock()
    response.read.return_value = json.dumps(payload).encode()
    response.__enter__.return_value = response
    return mock.MagicMock(return_value=response)


class LoginBase(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.login = self.load("login", JWT_SECRET=SECRET, GOOGLE_CLIENT_ID=CLIENT_ID)


class CreateJwtTests(LoginBase):
    def test_jwt_gerado_e_aceito_pelo_authorizer(self):
        """Contrato entre Lambdas: o token do login precisa passar no Authorizer."""
        authorizer = self.load("authorizer", JWT_SECRET=SECRET)
        token = self.login.create_jwt({"sub": "u1", "role": "admin", "exp": 9999999999}, SECRET)
        payload = authorizer.verify_jwt(token, SECRET)
        self.assertEqual((payload["sub"], payload["role"]), ("u1", "admin"))

    def test_jwt_tem_tres_partes_sem_padding(self):
        token = self.login.create_jwt({"sub": "u1"}, SECRET)
        self.assertEqual(len(token.split(".")), 3)
        self.assertNotIn("=", token)


class VerifyGoogleTokenTests(LoginBase):
    def verify(self, payload):
        with mock.patch.object(self.login.urllib.request, "urlopen", fake_urlopen(payload)):
            return self.login.verify_google_token("credencial")

    def test_token_valido(self):
        self.assertEqual(self.verify(google_payload())["sub"], "google-123")

    def test_aceita_emissor_sem_https(self):
        self.assertIsNotNone(self.verify(google_payload(iss="accounts.google.com")))

    def test_emissor_desconhecido_e_rejeitado(self):
        self.assertIsNone(self.verify(google_payload(iss="https://evil.example")))

    def test_audience_de_outro_app_e_rejeitada(self):
        self.assertIsNone(self.verify(google_payload(aud="outro-client-id")))

    def test_email_nao_verificado_e_rejeitado(self):
        for value in ("false", False, None):
            with self.subTest(email_verified=value):
                self.assertIsNone(self.verify(google_payload(email_verified=value)))

    def test_email_verificado_booleano_e_aceito(self):
        self.assertIsNotNone(self.verify(google_payload(email_verified=True)))

    def test_resposta_com_error_e_rejeitada(self):
        self.assertIsNone(self.verify({"error": "invalid_token"}))

    def test_http_error_do_google_e_rejeitado(self):
        error = urllib.error.HTTPError("url", 400, "Bad Request", {}, io.BytesIO(b""))
        with mock.patch.object(self.login.urllib.request, "urlopen", side_effect=error):
            self.assertIsNone(self.login.verify_google_token("credencial"))

    def test_consulta_o_endpoint_tokeninfo_com_a_credencial(self):
        opener = fake_urlopen(google_payload())
        with mock.patch.object(self.login.urllib.request, "urlopen", opener):
            self.login.verify_google_token("abc 123")
        request = opener.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://oauth2.googleapis.com/tokeninfo?"))
        self.assertIn("id_token=abc+123", request.full_url)


class LoginHandlerTests(LoginBase):
    def call(self, body=None, **kwargs):
        return parse(self.login.lambda_handler(make_event(body=body, **kwargs), None))

    def patch_google(self, result):
        return mock.patch.object(self.login, "verify_google_token", return_value=result)

    def test_sem_jwt_secret_da_500(self):
        with mock.patch.object(self.login, "JWT_SECRET", ""):
            status, body = self.call({"credential": "x"})
        self.assertEqual(status, 500)
        self.assertNotIn("JWT", body["message"])

    def test_json_invalido_da_400(self):
        status, _ = parse(self.login.lambda_handler({"body": "{nao-json"}, None))
        self.assertEqual(status, 400)

    def test_credential_ausente_ou_invalida_da_400(self):
        for body in ({}, {"credential": ""}, {"credential": 123}, {"credential": None}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body)[0], 400)

    def test_token_google_rejeitado_da_401(self):
        with self.patch_google(None):
            self.assertEqual(self.call({"credential": "x"})[0], 401)
        self.login.table.put_item.assert_not_called()

    def test_primeiro_acesso_cria_usuario_com_role_user(self):
        self.login.table.get_item.return_value = {}
        with self.patch_google(google_payload()):
            status, body = self.call({"credential": "x"})
        self.assertEqual(status, 200)
        item = self.login.table.put_item.call_args.kwargs["Item"]
        self.assertEqual((item["id"], item["email"], item["role"]), ("google-123", "skater@example.com", "user"))
        self.assertEqual(body["user"]["id"], "google-123")

    def test_usuario_existente_nao_e_recriado_e_mantem_a_role(self):
        self.login.table.get_item.return_value = {"Item": {"id": "google-123", "email": "a@b.c", "role": "admin"}}
        with self.patch_google(google_payload()):
            status, body = self.call({"credential": "x"})
        self.assertEqual(status, 200)
        self.login.table.put_item.assert_not_called()
        authorizer = self.load("authorizer", JWT_SECRET=SECRET)
        self.assertEqual(authorizer.verify_jwt(body["token"], SECRET)["role"], "admin")

    def test_token_da_aplicacao_expira_em_24h(self):
        self.login.table.get_item.return_value = {"Item": {"id": "u1", "email": "a@b.c"}}
        with self.patch_google(google_payload(sub="u1")):
            _, body = self.call({"credential": "x"})
        authorizer = self.load("authorizer", JWT_SECRET=SECRET)
        payload = authorizer.verify_jwt(body["token"], SECRET)
        self.assertEqual(payload["exp"] - payload["iat"], 86400)
        self.assertEqual(payload["role"], "user")

    def test_erro_inesperado_da_500_sem_vazar_detalhes(self):
        self.login.table.get_item.side_effect = RuntimeError("senha-do-banco")
        with self.patch_google(google_payload()):
            status, body = self.call({"credential": "x"})
        self.assertEqual(status, 500)
        self.assertNotIn("senha-do-banco", json.dumps(body))

    def test_resposta_tem_cabecalhos_cors(self):
        response = self.login.lambda_handler(make_event(body={}), None)
        self.assertEqual(response["headers"]["Access-Control-Allow-Origin"], "*")
