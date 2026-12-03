import json
import os
from datetime import date
from unittest import mock

from helpers import LambdaTestCase, client_error

TODAY = {"today": "2026-12-03"}

EVENTS = [
    {"id": "e7", "name": "Campeonato", "location": "Beira-Mar", "date": "2026-12-10",
     "interested_users": ["u1", {"id": "u2"}]},                       # em 7 dias
    {"id": "e1", "titulo": "Sessão Noturna", "local": "Trindade", "data": "2026-12-04",
     "interested_users": {"u1"}},                                      # amanhã
    {"id": "e3", "name": "Fora da janela", "date": "2026-12-06", "interested_users": ["u1"]},  # 3 dias
    {"id": "e0", "name": "Sem data", "interested_users": ["u1"]},
    {"id": "ep", "name": "Passado", "date": "2026-12-01", "interested_users": ["u1"]},
]
USERS = {"u1": {"id": "u1", "email": "um@example.com", "name": "Ana"},
         "u2": {"id": "u2", "name": "Sem Email"}}


class Base(LambdaTestCase):
    def load_dry_run(self, **env):
        mod = self.load("send_notifications", DRY_RUN="true", **env)
        self.events, self.users, self.notifs = (self.tables["events"], self.tables["users"],
                                                self.tables["notifications"])
        self.events.scan.return_value = {"Items": EVENTS}
        self.users.get_item.side_effect = lambda Key: {"Item": USERS[Key["id"]]} if Key["id"] in USERS else {}
        return mod


class HelpersTests(Base):
    def load_live(self, **env):
        """Carrega a Lambda fora do dry-run (o setUp deixou DRY_RUN=true no ambiente)."""
        os.environ.pop("DRY_RUN", None)
        return self.load("send_notifications", **env)

    def setUp(self):
        super().setUp()
        self.mod = self.load_dry_run()

    def test_event_date(self):
        self.assertEqual(self.mod._event_date({"date": "2026-12-10"}), date(2026, 12, 10))
        self.assertEqual(self.mod._event_date({"data": "2026-12-10T20:00:00"}), date(2026, 12, 10))
        for item in ({}, {"date": "10/12/2026"}, {"date": "lixo"}):
            with self.subTest(item=item):
                self.assertIsNone(self.mod._event_date(item))

    def test_interested_ids_aceita_lista_de_strings_dicts_e_set(self):
        self.assertEqual(self.mod._interested_ids({"interested_users": ["a", {"id": "b"}, "", None]}), {"a", "b"})
        self.assertEqual(self.mod._interested_ids({"interested_users": {"x", "y"}}), {"x", "y"})
        self.assertEqual(self.mod._interested_ids({}), set())

    def test_today_usa_override_do_payload(self):
        self.assertEqual(self.mod._today({"today": "2026-01-31"}), date(2026, 1, 31))
        self.assertIsInstance(self.mod._today({}), date)
        self.assertIsInstance(self.mod._today(None), date)

    def test_email_de_amanha(self):
        subject, body = self.mod._build_email({"name": "Campeonato", "location": "Beira-Mar"},
                                              date(2026, 12, 4), 1, "Ana")
        self.assertEqual(subject, "SkateZone: Campeonato acontece amanhã")
        self.assertIn("Fala, Ana!", body)
        self.assertIn("04/12/2026", body)
        self.assertIn("Local: Beira-Mar", body)

    def test_email_de_varios_dias_sem_local_e_sem_nome(self):
        subject, body = self.mod._build_email({}, date(2026, 12, 10), 7, None)
        self.assertEqual(subject, "SkateZone: Evento de skate acontece em 7 dias")
        self.assertIn("Fala, skatista!", body)
        self.assertNotIn("Local:", body)

    def test_email_aceita_titulo_em_portugues(self):
        subject, _ = self.mod._build_email({"titulo": "Sessão"}, date(2026, 12, 4), 1, "A")
        self.assertIn("Sessão", subject)

    def test_dry_run_nao_abre_conexao_smtp(self):
        with mock.patch.object(self.mod.smtplib, "SMTP_SSL") as smtp:
            self.assertEqual(self.mod._send_email("a@b.c", "s", "b"), "dry-run")
        smtp.assert_not_called()

    def test_envio_real_faz_login_e_envia(self):
        mod = self.load_live(SMTP_USER="skatezone@gmail.com", SMTP_PASSWORD="app-pass")
        with mock.patch.object(mod.smtplib, "SMTP_SSL") as smtp:
            server = smtp.return_value.__enter__.return_value
            message_id = mod._send_email("ana@example.com", "Assunto", "Corpo com acentuação")
        server.login.assert_called_once_with("skatezone@gmail.com", "app-pass")
        sent = server.send_message.call_args.args[0]
        self.assertEqual((sent["To"], sent["Subject"]), ("ana@example.com", "Assunto"))
        self.assertIn("skatezone@gmail.com", sent["From"])
        self.assertEqual(message_id, sent["Message-ID"])

    def test_claim_reserva_o_envio_e_detecta_duplicidade(self):
        table = mock.MagicMock()
        self.assertTrue(self.mod._claim(table, "n1", {"event_id": "e1"}))
        item = table.put_item.call_args.kwargs["Item"]
        self.assertEqual((item["id"], item["status"]), ("n1", "pending"))
        table.put_item.side_effect = client_error()
        self.assertFalse(self.mod._claim(table, "n1", {}))

    def test_claim_propaga_outros_erros(self):
        table = mock.MagicMock()
        table.put_item.side_effect = client_error("InternalServerError", "PutItem")
        with self.assertRaises(Exception):
            self.mod._claim(table, "n1", {})

    def test_scan_all_percorre_todas_as_paginas(self):
        table = mock.MagicMock()
        table.scan.side_effect = [{"Items": [1], "LastEvaluatedKey": {"id": "a"}}, {"Items": [2]}]
        self.assertEqual(self.mod._scan_all(table), [1, 2])
        self.assertEqual(table.scan.call_args_list[1].kwargs, {"ExclusiveStartKey": {"id": "a"}})


