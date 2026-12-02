import { useState, useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./App.css";

import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";

import {
  DEFAULT_LAT,
  DEFAULT_LNG,
  INITIAL_TRACKS,
  INITIAL_EVENTS,
  isValidTrack,
  isValidEvent
} from "./utils/validators";

import Header from "./components/Header";
import TrackCard from "./components/TrackCard";
import EventCard from "./components/EventCard";
import Modals from "./components/Modals";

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

  const [activeTab, setActiveTab] = useState("tracks");
  const [lat, setLat] = useState(String(DEFAULT_LAT));
  const [lng, setLng] = useState(String(DEFAULT_LNG));

  const [tracks, setTracks] = useState(() => {
    const saved = localStorage.getItem("skatezone_custom_tracks");
    const custom = saved ? JSON.parse(saved) : [];
    const all = [...INITIAL_TRACKS, ...custom].filter(isValidTrack);
    
    return all.map((t) => {
      const trackId = t.id || t.track_id;
      const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
      const localPhotos = savedPhotosStr ? JSON.parse(savedPhotosStr) : [];
      const currentImgs = t.images || [];
      return {
        ...t,
        images: [...currentImgs, ...localPhotos]
      };
    });
  });

  const [events, setEvents] = useState(() => {
    const savedEv = localStorage.getItem("skatezone_custom_events");
    const customEv = savedEv ? JSON.parse(savedEv) : [];
    return [...INITIAL_EVENTS, ...customEv].filter(isValidEvent);
  });

  const [statusMsg, setStatusMsg] = useState("");
  const [, setLoading] = useState(false);
  const [geocodingLoading, setGeocodingLoading] = useState(false);

  const [activeModal, setActiveModal] = useState(null);
  const [selectedTrack, setSelectedTrack] = useState(null);
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [userHistory, setUserHistory] = useState({ activities: [], loading: false });

  const [trackRatings, setTrackRatings] = useState([]);
  const [ratingsLoading, setRatingsLoading] = useState(false);

  // Formulários
  const [editCity, setEditCity] = useState("");
  const [editStance, setEditStance] = useState("goofy");
  const [trackFormName, setTrackFormName] = useState("");
  const [trackFormType, setTrackFormType] = useState("Street");
  const [trackFormAddress, setTrackFormAddress] = useState("");
  const [trackFormImage, setTrackFormImage] = useState("");
  const [detailImageUpload, setDetailImageUpload] = useState("");
  const [ratingScore, setRatingScore] = useState(5);
  const [ratingComment, setRatingComment] = useState("");
  const [ratingImage, setRatingImage] = useState("");

  const [eventFormName, setEventFormName] = useState("");
  const [eventFormDate, setEventFormDate] = useState("");
  const [eventFormLocation, setEventFormLocation] = useState("");
  const [eventFormDesc, setEventFormDesc] = useState("");

  const [user, setUser] = useState(() => {
    const savedUser = localStorage.getItem("skatezone_user");
    return savedUser ? JSON.parse(savedUser) : null;
  });

  const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
  const getUserId = () => user?.id || user?.user_id || user?.sub || "";

  const logUserActivity = (activity) => {
    const userId = getUserId();
    if (!userId) return;

    const savedLogs = localStorage.getItem("skatezone_user_activities");
    const logs = savedLogs ? JSON.parse(savedLogs) : [];

    const newLog = {
      ...activity,
      id: "act-" + Date.now(),
      user_id: userId,
      timestamp: new Date().toISOString()
    };

    const updatedLogs = [newLog, ...logs];
    localStorage.setItem("skatezone_user_activities", JSON.stringify(updatedLogs));
  };

  const canModifyItem = (item) => {
    if (!user || !item) return false;
    if (user.role === "admin") return true;
    const currentUserId = getUserId();
    const ownerId = item.user_id || item.userId || item.created_by;
    return Boolean(currentUserId && ownerId && currentUserId === ownerId);
  };

  const canDeleteImage = (imgObj, track) => {
    if (!user) return false;
    if (user.role === "admin") return true;
    const currentUserId = getUserId();
    if (canModifyItem(track)) return true;
    if (typeof imgObj === "object" && imgObj.user_id && imgObj.user_id === currentUserId) {
      return true;
    }
    return false;
  };

  const handleImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = () => setTrackFormImage(reader.result);
      reader.readAsDataURL(file);
    }
  };

  const handleDetailImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = () => setDetailImageUpload(reader.result);
      reader.readAsDataURL(file);
    }
  };

  const handleRatingImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = () => setRatingImage(reader.result);
      reader.readAsDataURL(file);
    }
  };

  const handleAddTrackImage = async () => {
    if (!detailImageUpload || !selectedTrack) return;
    const trackId = selectedTrack.id || selectedTrack.track_id;
    const currentUserId = getUserId();

    const newImgEntry = {
      id: "img-" + Date.now(),
      url: detailImageUpload,
      user_id: currentUserId
    };

    const currentImages = selectedTrack.images || [];
    const updatedImages = [...currentImages, newImgEntry];

    const updatedTrackObj = {
      ...selectedTrack,
      images: updatedImages,
      image_url: selectedTrack.image_url || detailImageUpload
    };

    setSelectedTrack(updatedTrackObj);

    const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
    const existingPhotos = savedPhotosStr ? JSON.parse(savedPhotosStr) : [];
    localStorage.setItem(`skatezone_photos_${trackId}`, JSON.stringify([...existingPhotos, newImgEntry]));

    const updatedTracksList = tracks.map((t) => {
      if ((t.id || t.track_id) === trackId) {
        return updatedTrackObj;
      }
      return t;
    });

    setTracks(updatedTracksList);

    const customTracks = updatedTracksList.filter(t => !INITIAL_TRACKS.some(init => init.id === t.id));
    localStorage.setItem("skatezone_custom_tracks", JSON.stringify(customTracks));

    logUserActivity({
      icon: "📷",
      type: "Foto Enviada",
      title: `Foto em ${selectedTrack.name || selectedTrack.nome}`,
      details: `Endereço: ${selectedTrack.address || selectedTrack.endereco || ""}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks/image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          track_id: String(trackId),
          image_url: detailImageUpload,
          user_id: currentUserId
        }),
      });
    } catch (err) {
      console.log("Foto salva localmente.");
    } finally {
      setDetailImageUpload("");
      alert("Foto enviada com sucesso!");
    }
  };

  const handleDeleteTrackImage = async (imgObj) => {
    if (!selectedTrack) return;
    const trackId = selectedTrack.id || selectedTrack.track_id;
    const imgUrl = typeof imgObj === "string" ? imgObj : imgObj.url;

    if (!window.confirm("Deseja realmente remover esta foto da pista?")) return;

    const currentImages = selectedTrack.images || [];
    const updatedImages = currentImages.filter((item) => {
      const itemUrl = typeof item === "string" ? item : item.url;
      return itemUrl !== imgUrl;
    });

    const updatedTrackObj = {
      ...selectedTrack,
      images: updatedImages
    };

    setSelectedTrack(updatedTrackObj);

    const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
    if (savedPhotosStr) {
      const existingPhotos = JSON.parse(savedPhotosStr);
      const filteredPhotos = existingPhotos.filter(p => (typeof p === "string" ? p : p.url) !== imgUrl);
      localStorage.setItem(`skatezone_photos_${trackId}`, JSON.stringify(filteredPhotos));
    }

    const updatedTracksList = tracks.map((t) => {
      if ((t.id || t.track_id) === trackId) {
        return updatedTrackObj;
      }
      return t;
    });

    setTracks(updatedTracksList);

    const customTracks = updatedTracksList.filter(t => !INITIAL_TRACKS.some(init => init.id === t.id));
    localStorage.setItem("skatezone_custom_tracks", JSON.stringify(customTracks));

    logUserActivity({
      icon: "🗑️",
      type: "Foto Excluída",
      title: `Removeu foto de ${selectedTrack.name || selectedTrack.nome}`,
      details: `Endereço: ${selectedTrack.address || selectedTrack.endereco || ""}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks/image`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          track_id: String(trackId),
          image_url: imgUrl,
          user_id: getUserId()
        }),
      });
    } catch (err) {
      console.log("Removido localmente.");
    }

    alert("Foto removida!");
  };

  const handleSelectTrackDetails = async (track) => {
    const trackId = track.id || track.track_id;
    const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
    const localPhotos = savedPhotosStr ? JSON.parse(savedPhotosStr) : [];

    const baseImages = (track.images || []).map((img) => typeof img === "string" ? { url: img, user_id: track.user_id } : img);
    const combinedImages = [...baseImages];

    localPhotos.forEach(lp => {
      const lpUrl = typeof lp === "string" ? lp : lp.url;
      if (!combinedImages.some(img => (typeof img === "string" ? img : img.url) === lpUrl)) {
        combinedImages.push(lp);
      }
    });

    const formattedTrack = {
      ...track,
      images: combinedImages
    };

    setSelectedTrack(formattedTrack);
    setActiveModal("track_details");
    setRatingsLoading(true);

    const localRatingsStr = localStorage.getItem(`skatezone_ratings_${trackId}`);
    const localRatings = localRatingsStr ? JSON.parse(localRatingsStr) : [];

    try {
      const res = await fetch(`${API_BASE_URL}/tracks/rating?track_id=${encodeURIComponent(trackId)}`);
      if (res.ok) {
        const data = await res.json();
        const apiRatings = data.ratings || data || [];
        const combined = Array.isArray(apiRatings) ? [...apiRatings, ...localRatings] : localRatings;
        setTrackRatings(combined);
      } else {
        setTrackRatings(localRatings);
      }
    } catch (err) {
      setTrackRatings(localRatings);
    } finally {
      setRatingsLoading(false);
    }
  };

  const handleRateTrack = async () => {
    const userId = getUserId();
    if (!userId || !selectedTrack) return;
    const trackId = selectedTrack.id || selectedTrack.track_id;

    const ratingId = "rat-" + Date.now();

    const newRating = {
      id: ratingId,
      track_id: String(trackId),
      rating: Number(ratingScore),
      comment: ratingComment,
      image_url: ratingImage || null,
      user_id: String(userId),
      user_name: user.name || "Skatista"
    };

    const updated = [newRating, ...trackRatings];
    setTrackRatings(updated);

    const localRatingsStr = localStorage.getItem(`skatezone_ratings_${trackId}`);
    const existingLocal = localRatingsStr ? JSON.parse(localRatingsStr) : [];
    localStorage.setItem(`skatezone_ratings_${trackId}`, JSON.stringify([newRating, ...existingLocal]));

    // Se anexou foto na avaliação, também anexa à galeria de fotos da pista
    if (ratingImage) {
      const newImgEntry = { id: "img-" + Date.now(), url: ratingImage, user_id: String(userId) };
      const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
      const existingPhotos = savedPhotosStr ? JSON.parse(savedPhotosStr) : [];
      localStorage.setItem(`skatezone_photos_${trackId}`, JSON.stringify([...existingPhotos, newImgEntry]));

      const currentImages = selectedTrack.images || [];
      setSelectedTrack({
        ...selectedTrack,
        images: [...currentImages, newImgEntry]
      });
    }

    logUserActivity({
      icon: "⭐",
      type: "Avaliação Registrada",
      title: `Avaliou ${selectedTrack.name || selectedTrack.nome}`,
      details: `Nota: ${"⭐".repeat(Number(ratingScore))} ${ratingComment ? `• "${ratingComment}"` : ""}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks/rating`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newRating),
      });
      alert("Avaliação registrada com sucesso!");
    } catch (err) {
      alert("Avaliação salva!");
    } finally {
      setRatingComment("");
      setRatingImage("");
    }
  };

  const handleDeleteRating = async (ratingItem) => {
    if (!selectedTrack) return;
    const trackId = selectedTrack.id || selectedTrack.track_id;
    const userId = getUserId();

    if (!window.confirm("Deseja excluir seu comentário/avaliação?")) return;

    const updatedRatings = trackRatings.filter((item) => {
      if (item.id && ratingItem.id) return item.id !== ratingItem.id;
      return !(item.user_id === userId && item.comment === ratingItem.comment);
    });

    setTrackRatings(updatedRatings);

    const localRatingsStr = localStorage.getItem(`skatezone_ratings_${trackId}`);
    if (localRatingsStr) {
      const existingLocal = JSON.parse(localRatingsStr);
      const filteredLocal = existingLocal.filter((item) => {
        if (item.id && ratingItem.id) return item.id !== ratingItem.id;
        return !(item.user_id === userId && item.comment === ratingItem.comment);
      });
      localStorage.setItem(`skatezone_ratings_${trackId}`, JSON.stringify(filteredLocal));
    }

    logUserActivity({
      icon: "🗑️",
      type: "Avaliação Excluída",
      title: `Excluiu comentário em ${selectedTrack.name || selectedTrack.nome}`,
      details: ratingItem.comment ? `"${ratingItem.comment}"` : "Avaliação em estrelas"
    });

    try {
      await fetch(`${API_BASE_URL}/tracks/rating`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          track_id: String(trackId),
          rating_id: ratingItem.id,
          user_id: String(userId)
        }),
      });
    } catch (err) {
      console.log("Comentário excluído localmente.");
    }

    alert("Avaliação removida!");
  };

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

          if (tempMarkerRef.current) {
            mapRef.current.removeLayer(tempMarkerRef.current);
          }

          const tempMarker = L.marker([newLat, newLng], { opacity: 0.9 }).addTo(mapRef.current);
          tempMarker.bindPopup(`📍 Local encontrado: <strong>${data[0].display_name.split(",")[0]}</strong>`).openPopup();
          tempMarkerRef.current = tempMarker;
        }
      }
    } catch (err) {
      console.error("Erro no geocoding:", err);
    } finally {
      setGeocodingLoading(false);
    }
  };

  const renderMapMarkers = (tab, trackList, eventList) => {
    const layer = markersLayerRef.current;
    if (!layer) return;

    layer.clearLayers();

    if (tab === "tracks") {
      const cleanList = trackList.filter(isValidTrack);

      cleanList.forEach((track) => {
        const trackLat = parseFloat(track.lat ?? track.latitude);
        const trackLng = parseFloat(track.lng ?? track.longitude);

        const name = track.name || track.nome || "Pista SkateZone";
        const type = track.type || track.tipo || "Street";
        const address = track.address || track.endereco || "";

        const marker = L.marker([trackLat, trackLng]).addTo(layer);

        const popupContainer = document.createElement("div");
        popupContainer.style.minWidth = "180px";
        popupContainer.innerHTML = `
          <div style="font-family: sans-serif;">
            <span style="font-size: 10px; font-weight: bold; text-transform: uppercase; color: #f39c12; letter-spacing: 0.5px;">Pista / Spot</span>
            <strong style="font-size: 14px; display: block; color: #1e293b; margin-top: 2px;">${name}</strong>
            <span style="color: #64748b; font-size: 12px; display: block;">Modalidade: ${type}</span>
            ${address ? `<small style="color: #94a3b8; display: block; margin-top: 4px;">${address}</small>` : ""}
          </div>
        `;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Ver Detalhes e Avaliar";
        btn.style.cssText = "margin-top: 10px; padding: 6px 12px; font-size: 11px; background: #f39c12; color: #fff; border: none; border-radius: 6px; cursor: pointer; width: 100%; font-weight: 600;";

        btn.onclick = (e) => {
          e.preventDefault();
          e.stopPropagation();
          handleSelectTrackDetails(track);
        };

        popupContainer.appendChild(btn);
        marker.bindPopup(popupContainer);
      });
    } else if (tab === "events") {
      const cleanEvents = eventList.filter(isValidEvent);

      cleanEvents.forEach((ev) => {
        const evLat = parseFloat(ev.lat || DEFAULT_LAT);
        const evLng = parseFloat(ev.lng || DEFAULT_LNG);

        const name = ev.name || ev.titulo || "Evento SkateZone";
        const date = ev.date || ev.data || "Em breve";
        const location = ev.location || ev.local || "São José";

        const marker = L.marker([evLat, evLng]).addTo(layer);

        const popupContainer = document.createElement("div");
        popupContainer.style.minWidth = "180px";
        popupContainer.innerHTML = `
          <div style="font-family: sans-serif;">
            <span style="font-size: 10px; font-weight: bold; text-transform: uppercase; color: #3b82f6; letter-spacing: 0.5px;">Evento Agendado</span>
            <strong style="font-size: 14px; display: block; color: #1e293b; margin-top: 2px;">${name}</strong>
            <span style="color: #64748b; font-size: 12px; display: block;">📅 ${date}</span>
            <small style="color: #94a3b8; display: block; margin-top: 4px;">📍 ${location}</small>
          </div>
        `;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Tenho Interesse";
        btn.style.cssText = "margin-top: 10px; padding: 6px 12px; font-size: 11px; background: #3b82f6; color: #fff; border: none; border-radius: 6px; cursor: pointer; width: 100%; font-weight: 600;";

        btn.onclick = (e) => {
          e.preventDefault();
          e.stopPropagation();
          handleEventInterest(ev.id || ev.event_id);
        };

        popupContainer.appendChild(btn);
        marker.bindPopup(popupContainer);
      });
    }
  };

  const fetchAllData = async () => {
    setLoading(true);
    try {
      const [tracksRes, eventsRes] = await Promise.all([
        fetch(`${API_BASE_URL}/tracks`),
        fetch(`${API_BASE_URL}/events`)
      ]);

      if (tracksRes.ok) {
        const tracksJson = await tracksRes.json();
        const apiTracks = tracksJson.tracks || tracksJson || [];
        if (Array.isArray(apiTracks)) {
          const filteredApi = apiTracks.filter(isValidTrack);
          
          setTracks((prevTracks) => {
            const combinedMap = new Map();
            INITIAL_TRACKS.forEach(t => combinedMap.set(t.id, t));
            filteredApi.forEach(t => combinedMap.set(t.id || t.track_id, t));
            prevTracks.forEach(t => combinedMap.set(t.id || t.track_id, t));

            const finalArray = Array.from(combinedMap.values()).filter(isValidTrack).map((t) => {
              const trackId = t.id || t.track_id;
              const savedPhotosStr = localStorage.getItem(`skatezone_photos_${trackId}`);
              const localPhotos = savedPhotosStr ? JSON.parse(savedPhotosStr) : [];
              
              const currentImgs = t.images || [];
              const mergedImages = [...currentImgs];

              localPhotos.forEach(lp => {
                const lpUrl = typeof lp === "string" ? lp : lp.url;
                if (!mergedImages.some(img => (typeof img === "string" ? img : img.url) === lpUrl)) {
                  mergedImages.push(lp);
                }
              });

              return {
                ...t,
                images: mergedImages
              };
            });

            renderMapMarkers(activeTab, finalArray, events);
            return finalArray;
          });
        }
      }

      if (eventsRes.ok) {
        const eventsJson = await eventsRes.json();
        const apiEvents = eventsJson.events || eventsJson || [];
        if (Array.isArray(apiEvents) && apiEvents.length > 0) {
          const filteredEventsApi = apiEvents.filter(isValidEvent);

          setEvents((prevEvents) => {
            const evMap = new Map();
            INITIAL_EVENTS.forEach(e => evMap.set(e.id, e));
            filteredEventsApi.forEach(e => evMap.set(e.id || e.event_id, e));
            prevEvents.filter(isValidEvent).forEach(e => evMap.set(e.id || e.event_id, e));
            return Array.from(evMap.values()).filter(isValidEvent);
          });
        }
      }
    } catch (err) {
      renderMapMarkers(activeTab, tracks, events);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const map = L.map("skatezone-map").setView([DEFAULT_LAT, DEFAULT_LNG], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const layer = L.layerGroup().addTo(map);

    map.on("click", (e) => {
      const clickedLat = e.latlng.lat.toFixed(6);
      const clickedLng = e.latlng.lng.toFixed(6);
      setLat(clickedLat);
      setLng(clickedLng);

      if (tempMarkerRef.current) {
        map.removeLayer(tempMarkerRef.current);
      }

      const tempMarker = L.marker([e.latlng.lat, e.latlng.lng], { opacity: 0.85 }).addTo(map);
      tempMarker.bindPopup("📍 Ponto selecionado! Clique em '+ Nova Pista' ou '+ Novo Evento' para cadastrar.").openPopup();
      tempMarkerRef.current = tempMarker;
    });

    mapRef.current = map;
    markersLayerRef.current = layer;

    renderMapMarkers(activeTab, tracks, events);
    fetchAllData();

    return () => {
      map.remove();
    };
  }, []);

  useEffect(() => {
    renderMapMarkers(activeTab, tracks, events);
  }, [activeTab]);

  const handleGoogleSuccess = async (credentialResponse) => {
    try {
      const res = await fetch(`${API_BASE_URL}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential: credentialResponse.credential }),
      });

      const data = await res.json();
      if (res.ok) {
        const loggedUser = data.user || data;
        setUser(loggedUser);
        setEditCity(loggedUser.city || "");
        setEditStance(loggedUser.stance || "goofy");
        localStorage.setItem("skatezone_user", JSON.stringify(loggedUser));
        localStorage.setItem("skatezone_token", data.token || credentialResponse.credential);
      }
    } catch (err) {
      setStatusMsg(`Falha na autenticação: ${err.message}`);
    }
  };

  const handleLogout = () => {
    setUser(null);
    localStorage.removeItem("skatezone_user");
    localStorage.removeItem("skatezone_token");
    setActiveModal(null);
  };

  const handleSaveProfile = async () => {
    const userId = getUserId();
    if (!userId) return;

    try {
      const res = await fetch(`${API_BASE_URL}/profile`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: userId, user_id: userId, name: user.name, city: editCity, stance: editStance }),
      });
      const data = await res.json();
      if (res.ok) {
        const updatedUser = data.user || data;
        setUser(updatedUser);
        localStorage.setItem("skatezone_user", JSON.stringify(updatedUser));
        alert("Perfil atualizado!");
        setActiveModal(null);
      }
    } catch (err) {
      alert(`Erro ao atualizar perfil: ${err.message}`);
    }
  };

  const handleFetchHistory = async () => {
    const userId = getUserId();
    if (!userId) {
      alert("Faça login para visualizar seu histórico.");
      return;
    }

    setActiveModal("history");
    setUserHistory({ activities: [], loading: true });

    const savedLogs = localStorage.getItem("skatezone_user_activities");
    const userLogs = savedLogs ? JSON.parse(savedLogs).filter(log => log.user_id === userId) : [];

    setUserHistory({ activities: userLogs, loading: false });
  };

  const handleEventInterest = async (eventId) => {
    const userId = getUserId();
    if (!userId || !user) {
      alert("Faça login com a sua conta do Google para demonstrar interesse no evento.");
      return;
    }

    const updatedEvents = events.map((ev) => {
      const currentEvId = ev.id || ev.event_id;
      if (currentEvId === eventId) {
        const currentInterests = ev.interested_users || [];
        const alreadyInterested = currentInterests.some((u) => u.id === userId);

        let newInterests;
        if (alreadyInterested) {
          newInterests = currentInterests.filter((u) => u.id !== userId);
        } else {
          newInterests = [
            ...currentInterests,
            { id: userId, name: user.name, picture: user.picture }
          ];

          logUserActivity({
            icon: "📅",
            type: "Presença Confirmada",
            title: ev.name || ev.titulo || "Evento",
            details: `Data: ${ev.date || ev.data || ""} • Local: ${ev.location || ev.local || ""}`
          });
        }

        return { ...ev, interested_users: newInterests };
      }
      return ev;
    });

    setEvents(updatedEvents);

    const customEvents = updatedEvents.filter(e => !INITIAL_EVENTS.some(init => init.id === e.id));
    localStorage.setItem("skatezone_custom_events", JSON.stringify(customEvents));

    try {
      await fetch(`${API_BASE_URL}/events/interest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          event_id: String(eventId), 
          user_id: String(userId),
          user_name: user.name,
          user_picture: user.picture 
        }),
      });
    } catch (err) {
      console.log("Registrado localmente.");
    }
  };

  const handleCreateTrack = async () => {
    if (!trackFormName.trim() || trackFormName.trim().length < 3) {
      alert("⚠️ Preenchimento obrigatório: Digite um nome para a pista com pelo menos 3 caracteres.");
      return;
    }

    if (!trackFormAddress.trim()) {
      alert("⚠️ Preenchimento obrigatório: Informe um endereço ou referência válida.");
      return;
    }

    const currentUserId = getUserId();
    if (!currentUserId) {
      alert("Você precisa estar conectado para cadastrar uma pista.");
      return;
    }

    const trackId = "track-" + Date.now();
    const initialImgObj = trackFormImage ? [{ url: trackFormImage, user_id: currentUserId }] : [];

    const newTrackObj = {
      id: trackId,
      track_id: trackId,
      name: trackFormName.trim(),
      type: trackFormType,
      address: trackFormAddress.trim(),
      images: initialImgObj,
      lat: parseFloat(lat),
      lng: parseFloat(lng),
      user_id: currentUserId,
    };

    if (trackFormImage) {
      localStorage.setItem(`skatezone_photos_${trackId}`, JSON.stringify([{ id: "img-" + Date.now(), url: trackFormImage, user_id: currentUserId }]));
    }

    logUserActivity({
      icon: "🛹",
      type: "Pista Cadastrada",
      title: newTrackObj.name,
      details: `Modalidade: ${newTrackObj.type} • ${newTrackObj.address}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newTrackObj),
      });
    } catch (err) {
      console.log("Salvo localmente.");
    }

    const updated = [...tracks, newTrackObj].filter(isValidTrack);
    setTracks(updated);

    const customTracks = updated.filter(t => !INITIAL_TRACKS.some(init => init.id === t.id));
    localStorage.setItem("skatezone_custom_tracks", JSON.stringify(customTracks));

    renderMapMarkers(activeTab, updated, events);

    if (tempMarkerRef.current && mapRef.current) {
      mapRef.current.removeLayer(tempMarkerRef.current);
    }

    setTrackFormName("");
    setTrackFormAddress("");
    setTrackFormImage("");
    setActiveModal(null);
    alert("Nova pista cadastrada com sucesso!");
  };

  const handleOpenEditTrack = (track) => {
    if (!canModifyItem(track)) {
      alert("Você só tem permissão para editar pistas criadas por você.");
      return;
    }
    setSelectedTrack(track);
    setTrackFormName(track.name || track.nome || "");
    setTrackFormType(track.type || track.tipo || "Street");
    setTrackFormAddress(track.address || track.endereco || "");
    setActiveModal("edit_track");
  };

  const handleUpdateTrack = async () => {
    if (!trackFormName.trim() || trackFormName.trim().length < 3) {
      alert("⚠️ O nome da pista não pode ficar em branco.");
      return;
    }

    if (!selectedTrack || !canModifyItem(selectedTrack)) {
      alert("Permissão negada para editar esta pista.");
      return;
    }

    const trackId = selectedTrack.id || selectedTrack.track_id;

    const updatedTracks = tracks.map((t) => {
      if ((t.id && t.id === trackId) || (t.track_id && t.track_id === trackId)) {
        return {
          ...t,
          name: trackFormName.trim(),
          type: trackFormType,
          address: trackFormAddress.trim(),
        };
      }
      return t;
    }).filter(isValidTrack);

    logUserActivity({
      icon: "✏️",
      type: "Pista Atualizada",
      title: trackFormName.trim(),
      details: `Modalidade: ${trackFormType} • ${trackFormAddress.trim()}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: trackId,
          track_id: trackId,
          name: trackFormName.trim(),
          type: trackFormType,
          address: trackFormAddress.trim(),
          user_id: getUserId(),
        }),
      });
    } catch (err) {
      console.log("Atualizado.");
    }

    setTracks(updatedTracks);
    const customTracks = updatedTracks.filter(t => !INITIAL_TRACKS.some(init => init.id === t.id));
    localStorage.setItem("skatezone_custom_tracks", JSON.stringify(customTracks));

    renderMapMarkers(activeTab, updatedTracks, events);
    setActiveModal(null);
    setSelectedTrack(null);
    alert("Pista atualizada com sucesso!");
  };

  const handleDeleteTrack = async (track) => {
    if (!canModifyItem(track)) {
      alert("Você só pode excluir pistas cadastradas pela sua conta.");
      return;
    }

    const trackId = track.id || track.track_id;
    const trackName = track.name || track.nome || "Pista";

    if (!window.confirm(`Tem certeza que deseja excluir a pista "${trackName}"?`)) return;

    logUserActivity({
      icon: "🗑️",
      type: "Pista Excluída",
      title: trackName,
      details: `Endereço: ${track.address || track.endereco || ""}`
    });

    try {
      await fetch(`${API_BASE_URL}/tracks`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: trackId, user_id: getUserId() }),
      });
    } catch (err) {
      console.log("Excluído localmente.");
    }

    const filtered = tracks.filter((t) => (t.id || t.track_id) !== trackId && (t.id !== trackId));
    setTracks(filtered);

    const customTracks = filtered.filter(t => !INITIAL_TRACKS.some(init => init.id === t.id));
    localStorage.setItem("skatezone_custom_tracks", JSON.stringify(customTracks));

    renderMapMarkers(activeTab, filtered, events);

    if (activeModal === "track_details") {
      setActiveModal(null);
      setSelectedTrack(null);
    }

    alert(`Pista "${trackName}" excluída com sucesso!`);
  };

  const handleCreateEvent = async () => {
    if (!eventFormName.trim() || eventFormName.trim().length < 3) {
      alert("⚠️ Preenchimento obrigatório: Digite um nome/título para o evento (mínimo 3 caracteres).");
      return;
    }

    if (!eventFormDate) {
      alert("⚠️ Preenchimento obrigatório: Escolha uma data para o evento.");
      return;
    }

    if (!eventFormLocation.trim()) {
      alert("⚠️ Preenchimento obrigatório: Informe o local ou pista do evento.");
      return;
    }

    if (!eventFormDesc.trim()) {
      alert("⚠️ Preenchimento obrigatório: Digite uma breve descrição do evento.");
      return;
    }

    const currentUserId = getUserId();
    if (!currentUserId) {
      alert("Faça login para cadastrar um evento.");
      return;
    }

    const eventId = "event-" + Date.now();
    const newEventObj = {
      id: eventId,
      event_id: eventId,
      name: eventFormName.trim(),
      date: eventFormDate,
      location: eventFormLocation.trim(),
      description: eventFormDesc.trim(),
      lat: parseFloat(lat),
      lng: parseFloat(lng),
      user_id: currentUserId,
      interested_users: []
    };

    logUserActivity({
      icon: "🏆",
      type: "Evento Criado",
      title: newEventObj.name,
      details: `Data: ${newEventObj.date} • Local: ${newEventObj.location}`
    });

    try {
      await fetch(`${API_BASE_URL}/events`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newEventObj),
      });
    } catch (err) {
      console.log("Salvo localmente.");
    }

    const updated = [...events, newEventObj].filter(isValidEvent);
    setEvents(updated);

    const customEvents = updated.filter(e => !INITIAL_EVENTS.some(init => init.id === e.id));
    localStorage.setItem("skatezone_custom_events", JSON.stringify(customEvents));

    renderMapMarkers(activeTab, tracks, updated);

    setEventFormName("");
    setEventFormDate("");
    setEventFormLocation("");
    setEventFormDesc("");
    setActiveModal(null);
    alert("Novo evento cadastrado com sucesso!");
  };

  const handleOpenEditEvent = (ev) => {
    if (!canModifyItem(ev)) {
      alert("Você só pode editar eventos criados por você.");
      return;
    }
    setSelectedEvent(ev);
    setEventFormName(ev.name || ev.titulo || "");
    setEventFormDate(ev.date || ev.data || "");
    setEventFormLocation(ev.location || ev.local || "");
    setEventFormDesc(ev.description || ev.descricao || "");
    setActiveModal("edit_event");
  };

  const handleUpdateEvent = async () => {
    if (!eventFormName.trim() || eventFormName.trim().length < 3 || !eventFormDate || !eventFormLocation.trim()) {
      alert("⚠️ Preencha todos os campos obrigatórios do evento.");
      return;
    }

    if (!selectedEvent || !canModifyItem(selectedEvent)) {
      alert("Permissão negada para editar o evento.");
      return;
    }

    const eventId = selectedEvent.id || selectedEvent.event_id;

    const updatedEvents = events.map((ev) => {
      if ((ev.id && ev.id === eventId) || (ev.event_id && ev.event_id === eventId)) {
        return {
          ...ev,
          name: eventFormName.trim(),
          date: eventFormDate,
          location: eventFormLocation.trim(),
          description: eventFormDesc.trim(),
        };
      }
      return ev;
    }).filter(isValidEvent);

    logUserActivity({
      icon: "✏️",
      type: "Evento Atualizado",
      title: eventFormName.trim(),
      details: `Data: ${eventFormDate} • Local: ${eventFormLocation.trim()}`
    });

    try {
      await fetch(`${API_BASE_URL}/events`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: eventId,
          event_id: eventId,
          name: eventFormName.trim(),
          date: eventFormDate,
          location: eventFormLocation.trim(),
          description: eventFormDesc.trim(),
          user_id: getUserId(),
        }),
      });
    } catch (err) {
      console.log("Atualizado localmente.");
    }

    setEvents(updatedEvents);
    const customEvents = updatedEvents.filter(e => !INITIAL_EVENTS.some(init => init.id === e.id));
    localStorage.setItem("skatezone_custom_events", JSON.stringify(customEvents));

    renderMapMarkers(activeTab, tracks, updatedEvents);
    setActiveModal(null);
    setSelectedEvent(null);
    alert("Evento atualizado com sucesso!");
  };

  const handleDeleteEvent = async (ev) => {
    if (!canModifyItem(ev)) {
      alert("Você só pode excluir eventos que você criou.");
      return;
    }

    const eventId = ev.id || ev.event_id;
    const eventName = ev.name || ev.titulo || "Evento";

    if (!window.confirm(`Tem certeza que deseja excluir o evento "${eventName}"?`)) return;

    logUserActivity({
      icon: "🗑️",
      type: "Evento Excluído",
      title: eventName,
      details: `Data: ${ev.date || ev.data || ""} • Local: ${ev.location || ev.local || ""}`
    });

    try {
      await fetch(`${API_BASE_URL}/events`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: eventId, user_id: getUserId() }),
      });
    } catch (err) {
      console.log("Excluído localmente.");
    }

    const filtered = events.filter((e) => (e.id || e.event_id) !== eventId);
    setEvents(filtered);

    const customEvents = filtered.filter(e => !INITIAL_EVENTS.some(init => init.id === e.id));
    localStorage.setItem("skatezone_custom_events", JSON.stringify(customEvents));

    renderMapMarkers(activeTab, tracks, filtered);
    alert(`Evento "${eventName}" excluído!`);
  };

  const handleOpenCreateModal = () => {
    if (!user) {
      alert(
        activeTab === "tracks"
          ? "Faça login com a sua conta do Google para cadastrar uma nova pista."
          : "Faça login com a sua conta do Google para criar um evento."
      );
      return;
    }
    if (activeTab === "tracks") {
      setTrackFormName("");
      setTrackFormAddress("");
      setTrackFormImage("");
      setActiveModal("new_track");
    } else {
      setEventFormName("");
      setEventFormDate("");
      setEventFormLocation("");
      setEventFormDesc("");
      setActiveModal("new_event");
    }
  };

  return (
    <div className="skatezone-app">
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        tracksCount={tracks.filter(isValidTrack).length}
        eventsCount={events.filter(isValidEvent).length}
        user={user}
        onOpenCreateModal={handleOpenCreateModal}
        onOpenProfile={() => setActiveModal("profile")}
        onFetchHistory={handleFetchHistory}
        onLogout={handleLogout}
        onGoogleSuccess={handleGoogleSuccess}
        setStatusMsg={setStatusMsg}
      />

      <Modals
        activeModal={activeModal}
        setActiveModal={setActiveModal}
        user={user}
        editCity={editCity}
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
              <h2>Pistas e Spots</h2>
              <span className="count-tag">{tracks.filter(isValidTrack).length} locais no mapa</span>
            </div>

            <div className="cards-grid">
              {tracks.filter(isValidTrack).map((track) => (
                <TrackCard
                  key={track.id || track.track_id}
                  track={track}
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
              <h2>Eventos e Campeonatos</h2>
              <span className="count-tag">{events.filter(isValidEvent).length} eventos no mapa</span>
            </div>

            <div className="cards-grid">
              {events.filter(isValidEvent).map((ev) => (
                <EventCard
                  key={ev.id || ev.event_id}
                  event={ev}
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
    </div>
  );
}