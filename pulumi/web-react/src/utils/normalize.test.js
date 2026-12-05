import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  distanceKm, distancesFrom, filterTracks, escapeHtml, filterEvents, formatDistance, formatRating, normalizeEvent, normalizeTrack,
  sortByDistance, sortRatings, toActivity,
} from "./normalize.js";

describe("normalizeTrack", () => {
  test("usa photos da API e aceita fotos no formato antigo (string)", () => {
    const t = normalizeTrack({
      id: "t1", name: "Bowl", lat: "-27.5", lng: -48.6, created_by: "u1",
      photos: ["https://a/x.png", { id: "p1", url: "/photos/tracks/t1/p1.jpg", user_id: "u2" }],
      ratings: [{ user_id: "u2", rating: 4 }, { user_id: "u3", rating: 5 }],
    });
    assert.equal(t.lat, -27.5);
    assert.deepEqual(t.images, [
      { id: null, url: "https://a/x.png", user_id: null },
      { id: "p1", url: "/photos/tracks/t1/p1.jpg", user_id: "u2" },
    ]);
    assert.equal(t.average, 4.5);
    assert.equal(t.ratingsCount, 2);
  });

  test("campos em português e ausentes", () => {
    const t = normalizeTrack({ id: "t2", nome: "Spot", latitude: "1", longitude: "2" });
    assert.equal(t.name, "Spot");
    assert.equal(t.type, "Street");
    assert.deepEqual(t.images, []);
    assert.equal(t.average, null);
  });
});

describe("normalizeEvent", () => {
  test("interessados viram objetos com id", () => {
    const e = normalizeEvent({ id: "e1", name: "Jam", interested_users: ["u1", { id: "u2", name: "Ana", picture: "p" }] });
    assert.deepEqual(e.interested_users, [
      { id: "u1", name: "", picture: "" },
      { id: "u2", name: "Ana", picture: "p" },
    ]);
    assert.equal(e.lat, null);
  });
});

test("sortRatings ordena da mais recente para a mais antiga", () => {
  const sorted = sortRatings([{ created_at: 1 }, { created_at: 3 }, { created_at: 2, updated_at: 5 }]);
  assert.deepEqual(sorted.map((r) => r.created_at), [2, 3, 1]);
});

test("toActivity traduz a ação do backend", () => {
  const a = toActivity({ id: "x", action: "track_created", title: "Bowl", details: "Street", created_at: 1 });
  assert.equal(a.type, "Pista Cadastrada");
  assert.equal(a.icon, "🛹");
  assert.ok(a.when);
  assert.equal(toActivity({ action: "desconhecida" }).type, "desconhecida");
});

test("escapeHtml neutraliza HTML vindo do servidor", () => {
  assert.equal(escapeHtml(`<img src=x onerror="alert('1')">&`), "&lt;img src=x onerror=&quot;alert(&#39;1&#39;)&quot;&gt;&amp;");
});

describe("RF22 - média de avaliação", () => {
  test("mostra média com vírgula e quantidade", () => {
    assert.equal(formatRating(normalizeTrack({ id: "t", ratings: [{ rating: 4 }, { rating: 5 }] })), "★ 4,5 · 2 avaliações");
    assert.equal(formatRating(normalizeTrack({ id: "t", ratings: [{ rating: 3 }] })), "★ 3,0 · 1 avaliação");
  });
  test("sem avaliações", () => {
    assert.equal(formatRating(normalizeTrack({ id: "t" })), "Sem avaliações");
    assert.equal(formatRating(null), "Sem avaliações");
  });
});

describe("RF18 - pistas próximas", () => {
  test("formata distância em metros e quilômetros", () => {
    assert.equal(formatDistance(0.85), "850 m");
    assert.equal(formatDistance(3.44), "3,4 km");
    assert.equal(formatDistance(null), "");
    assert.equal(formatDistance("abc"), "");
  });
  test("ordena pela distância e deixa as desconhecidas no fim", () => {
    const tracks = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }];
    const sorted = sortByDistance(tracks, { c: 0.5, a: 2, d: 1 });
    assert.deepEqual(sorted.map((t) => t.id), ["c", "d", "a", "b"]);
    assert.deepEqual(sortByDistance(tracks).map((t) => t.id), ["a", "b", "c", "d"]);
  });
});

describe("RF13 - filtro de eventos", () => {
  const events = [
    { id: "1", name: "Jam", location: "Pista Beira-Mar, São José", date: "2026-12-10", type: "Sessão / Jam" },
    { id: "2", name: "Best Trick", location: "Florianópolis", date: "2026-12-20", type: "Campeonato" },
    { id: "3", name: "Sem data", location: "São José", date: "" },
  ];
  test("por local, sem acento e sem diferenciar maiúsculas", () => {
    assert.deepEqual(filterEvents(events, { place: "sao jose" }).map((e) => e.id), ["1", "3"]);
    assert.deepEqual(filterEvents(events, { place: "FLORIANOPOLIS" }).map((e) => e.id), ["2"]);
  });
  test("por período com limites inclusivos", () => {
    assert.deepEqual(filterEvents(events, { from: "2026-12-10" }).map((e) => e.id), ["1", "2"]);
    assert.deepEqual(filterEvents(events, { from: "2026-12-11", to: "2026-12-20" }).map((e) => e.id), ["2"]);
    assert.deepEqual(filterEvents(events, { to: "2026-12-10" }).map((e) => e.id), ["1"]);
  });
  test("por tipo (evento sem tipo conta como Outro)", () => {
    assert.deepEqual(filterEvents(events, { type: "Campeonato" }).map((e) => e.id), ["2"]);
    assert.deepEqual(filterEvents(events, { type: "Outro" }).map((e) => e.id), ["3"]);
    assert.deepEqual(filterEvents(events, { type: "Campeonato", place: "sao jose" }).map((e) => e.id), []);
  });
  test("sem filtros devolve tudo", () => {
    assert.equal(filterEvents(events, {}).length, 3);
  });
});

