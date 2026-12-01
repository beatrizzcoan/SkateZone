export const DEFAULT_LAT = -27.5956;
export const DEFAULT_LNG = -48.6191;

export const INITIAL_TRACKS = [
  { id: "t1", track_id: "t1", name: "Pista de Skate Beira-Mar de São José", type: "Street/Bowl", address: "Av. Acioni Souza Filho, São José - SC", lat: -27.5956, lng: -48.6191, user_id: "system" },
  { id: "t2", track_id: "t2", name: "Pista de Skate Trindade", type: "Street", address: "Praça Bento Silveira, Trindade, Florianópolis - SC", lat: -27.5850, lng: -48.5180, user_id: "system" },
  { id: "t3", track_id: "t3", name: "Skatepark Parque de Coqueiros", type: "Park/Bowl", address: "Parque de Coqueiros, Florianópolis - SC", lat: -27.6075, lng: -48.5750, user_id: "system" }
];

export const INITIAL_EVENTS = [
  { 
    id: "e1", 
    event_id: "e1", 
    name: "Campeonato Amador SkateZone SJ", 
    date: "2026-12-10", 
    location: "Pista Beira-Mar de São José", 
    description: "Etapa regional amadora de Street e Mini Ramp.", 
    lat: -27.5956, 
    lng: -48.6191, 
    user_id: "system",
    interested_users: [] 
  },
  { 
    id: "e2", 
    event_id: "e2", 
    name: "Sessão Noturna & Best Trick", 
    date: "2026-12-18", 
    location: "Pista de Skate Trindade", 
    description: "Best trick no corrimão aberto a todas as categorias.", 
    lat: -27.5850, 
    lng: -48.5180, 
    user_id: "system",
    interested_users: [] 
  }
];

export const isValidTrack = (t) => {
  if (!t) return false;
  const name = (t.name || t.nome || "").trim();
  if (!name || name === "SKATE" || name === "ffhj" || name.length < 3) return false;

  const rawLat = t.lat ?? t.latitude;
  const rawLng = t.lng ?? t.longitude;
  const latNum = parseFloat(rawLat);
  const lngNum = parseFloat(rawLng);

  return !isNaN(latNum) && !isNaN(lngNum) && latNum >= -90 && latNum <= 90 && lngNum >= -180 && lngNum <= 180;
};

export const isValidEvent = (e) => {
  if (!e) return false;
  const name = (e.name || e.titulo || "").trim();
  const date = (e.date || e.data || "").trim();
  const location = (e.location || e.local || "").trim();
  return Boolean(name && name.length >= 3 && date && location);
};