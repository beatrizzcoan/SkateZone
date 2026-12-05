// Cliente da API do SkateZone.
//
// - Em produção o front é servido pelo mesmo CloudFront da API, então a base é ""
//   (caminhos relativos). Em desenvolvimento, defina VITE_API_BASE_URL.
// - Rotas protegidas enviam "Authorization: Bearer <token>" (JWT emitido por POST /login).
// - O navegador guarda só a sessão (token e dados do usuário logado). Pistas, eventos,
//   fotos, avaliações e histórico vêm sempre da API.

const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL || "").replace(/\/$/, "");

const TOKEN_KEY = "skatezone_token";
const USER_KEY = "skatezone_user";

// Chaves usadas pela versão antiga, que guardava os dados no navegador.
const LEGACY_KEYS_PREFIXES = [
  "skatezone_custom_tracks",
  "skatezone_custom_events",
  "skatezone_user_activities",
  "skatezone_photos_",
  "skatezone_ratings_",
];

export class ApiError extends Error {
  constructor(status, message, data) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

const storage = () => (typeof localStorage !== "undefined" ? localStorage : null);

/** Lê o campo exp (segundos) do JWT sem validar a assinatura (quem valida é o backend). */
export function tokenExpiresAt(token) {
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const json = JSON.parse(atob(payload.padEnd(payload.length + ((4 - (payload.length % 4)) % 4), "=")));
    return typeof json.exp === "number" ? json.exp * 1000 : null;
  } catch {
    return null;
  }
}

export function isTokenExpired(token, now = Date.now()) {
  if (!token) return true;
  const exp = tokenExpiresAt(token);
  return exp === null || exp <= now + 30_000; // 30 s de margem
}

export const session = {
  getToken() {
    return storage()?.getItem(TOKEN_KEY) || "";
  },
  getUser() {
    try {
      const raw = storage()?.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },
  /** Usuário só é considerado logado com um token ainda válido. */
  restore() {
    const token = this.getToken();
    if (isTokenExpired(token)) {
      this.clear();
      return null;
    }
    return this.getUser();
  },
  save(token, user) {
    storage()?.setItem(TOKEN_KEY, token);
    storage()?.setItem(USER_KEY, JSON.stringify(user));
  },
  saveUser(user) {
    storage()?.setItem(USER_KEY, JSON.stringify(user));
  },
  clear() {
    storage()?.removeItem(TOKEN_KEY);
    storage()?.removeItem(USER_KEY);
  },
};

/** Remove os dados que a versão antiga do front deixava no navegador. */
export function clearLegacyLocalData() {
  const s = storage();
  if (!s) return;
  for (let i = s.length - 1; i >= 0; i -= 1) {
    const key = s.key(i);
    if (key && LEGACY_KEYS_PREFIXES.some((prefix) => key.startsWith(prefix))) s.removeItem(key);
  }
}

let unauthorizedHandler = null;
/** Chamado quando a API responde 401 (token ausente/expirado). */
export function onUnauthorized(handler) {
  unauthorizedHandler = handler;
}

/**
 * Faz a requisição e devolve o JSON. Lança ApiError com a mensagem da API em caso de erro.
 * auth=true exige sessão e envia o cabeçalho Authorization.
 * auth="optional" envia o cabeçalho só se houver sessão válida e não derruba a sessão em caso de erro
 * (usado em rotas públicas que mostram mais dados para quem está logado, como GET /events).
 */
export async function apiFetch(path, { method = "GET", body, auth = false, signal } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  if (auth === "optional") {
    const token = session.getToken();
    if (!isTokenExpired(token)) headers.Authorization = `Bearer ${token}`;
  } else if (auth) {
    const token = session.getToken();
    if (isTokenExpired(token)) {
      unauthorizedHandler?.();
      throw new ApiError(401, "Sua sessão expirou. Entre novamente com o Google.");
    }
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    throw new ApiError(0, "Não foi possível conectar ao servidor. Verifique sua conexão.");
  }

  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { message: text };
  }

  if (!response.ok) {
    if (response.status === 401 && auth === true) {
      unauthorizedHandler?.();
      throw new ApiError(401, "Sua sessão expirou. Entre novamente com o Google.", data);
    }
    // O HTTP API responde {"message":"Forbidden"} quando o authorizer recusa o token.
    if (response.status === 403 && auth === true && data?.message === "Forbidden") {
      unauthorizedHandler?.();
      throw new ApiError(401, "Sua sessão não é mais válida. Entre novamente com o Google.", data);
    }
    throw new ApiError(response.status, data?.message || `Erro ${response.status} ao falar com o servidor.`, data);
  }
  return data;
}

export const api = {
  get: (path, opts) => apiFetch(path, { ...opts, method: "GET" }),
  post: (path, body, opts) => apiFetch(path, { ...opts, method: "POST", body }),
  put: (path, body, opts) => apiFetch(path, { ...opts, method: "PUT", body }),
  del: (path, opts) => apiFetch(path, { ...opts, method: "DELETE" }),
};

export const enc = encodeURIComponent;
