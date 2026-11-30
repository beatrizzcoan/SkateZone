import { useState, useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { GoogleLogin } from "@react-oauth/google";
import "./App.css";

const DEFAULT_LAT = -27.5956;
const DEFAULT_LNG = -48.6191;

export default function App() {
  const mapRef = useRef(null);
  const markersLayerRef = useRef(null);

  const [lat, setLat] = useState(String(DEFAULT_LAT));
  const [lng, setLng] = useState(String(DEFAULT_LNG));
  const [tracks, setTracks] = useState([]);
  const [nearbyTracks, setNearbyTracks] = useState([]);
  const [events, setEvents] = useState([]);
  const [locationFilter, setLocationFilter] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [loading, setLoading] = useState(false);

  // Ator Atual: 'Visitante' (null) ou 'Usuário'/'Administrador'
  const [user, setUser] = useState(() => {
    const savedUser = localStorage.getItem("skatezone_user");
    return savedUser ? JSON.parse(savedUser) : null;
  });

  const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

  // Actor External Provider (UC01 / RF03)
  const handleGoogleSuccess = async (credentialResponse) => {
    try {
      const res = await fetch(`${API_BASE_URL}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential: credentialResponse.credential }),
      });

      const data = await res.json();
      if (res.ok) {
        setUser(data.user);
        localStorage.setItem("skatezone_user", JSON.stringify(data.user));
        localStorage.setItem("skatezone_token", data.token);
        setStatusMsg("");
      } else {
        setStatusMsg(`Erro na autenticação: ${data.message}`);
      }
    } catch (err) {
      setStatusMsg(`Falha na conexão com o login: ${err.message}`);
    }
  };

  const handleLogout = () => {
    setUser(null);
    localStorage.removeItem("skatezone_user");
    localStorage.removeItem("skatezone_token");
  };

  // Actor Support: Sistema de Notificação (UC08 / RF06)
  const handleTriggerNotification = async (eventId) => {
    try {
      const res = await fetch(`${API_BASE_URL}/notifications`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target: "interested_users", eventId }),
      });
      const data = await res.json();
      if (res.ok) {
        alert(`Sistema de Notificação: ${data.message}`);
      }
    } catch (err) {
      alert("Falha ao disparar sistema de notificação.");
    }
  };

  const renderTrackMarkers = (trackList) => {
    const layer = markersLayerRef.current;
    if (!layer) return;

    layer.clearLayers();
    trackList.forEach((track) => {
      const trackLat = track.lat ?? track.latitude;
      const trackLng = track.lng ?? track.longitude;
      if (trackLat == null || trackLng == null) return;

      const name = track.name || track.nome || "Pista SkateZone";
      const type = track.type || track.tipo || "Street";
      const address = track.address || track.endereco || "";

      L.marker([Number(trackLat), Number(trackLng)])
        .bindPopup(
          `<strong>${name}</strong><br/><span>Tipo: ${type}</span>${
            address ? `<br/><small>${address}</small>` : ""
          }`
        )
        .addTo(layer);
    });
  };

  const fetchAllData = async (targetLat, targetLng, locationQuery = "") => {
    setLoading(true);
    setStatusMsg("");

    try {
      const eventsUrl = locationQuery.trim()
        ? `${API_BASE_URL}/events?location=${encodeURIComponent(locationQuery.trim())}`
        : `${API_BASE_URL}/events`;

      const [tracksRes, nearbyRes, eventsRes] = await Promise.all([
        fetch(`${API_BASE_URL}/tracks`),
        fetch(`${API_BASE_URL}/tracks/nearby?lat=${targetLat}&lng=${targetLng}`),
        fetch(eventsUrl),
      ]);

      if (!tracksRes.ok) {
        throw new Error(`Falha ao buscar pistas (${tracksRes.status})`);
      }
      const tracksJson = await tracksRes.json();
      const allTracks = tracksJson.tracks || [];
      setTracks(allTracks);
      renderTrackMarkers(allTracks);

      if (nearbyRes.ok) {
        const nearbyJson = await nearbyRes.json();
        setNearbyTracks(nearbyJson.nearbyTracks || []);
      }

      if (eventsRes.ok) {
        const eventsJson = await eventsRes.json();
        setEvents(eventsJson.events || []);
      }
    } catch (err) {
      setStatusMsg(`Não foi possível carregar dados da API: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const map = L.map("skatezone-map").setView([DEFAULT_LAT, -48.5691], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const layer = L.layerGroup().addTo(map);
    map.on("click", (e) => {
      const clickedLat = e.latlng.lat.toFixed(6);
      const clickedLng = e.latlng.lng.toFixed(6);
      setLat(clickedLat);
      setLng(clickedLng);
    });

    mapRef.current = map;
    markersLayerRef.current = layer;

    fetchAllData(DEFAULT_LAT, DEFAULT_LNG);

    return () => {
      map.remove();
    };
  }, []);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const parsedLat = parseFloat(lat);
    const parsedLng = parseFloat(lng);
    if (Number.isNaN(parsedLat) || Number.isNaN(parsedLng)) {
      setStatusMsg("Informe latitude e longitude válidas.");
      return;
    }
    if (mapRef.current) {
      mapRef.current.setView([parsedLat, parsedLng], 13);
    }
    fetchAllData(parsedLat, parsedLng, locationFilter);
  };

  return (
    <div className="skatezone-app">
      <header className="skatezone-header">
        <div>
          <h1>SkateZone</h1>
          <p>Pistas, sessões e eventos de skate — Grande Florianópolis e além</p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <span className="badge">{tracks.length} pistas no mapa</span>

          {/* Renderização condicional baseada nos Atores */}
          {user ? (
            <div className="user-profile" style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              {user.picture && (
                <img
                  src={user.picture}
                  alt={user.name}
                  style={{ width: "32px", height: "32px", borderRadius: "50%" }}
                />
              )}
              <div style={{ display: "flex", flexDirection: "column" }}>
                <span style={{ fontWeight: "bold", fontSize: "14px" }}>{user.name}</span>
                <span className="muted" style={{ fontSize: "11px", textTransform: "capitalize" }}>
                  Ator: {user.role === "admin" ? "Administrador" : "Usuário"}
                </span>
              </div>

              {/* Ação exclusiva de Administrador */}
              {user.role === "admin" && (
                <span style={{ background: "#e74c3c", color: "#fff", padding: "2px 6px", borderRadius: "4px", fontSize: "10px" }}>
                  Painel Admin
                </span>
              )}

              <button
                type="button"
                onClick={handleLogout}
                style={{ padding: "4px 8px", fontSize: "12px", cursor: "pointer" }}
              >
                Sair
              </button>
            </div>
          ) : (
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span className="muted" style={{ fontSize: "12px" }}>Ator: Visitante</span>
              {/* Provedor de Autenticação Externo */}
              <GoogleLogin
                onSuccess={handleGoogleSuccess}
                onError={() => setStatusMsg("Falha na autenticação via Google")}
              />
            </div>
          )}
        </div>
      </header>

      <div id="skatezone-map" className="skatezone-map"></div>

      <main className="skatezone-content">
        <form className="filter-form" onSubmit={handleSearchSubmit}>
          <div className="field">
            <label htmlFor="lat-input">Latitude</label>
            <input
              id="lat-input"
              type="number"
              step="any"
              value={lat}
              onChange={(e) => setLat(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="lng-input">Longitude</label>
            <input
              id="lng-input"
              type="number"
              step="any"
              value={lng}
              onChange={(e) => setLng(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="location-input">Filtrar eventos por local</label>
            <input
              id="location-input"
              type="text"
              placeholder="Ex.: São José, Trindade"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
            />
          </div>

          <button type="submit" disabled={loading}>
            {loading ? "Buscando..." : "Atualizar busca"}
          </button>
        </form>

        {statusMsg && <p className="status-error">{statusMsg}</p>}

        <div className="grid-sections">
          <section className="card">
            <h2>Pistas próximas</h2>
            {nearbyTracks.length === 0 ? (
              <p className="muted">Nenhuma pista encontrada para a coordenada.</p>
            ) : (
              <ul className="item-list">
                {nearbyTracks.map((track) => (
                  <li key={track.id} className="item-row">
                    <div>
                      <strong>{track.name || track.nome}</strong>
                      <div className="muted">
                        {track.type || track.tipo || "Street"}
                        {track.address || track.endereco
                          ? ` • ${track.address || track.endereco}`
                          : ""}
                      </div>
                    </div>
                    {track.distanceKm != null && (
                      <span className="distance-pill">{track.distanceKm} km</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card">
            <h2>Agenda de eventos</h2>
            {events.length === 0 ? (
              <p className="muted">Nenhum evento encontrado.</p>
            ) : (
              <ul className="item-list">
                {events.map((ev) => (
                  <li key={ev.id} className="item-row">
                    <div>
                      <strong>{ev.name || ev.titulo}</strong>
                      <div className="muted">
                        {ev.date || ev.data} • {ev.location || ev.local}
                      </div>
                      {(ev.description || ev.descricao) && (
                        <p className="item-desc">{ev.description || ev.descricao}</p>
                      )}
                    </div>

                    {/* Botão para simular Sistema de Notificação */}
                    <button
                      type="button"
                      onClick={() => handleTriggerNotification(ev.id)}
                      style={{ fontSize: "11px", padding: "4px 6px" }}
                    >
                      Notificar Interessados
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}