class HandlerTests(Base):
    def setUp(self):
        super().setUp()
        self.mod = self.load_dry_run()

    def test_sem_credenciais_smtp_e_fora_do_dry_run_falha(self):
        os.environ.pop("DRY_RUN", None)
        mod = self.load("send_notifications")
        with self.assertRaisesRegex(RuntimeError, "SMTP_USER"):
            mod.lambda_handler(TODAY, None)

    def test_notifica_somente_eventos_a_7_e_1_dias(self):
        summary = self.mod.lambda_handler(TODAY, None)
        ids = [c.kwargs["Item"]["id"] for c in self.notifs.put_item.call_args_list]
        self.assertCountEqual(ids, ["e7#u1#7", "e1#u1#1"])
        # u2 não tem e-mail -> pulado; e3/e0/ep fora da janela ou sem data
        self.assertEqual(summary, {"sent": 2, "skipped": 1, "failed": 0})

    def test_notificacao_e_marcada_como_enviada(self):
        self.mod.lambda_handler(TODAY, None)
        statuses = [c.kwargs["ExpressionAttributeValues"][":s"] for c in self.notifs.update_item.call_args_list]
        self.assertEqual(statuses, ["sent", "sent"])

    def test_nao_reenvia_notificacao_ja_registrada(self):
        self.notifs.put_item.side_effect = client_error()
        summary = self.mod.lambda_handler(TODAY, None)
        self.assertEqual(summary, {"sent": 0, "skipped": 3, "failed": 0})
        self.notifs.update_item.assert_not_called()

    def test_respeita_REMINDER_DAYS_BEFORE(self):
        mod = self.load_dry_run(REMINDER_DAYS_BEFORE="3")
        summary = mod.lambda_handler(TODAY, None)
        ids = [c.kwargs["Item"]["id"] for c in self.notifs.put_item.call_args_list]
        self.assertEqual(ids, ["e3#u1#3"])
        self.assertEqual(summary["sent"], 1)

    def test_falha_no_envio_e_registrada_e_nao_interrompe_os_demais(self):
        os.environ.pop("DRY_RUN", None)
        mod = self.load("send_notifications", SMTP_USER="a@gmail.com", SMTP_PASSWORD="x")
        self.events.scan.return_value = {"Items": EVENTS}
        self.users.get_item.side_effect = lambda Key: {"Item": USERS[Key["id"]]}
        with mock.patch.object(mod, "_send_email", side_effect=[RuntimeError("smtp caiu"), "msg-id"]):
            summary = mod.lambda_handler(TODAY, None)
        self.assertEqual(summary, {"sent": 1, "skipped": 1, "failed": 1})
        updates = [c.kwargs["ExpressionAttributeValues"] for c in self.notifs.update_item.call_args_list]
        self.assertEqual(updates[0][":s"], "failed")
        self.assertIn("smtp caiu", updates[0][":v0"])
        self.assertEqual(updates[1][":s"], "sent")

    def test_logs_nao_expõem_o_email_do_usuario(self):
        with self.assertLogs(level="INFO") as logs:
            self.mod.lambda_handler(TODAY, None)
        output = "\n".join(logs.output)
        self.assertIn("notification_sent", output)
        self.assertNotIn("um@example.com", output)

    def test_ultimo_log_traz_o_resumo_da_execucao(self):
        with self.assertLogs(level="INFO") as logs:
            self.mod.lambda_handler(TODAY, None)
        last = json.loads(logs.records[-1].getMessage())
        self.assertEqual((last["action"], last["sent"], last["today"]), ("run_finished", 2, "2026-12-03"))

    def test_evento_na_janela_sem_interessados_nao_gera_envio(self):
        self.events.scan.return_value = {"Items": [{"id": "e7", "name": "X", "date": "2026-12-10"}]}
        self.assertEqual(self.mod.lambda_handler(TODAY, None), {"sent": 0, "skipped": 0, "failed": 0})
