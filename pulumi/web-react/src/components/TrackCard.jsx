import { trackTypeLabel } from "../utils/options";
import { formatDistance, formatRating } from "../utils/normalize";

export default function TrackCard({ track, distanceKm, canModify, onSelectDetails, onOpenEdit, onDelete }) {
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
    <article className="card">
      <div className="card-media">
        {imageUrl ? (
          <img
            src={imageUrl}
            alt=""
            onError={(e) => {
              e.target.onerror = null;
              e.target.style.display = "none";
            }}
          />
        ) : (
          <span>Sem foto</span>
        )}
      </div>

      <div className="card-body">
        <div className="card-badges">
          <span className="badge badge-type">{trackTypeLabel(track.type || track.tipo)}</span>
          {distanceKm != null && <span className="badge badge-distance">{formatDistance(distanceKm)}</span>}
        </div>
        <h3>{track.name || track.nome}</h3>
        <p className="card-meta">{track.address || track.endereco || "Grande Florianópolis"}</p>
        <p className={`card-rating${track.ratingsCount ? "" : " card-rating--empty"}`}>{formatRating(track)}</p>
        {track.structures?.length > 0 && (
          <ul className="structure-tags" aria-label="Estrutura disponível">
            {track.structures.slice(0, 4).map((item) => (
              <li key={item}>{item}</li>
            ))}
            {track.structures.length > 4 && <li className="structure-more">+{track.structures.length - 4}</li>}
          </ul>
        )}
      </div>

      <div className="card-actions">
        <button type="button" className="btn btn-light" onClick={() => onSelectDetails(track)}>
          Ver detalhes
        </button>
        {canModify && (
          <>
            <button type="button" className="btn btn-ghost" onClick={() => onOpenEdit(track)}>Editar</button>
            <button type="button" className="btn btn-danger" onClick={() => onDelete(track)}>Excluir</button>
          </>
        )}
      </div>
    </article>
  );
}
