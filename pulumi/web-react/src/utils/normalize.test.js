import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { escapeHtml, normalizeEvent, normalizeTrack, sortRatings, toActivity } from "./normalize.js";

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
