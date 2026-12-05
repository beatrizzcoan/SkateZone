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
    structures: Array.isArray(t.structures) ? t.structures.map(String) : [],
    ratings,
    ratingsCount: values.length,
    average: values.length ? Math.round((values.reduce((a, b) => a + b, 0) / values.length) * 10) / 10 : null,
  };
}

/** RF22: "★ 4,5 · 2 avaliações" ou "Sem avaliações". */
export function formatRating(track) {
  const count = Number(track?.ratingsCount) || 0;
  if (!count || track?.average == null) return "Sem avaliações";
  const avg = Number(track.average).toFixed(1).replace(".", ",");
  return `★ ${avg} · ${count} ${count === 1 ? "avaliação" : "avaliações"}`;
}

/** RF18: distância legível ("850 m", "3,4 km"). */
export function formatDistance(km) {
  const n = Number(km);
  if (km == null || !Number.isFinite(n) || n < 0) return "";
  if (n < 1) return `${Math.round(n * 1000)} m`;
  return `${n.toFixed(1).replace(".", ",")} km`;
}

/** Distância em km entre dois pontos {lat, lng} (fórmula de Haversine, a mesma da API). */
export function distanceKm(a, b) {
  const nums = [a?.lat, a?.lng, b?.lat, b?.lng].map(Number);
  if (nums.some((n) => !Number.isFinite(n)) || a?.lat == null || b?.lat == null) return null;
  const [lat1, lng1, lat2, lng2] = nums;
  const rad = (deg) => (deg * Math.PI) / 180;
  const h =
    Math.sin(rad(lat2 - lat1) / 2) ** 2 +
    Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/** Distância de cada item (com lat/lng) até a posição do usuário, por id. */
export function distancesFrom(position, items = []) {
  const result = {};
  for (const item of items) {
    const km = distanceKm(position, item);
    if (km != null) result[item.id] = Math.round(km * 100) / 100;
  }
  return result;
}

/** Ordena pistas pela distância conhecida; as sem distância ficam no fim, na ordem original. */
export function sortByDistance(tracks, distances = {}) {
  const has = (t) => Number.isFinite(distances[t.id]);
  return [...tracks].sort((a, b) => {
    if (has(a) && has(b)) return distances[a.id] - distances[b.id];
    if (has(a)) return -1;
    if (has(b)) return 1;
    return 0;
  });
}

const fold = (text) =>
  String(text ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();

/**
 * RF13: filtra eventos por local/cidade (texto, sem acento e sem diferenciar maiúsculas),
 * por tipo (RF11) e por período de datas (YYYY-MM-DD, limites inclusivos).
 */
export function filterEvents(events, { place = "", from = "", to = "", type = "" } = {}) {
  const wanted = fold(place);
  return events.filter((e) => {
    if (type && (e.type || "Outro") !== type) return false;
    if (wanted && !fold(`${e.location} ${e.name}`).includes(wanted)) return false;
    if ((from || to) && !e.date) return false;
    const day = String(e.date || "").slice(0, 10);
    if (from && day < from) return false;
    if (to && day > to) return false;
    return true;
  });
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
    type: e.type || "Outro",
    organizer: e.organizer || "",
    interested_users: interested,
    // RNF06: visitantes recebem só a contagem (lista vazia)
    interested_count: Number.isFinite(Number(e.interested_count)) ? Number(e.interested_count) : interested.length,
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
  login: { icon: "🔑", type: "Login" },
  account_created: { icon: "🎉", type: "Conta Criada" },
  track_moderated: { icon: "🛡️", type: "Pista Moderada" },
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

/**
 * Filtro de pistas: texto (nome ou endereço, sem acento), tipo, uma estrutura
 * e avaliação mínima (pistas sem avaliação ficam de fora quando há mínimo).
 */
export function filterTracks(tracks, { text = "", type = "", structure = "", minRating = 0 } = {}) {
  const wanted = fold(text);
  const min = Number(minRating) || 0;
  return tracks.filter((t) => {
    if (wanted && !fold(`${t.name} ${t.address}`).includes(wanted)) return false;
    if (type && t.type !== type) return false;
    if (structure && !(t.structures || []).includes(structure)) return false;
    if (min > 0 && !(t.average != null && t.average >= min)) return false;
    return true;
  });
}
