import { useEffect, useRef, useState } from "react";
import { dismiss, subscribe } from "../utils/notify";

const ICONS = { success: "✓", info: "i", warning: "!", error: "✕" };
const TITLES = { success: "Pronto", info: "Aviso", warning: "Atenção", error: "Algo deu errado" };

export default function Notifications() {
  const [state, setState] = useState({ toasts: [], dialog: null });
  const cancelRef = useRef(null);

  useEffect(() => subscribe(setState), []);

  const { toasts, dialog } = state;

  // Confirmação: foco no "Cancelar" (ação segura) e Esc cancela
  useEffect(() => {
    if (!dialog) return undefined;
    cancelRef.current?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") dialog.resolve(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dialog]);

  return (
    <>
      <div className="sz-toasts" aria-live="polite" aria-atomic="false">
        {toasts.map((t) => (
          <div key={t.id} className={`sz-toast sz-toast--${t.type}`} role={t.type === "error" ? "alert" : "status"}>
            <span className="sz-toast-icon" aria-hidden="true">{ICONS[t.type]}</span>
            <div className="sz-toast-body">
              <strong>{t.title || TITLES[t.type]}</strong>
              <p>{t.message}</p>
            </div>
            <button type="button" className="sz-toast-close" onClick={() => dismiss(t.id)} aria-label="Fechar aviso">
              ×
            </button>
          </div>
        ))}
      </div>

      {dialog && (
        <div className="modal-overlay sz-confirm-overlay" onClick={() => dialog.resolve(false)}>
          <div
            className="modal-card sz-confirm"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="sz-confirm-title"
            aria-describedby="sz-confirm-message"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="sz-confirm-title">{dialog.title}</h2>
            {dialog.message && <p id="sz-confirm-message" className="sz-confirm-message">{dialog.message}</p>}
            <div className="modal-actions">
              <button type="button" ref={cancelRef} className="btn btn-ghost" onClick={() => dialog.resolve(false)}>
                {dialog.cancelText}
              </button>
              <button
                type="button"
                className={`btn ${dialog.danger ? "btn-red" : "btn-light"}`}
                onClick={() => dialog.resolve(true)}
              >
                {dialog.confirmText}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
