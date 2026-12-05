import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./App.css";

import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";

import { DEFAULT_LAT, DEFAULT_LNG, isValidTrack, isValidEvent } from "./utils/validators";
import {
  distancesFrom, escapeHtml, filterEvents, filterTracks, formatRating, normalizeEvent, normalizeTrack, sortByDistance,
  sortRatings, toActivity,
} from "./utils/normalize";
import { prepareImage } from "./utils/image";
import { EVENT_TYPES, TRACK_STRUCTURES, TRACK_TYPES, trackTypeLabel } from "./utils/options";
import { confirmAction, notify } from "./utils/notify";
import { api, clearLegacyLocalData, enc, onUnauthorized, session } from "./api";

import Header from "./components/Header";
import TrackCard from "./components/TrackCard";
import EventCard from "./components/EventCard";
import Modals from "./components/Modals";
import Notifications from "./components/Notifications";

const makePin = (cls) =>
  L.divIcon({
    className: "sz-pin-wrap",
    html: `<span class="sz-pin ${cls}"></span>`,
    iconSize: [28, 28],
    iconAnchor: [14, 34],
    popupAnchor: [0, -32],
  });
const trackPin = makePin("");
const eventPin = makePin("sz-pin--event");

// Modais de cadastro que usam o ponto marcado no mapa
const CREATE_MODALS = new Set(["new_track", "new_event"]);

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconUrl: markerIcon,
  iconRetinaUrl: markerIcon2x,
  shadowUrl: markerShadow,
});

