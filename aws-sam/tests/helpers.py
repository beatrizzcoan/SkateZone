"""Utilitários compartilhados pelos testes das Lambdas.

Os testes NÃO acessam a AWS nem o DynamoDB local: `boto3.resource` é
substituído por um objeto falso, e cada tabela vira um MagicMock que o teste
configura (return_value / side_effect) e inspeciona (call_args).

Se o `boto3` não estiver instalado, um stub mínimo é registrado, então a suíte
roda só com a biblioteca padrão do Python.
"""
import base64
import hashlib
import hmac
import importlib.util
import io
import json
import os
import sys
import types
import unittest
from collections import defaultdict
from pathlib import Path
from unittest import mock

LAMBDA_ROOT = Path(__file__).resolve().parents[1]

BASE_ENV = {
    "AWS_DEFAULT_REGION": "sa-east-1",
    "AWS_ACCESS_KEY_ID": "test",
    "AWS_SECRET_ACCESS_KEY": "test",
}

# Variáveis que mudam o comportamento das Lambdas: começam limpas em cada teste.
ENV_TO_CLEAR = (
    "TABLE_NAME", "EVENTS_TABLE", "USERS_TABLE", "NOTIFICATIONS_TABLE",
    "DYNAMODB_ENDPOINT", "AWS_REGION", "JWT_SECRET", "GOOGLE_CLIENT_ID",
    "DRY_RUN", "REMINDER_DAYS_BEFORE", "ACTIVITY_TABLE", "PHOTOS_BUCKET", "SMTP_HOST", "SMTP_PORT",
    "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_NAME",
)


def _ensure_aws_libs():
    """Registra stubs de boto3/botocore quando as bibliotecas reais não existem."""
    try:
        import boto3  # noqa: F401
        import botocore.exceptions  # noqa: F401
        return
    except ImportError:
        pass

    class ClientError(Exception):
        def __init__(self, error_response, operation_name):
            super().__init__(f"{operation_name}: {error_response}")
            self.response = error_response
            self.operation_name = operation_name

    boto3_stub = types.ModuleType("boto3")
    boto3_stub.resource = lambda *args, **kwargs: None
    botocore_stub = types.ModuleType("botocore")
    exceptions_stub = types.ModuleType("botocore.exceptions")
    exceptions_stub.ClientError = ClientError
    exceptions_stub.NoCredentialsError = type("NoCredentialsError", (Exception,), {})
    botocore_stub.exceptions = exceptions_stub
    sys.modules.update({
        "boto3": boto3_stub,
        "botocore": botocore_stub,
        "botocore.exceptions": exceptions_stub,
    })


def client_error(code="ConditionalCheckFailedException", operation="UpdateItem"):
    from botocore.exceptions import ClientError
    return ClientError({"Error": {"Code": code, "Message": code}}, operation)


def make_event(user_id="user-1", role="user", body=None, raw_body=None,
               path=None, query=None, method=None, authenticated=True, http_api=False, name=None):
    """Monta um evento do API Gateway já com o contexto do Authorizer.

    http_api=True usa o formato do HTTP API (deploy via Pulumi), em que o contexto
    fica em requestContext.authorizer.lambda.
    """
    event = {"requestContext": {}}
    if authenticated:
        ctx = {"userId": user_id, "role": role}
        if name is not None:
            ctx["name"] = name
        event["requestContext"]["authorizer"] = {"lambda": ctx} if http_api else ctx
    if body is not None:
        event["body"] = json.dumps(body)
    if raw_body is not None:
        event["body"] = raw_body
    if path is not None:
        event["pathParameters"] = path
    if query is not None:
        event["queryStringParameters"] = query
    if method is not None:
        event["httpMethod"] = method
    return event


def parse(response):
    """Devolve (statusCode, corpo JSON) de uma resposta de Lambda."""
    body = response.get("body")
    return response["statusCode"], (json.loads(body) if body else None)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(payload, secret="segredo-de-teste"):
    """Gera um JWT HS256 independente do código do projeto (para validar o Authorizer)."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps(payload).encode())
    signature = hmac.new(secret.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()
    return f"{header}.{body}.{_b64(signature)}"


def load_lambda_module(name):
    """Importa aws-sam/<name>/app.py como um módulo novo e isolado."""
    path = LAMBDA_ROOT / name / "app.py"
    spec = importlib.util.spec_from_file_location(f"lambda_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LambdaTestCase(unittest.TestCase):
    """Base: ambiente limpo, boto3 falso e `self.tables` com um MagicMock por tabela."""

    def setUp(self):
        _ensure_aws_libs()
        # defaultdict: o teste pode configurar a tabela antes de a Lambda criá-la.
        self.tables = defaultdict(lambda: mock.MagicMock(name="Table"))

        env_patch = mock.patch.dict(os.environ, BASE_ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        for key in ENV_TO_CLEAR:
            os.environ.pop(key, None)

        # As Lambdas fazem print() dos erros internos; silencia para a saída dos testes ficar limpa.
        stdout_patch = mock.patch("sys.stdout", new_callable=io.StringIO)
        self.captured_stdout = stdout_patch.start()
        self.addCleanup(stdout_patch.stop)

        boto3_patch = mock.patch("boto3.resource", side_effect=self._fake_resource)
        boto3_patch.start()
        self.addCleanup(boto3_patch.stop)

    def _fake_resource(self, *args, **kwargs):
        resource = mock.MagicMock(name="dynamodb")
        resource.Table.side_effect = lambda name: self.tables[name]
        return resource

    def load(self, name, **env):
        """Carrega a Lambda `name` com as variáveis de ambiente `env` já definidas."""
        os.environ.update({k: str(v) for k, v in env.items()})
        return load_lambda_module(name)
