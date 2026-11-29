import { useState, useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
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

  // Em produção via CloudFront, rotas /tracks* e /events* apontam para a mesma origem ("").
  // Em teste local apontando direto para o SAM API, defina VITE_API_BASE_URL=http://127.0.0.1:3000
  const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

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
        <span className="badge">{tracks.length} pistas no mapa</span>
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