export default function App() {
  const mapRef = useRef(null);
  const markersLayerRef = useRef(null);
  const tempMarkerRef = useRef(null);
  const userMarkerRef = useRef(null);
  // Os botões dos popups do Leaflet chamam sempre a versão mais recente dos handlers
  const popupHandlersRef = useRef({});

  const [activeTab, setActiveTab] = useState("tracks");
  const [lat, setLat] = useState(String(DEFAULT_LAT));
  const [lng, setLng] = useState(String(DEFAULT_LNG));

  const [tracks, setTracks] = useState([]);
  const [events, setEvents] = useState([]);

  // RF18: "perto de mim". Pistas: distâncias vindas de GET /tracks/nearby.
  // Eventos: distância calculada no navegador a partir da posição do usuário.
  const [nearby, setNearby] = useState({ distances: null });
  const [eventsNearby, setEventsNearby] = useState(false);
  const [userPos, setUserPos] = useState(null);
  const [locating, setLocating] = useState(""); // "tracks" | "events" | ""
  // RF13: filtros da agenda; filtros das pistas
  const [eventFilters, setEventFilters] = useState({ place: "", from: "", to: "", type: "" });
  const EMPTY_TRACK_FILTERS = { text: "", type: "", structure: "", minRating: "" };
  const [trackFilters, setTrackFilters] = useState(EMPTY_TRACK_FILTERS);
  const hasTrackFilters = Object.values(trackFilters).some(Boolean);

  const visibleTracks = useMemo(() => {
    const filtered = filterTracks(tracks, trackFilters);
    return nearby.distances ? sortByDistance(filtered, nearby.distances) : filtered;
  }, [tracks, trackFilters, nearby.distances]);
  const eventDistances = useMemo(
    () => (eventsNearby && userPos ? distancesFrom(userPos, events) : null),
    [eventsNearby, userPos, events]
  );
  const visibleEvents = useMemo(() => {
    const filtered = filterEvents(events, eventFilters);
    return eventDistances ? sortByDistance(filtered, eventDistances) : filtered;
  }, [events, eventFilters, eventDistances]);
  const hasEventFilters = Boolean(eventFilters.place || eventFilters.from || eventFilters.to || eventFilters.type);

  const [statusMsg, setStatusMsg] = useState("");
  const [saving, setSaving] = useState(false);
  const [geocodingLoading, setGeocodingLoading] = useState(false);

  const [activeModal, setActiveModal] = useState(null);
  // Os eventos do Leaflet leem o modal aberto por ref (o handler do mapa é criado uma vez só)
  const activeModalRef = useRef(null);
  activeModalRef.current = activeModal;
  const [selectedTrack, setSelectedTrack] = useState(null);
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [userHistory, setUserHistory] = useState({ activities: [], loading: false });

  const [trackRatings, setTrackRatings] = useState([]);
  const [ratingsLoading, setRatingsLoading] = useState(false);

  // Formulários
  const [editCity, setEditCity] = useState("");
  const [editStance, setEditStance] = useState("goofy");
  const [editName, setEditName] = useState("");
  // undefined = foto mantida; "" = remover; data URI = foto nova
  const [editPicture, setEditPicture] = useState(undefined);
  const [trackFormName, setTrackFormName] = useState("");
  const [trackFormType, setTrackFormType] = useState("Street");
  const [trackFormAddress, setTrackFormAddress] = useState("");
  const [trackFormImage, setTrackFormImage] = useState("");
  const [trackFormStructures, setTrackFormStructures] = useState([]);
  const [detailImageUpload, setDetailImageUpload] = useState("");
  const [ratingScore, setRatingScore] = useState(5);
  const [ratingComment, setRatingComment] = useState("");
  const [ratingImage, setRatingImage] = useState("");

  const [eventFormName, setEventFormName] = useState("");
  const [eventFormDate, setEventFormDate] = useState("");
  const [eventFormLocation, setEventFormLocation] = useState("");
  const [eventFormDesc, setEventFormDesc] = useState("");
  const [eventFormType, setEventFormType] = useState("Campeonato");
  const [eventFormOrganizer, setEventFormOrganizer] = useState("");

  // Só a sessão (token + usuário logado) fica no navegador
  const [user, setUser] = useState(() => session.restore());

  const getUserId = () => user?.id || user?.user_id || user?.sub || "";
  const isAdmin = user?.role === "admin";

  // ---------------------------------------------------------------- sessão
  const handleLogout = useCallback(() => {
    session.clear();
    setUser(null);
    setActiveModal(null);
  }, []);

  useEffect(() => {
    clearLegacyLocalData();
    onUnauthorized(() => {
      session.clear();
      setUser(null);
      setStatusMsg("Sua sessão expirou. Entre novamente com o Google.");
    });
    return () => onUnauthorized(null);
  }, []);

  const handleGoogleSuccess = async (credentialResponse) => {
    try {
      const data = await api.post("/login", { credential: credentialResponse.credential });
      if (!data?.token || !data?.user) throw new Error("Resposta de login inválida.");
      session.save(data.token, data.user);
      setUser(data.user);
      setStatusMsg("");
    } catch (err) {
      setStatusMsg(`Falha na autenticação: ${err.message}`);
    }
  };

  /** Executa uma ação de escrita mostrando o erro da API ao usuário. */
  const runAction = async (fn) => {
    if (saving) return false;
    setSaving(true);
    try {
      await fn();
      return true;
    } catch (err) {
      notify.error(err.message || "Não foi possível concluir a operação.");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const requireLogin = (message) => {
    if (user) return true;
    notify.info(message, { title: "Faça login" });
    return false;
  };

  // ---------------------------------------------------------------- permissões
  const canModifyItem = (item) => {
    if (!user || !item) return false;
    if (isAdmin) return true;
    const ownerId = item.created_by || item.user_id;
    return Boolean(getUserId() && ownerId && getUserId() === ownerId);
  };

  const canDeleteImage = (imgObj, track) => {
    if (!user || !imgObj?.id) return false; // fotos antigas (sem id) não podem ser removidas pela API
    return isAdmin || canModifyItem(track) || imgObj.user_id === getUserId();
  };

  // ---------------------------------------------------------------- carga de dados
  const loadTracks = useCallback(async () => {
    const data = await api.get("/tracks");
    const list = (data?.tracks || []).map(normalizeTrack).filter(isValidTrack);
    setTracks(list);
    return list;
  }, []);

  const loadEvents = useCallback(async () => {
    // Com sessão, a API devolve também quem tem interesse (RNF06)
    const data = await api.get("/events", { auth: "optional" });
    const list = (data?.events || []).map(normalizeEvent).filter(isValidEvent);
    setEvents(list);
    return list;
  }, []);

  const loadTrackDetails = async (trackId) => {
    const data = await api.get(`/tracks/${enc(trackId)}`);
    const track = normalizeTrack(data);
    setSelectedTrack(track);
    setTrackRatings(sortRatings(track.ratings));
    setTracks((prev) => prev.map((t) => (t.id === track.id ? track : t)));
    return track;
  };

  useEffect(() => {
    loadTracks().catch((err) => setStatusMsg(`Não foi possível carregar as pistas: ${err.message}`));
  }, [loadTracks]);

  // Recarrega a agenda ao entrar ou sair: logado, ela traz quem tem interesse em cada evento
  const userKey = user?.id || user?.user_id || "";
  useEffect(() => {
    loadEvents().catch((err) => setStatusMsg(`Não foi possível carregar os eventos: ${err.message}`));
  }, [loadEvents, userKey]);

  // ---------------------------------------------------------------- imagens
  const pickImage = (setter) => async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      setter(await prepareImage(file));
    } catch (err) {
      notify.error(err.message);
    }
  };
  const handleImageUpload = pickImage(setTrackFormImage);
  const handleDetailImageUpload = pickImage(setDetailImageUpload);
  const handleRatingImageUpload = pickImage(setRatingImage);

  const uploadPhoto = async (trackId, image) => {
    const data = await api.post(`/tracks/${enc(trackId)}/photos`, { image }, { auth: true });
    return data.photo;
  };

  const handleAddTrackImage = async () => {
    if (!detailImageUpload || !selectedTrack) return;
    const ok = await runAction(async () => {
      await uploadPhoto(selectedTrack.id, detailImageUpload);
      await loadTrackDetails(selectedTrack.id);
    });
    if (ok) {
      setDetailImageUpload("");
      notify.success("Foto enviada com sucesso!");
    }
  };

  const handleDeleteTrackImage = async (imgObj) => {
    if (!selectedTrack || !imgObj?.id) return;
    const confirmed = await confirmAction({
      title: "Remover foto?",
      message: "A foto sai da galeria da pista e não pode ser recuperada.",
      confirmText: "Remover",
    });
    if (!confirmed) return;
    const ok = await runAction(async () => {
      await api.del(`/tracks/${enc(selectedTrack.id)}/photos/${enc(imgObj.id)}`, { auth: true });
      await loadTrackDetails(selectedTrack.id);
    });
    if (ok) notify.success("Foto removida!");
  };

  // ---------------------------------------------------------------- detalhes e avaliações
  const handleSelectTrackDetails = async (track) => {
    const normalized = normalizeTrack(track);
    setSelectedTrack(normalized);
    setTrackRatings(sortRatings(normalized.ratings));
    setDetailImageUpload("");
    setActiveModal("track_details");
    setRatingsLoading(true);
    try {
      await loadTrackDetails(normalized.id);
    } catch (err) {
      setStatusMsg(`Não foi possível carregar os detalhes da pista: ${err.message}`);
    } finally {
      setRatingsLoading(false);
    }
  };

  const handleRateTrack = async () => {
    if (!selectedTrack || !requireLogin("Faça login para avaliar esta pista.")) return;
    const trackId = selectedTrack.id;
    const ok = await runAction(async () => {
      let imageUrl;
      if (ratingImage) {
        // A foto da avaliação também entra na galeria da pista
        imageUrl = (await uploadPhoto(trackId, ratingImage)).url;
      }
      await api.post(
        `/tracks/${enc(trackId)}/ratings`,
        { rating: Number(ratingScore), comment: ratingComment.trim(), ...(imageUrl ? { image_url: imageUrl } : {}) },
        { auth: true }
      );
      await loadTrackDetails(trackId);
    });
    if (ok) {
      setRatingComment("");
      setRatingImage("");
      notify.success("Avaliação registrada com sucesso!");
    }
  };

  const handleDeleteRating = async (ratingItem) => {
    if (!selectedTrack) return;
    const confirmed = await confirmAction({
      title: "Excluir avaliação?",
      message: "A nota e o comentário saem da pista e a média é recalculada.",
      confirmText: "Excluir",
    });
    if (!confirmed) return;
    const isOther = ratingItem.user_id && ratingItem.user_id !== getUserId();
    const query = isOther && isAdmin ? `?user_id=${enc(ratingItem.user_id)}` : "";
    const ok = await runAction(async () => {
      await api.del(`/tracks/${enc(selectedTrack.id)}/ratings${query}`, { auth: true });
      await loadTrackDetails(selectedTrack.id);
    });
    if (ok) notify.success("Avaliação removida!");
  };

  // ---------------------------------------------------------------- mapa
  const handleGeocodeAddress = async () => {
    if (!trackFormAddress.trim()) return;
    setGeocodingLoading(true);
    try {
      const query = encodeURIComponent(trackFormAddress.trim() + ", Santa Catarina, Brasil");
      const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${query}&limit=1`);
      const data = await res.json();

      if (data && data.length > 0) {
        const foundLat = parseFloat(data[0].lat).toFixed(6);
        const foundLng = parseFloat(data[0].lon).toFixed(6);
        setLat(foundLat);
        setLng(foundLng);

        if (mapRef.current) {
          const newLat = parseFloat(foundLat);
          const newLng = parseFloat(foundLng);
          mapRef.current.setView([newLat, newLng], 14);
          clearTempMarker();
          const tempMarker = L.marker([newLat, newLng], { icon: trackPin, opacity: 0.9 }).addTo(mapRef.current);
          tempMarker
            .bindPopup(`Local encontrado: <strong>${escapeHtml(data[0].display_name.split(",")[0])}</strong>`)
            .openPopup();
          tempMarkerRef.current = tempMarker;
        }
      }
    } catch (err) {
      console.error("Erro no geocoding:", err);
    } finally {
      setGeocodingLoading(false);
    }
  };

  const clearTempMarker = () => {
    const marker = tempMarkerRef.current;
    tempMarkerRef.current = null; // antes de remover: o popupclose do marcador não deve reagir
    if (marker && mapRef.current) mapRef.current.removeLayer(marker);
  };

  // Ponto escolhido e não usado: some do mapa e as coordenadas voltam ao padrão
  const discardTempMarker = () => {
    if (!tempMarkerRef.current) return;
    clearTempMarker();
    setLat(String(DEFAULT_LAT));
    setLng(String(DEFAULT_LNG));
  };

  // Fechou "Nova pista" / "Novo evento" sem cadastrar: descarta o ponto marcado
  const previousModalRef = useRef(null);
  useEffect(() => {
    const previous = previousModalRef.current;
    previousModalRef.current = activeModal;
    if (CREATE_MODALS.has(previous) && !CREATE_MODALS.has(activeModal)) discardTempMarker();
  }, [activeModal]);

  const buildPopup = ({ kind, kindClass, title, line, small, buttonText, onClick }) => {
    const container = document.createElement("div");
    container.style.minWidth = "180px";
    container.innerHTML = `
      <div class="pop">
        <span class="pop-kind ${kindClass}">${kind}</span>
        <strong class="pop-title">${escapeHtml(title)}</strong>
        <span class="pop-line">${escapeHtml(line)}</span>
        ${small ? `<small class="pop-small">${escapeHtml(small)}</small>` : ""}
      </div>
    `;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = buttonText;
    btn.className = "pop-btn";
    btn.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      onClick();
    };
    container.appendChild(btn);
    return container;
  };

  popupHandlersRef.current = {
    selectTrack: handleSelectTrackDetails,
    interest: (id) => handleEventInterest(id),
  };

  useEffect(() => {
    const map = L.map("skatezone-map").setView([DEFAULT_LAT, DEFAULT_LNG], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const layer = L.layerGroup().addTo(map);

    map.on("click", (e) => {
      // Troca o ponto anterior (zera a ref antes, para o popupclose dele não reagir)
      const previous = tempMarkerRef.current;
      tempMarkerRef.current = null;
      if (previous) map.removeLayer(previous);

      setLat(e.latlng.lat.toFixed(6));
      setLng(e.latlng.lng.toFixed(6));
      const tempMarker = L.marker([e.latlng.lat, e.latlng.lng], { icon: trackPin, opacity: 0.85 }).addTo(map);
      tempMarker
        .bindPopup("Ponto selecionado. Clique em Nova pista ou Novo evento para cadastrar aqui. Feche este aviso para descartar o ponto.")
        .openPopup();
      tempMarkerRef.current = tempMarker;

      // Fechou o aviso sem abrir o cadastro: o ponto some
      tempMarker.on("popupclose", () => {
        if (tempMarkerRef.current !== tempMarker || CREATE_MODALS.has(activeModalRef.current)) return;
        tempMarkerRef.current = null;
        map.removeLayer(tempMarker);
        setLat(String(DEFAULT_LAT));
        setLng(String(DEFAULT_LNG));
      });
    });

    mapRef.current = map;
    markersLayerRef.current = layer;

    return () => {
      map.remove();
    };
  }, []);

  // Redesenha os marcadores sempre que a aba ou os dados mudam
  useEffect(() => {
    const layer = markersLayerRef.current;
    if (!layer) return;
    layer.clearLayers();

    if (activeTab === "tracks") {
      visibleTracks.forEach((track) => {
        const marker = L.marker([track.lat, track.lng], { icon: trackPin }).addTo(layer);
        marker.bindPopup(
          buildPopup({
            kind: "Pista",
            kindClass: "",
            title: track.name || "Pista SkateZone",
            line: `${trackTypeLabel(track.type)} · ${formatRating(track)}`,
            small: track.address,
            buttonText: "Ver Detalhes e Avaliar",
            onClick: () => popupHandlersRef.current.selectTrack(track),
          })
        );
      });
    } else {
      visibleEvents.forEach((ev) => {
        const marker = L.marker([ev.lat ?? DEFAULT_LAT, ev.lng ?? DEFAULT_LNG], { icon: eventPin }).addTo(layer);
        marker.bindPopup(
          buildPopup({
            kind: "Evento",
            kindClass: "pop-kind--event",
            title: ev.name || "Evento SkateZone",
            line: ev.date || "Em breve",
            small: ev.location,
            buttonText: "Tenho Interesse",
            onClick: () => popupHandlersRef.current.interest(ev.id),
          })
        );
      });
    }
  }, [activeTab, visibleTracks, visibleEvents]);

  // ---------------------------------------------------------------- perto de mim (RF18)
  /** Pede a posição ao navegador (reaproveita a última por 1 minuto). */
  const locateUser = () =>
    new Promise((resolve, reject) => {
      if (userPos && Date.now() - userPos.at < 60000) {
        resolve(userPos);
        return;
      }
      if (!navigator.geolocation) {
        reject(new Error("Seu navegador não informa a localização."));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          const pos = { lat: coords.latitude, lng: coords.longitude, at: Date.now() };
          setUserPos(pos);
          resolve(pos);
        },
        (err) =>
          reject(
            new Error(
              err.code === err.PERMISSION_DENIED
                ? "Permita o acesso à localização no navegador para ver o que está perto de você."
                : "Não foi possível obter a sua localização. Tente de novo."
            )
          ),
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
      );
    });

  const showUserOnMap = (pos) => {
    const map = mapRef.current;
    if (!map) return;
    if (userMarkerRef.current) map.removeLayer(userMarkerRef.current);
    userMarkerRef.current = L.circleMarker([pos.lat, pos.lng], {
      radius: 9, color: "#fbfaf7", weight: 3, fillColor: "#ad1927", fillOpacity: 1,
    })
      .addTo(map)
      .bindPopup("Você está aqui");
    map.setView([pos.lat, pos.lng], 13);
  };

  const removeUserMarker = () => {
    if (userMarkerRef.current && mapRef.current) mapRef.current.removeLayer(userMarkerRef.current);
    userMarkerRef.current = null;
  };

  const handleFindNearby = async () => {
    setLocating("tracks");
    try {
      const pos = await locateUser();
      const data = await api.get(`/tracks/nearby?lat=${pos.lat}&lng=${pos.lng}`);
      const distances = {};
      (data?.nearbyTracks || []).forEach((t) => {
        if (t?.id != null && Number.isFinite(Number(t.distanceKm))) distances[t.id] = Number(t.distanceKm);
      });
      setNearby({ distances });
      showUserOnMap(pos);
    } catch (err) {
      notify.warning(err.message, { title: "Localização" });
    } finally {
      setLocating("");
    }
  };

  const clearNearby = () => {
    setNearby({ distances: null });
    if (!eventsNearby) removeUserMarker();
  };

  const handleFindEventsNearby = async () => {
    setLocating("events");
    try {
      const pos = await locateUser();
      setEventsNearby(true);
      showUserOnMap(pos);
    } catch (err) {
      notify.warning(err.message, { title: "Localização" });
    } finally {
      setLocating("");
    }
  };

  const clearEventsNearby = () => {
    setEventsNearby(false);
    if (!nearby.distances) removeUserMarker();
  };

  // ---------------------------------------------------------------- perfil e histórico
  const handleOpenProfile = () => {
    setEditName(user?.name || "");
    setEditPicture(undefined);
    setEditCity(user?.city || "");
    setEditStance(user?.stance || "goofy");
    setActiveModal("profile");
  };

  const handleProfilePicture = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      setEditPicture(await prepareImage(file, { maxSize: 400, quality: 0.85 }));
    } catch (err) {
      notify.error(err.message);
    }
  };

  const handleSaveProfile = async () => {
    if (!user) return;
    if (!editName.trim()) {
      notify.warning("O nome não pode ficar em branco.", { title: "Campo obrigatório" });
      return;
    }
    const ok = await runAction(async () => {
      const data = await api.post(
        "/profile",
        {
          name: editName.trim(),
          city: editCity.trim(),
          stance: editStance,
          ...(editPicture !== undefined ? { picture: editPicture } : {}),
        },
        { auth: true }
      );
      const updatedUser = { ...user, ...(data.user || {}) };
      // A API devolve um token novo com o nome atualizado (usado nas avaliações e eventos)
      if (data.token) session.save(data.token, updatedUser);
      else session.saveUser(updatedUser);
      setUser(updatedUser);
    });
    if (ok) {
      notify.success("Perfil atualizado!");
      setActiveModal(null);
    }
  };

  const handleFetchHistory = async () => {
    if (!requireLogin("Faça login para visualizar seu histórico.")) return;
    setActiveModal("history");
    setUserHistory({ activities: [], loading: true });
    try {
      const data = await api.get("/users/history", { auth: true });
      setUserHistory({ activities: (data?.history || []).map(toActivity), loading: false });
    } catch (err) {
      setUserHistory({ activities: [], loading: false, error: err.message });
    }
  };

  // ---------------------------------------------------------------- eventos
  const handleEventInterest = async (eventId) => {
    if (!requireLogin("Faça login com a sua conta do Google para demonstrar interesse no evento.")) return;
    await runAction(async () => {
      await api.post(`/events/${enc(eventId)}/interest`, {}, { auth: true });
      await loadEvents();
    });
  };

  const validateEventForm = () => {
    if (!eventFormName.trim() || eventFormName.trim().length < 3) {
      notify.warning("Digite um nome/título para o evento (mínimo 3 caracteres).", { title: "Campo obrigatório" });
      return false;
    }
    if (!eventFormDate) {
      notify.warning("Escolha uma data para o evento.", { title: "Campo obrigatório" });
      return false;
    }
    if (!eventFormLocation.trim()) {
      notify.warning("Informe o local ou pista do evento.", { title: "Campo obrigatório" });
      return false;
    }
    if (!eventFormDesc.trim()) {
      notify.warning("Digite uma breve descrição do evento.", { title: "Campo obrigatório" });
      return false;
    }
    return true;
  };

  const resetEventForm = () => {
    setEventFormName("");
    setEventFormDate("");
    setEventFormLocation("");
    setEventFormDesc("");
    setEventFormType("Campeonato");
    setEventFormOrganizer(user?.name || "");
  };

  const handleCreateEvent = async () => {
    if (!validateEventForm() || !requireLogin("Faça login para cadastrar um evento.")) return;
    const ok = await runAction(async () => {
      await api.post(
        "/events",
        {
          name: eventFormName.trim(),
          date: eventFormDate,
          location: eventFormLocation.trim(),
          description: eventFormDesc.trim(),
          type: eventFormType,
          organizer: eventFormOrganizer.trim(),
          lat: parseFloat(lat),
          lng: parseFloat(lng),
        },
        { auth: true }
      );
      await loadEvents();
    });
    if (ok) {
      clearTempMarker();
      resetEventForm();
      setActiveModal(null);
      notify.success("Novo evento cadastrado com sucesso!");
    }
  };

  const handleOpenEditEvent = (ev) => {
    if (!canModifyItem(ev)) {
      notify.error("Você só pode editar eventos criados por você.", { title: "Sem permissão" });
      return;
    }
    setSelectedEvent(ev);
    setEventFormName(ev.name || "");
    setEventFormDate(ev.date || "");
    setEventFormLocation(ev.location || "");
    setEventFormDesc(ev.description || "");
    setEventFormType(ev.type || "Outro");
    setEventFormOrganizer(ev.organizer || "");
    setActiveModal("edit_event");
  };

  const handleUpdateEvent = async () => {
    if (!validateEventForm()) return;
    if (!selectedEvent || !canModifyItem(selectedEvent)) {
      notify.error("Você não pode editar este evento.", { title: "Sem permissão" });
      return;
    }
    const ok = await runAction(async () => {
      await api.put(
        `/events/${enc(selectedEvent.id)}`,
        {
          name: eventFormName.trim(),
          date: eventFormDate,
          location: eventFormLocation.trim(),
          description: eventFormDesc.trim(),
          type: eventFormType,
          organizer: eventFormOrganizer.trim(),
          track_id: selectedEvent.track_id || "",
          ...(selectedEvent.lat != null ? { lat: selectedEvent.lat, lng: selectedEvent.lng } : {}),
        },
        { auth: true }
      );
      await loadEvents();
    });
    if (ok) {
      setActiveModal(null);
      setSelectedEvent(null);
      notify.success("Evento atualizado com sucesso!");
    }
  };

  const handleDeleteEvent = async (ev) => {
    if (!canModifyItem(ev)) {
      notify.error("Você só pode excluir eventos que você criou.", { title: "Sem permissão" });
      return;
    }
    const eventName = ev.name || "Evento";
    const confirmed = await confirmAction({
      title: "Excluir evento?",
      message: `"${eventName}" sai da agenda e os interessados deixam de receber lembretes.`,
      confirmText: "Excluir evento",
    });
    if (!confirmed) return;
    const ok = await runAction(async () => {
      await api.del(`/events/${enc(ev.id)}`, { auth: true });
      await loadEvents();
    });
    if (ok) notify.success(`Evento "${eventName}" excluído!`);
  };

  // ---------------------------------------------------------------- pistas
  const handleCreateTrack = async () => {
    if (!trackFormName.trim() || trackFormName.trim().length < 3) {
      notify.warning("Digite um nome para a pista com pelo menos 3 caracteres.", { title: "Campo obrigatório" });
      return;
    }
    if (!trackFormAddress.trim()) {
      notify.warning("Informe um endereço ou referência válida.", { title: "Campo obrigatório" });
      return;
    }
    if (!requireLogin("Você precisa estar conectado para cadastrar uma pista.")) return;

    let photoFailed = false;
    const ok = await runAction(async () => {
      const data = await api.post(
        "/tracks",
        {
          name: trackFormName.trim(),
          type: trackFormType,
          address: trackFormAddress.trim(),
          structures: trackFormStructures,
          lat: parseFloat(lat),
          lng: parseFloat(lng),
        },
        { auth: true }
      );
      if (trackFormImage && data?.track?.id) {
        try {
          await uploadPhoto(data.track.id, trackFormImage);
        } catch (err) {
          photoFailed = err.message;
        }
      }
      await loadTracks();
    });

    if (ok) {
      clearTempMarker();
      setTrackFormName("");
      setTrackFormAddress("");
      setTrackFormImage("");
      setActiveModal(null);
      if (photoFailed) notify.warning(`Pista cadastrada, mas a foto não foi enviada: ${photoFailed}`);
      else notify.success("Nova pista cadastrada!");
    }
  };

  const handleOpenEditTrack = (track) => {
    if (!canModifyItem(track)) {
      notify.error("Você só pode editar pistas cadastradas por você.", { title: "Sem permissão" });
      return;
    }
    setSelectedTrack(track);
    setTrackFormName(track.name || "");
    setTrackFormType(track.type || "Street");
    setTrackFormAddress(track.address || "");
    setTrackFormStructures(track.structures || []);
    setActiveModal("edit_track");
  };

  const handleUpdateTrack = async () => {
    if (!trackFormName.trim() || trackFormName.trim().length < 3) {
      notify.warning("O nome da pista não pode ficar em branco.", { title: "Campo obrigatório" });
      return;
    }
    if (!selectedTrack || !canModifyItem(selectedTrack)) {
      notify.error("Você não pode editar esta pista.", { title: "Sem permissão" });
      return;
    }
    const ok = await runAction(async () => {
      await api.put(
        `/tracks/${enc(selectedTrack.id)}`,
        { name: trackFormName.trim(), type: trackFormType, address: trackFormAddress.trim(), structures: trackFormStructures },
        { auth: true }
      );
      await loadTracks();
    });
    if (ok) {
      setActiveModal(null);
      setSelectedTrack(null);
      notify.success("Pista atualizada com sucesso!");
    }
  };

  const handleDeleteTrack = async (track) => {
    if (!canModifyItem(track)) {
      notify.error("Você só pode excluir pistas cadastradas por você.", { title: "Sem permissão" });
      return;
    }
    const trackName = track.name || "Pista";
    const confirmed = await confirmAction({
      title: "Excluir pista?",
      message: `"${trackName}" sai do mapa junto com as fotos e avaliações.`,
      confirmText: "Excluir pista",
    });
    if (!confirmed) return;
    const ok = await runAction(async () => {
      await api.del(`/tracks/${enc(track.id)}`, { auth: true });
      await loadTracks();
    });
    if (ok) {
      if (activeModal === "track_details") {
        setActiveModal(null);
        setSelectedTrack(null);
      }
      notify.success(`Pista "${trackName}" excluída com sucesso!`);
    }
  };

  const handleOpenCreateModal = () => {
    if (!user) {
      notify.info(
        activeTab === "tracks"
          ? "Entre com a sua conta do Google, no canto superior direito, para cadastrar uma pista."
          : "Entre com a sua conta do Google, no canto superior direito, para criar um evento.",
        { title: "Faça login" }
      );
      return;
    }
    if (activeTab === "tracks") {
      setTrackFormName("");
      setTrackFormAddress("");
      setTrackFormImage("");
      setTrackFormStructures([]);
      setActiveModal("new_track");
    } else {
      resetEventForm();
      setActiveModal("new_event");
    }
  };

  return (
    <div className="skatezone-app">
      <Notifications />
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        tracksCount={tracks.length}
        eventsCount={events.length}
        user={user}
        onOpenCreateModal={handleOpenCreateModal}
        onOpenProfile={handleOpenProfile}
        onFetchHistory={handleFetchHistory}
        onLogout={handleLogout}
        onGoogleSuccess={handleGoogleSuccess}
        setStatusMsg={setStatusMsg}
      />

      <Modals
        activeModal={activeModal}
        setActiveModal={setActiveModal}
        saving={saving}
        user={user}
        isAdmin={isAdmin}
        editCity={editCity}
        editName={editName}
        setEditName={setEditName}
        editPicture={editPicture}
        setEditPicture={setEditPicture}
        handleProfilePicture={handleProfilePicture}
        setEditCity={setEditCity}
        editStance={editStance}
        setEditStance={setEditStance}
        handleSaveProfile={handleSaveProfile}
        userHistory={userHistory}
        trackFormName={trackFormName}
        setTrackFormName={setTrackFormName}
        trackFormType={trackFormType}
        setTrackFormType={setTrackFormType}
        trackFormAddress={trackFormAddress}
        setTrackFormAddress={setTrackFormAddress}
        trackFormImage={trackFormImage}
        trackFormStructures={trackFormStructures}
        setTrackFormStructures={setTrackFormStructures}
        handleImageUpload={handleImageUpload}
        handleGeocodeAddress={handleGeocodeAddress}
        geocodingLoading={geocodingLoading}
        handleCreateTrack={handleCreateTrack}
        handleUpdateTrack={handleUpdateTrack}
        eventFormName={eventFormName}
        setEventFormName={setEventFormName}
        eventFormDate={eventFormDate}
        setEventFormDate={setEventFormDate}
        eventFormLocation={eventFormLocation}
        setEventFormLocation={setEventFormLocation}
        eventFormDesc={eventFormDesc}
        setEventFormDesc={setEventFormDesc}
        eventFormType={eventFormType}
        setEventFormType={setEventFormType}
        eventFormOrganizer={eventFormOrganizer}
        setEventFormOrganizer={setEventFormOrganizer}
        handleCreateEvent={handleCreateEvent}
        handleUpdateEvent={handleUpdateEvent}
        selectedTrack={selectedTrack}
        trackRatings={trackRatings}
        ratingsLoading={ratingsLoading}
        canModifyItem={canModifyItem}
        handleOpenEditTrack={handleOpenEditTrack}
        handleDeleteTrack={handleDeleteTrack}
        ratingScore={ratingScore}
        setRatingScore={setRatingScore}
        ratingComment={ratingComment}
        setRatingComment={setRatingComment}
        handleRateTrack={handleRateTrack}
        detailImageUpload={detailImageUpload}
        handleDetailImageUpload={handleDetailImageUpload}
        handleAddTrackImage={handleAddTrackImage}
        handleDeleteTrackImage={handleDeleteTrackImage}
        canDeleteImage={canDeleteImage}
        ratingImage={ratingImage}
        handleRatingImageUpload={handleRatingImageUpload}
        handleDeleteRating={handleDeleteRating}
        getUserId={getUserId}
      />

      <div id="skatezone-map" className="skatezone-map"></div>

      <main className="skatezone-content">
        {statusMsg && <p className="status-error">{statusMsg}</p>}

        {activeTab === "tracks" ? (
          <section className="section-container">
            <div className="section-header">
              <h2>Pistas e spots</h2>
              <div className="section-tools">
                {nearby.distances ? (
                  <button type="button" className="btn btn-ghost" onClick={clearNearby}>
                    Limpar proximidade
                  </button>
                ) : (
                  <button type="button" className="btn btn-red" onClick={handleFindNearby} disabled={locating === "tracks"}>
                    {locating === "tracks" ? "Localizando..." : "📍 Pistas perto de mim"}
                  </button>
                )}
                <span className="count-tag">
                  {hasTrackFilters ? `${visibleTracks.length} de ${tracks.length} pistas` : `${tracks.length} locais no mapa`}
                </span>
              </div>
            </div>

            <form className="filters-bar" onSubmit={(e) => e.preventDefault()} aria-label="Filtrar pistas">
              <label className="filter-field filter-place">
                <span>Nome ou endereço</span>
                <input
                  type="search"
                  value={trackFilters.text}
                  onChange={(e) => setTrackFilters((f) => ({ ...f, text: e.target.value }))}
                  placeholder="Ex.: Trindade"
                />
              </label>
              <label className="filter-field">
                <span>Tipo</span>
                <select value={trackFilters.type} onChange={(e) => setTrackFilters((f) => ({ ...f, type: e.target.value }))}>
                  <option value="">Todos</option>
                  {TRACK_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
              </label>
              <label className="filter-field">
                <span>Estrutura</span>
                <select
                  value={trackFilters.structure}
                  onChange={(e) => setTrackFilters((f) => ({ ...f, structure: e.target.value }))}
                >
                  <option value="">Qualquer</option>
                  {TRACK_STRUCTURES.map((item) => (
                    <option key={item} value={item}>{item}</option>
                  ))}
                </select>
              </label>
              <label className="filter-field">
                <span>Avaliação</span>
                <select
                  value={trackFilters.minRating}
                  onChange={(e) => setTrackFilters((f) => ({ ...f, minRating: e.target.value }))}
                >
                  <option value="">Todas</option>
                  <option value="3">★ 3 ou mais</option>
                  <option value="4">★ 4 ou mais</option>
                  <option value="5">★ 5</option>
                </select>
              </label>
              {hasTrackFilters && (
                <button type="button" className="btn btn-ghost" onClick={() => setTrackFilters(EMPTY_TRACK_FILTERS)}>
                  Limpar filtros
                </button>
              )}
            </form>

            {nearby.distances && (
              <p className="filters-note">Ordenadas da mais próxima para a mais distante da sua localização.</p>
            )}
            {hasTrackFilters && visibleTracks.length === 0 && (
              <p className="filters-note">Nenhuma pista encontrada com esses filtros.</p>
            )}

            <div className="cards-grid">
              {visibleTracks.map((track) => (
                <TrackCard
                  key={track.id}
                  track={track}
                  distanceKm={nearby.distances?.[track.id]}
                  canModify={canModifyItem(track)}
                  onSelectDetails={handleSelectTrackDetails}
                  onOpenEdit={handleOpenEditTrack}
                  onDelete={handleDeleteTrack}
                />
              ))}
            </div>
          </section>
        ) : (
          <section className="section-container">
            <div className="section-header">
              <h2>Eventos e campeonatos</h2>
              <div className="section-tools">
                {eventsNearby ? (
                  <button type="button" className="btn btn-ghost" onClick={clearEventsNearby}>
                    Limpar proximidade
                  </button>
                ) : (
                  <button type="button" className="btn btn-red" onClick={handleFindEventsNearby} disabled={locating === "events"}>
                    {locating === "events" ? "Localizando..." : "📍 Eventos perto de mim"}
                  </button>
                )}
                <span className="count-tag">
                  {hasEventFilters ? `${visibleEvents.length} de ${events.length} eventos` : `${events.length} eventos no mapa`}
                </span>
              </div>
            </div>

            <form className="filters-bar" onSubmit={(e) => e.preventDefault()} aria-label="Filtrar eventos">
              <label className="filter-field filter-place">
                <span>Cidade ou local</span>
                <input
                  type="search"
                  value={eventFilters.place}
                  onChange={(e) => setEventFilters((f) => ({ ...f, place: e.target.value }))}
                  placeholder="Ex.: São José"
                />
              </label>
              <label className="filter-field">
                <span>Tipo</span>
                <select
                  value={eventFilters.type}
                  onChange={(e) => setEventFilters((f) => ({ ...f, type: e.target.value }))}
                >
                  <option value="">Todos</option>
                  {EVENT_TYPES.map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </label>
              <label className="filter-field">
                <span>De</span>
                <input
                  type="date"
                  value={eventFilters.from}
                  onChange={(e) => setEventFilters((f) => ({ ...f, from: e.target.value }))}
                />
              </label>
              <label className="filter-field">
                <span>Até</span>
                <input
                  type="date"
                  value={eventFilters.to}
                  min={eventFilters.from || undefined}
                  onChange={(e) => setEventFilters((f) => ({ ...f, to: e.target.value }))}
                />
              </label>
              {hasEventFilters && (
                <button type="button" className="btn btn-ghost" onClick={() => setEventFilters({ place: "", from: "", to: "", type: "" })}>
                  Limpar filtros
                </button>
              )}
            </form>

            {eventsNearby && (
              <p className="filters-note">Ordenados do mais próximo para o mais distante da sua localização.</p>
            )}
            {hasEventFilters && visibleEvents.length === 0 && (
              <p className="filters-note">Nenhum evento encontrado com esses filtros.</p>
            )}

            <div className="cards-grid">
              {visibleEvents.map((ev) => (
                <EventCard
                  key={ev.id}
                  event={ev}
                  distanceKm={eventDistances?.[ev.id]}
                  userId={getUserId()}
                  canModify={canModifyItem(ev)}
                  onInterest={handleEventInterest}
                  onOpenEdit={handleOpenEditEvent}
                  onDelete={handleDeleteEvent}
                />
              ))}
            </div>
          </section>
        )}
      </main>

      <footer className="sz-footer">
        <div className="sz-footer-inner">
          <img className="sz-footer-logo" src="/logo.png" alt="SkateZone" />
          <div className="sz-footer-brand">
            <strong>SkateZone</strong>
            <p>Pistas, eventos e a comunidade do skate da Grande Florianópolis.</p>
            <p>Criado por Beatriz Coan e Letícia Furlan.</p>
          </div>
          <div className="sz-footer-contact">
            <span>Contato</span>
            <a href="mailto:skatezoneclub@gmail.com">skatezoneclub@gmail.com</a>
          </div>
        </div>
        <p className="sz-footer-legal">© {new Date().getFullYear()} SkateZone. Todos os direitos reservados.</p>
      </footer>
    </div>
  );
}
