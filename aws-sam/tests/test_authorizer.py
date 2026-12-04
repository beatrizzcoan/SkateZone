import time
from unittest import mock

from helpers import LambdaTestCase, make_token

SECRET = "segredo-de-teste"
USER_ARN = "arn:aws:execute-api:sa-east-1:123456789012:abc123/dev/GET/tracks"
ADMIN_ARN = "arn:aws:execute-api:sa-east-1:123456789012:abc123/dev/GET/admin/moderation"


def valid_payload(**overrides):
    payload = {"sub": "user-1", "email": "skater@example.com", "role": "user",
               "exp": int(time.time()) + 3600}
    payload.update(overrides)
    return payload


class VerifyJwtTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.auth = self.load("authorizer", JWT_SECRET=SECRET)

    def test_token_valido_devolve_payload(self):
        payload = self.auth.verify_jwt(make_token(valid_payload()), SECRET)
        self.assertEqual(payload["sub"], "user-1")

    def test_token_expirado_e_rejeitado(self):
        token = make_token(valid_payload(exp=int(time.time()) - 1))
        self.assertIsNone(self.auth.verify_jwt(token, SECRET))

    def test_token_sem_exp_e_rejeitado(self):
        payload = valid_payload()
        del payload["exp"]
        self.assertIsNone(self.auth.verify_jwt(make_token(payload), SECRET))

    def test_assinatura_com_outro_segredo_e_rejeitada(self):
        token = make_token(valid_payload(), secret="outro-segredo")
        self.assertIsNone(self.auth.verify_jwt(token, SECRET))

    def test_payload_adulterado_invalida_a_assinatura(self):
        header, _, signature = make_token(valid_payload()).split(".")
        forged_payload = make_token(valid_payload(role="admin")).split(".")[1]
        self.assertIsNone(self.auth.verify_jwt(f"{header}.{forged_payload}.{signature}", SECRET))

    def test_formatos_invalidos_devolvem_none(self):
        for token in ["", "abc", "a.b", "a.b.c.d", "...", "não.é.jwt"]:
            with self.subTest(token=token):
                self.assertIsNone(self.auth.verify_jwt(token, SECRET))


class GeneratePolicyTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.auth = self.load("authorizer", JWT_SECRET=SECRET)

    def test_politica_libera_todas_as_rotas_da_api(self):
        policy = self.auth.generate_policy("user-1", "Allow", USER_ARN)
        statement = policy["policyDocument"]["Statement"][0]
        self.assertEqual(policy["principalId"], "user-1")
        self.assertEqual(statement["Effect"], "Allow")
        self.assertEqual(statement["Action"], "execute-api:Invoke")
        self.assertEqual(statement["Resource"], "arn:aws:execute-api:sa-east-1:123456789012:abc123/*")

    def test_contexto_so_aparece_quando_informado(self):
        self.assertNotIn("context", self.auth.generate_policy("u", "Allow", USER_ARN))
        policy = self.auth.generate_policy("u", "Allow", USER_ARN, {"role": "user"})
        self.assertEqual(policy["context"], {"role": "user"})


