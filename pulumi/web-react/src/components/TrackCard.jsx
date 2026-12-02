export default function TrackCard({ track, canModify, onSelectDetails, onOpenEdit, onDelete }) {
  // Extrai a primeira imagem disponível da pista
  const getFirstImage = () => {
    if (track.images && track.images.length > 0) {
      const first = track.images[0];
      return typeof first === "string" ? first : first?.url;
    }
    return track.image_url || track.image || null;
  };

  const imageUrl = getFirstImage();

  return (
    <div className="info-card" style={{ display: "flex", flexDirection: "column", height: "100%", justifyContent: "space-between" }}>
      <div>
        {imageUrl ? (
          <div style={{ width: "100%", height: "140px", overflow: "hidden", borderRadius: "8px", marginBottom: "12px", background: "#0f172a" }}>
            <img
              src={imageUrl}
              alt=""
              onError={(e) => {
                e.target.onerror = null;
                e.target.style.display = "none";
              }}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
            />
          </div>
        ) : (
          <div style={{ width: "100%", height: "80px", background: "#1e293b", borderRadius: "8px", marginBottom: "12px", display: "flex", alignItems: "center", justifyContent: "center", color: "#64748b", fontSize: "12px" }}>
            <span>Sem foto</span>
          </div>
        )}

        <div className="card-top">
          <span className="type-badge">{track.type || track.tipo || "Street"}</span>
          <h3 style={{ marginTop: "6px", marginBottom: "4px" }}>{track.name || track.nome}</h3>
          <p className="address-text">📍 {track.address || track.endereco || "Grande Florianópolis"}</p>
        </div>
      </div>

      <div className="card-actions" style={{ marginTop: "16px" }}>
        <button type="button" className="btn-card-action" onClick={() => onSelectDetails(track)}>
          Ver Detalhes
        </button>

        {canModify && (
          <div style={{ display: "flex", gap: "6px", marginTop: "6px" }}>
            <button type="button" className="btn-card-edit" style={{ flex: 1 }} onClick={() => onOpenEdit(track)}>Editar</button>
            <button type="button" className="btn-card-del" style={{ flex: 1 }} onClick={() => onDelete(track)}>Excluir</button>
          </div>
        )}
      </div>
    </div>
  );
}