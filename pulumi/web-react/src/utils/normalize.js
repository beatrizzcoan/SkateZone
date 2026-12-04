// Converte as respostas da API para o formato usado pelos componentes.

const toNumber = (value) => {
  const n = parseFloat(value);
  return Number.isFinite(n) ? n : null;
};

/** Fotos podem vir como string (formato antigo) ou {id, url, user_id}. */
export function normalizePhoto(photo, fallbackOwner = null) {
  if (!photo) return null;
  if (typeof photo === "string") return { id: null, url: photo, user_id: fallbackOwner };
  if (!photo.url) return null;
  return { id: photo.id ?? null, url: photo.url, user_id: photo.user_id ?? fallbackOwner };
}

export function normalizeTrack(t) {
  if (!t) return null;
  const ratings = Array.isArray(t.ratings) ? t.ratings : [];
  const values = ratings.map((r) => Number(r.rating)).filter((n) => Number.isFinite(n));
  return {
    ...t,
    id: t.id ?? t.track_id,
    name: t.name ?? t.nome ?? "",
    type: t.type ?? t.tipo ?? "Street",
    address: t.address ?? t.endereco ?? "",
    lat: toNumber(t.lat ?? t.latitude),
    lng: toNumber(t.lng ?? t.longitude),
    created_by: t.created_by ?? t.user_id ?? null,
    images: (t.photos ?? t.images ?? []).map((p) => normalizePhoto(p)).filter(Boolean),
    ratings,
    average: values.length ? Math.round((values.reduce((a, b) => a + b, 0) / values.length) * 10) / 10 : null,
  };
}

export function normalizeEvent(e) {
  if (!e) return null;
  const interested = (e.interested_users ?? []).map((u) =>
    typeof u === "object" && u !== null ? { id: String(u.id), name: u.name || "", picture: u.picture || "" } : { id: String(u), name: "", picture: "" }
  );
  return {
    ...e,
    id: e.id ?? e.event_id,
    name: e.name ?? e.titulo ?? "",
    date: e.date ?? e.data ?? "",
    location: e.location ?? e.local ?? "",
    description: e.description ?? e.descricao ?? "",
    lat: toNumber(e.lat),
    lng: toNumber(e.lng),
    created_by: e.created_by ?? e.user_id ?? null,
    interested_users: interested,
  };
}

/** Avaliações mais recentes primeiro. */
export function sortRatings(ratings = []) {
  return [...ratings].sort((a, b) => Number(b.updated_at || b.created_at || 0) - Number(a.updated_at || a.created_at || 0));
}

const ACTIVITY_LABELS = {
  track_created: { icon: "🛹", type: "Pista Cadastrada" },
  track_updated: { icon: "✏️", type: "Pista Atualizada" },
  track_deleted: { icon: "🗑️", type: "Pista Excluída" },
  photo_added: { icon: "📷", type: "Foto Enviada" },
  photo_deleted: { icon: "🗑️", type: "Foto Excluída" },
  rating_saved: { icon: "⭐", type: "Avaliação Registrada" },
  rating_deleted: { icon: "🗑️", type: "Avaliação Excluída" },
  event_created: { icon: "🏆", type: "Evento Criado" },
  event_updated: { icon: "✏️", type: "Evento Atualizado" },
  event_deleted: { icon: "🗑️", type: "Evento Excluído" },
  interest_added: { icon: "📅", type: "Presença Confirmada" },
  interest_removed: { icon: "↩️", type: "Interesse Removido" },
  profile_updated: { icon: "👤", type: "Perfil Atualizado" },
};

/** Item de GET /users/history -> linha do modal "Meu histórico". */
export function toActivity(item) {
  const label = ACTIVITY_LABELS[item?.action] || { icon: "•", type: item?.action || "Atividade" };
  const seconds = Number(item?.created_at);
  return {
    id: item?.id,
    icon: label.icon,
    type: label.type,
    title: item?.title || "",
    details: item?.details || "",
    when: Number.isFinite(seconds) && seconds > 0 ? new Date(seconds * 1000).toLocaleString("pt-BR") : "",
  };
}

/** Escapa texto vindo do servidor antes de montar HTML (popups do Leaflet). */
export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
