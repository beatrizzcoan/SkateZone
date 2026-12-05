import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { _reset, confirmAction, dismiss, notify, subscribe } from "./notify.js";

let last;
beforeEach(() => {
  _reset();
  subscribe((state) => { last = state; });
});

test("publica avisos com tipo e tira o emoji de alerta", () => {
  notify.warning("⚠️ Informe o endereço", { duration: 0 });
  assert.equal(last.toasts.length, 1);
  assert.equal(last.toasts[0].type, "warning");
  assert.equal(last.toasts[0].message, "Informe o endereço");
});

test("não repete a mesma mensagem e guarda no máximo 4", () => {
  notify.error("Falhou", { duration: 0 });
  notify.error("Falhou", { duration: 0 });
  assert.equal(last.toasts.length, 1);
  for (let i = 0; i < 6; i += 1) notify.info(`m${i}`, { duration: 0 });
  assert.equal(last.toasts.length, 4);
  assert.equal(last.toasts.at(-1).message, "m5");
});

test("mensagem vazia é ignorada e dismiss remove", () => {
  assert.equal(notify.success("   ", { duration: 0 }), null);
  const id = notify.success("Ok", { duration: 0 });
  dismiss(id);
  assert.equal(last.toasts.length, 0);
});

test("confirmAction resolve com a escolha da pessoa", async () => {
  const yes = confirmAction({ title: "Excluir?" });
  assert.equal(last.dialog.title, "Excluir?");
  last.dialog.resolve(true);
  assert.equal(await yes, true);
  assert.equal(last.dialog, null);

  const no = confirmAction({});
  last.dialog.resolve(false);
  assert.equal(await no, false);
});

test("abrir outra confirmação cancela a anterior", async () => {
  const first = confirmAction({ title: "A" });
  confirmAction({ title: "B" });
  assert.equal(await first, false);
  assert.equal(last.dialog.title, "B");
});
