// Roda com o test runner nativo do Node (sem instalar nada): `npm test`
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_LAT,
  DEFAULT_LNG,
  INITIAL_EVENTS,
  INITIAL_TRACKS,
  isValidEvent,
  isValidTrack,
} from "./validators.js";

const track = (overrides = {}) => ({ name: "Pista Central", lat: -27.59, lng: -48.61, ...overrides });
const event = (overrides = {}) => ({ name: "Campeonato", date: "2026-12-10", location: "Pista Central", ...overrides });

describe("isValidTrack", () => {
  test("aceita uma pista completa", () => {
    assert.equal(isValidTrack(track()), true);
  });

  test("rejeita valores vazios", () => {
    for (const value of [null, undefined]) assert.equal(isValidTrack(value), false);
    assert.equal(isValidTrack({}), false);
  });

  test("rejeita nome vazio, só espaços ou com menos de 3 caracteres", () => {
    for (const name of ["", "   ", "ab", " a "]) {
      assert.equal(isValidTrack(track({ name })), false, `nome: "${name}"`);
    }
  });

  test("aceita nome com exatamente 3 caracteres", () => {
    assert.equal(isValidTrack(track({ name: "ABC" })), true);
  });

  test("rejeita os nomes de teste conhecidos (SKATE e ffhj)", () => {
    assert.equal(isValidTrack(track({ name: "SKATE" })), false);
    assert.equal(isValidTrack(track({ name: "ffhj" })), false);
    assert.equal(isValidTrack(track({ name: "  SKATE  " })), false);
  });

  test("aceita os aliases em português: nome, latitude e longitude", () => {
    assert.equal(isValidTrack({ nome: "Pista BR", latitude: "-27.5", longitude: "-48.6" }), true);
  });

  test("aceita coordenadas numéricas em formato de texto", () => {
    assert.equal(isValidTrack(track({ lat: "-27.59", lng: "-48.61" })), true);
  });

  test("aceita coordenadas zero (0,0 é um ponto válido)", () => {
    assert.equal(isValidTrack(track({ lat: 0, lng: 0 })), true);
  });

  test("aceita as coordenadas nos limites", () => {
    assert.equal(isValidTrack(track({ lat: 90, lng: 180 })), true);
    assert.equal(isValidTrack(track({ lat: -90, lng: -180 })), true);
  });

  test("rejeita coordenadas fora dos limites", () => {
    assert.equal(isValidTrack(track({ lat: 90.1 })), false);
    assert.equal(isValidTrack(track({ lat: -91 })), false);
    assert.equal(isValidTrack(track({ lng: 180.1 })), false);
    assert.equal(isValidTrack(track({ lng: -181 })), false);
  });

  test("rejeita coordenadas ausentes ou não numéricas", () => {
    assert.equal(isValidTrack({ name: "Pista Central" }), false);
    assert.equal(isValidTrack(track({ lat: "abc" })), false);
    assert.equal(isValidTrack(track({ lng: null })), false);
    assert.equal(isValidTrack(track({ lat: NaN })), false);
  });
});

describe("isValidEvent", () => {
  test("aceita um evento completo", () => {
    assert.equal(isValidEvent(event()), true);
  });

  test("rejeita valores vazios", () => {
    assert.equal(isValidEvent(null), false);
    assert.equal(isValidEvent(undefined), false);
    assert.equal(isValidEvent({}), false);
  });

  test("aceita os aliases em português: titulo, data e local", () => {
    assert.equal(isValidEvent({ titulo: "Sessão Noturna", data: "2026-12-18", local: "Trindade" }), true);
  });

  test("exige nome, data e local preenchidos", () => {
    assert.equal(isValidEvent(event({ name: "" })), false);
    assert.equal(isValidEvent(event({ date: "" })), false);
    assert.equal(isValidEvent(event({ location: "   " })), false);
  });

  test("rejeita nome com menos de 3 caracteres", () => {
    assert.equal(isValidEvent(event({ name: "ab" })), false);
    assert.equal(isValidEvent(event({ name: "abc" })), true);
  });
});

describe("dados iniciais", () => {
  test("coordenadas padrão estão dentro dos limites", () => {
    assert.ok(DEFAULT_LAT >= -90 && DEFAULT_LAT <= 90);
    assert.ok(DEFAULT_LNG >= -180 && DEFAULT_LNG <= 180);
  });

  test("todas as pistas iniciais são válidas e têm ids únicos", () => {
    for (const t of INITIAL_TRACKS) assert.equal(isValidTrack(t), true, t.name);
    assert.equal(new Set(INITIAL_TRACKS.map((t) => t.id)).size, INITIAL_TRACKS.length);
  });

  test("todos os eventos iniciais são válidos, com ids únicos e sem interessados", () => {
    for (const e of INITIAL_EVENTS) {
      assert.equal(isValidEvent(e), true, e.name);
      assert.deepEqual(e.interested_users, []);
    }
    assert.equal(new Set(INITIAL_EVENTS.map((e) => e.id)).size, INITIAL_EVENTS.length);
  });

  test("id e track_id/event_id coincidem em cada item inicial", () => {
    for (const t of INITIAL_TRACKS) assert.equal(t.id, t.track_id);
    for (const e of INITIAL_EVENTS) assert.equal(e.id, e.event_id);
  });
});
