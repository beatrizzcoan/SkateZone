export const DEFAULT_LAT = -27.5956;
export const DEFAULT_LNG = -48.6191;

// Pistas e eventos vêm da API (GET /tracks e GET /events). Dados de exemplo para
// desenvolvimento local ficam em aws-sam/seed.py.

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