class HandlerTests(LambdaTestCase):
    def setUp(self):
        super().setUp()
        self.auth = self.load("authorizer", JWT_SECRET=SECRET)

    def call(self, token=None, arn=USER_ARN, header=None):
        header = header if header is not None else (f"Bearer {token}" if token else "")
        return self.auth.lambda_handler({"authorizationToken": header, "methodArn": arn}, None)

    def test_sem_jwt_secret_configurado_nega(self):
        with mock.patch.object(self.auth, "JWT_SECRET", ""):
            with self.assertRaisesRegex(Exception, "Unauthorized"):
                self.call(make_token(valid_payload()))

    def test_cabecalho_ausente_ou_sem_bearer_da_401(self):
        for header in ["", "Basic abc", make_token(valid_payload())]:
            with self.subTest(header=header[:12]):
                with self.assertRaisesRegex(Exception, "Unauthorized"):
                    self.call(header=header)

    def test_token_invalido_da_401(self):
        with self.assertRaisesRegex(Exception, "Unauthorized"):
            self.call("token.invalido.aqui")

    def test_token_sem_sub_da_401(self):
        payload = valid_payload()
        del payload["sub"]
        with self.assertRaisesRegex(Exception, "Unauthorized"):
            self.call(make_token(payload))

    def test_usuario_comum_e_autorizado_com_contexto(self):
        policy = self.call(make_token(valid_payload()))
        self.assertEqual(policy["policyDocument"]["Statement"][0]["Effect"], "Allow")
        self.assertEqual(policy["context"], {"userId": "user-1", "email": "skater@example.com", "name": "", "role": "user"})

    def test_role_padrao_e_user_quando_o_token_nao_tem_role(self):
        payload = valid_payload()
        del payload["role"]
        self.assertEqual(self.call(make_token(payload))["context"]["role"], "user")

    def test_usuario_comum_e_barrado_em_rota_admin(self):
        policy = self.call(make_token(valid_payload(role="user")), arn=ADMIN_ARN)
        self.assertEqual(policy["policyDocument"]["Statement"][0]["Effect"], "Deny")
        self.assertNotIn("context", policy)

    def test_admin_acessa_rota_admin(self):
        policy = self.call(make_token(valid_payload(role="admin")), arn=ADMIN_ARN)
        self.assertEqual(policy["policyDocument"]["Statement"][0]["Effect"], "Allow")
        self.assertEqual(policy["context"]["role"], "admin")

    def test_espacos_extras_no_token_sao_ignorados(self):
        policy = self.call(header=f"Bearer   {make_token(valid_payload())}  ")
        self.assertEqual(policy["policyDocument"]["Statement"][0]["Effect"], "Allow")


class HttpApiHandlerTests(LambdaTestCase):
    """Formato do HTTP API (deploy via Pulumi): payload 2.0 e resposta simples."""

    ROUTE_ARN = "arn:aws:execute-api:sa-east-1:123456789012:abc123/$default/POST/tracks"

    def setUp(self):
        super().setUp()
        self.auth = self.load("authorizer", JWT_SECRET=SECRET)

    def call(self, header=None, use_identity_source=False):
        event = {"version": "2.0", "type": "REQUEST", "routeArn": self.ROUTE_ARN, "headers": {}}
        if header is not None:
            if use_identity_source:
                event["identitySource"] = [header]
            else:
                event["headers"]["authorization"] = header
        return self.auth.lambda_handler(event, None)

    def test_token_valido_autoriza_com_contexto(self):
        result = self.call(f"Bearer {make_token(valid_payload(name='Bia'))}")
        self.assertTrue(result["isAuthorized"])
        self.assertEqual(result["context"], {"userId": "user-1", "email": "skater@example.com",
                                             "name": "Bia", "role": "user"})

    def test_le_o_token_do_identitySource(self):
        result = self.call(f"Bearer {make_token(valid_payload())}", use_identity_source=True)
        self.assertTrue(result["isAuthorized"])

    def test_cabecalho_com_maiusculas_e_aceito(self):
        event = {"version": "2.0", "routeArn": self.ROUTE_ARN,
                 "headers": {"Authorization": f"Bearer {make_token(valid_payload())}"}}
        self.assertTrue(self.auth.lambda_handler(event, None)["isAuthorized"])

    def test_token_invalido_ou_ausente_nao_autoriza_e_nao_lanca(self):
        for header in [None, "", "Basic abc", "Bearer x.y.z",
                       f"Bearer {make_token(valid_payload(exp=int(time.time()) - 10))}"]:
            with self.subTest(header=str(header)[:14]):
                self.assertEqual(self.call(header), {"isAuthorized": False})

    def test_sem_jwt_secret_nao_autoriza(self):
        with mock.patch.object(self.auth, "JWT_SECRET", ""):
            self.assertFalse(self.call(f"Bearer {make_token(valid_payload())}")["isAuthorized"])

    def test_nao_nega_rota_admin_por_caminho(self):
        """O cache do HTTP API vale para todas as rotas: o papel é checado nas Lambdas de /admin."""
        self.ROUTE_ARN = "arn:aws:execute-api:sa-east-1:123456789012:abc123/$default/GET/admin/moderation"
        result = self.call(f"Bearer {make_token(valid_payload())}")
        self.assertTrue(result["isAuthorized"])
        self.assertEqual(result["context"]["role"], "user")
