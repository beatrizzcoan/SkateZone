import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { ApiError, apiFetch, clearLegacyLocalData, isTokenExpired, onUnauthorized, session } from "./api.js";

const b64 = (obj) => Buffer.from(JSON.stringify(obj)).toString("base64url");
const jwt = (exp) => `${b64({ alg: "HS256" })}.${b64({ sub: "u1", exp })}.assinatura`;
const future = () => Math.floor(Date.now() / 1000) + 3600;

class MemoryStorage {
  constructor() { this.map = new Map(); }
  get length() { return this.map.size; }
  key(i) { return [...this.map.keys()][i] ?? null; }
  getItem(k) { return this.map.has(k) ? this.map.get(k) : null; }
  setItem(k, v) { this.map.set(k, String(v)); }
  removeItem(k) { this.map.delete(k); }
}

let calls;
const mockFetch = (status, body) => {
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
  };
};

beforeEach(() => {
  globalThis.localStorage = new MemoryStorage();
  calls = [];
  onUnauthorized(null);
});

describe("token", () => {
  test("expiração lida do JWT", () => {
    assert.equal(isTokenExpired(jwt(future())), false);
    assert.equal(isTokenExpired(jwt(Math.floor(Date.now() / 1000) - 10)), true);
    assert.equal(isTokenExpired("lixo"), true);
    assert.equal(isTokenExpired(""), true);
  });

  test("restore descarta sessão expirada", () => {
    session.save(jwt(1), { id: "u1" });
    assert.equal(session.restore(), null);
    assert.equal(session.getToken(), "");
    session.save(jwt(future()), { id: "u1" });
    assert.deepEqual(session.restore(), { id: "u1" });
  });
});

describe("apiFetch", () => {
  test("rota protegida envia Authorization Bearer e corpo JSON", async () => {
    const token = jwt(future());
    session.save(token, { id: "u1" });
    mockFetch(201, { ok: true });
    const data = await apiFetch("/tracks", { method: "POST", body: { name: "x" }, auth: true });
    assert.deepEqual(data, { ok: true });
    assert.equal(calls[0].url, "/tracks");
    assert.equal(calls[0].init.headers.Authorization, `Bearer ${token}`);
    assert.equal(calls[0].init.headers["Content-Type"], "application/json");
    assert.equal(calls[0].init.body, JSON.stringify({ name: "x" }));
  });

  test("rota pública não envia Authorization", async () => {
    session.save(jwt(future()), { id: "u1" });
    mockFetch(200, { tracks: [] });
    await apiFetch("/tracks");
    assert.equal(calls[0].init.headers.Authorization, undefined);
  });

  test("sem sessão válida nem chama a API e avisa o app", async () => {
    let avisado = false;
    onUnauthorized(() => { avisado = true; });
    mockFetch(200, {});
    await assert.rejects(apiFetch("/profile", { auth: true }), (err) => err instanceof ApiError && err.status === 401);
    assert.equal(calls.length, 0);
    assert.equal(avisado, true);
  });

  test("401 e 403 'Forbidden' do authorizer derrubam a sessão; 403 da Lambda não", async () => {
    session.save(jwt(future()), { id: "u1" });
    let avisos = 0;
    onUnauthorized(() => { avisos += 1; });
    mockFetch(401, { message: "Unauthorized" });
    await assert.rejects(apiFetch("/profile", { auth: true }), { status: 401 });
    mockFetch(403, { message: "Forbidden" });
    await assert.rejects(apiFetch("/profile", { auth: true }), { status: 401 });
    mockFetch(403, { message: "Você não tem permissão para editar esta pista." });
    await assert.rejects(apiFetch("/tracks/t1", { method: "PUT", body: {}, auth: true }), {
      status: 403, message: "Você não tem permissão para editar esta pista.",
    });
    assert.equal(avisos, 2);
  });

  test("falha de rede vira ApiError amigável", async () => {
    globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
    await assert.rejects(apiFetch("/tracks"), (err) => err instanceof ApiError && err.status === 0);
  });
});

test("clearLegacyLocalData remove só os dados antigos", () => {
  localStorage.setItem("skatezone_custom_tracks", "[]");
  localStorage.setItem("skatezone_photos_t1", "[]");
  localStorage.setItem("skatezone_ratings_t1", "[]");
  localStorage.setItem("skatezone_user_activities", "[]");
  localStorage.setItem("skatezone_token", "tok");
  localStorage.setItem("outra_coisa", "1");
  clearLegacyLocalData();
  assert.deepEqual([...localStorage.map.keys()].sort(), ["outra_coisa", "skatezone_token"]);
});

describe("auth opcional (RNF06)", () => {
  test("envia o token quando há sessão válida", async () => {
    const token = jwt(future());
    session.save(token, { id: "u1" });
    mockFetch(200, { events: [] });
    await apiFetch("/events", { auth: "optional" });
    assert.equal(calls[0].init.headers.Authorization, `Bearer ${token}`);
  });

  test("sem sessão chama a rota sem cabeçalho e sem derrubar nada", async () => {
    let avisado = false;
    onUnauthorized(() => { avisado = true; });
    mockFetch(200, { events: [] });
    await apiFetch("/events", { auth: "optional" });
    assert.equal(calls[0].init.headers.Authorization, undefined);
    assert.equal(avisado, false);
  });

  test("erro 401 numa rota opcional não encerra a sessão", async () => {
    session.save(jwt(future()), { id: "u1" });
    let avisado = false;
    onUnauthorized(() => { avisado = true; });
    mockFetch(401, { message: "Unauthorized" });
    await assert.rejects(apiFetch("/events", { auth: "optional" }), { status: 401 });
    assert.equal(avisado, false);
    assert.notEqual(session.getToken(), "");
  });
});
