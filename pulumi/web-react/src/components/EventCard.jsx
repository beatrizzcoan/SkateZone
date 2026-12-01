export default function EventCard({ event, userId, canModify, onInterest, onOpenEdit, onDelete }) {
  const evId = event.id || event.event_id;
  const interestedList = event.interested_users || [];
  const isUserInterested = Boolean(userId && interestedList.some((u) => u.id === userId));

  return (
    <div className="info-card event-card">
      <div className="card-top">
        <span className="date-badge">📅 {event.date || event.data}</span>
        <h3>{event.name || event.titulo}</h3>
        <p className="address-text">📍 {event.location || event.local}</p>
        {event.description && <p className="desc-text">{event.description}</p>}
      </div>

      <div style={{ marginTop: "10px", paddingTop: "8px", borderTop: "1px solid #334155" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "6px" }}>
          <span style={{ fontSize: "11px", color: "#cbd5e1", fontWeight: "600" }}>
            👥 {interestedList.length} {interestedList.length === 1 ? "interessado" : "interessados"}
          </span>
        </div>

        {interestedList.length > 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: "4px", flexWrap: "wrap", marginBottom: "10px" }}>
            {interestedList.map((u, idx) => (
              <img
                key={u.id || idx}
                src={u.picture || "https://lh3.googleusercontent.com/a/default-user"}
                alt={u.name}
                title={u.name}
                style={{
                  width: "24px",
                  height: "24px",
                  borderRadius: "50%",
                  border: "1.5px solid #3b82f6",
                  objectFit: "cover"
                }}
              />
            ))}
          </div>
        )}

        <button
          type="button"
          className="btn-event-interest"
          style={{
            background: isUserInterested ? "#22c55e" : "#3b82f6",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: "6px"
          }}
          onClick={() => onInterest(evId)}
        >
          {isUserInterested ? "✓ Interesse Confirmado" : "Tenho Interesse"}
        </button>
      </div>

      {canModify && (
        <div style={{ display: "flex", gap: "6px", width: "100%", marginTop: "8px" }}>
          <button type="button" className="btn-card-edit" style={{ flex: 1 }} onClick={() => onOpenEdit(event)}>Editar</button>
          <button type="button" className="btn-card-del" style={{ flex: 1 }} onClick={() => onDelete(event)}>Excluir</button>
        </div>
      )}
    </div>
  );
}