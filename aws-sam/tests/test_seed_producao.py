"""Script que coloca pistas e eventos de exemplo no DynamoDB de produção."""
import importlib.util
import io
import os
import sys
from contextlib import redirect_stdout
from unittest import TestCase, mock

import helpers

helpers._ensure_aws_libs()  # registra o stub de boto3/botocore quando não estão instalados
from botocore.exceptions import ClientError  # noqa: E402

PATH = os.path.join(os.path.dirname(__file__), "..", "seed_producao.py")


def load():
    spec = importlib.util.spec_from_file_location("seed_producao", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeTable:
    def __init__(self, existing=(), users=()):
        self.items = {i: {"id": i} for i in existing}
        self.users = list(users)

    def put_item(self, Item, ConditionExpression):
        if Item["id"] in self.items:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.items[Item["id"]] = Item

    def scan(self, **_):
        return {"Items": self.users}


class SeedProducaoTests(TestCase):
    def setUp(self):
        self.seed = load()
        self.tables = {
            "skatezone-tracks-abc": FakeTable(existing=["exemplo-pista-trindade"]),
            "skatezone-events-abc": FakeTable(),
            "skatezone-users-abc": FakeTable(users=[{"id": "g-123", "email": "Bia@Gmail.com", "name": "Bia"}]),
        }
        self.listed = ["skatezone-events-abc", "skatezone-tracks-abc", "skatezone-users-abc", "outra-tabela"]

    def run_seed(self, *argv):
        resource = mock.MagicMock()
        resource.Table.side_effect = lambda name: self.tables[name]
        client = mock.MagicMock()
        client.list_tables.return_value = {"TableNames": self.listed}
        out = io.StringIO()
        with mock.patch.object(self.seed.boto3, "resource", return_value=resource, create=True), \
                mock.patch.object(self.seed.boto3, "client", return_value=client, create=True), \
                mock.patch.object(sys, "argv", ["seed_producao.py", *argv]), redirect_stdout(out):
            self.seed.main()
        return out.getvalue()

    def test_grava_com_o_dono_e_nao_duplica(self):
        out = self.run_seed("--dono-email", "bia@gmail.com", "--sim")
        tracks = self.tables["skatezone-tracks-abc"].items
        events = self.tables["skatezone-events-abc"].items
        self.assertEqual(len(tracks), 3)
        self.assertEqual(tracks["exemplo-pista-trindade"], {"id": "exemplo-pista-trindade"})  # já existia: intacto
        self.assertEqual(tracks["exemplo-pista-coqueiros"]["created_by"], "g-123")
        self.assertEqual(events["exemplo-evento-campeonato-sj"]["organizer"], "Bia")
        self.assertIn("4 gravados, 1 já existiam", out)

    def test_simular_nao_grava(self):
        self.run_seed("--simular")
        self.assertEqual(len(self.tables["skatezone-events-abc"].items), 0)

    def test_cancelar_na_confirmacao_nao_grava(self):
        with mock.patch("builtins.input", return_value="n"):
            out = self.run_seed()
        self.assertIn("Cancelado", out)
        self.assertEqual(len(self.tables["skatezone-events-abc"].items), 0)

    def test_email_desconhecido_para_sem_gravar(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_seed("--dono-email", "ninguem@x.com", "--sim")
        self.assertIn("Entre no site", str(ctx.exception))
        self.assertEqual(len(self.tables["skatezone-events-abc"].items), 0)

    def test_dois_stacks_na_conta_pede_o_nome_da_tabela(self):
        self.listed.append("skatezone-tracks-dev999")
        with self.assertRaises(SystemExit) as ctx:
            self.run_seed("--simular")
        self.assertIn("--tabela-pistas", str(ctx.exception))
        # com os nomes explícitos funciona
        self.run_seed("--tabela-pistas", "skatezone-tracks-abc", "--simular")
