// Avisos e confirmações no visual do SkateZone, no lugar de alert() e confirm() do navegador.
//
//   notify.success("Pista cadastrada!")
//   notify.error(err.message)
//   if (!(await confirmAction({ title: "Excluir pista?", message: "...", confirmText: "Excluir" }))) return;
//
// O componente <Notifications /> (montado uma vez no App) desenha o que este módulo publica.

const DURATION = { success: 3500, info: 4500, warning: 5500, error: 6500 };

let toasts = [];
let dialog = null;
let nextId = 1;
const listeners = new Set();

const emit = () => listeners.forEach((fn) => fn({ toasts, dialog }));

export function subscribe(fn) {
  listeners.add(fn);
  fn({ toasts, dialog });
  return () => listeners.delete(fn);
}

export function dismiss(id) {
  toasts = toasts.filter((t) => t.id !== id);
  emit();
}

function push(type, message, { title, duration } = {}) {
  const text = String(message ?? "").replace(/^⚠️\s*/, "").trim();
  if (!text) return null;
  // Evita empilhar a mesma mensagem várias vezes (ex.: dois cliques seguidos)
  const repeated = toasts.find((t) => t.type === type && t.message === text);
  if (repeated) dismiss(repeated.id);
  const id = nextId++;
  toasts = [...toasts.slice(-3), { id, type, title, message: text }];
  emit();
  const ms = duration ?? DURATION[type];
  if (ms > 0 && typeof setTimeout === "function") setTimeout(() => dismiss(id), ms);
  return id;
}

export const notify = {
  success: (message, opts) => push("success", message, opts),
  info: (message, opts) => push("info", message, opts),
  warning: (message, opts) => push("warning", message, opts),
  error: (message, opts) => push("error", message, opts),
};

/** Abre a janela de confirmação e resolve com true (confirmou) ou false (cancelou). */
export function confirmAction({ title = "Tem certeza?", message = "", confirmText = "Confirmar", cancelText = "Cancelar", danger = true } = {}) {
  if (dialog) dialog.resolve(false);
  return new Promise((resolve) => {
    dialog = {
      title, message, confirmText, cancelText, danger,
      resolve: (value) => {
        dialog = null;
        emit();
        resolve(value);
      },
    };
    emit();
  });
}

/** Só para os testes. */
export function _reset() {
  toasts = [];
  dialog = null;
  emit();
}
