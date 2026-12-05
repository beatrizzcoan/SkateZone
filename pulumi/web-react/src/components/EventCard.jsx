import { formatDistance } from "../utils/normalize";

const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

export default function EventCard({ event, distanceKm, userId, canModify, onInterest, onOpenEdit, onDelete }) {
  const evId = event.id || event.event_id;
  const interestedList = event.interested_users || [];
  // RNF06: visitantes recebem só a contagem; a lista vem apenas para quem está logado
  const interestedCount = Number.isFinite(Number(event.interested_count))
    ? Number(event.interested_count)
    : interestedList.length;
  const isUserInterested = Boolean(userId && interestedList.some((u) => u.id === userId));

  const rawDate = event.date || event.data || "";
  const parts = /^(\d{4})-(\d{2})-(\d{2})/.exec(rawDate);
  const day = parts ? String(Number(parts[3])) : null;
  const month = parts ? MONTHS[Number(parts[2]) - 1] : null;

  return (
    <article className="card card--event">
      <div className="card-body">
        <div className="event-head">
          <div className="event-date">
            {day ? (
              <>
                <span className="event-day">{day}</span>
                <span className="event-month">{month}</span>
              </>
            ) : (
              <span className="event-month">{rawDate || "Em breve"}</span>
            )}
          </div>
          <div className="event-info">
            <div className="card-badges">
              <span className="badge badge-type">{event.type || "Outro"}</span>
              {distanceKm != null && <span className="badge badge-distance">{formatDistance(distanceKm)}</span>}
            </div>
            <h3>{event.name || event.titulo}</h3>
            <p className="card-meta">{event.location || event.local}</p>
            {event.organizer && <p className="card-meta">Organização: {event.organizer}</p>}
          </div>
        </div>

        {event.description && <p className="card-desc">{event.description}</p>}

        <div className="event-people">
          {interestedList.length > 0 && (
            <div className="avatar-stack">
              {interestedList.slice(0, 6).map((u, idx) => (
                <img
                  key={u.id || idx}
                  src={u.picture || "https://lh3.googleusercontent.com/a/default-user"}
                  alt={u.name}
                  title={u.name}
                />
              ))}
            </div>
          )}
          <span>
            {interestedCount === 0
              ? "Seja o primeiro a marcar"
              : `${interestedCount} ${interestedCount === 1 ? "interessado" : "interessados"}`}
          </span>
        </div>
      </div>

      <div className="card-actions">
        <button
          type="button"
          className={`btn btn-block ${isUserInterested ? "btn-ghost" : "btn-red"}`}
          aria-pressed={isUserInterested}
          onClick={() => onInterest(evId)}
        >
          {isUserInterested ? "✓ Interesse confirmado" : "Tenho interesse"}
        </button>
        {canModify && (
          <>
            <button type="button" className="btn btn-ghost" onClick={() => onOpenEdit(event)}>Editar</button>
            <button type="button" className="btn btn-danger" onClick={() => onDelete(event)}>Excluir</button>
          </>
        )}
      </div>
    </article>
  );
}
