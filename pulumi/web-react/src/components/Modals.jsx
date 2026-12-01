export default function Modals({
  activeModal,
  setActiveModal,
  user,
  editCity,
  setEditCity,
  editStance,
  setEditStance,
  handleSaveProfile,
  userHistory,
  trackFormName,
  setTrackFormName,
  trackFormType,
  setTrackFormType,
  trackFormAddress,
  setTrackFormAddress,
  handleGeocodeAddress,
  geocodingLoading,
  handleCreateTrack,
  handleUpdateTrack,
  eventFormName,
  setEventFormName,
  eventFormDate,
  setEventFormDate,
  eventFormLocation,
  setEventFormLocation,
  eventFormDesc,
  setEventFormDesc,
  handleCreateEvent,
  handleUpdateEvent,
  selectedTrack,
  trackRatings = [],
  ratingsLoading = false,
  canModifyItem,
  handleOpenEditTrack,
  handleDeleteTrack,
  ratingScore,
  setRatingScore,
  ratingComment,
  setRatingComment,
  handleRateTrack
}) {
  if (!activeModal) return null;

  return (
    <>
      {activeModal === "profile" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Gerenciar Perfil</h2>
            <div className="form-group">
              <label>Nome</label>
              <input type="text" value={user?.name || ""} disabled className="input-disabled" />
              <label>Cidade / Estado</label>
              <input type="text" value={editCity} onChange={(e) => setEditCity(e.target.value)} placeholder="Ex.: São José - SC" />
              <label>Base (Stance)</label>
              <select value={editStance} onChange={(e) => setEditStance(e.target.value)}>
                <option value="goofy">Goofy (Pé direito na frente)</option>
                <option value="regular">Regular (Pé esquerdo na frente)</option>
              </select>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" onClick={handleSaveProfile}>Salvar</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "history" && (
        <div className="modal-overlay">
          <div className="modal-card modal-wide">
            <h2>Meu Histórico Pessoal</h2>
            {userHistory.loading ? (
              <p>Carregando histórico...</p>
            ) : (
              <div>
                <h3>Eventos Confirmados</h3>
                {userHistory.interestedEvents?.length === 0 ? (
                  <p className="muted">Nenhum evento registrado ainda.</p>
                ) : (
                  <ul>
                    {userHistory.interestedEvents.map((ev, idx) => (
                      <li key={idx}><strong>{ev.name}</strong> — {ev.date} ({ev.location})</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Fechar</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "new_track" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Cadastrar nova pista</h2>
            <div className="form-group">
              <label>Nome da Pista / Spot *</label>
              <input type="text" value={trackFormName} onChange={(e) => setTrackFormName(e.target.value)} placeholder="Ex.: Skatepark Beira-Mar" required />
              
              <label>Tipo / Modalidade *</label>
              <select value={trackFormType} onChange={(e) => setTrackFormType(e.target.value)}>
                <option value="Street">Street</option>
                <option value="Park">Park / Bowl</option>
                <option value="Mini Ramp">Mini Ramp</option>
                <option value="Plaza">Plaza</option>
              </select>

              <label>Endereço / Referência *</label>
              <div style={{ display: "flex", gap: "8px" }}>
                <input
                  type="text"
                  value={trackFormAddress}
                  onChange={(e) => setTrackFormAddress(e.target.value)}
                  onBlur={handleGeocodeAddress}
                  placeholder="Ex.: Av. Beira-Mar de São José, São José"
                  style={{ flex: 1 }}
                  required
                />
                <button
                  type="button"
                  onClick={handleGeocodeAddress}
                  disabled={geocodingLoading}
                  style={{ padding: "8px 12px", background: "#3b82f6", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer", fontSize: "12px", whiteSpace: "nowrap" }}
                >
                  {geocodingLoading ? "Buscando..." : "🔍 Localizar"}
                </button>
              </div>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-success" onClick={handleCreateTrack}>Cadastrar Pista</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "new_event" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Cadastrar novo evento</h2>
            <div className="form-group">
              <label>Nome do Evento / Campeonato *</label>
              <input type="text" value={eventFormName} onChange={(e) => setEventFormName(e.target.value)} placeholder="Ex.: Best Trick Beira-Mar" required />
              
              <label>Data *</label>
              <input type="date" value={eventFormDate} onChange={(e) => setEventFormDate(e.target.value)} required />

              <label>Local / Pista *</label>
              <input type="text" value={eventFormLocation} onChange={(e) => setEventFormLocation(e.target.value)} placeholder="Ex.: Pista Beira-Mar de São José" required />

              <label>Descrição *</label>
              <textarea value={eventFormDesc} onChange={(e) => setEventFormDesc(e.target.value)} placeholder="Detalhes da premiação, categorias..." rows="3" required></textarea>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" style={{ background: "#3b82f6" }} onClick={handleCreateEvent}>Cadastrar Evento</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "edit_event" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Editar Evento</h2>
            <div className="form-group">
              <label>Nome do Evento *</label>
              <input type="text" value={eventFormName} onChange={(e) => setEventFormName(e.target.value)} required />

              <label>Data *</label>
              <input type="date" value={eventFormDate} onChange={(e) => setEventFormDate(e.target.value)} required />

              <label>Local / Pista *</label>
              <input type="text" value={eventFormLocation} onChange={(e) => setEventFormLocation(e.target.value)} required />

              <label>Descrição *</label>
              <textarea value={eventFormDesc} onChange={(e) => setEventFormDesc(e.target.value)} rows="3" required></textarea>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" onClick={handleUpdateEvent}>Salvar Alterações</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "edit_track" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Editar Pista</h2>
            <div className="form-group">
              <label>Nome da Pista *</label>
              <input type="text" value={trackFormName} onChange={(e) => setTrackFormName(e.target.value)} required />
              <label>Tipo / Modalidade *</label>
              <select value={trackFormType} onChange={(e) => setTrackFormType(e.target.value)}>
                <option value="Street">Street</option>
                <option value="Park">Park / Bowl</option>
                <option value="Mini Ramp">Mini Ramp</option>
                <option value="Plaza">Plaza</option>
              </select>
              <label>Endereço / Referência *</label>
              <input type="text" value={trackFormAddress} onChange={(e) => setTrackFormAddress(e.target.value)} required />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" onClick={handleUpdateTrack}>Salvar Alterações</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "track_details" && selectedTrack && (
        <div className="modal-overlay">
          <div className="modal-card modal-wide">
            <div className="modal-header-flex">
              <div>
                <h2>{selectedTrack.name || selectedTrack.nome}</h2>
                <p className="muted">{selectedTrack.type || selectedTrack.tipo || "Street"} • {selectedTrack.address || selectedTrack.endereco}</p>
              </div>
              
              {canModifyItem(selectedTrack) && (
                <div className="action-btns-mini">
                  <button type="button" className="btn-edit" onClick={() => handleOpenEditTrack(selectedTrack)}>Editar</button>
                  <button type="button" className="btn-del" onClick={() => handleDeleteTrack(selectedTrack)}>Excluir</button>
                </div>
              )}
            </div>

            <hr className="divider" />

            <h3>Comentários e Avaliações</h3>
            {ratingsLoading ? (
              <p className="muted">Carregando comentários...</p>
            ) : trackRatings.length === 0 ? (
              <p className="muted" style={{ marginBottom: "16px" }}>Nenhuma avaliação cadastrada ainda para esta pista. Seja o primeiro a comentar!</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "10px", maxHeight: "200px", overflowY: "auto", marginBottom: "16px" }}>
                {trackRatings.map((item, idx) => (
                  <div key={idx} style={{ background: "#1e293b", padding: "10px", borderRadius: "8px", border: "1px solid #334155" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "4px" }}>
                      <strong style={{ fontSize: "13px", color: "#f8fafc" }}>{item.user_name || "Skatista"}</strong>
                      <span style={{ fontSize: "12px", color: "#f39c12" }}>{"⭐".repeat(Number(item.rating) || 5)}</span>
                    </div>
                    {item.comment && <p style={{ fontSize: "12px", color: "#cbd5e1", margin: 0 }}>"{item.comment}"</p>}
                  </div>
                ))}
              </div>
            )}

            <hr className="divider" />

            <h3>Avaliar Pista</h3>
            {user ? (
              <div className="form-group">
                <label>Nota (1 a 5 estrelas)</label>
                <select value={ratingScore} onChange={(e) => setRatingScore(e.target.value)}>
                  <option value="5">⭐⭐⭐⭐⭐ (5/5)</option>
                  <option value="4">⭐⭐⭐⭐ (4/5)</option>
                  <option value="3">⭐⭐⭐ (3/5)</option>
                  <option value="2">⭐⭐ (2/5)</option>
                  <option value="1">⭐ (1/5)</option>
                </select>
                <label>Comentário</label>
                <textarea value={ratingComment} onChange={(e) => setRatingComment(e.target.value)} placeholder="Como está o piso e os obstáculos?" rows="3"></textarea>
                <button type="button" className="btn-primary" onClick={handleRateTrack}>Enviar Avaliação</button>
              </div>
            ) : (
              <p className="muted">Faça login com sua conta do Google para avaliar esta pista.</p>
            )}

            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Fechar</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}