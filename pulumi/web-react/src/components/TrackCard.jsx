export default function TrackCard({ track, canModify, onSelectDetails, onOpenEdit, onDelete }) {
  return (
    <div className="info-card">
      <div className="card-top">
        <span className="type-badge">{track.type || track.tipo || "Street"}</span>
        <h3>{track.name || track.nome}</h3>
        <p className="address-text">📍 {track.address || track.endereco || "Grande Florianópolis"}</p>
      </div>

      <div className="card-actions">
        <button type="button" className="btn-card-action" onClick={() => onSelectDetails(track)}>
          Ver Detalhes
        </button>

        {canModify && (
          <>
            <button type="button" className="btn-card-edit" onClick={() => onOpenEdit(track)}>Editar</button>
            <button type="button" className="btn-card-del" onClick={() => onDelete(track)}>Excluir</button>
          </>
        )}
      </div>
    </div>
  );
}