describe("RF11 e RF19 - novos campos", () => {
  test("evento traz tipo e organizador, com padrões", () => {
    const e = normalizeEvent({ id: "e", name: "Copa", type: "Campeonato", organizer: "Loja X" });
    assert.equal(e.type, "Campeonato");
    assert.equal(e.organizer, "Loja X");
    const legado = normalizeEvent({ id: "e2", name: "Antigo" });
    assert.equal(legado.type, "Outro");
    assert.equal(legado.organizer, "");
  });
  test("pista traz a lista de estruturas", () => {
    assert.deepEqual(normalizeTrack({ id: "t", structures: ["Bowl", "Gap"] }).structures, ["Bowl", "Gap"]);
    assert.deepEqual(normalizeTrack({ id: "t" }).structures, []);
  });
  test("listas do front batem com as da API", async () => {
    const { EVENT_TYPES, TRACK_STRUCTURES } = await import("./options.js");
    const fs = await import("node:fs");
    const read = (p) => fs.readFileSync(new URL(p, import.meta.url), "utf8");
    const lambdaEvent = read("../../../../aws-sam/post_event/app.py");
    const lambdaTrack = read("../../../../aws-sam/post_track/app.py");
    for (const t of EVENT_TYPES) assert.ok(lambdaEvent.includes(`"${t}"`), `tipo ausente na Lambda: ${t}`);
    for (const t of TRACK_STRUCTURES) assert.ok(lambdaTrack.includes(`"${t}"`), `estrutura ausente na Lambda: ${t}`);
  });
});

describe("RNF06, RF07 e RF24", () => {
  test("visitante recebe só a contagem de interessados", () => {
    const e = normalizeEvent({ id: "e", name: "Jam", interested_users: [], interested_count: 3 });
    assert.deepEqual(e.interested_users, []);
    assert.equal(e.interested_count, 3);
    assert.equal(normalizeEvent({ id: "e", interested_users: ["a", "b"] }).interested_count, 2);
  });
  test("histórico traduz login, conta criada e moderação", () => {
    assert.equal(toActivity({ action: "login" }).type, "Login");
    assert.equal(toActivity({ action: "account_created" }).type, "Conta Criada");
    assert.equal(toActivity({ action: "track_moderated" }).type, "Pista Moderada");
  });
});

describe("eventos perto de mim e filtro de pistas", () => {
  test("distância de Haversine em km", () => {
    const beiraMar = { lat: -27.5956, lng: -48.6191 };
    const trindade = { lat: -27.5852, lng: -48.5173 };
    const km = distanceKm(beiraMar, trindade);
    assert.ok(km > 9.9 && km < 10.3, String(km));
    assert.equal(distanceKm(beiraMar, beiraMar), 0);
    assert.equal(distanceKm(beiraMar, { lat: null, lng: null }), null);
  });

  test("distancesFrom ignora itens sem coordenadas", () => {
    const d = distancesFrom({ lat: -27.5956, lng: -48.6191 }, [
      { id: "a", lat: -27.5956, lng: -48.6191 }, { id: "b", lat: null, lng: null },
    ]);
    assert.deepEqual(d, { a: 0 });
  });

  const tracks = [
    normalizeTrack({ id: "1", name: "Pista Beira-Mar", address: "São José", type: "Park", structures: ["Bowl"], ratings: [{ rating: 5 }] }),
    normalizeTrack({ id: "2", name: "Trindade", address: "Florianópolis", type: "Street", structures: ["Corrimão"], ratings: [{ rating: 3 }] }),
    normalizeTrack({ id: "3", name: "Pico da escadaria", address: "Centro, Florianópolis", type: "Spot" }),
  ];

  test("filtra por texto, tipo e estrutura", () => {
    assert.deepEqual(filterTracks(tracks, { text: "florianopolis" }).map((t) => t.id), ["2", "3"]);
    assert.deepEqual(filterTracks(tracks, { type: "Spot" }).map((t) => t.id), ["3"]);
    assert.deepEqual(filterTracks(tracks, { structure: "Bowl" }).map((t) => t.id), ["1"]);
  });

  test("avaliação mínima deixa de fora as pistas sem nota", () => {
    assert.deepEqual(filterTracks(tracks, { minRating: 4 }).map((t) => t.id), ["1"]);
    assert.deepEqual(filterTracks(tracks, { minRating: 3 }).map((t) => t.id), ["1", "2"]);
    assert.equal(filterTracks(tracks, {}).length, 3);
  });

  test("rótulos dos tipos de pista", async () => {
    const { trackTypeLabel } = await import("./options.js");
    assert.equal(trackTypeLabel("Street/Park"), "Street + Park");
    assert.equal(trackTypeLabel("Spot"), "Spot (pico de rua)");
    assert.equal(trackTypeLabel("Flow Park"), "Flow Park");
  });
});
