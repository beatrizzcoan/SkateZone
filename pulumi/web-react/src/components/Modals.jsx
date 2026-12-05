import { useState } from "react";
import { formatRating } from "../utils/normalize";
import { EVENT_TYPES, TRACK_STRUCTURES } from "../utils/options";

function StructurePicker({ value, onChange }) {
  const toggle = (item) =>
    onChange(value.includes(item) ? value.filter((v) => v !== item) : [...value, item]);
  return (
    <div className="chip-picker" role="group" aria-label="Estrutura disponível">
      {TRACK_STRUCTURES.map((item) => (
        <label key={item} className={`chip-option${value.includes(item) ? " chip-option--on" : ""}`}>
          <input type="checkbox" checked={value.includes(item)} onChange={() => toggle(item)} />
          {item}
        </label>
      ))}
    </div>
  );
}

function EventTypeAndOrganizer({ type, setType, organizer, setOrganizer }) {
  return (
    <>
      <label>Tipo / Modalidade *</label>
      <select value={type} onChange={(e) => setType(e.target.value)}>
        {EVENT_TYPES.map((t) => (
          <option key={t} value={t}>{t}</option>
        ))}
      </select>

      <label>Organizador</label>
      <input type="text" value={organizer} onChange={(e) => setOrganizer(e.target.value)} maxLength={120} placeholder="Ex.: Associação de Skate de São José" />
    </>
  );
}

export default function Modals({
  activeModal,
  setActiveModal,
  saving = false,
  user,
  isAdmin = false,
  editCity,
  editName = "",
  setEditName,
  editPicture,
  setEditPicture,
  handleProfilePicture,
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
  trackFormImage,
  trackFormStructures = [],
  setTrackFormStructures,
  handleImageUpload,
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
  eventFormType = "Campeonato",
  setEventFormType,
  eventFormOrganizer = "",
  setEventFormOrganizer,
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
  handleRateTrack,
  detailImageUpload,
  handleDetailImageUpload,
  handleAddTrackImage,
  handleDeleteTrackImage,
  canDeleteImage,
  ratingImage,
  handleRatingImageUpload,
  handleDeleteRating,
  getUserId
}) {
  const [expandedImage, setExpandedImage] = useState(null);

  if (!activeModal && !expandedImage) return null;

  const getBadgeStyle = (actionType) => {
    if (actionType?.includes("Exclu")) {
      return { background: "var(--red)", color: "var(--paper)" };
    }
    if (actionType?.includes("Atualiz") || actionType?.includes("Edit")) {
      return { background: "var(--red)", color: "var(--paper)" };
    }
    if (actionType?.includes("Cadastrad") || actionType?.includes("Criad") || actionType?.includes("Enviad")) {
      return { background: "var(--ok)", color: "var(--paper)" };
    }
    return { background: "var(--line-strong)", color: "var(--muted)" };
  };

  const currentUserId = getUserId ? getUserId() : (user?.id || user?.user_id || user?.sub || "");

  return (
    <>
      {/* LIGHTBOX / ZOOM DA FOTO (Z-INDEX 99999 PARA FICAR NA FRENTE DE TUDO) */}
      {expandedImage && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            width: "100vw",
            height: "100vh",
            backgroundColor: "rgba(0, 0, 0, 0.9)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 99999,
            padding: "20px"
          }}
          onClick={() => setExpandedImage(null)}
        >
          <div style={{ position: "relative", maxWidth: "90vw", maxHeight: "90vh" }} onClick={(e) => e.stopPropagation()}>
            <img
              src={expandedImage}
              alt="Visualização em tamanho real"
              style={{ maxWidth: "100%", maxHeight: "85vh", borderRadius: "10px", objectFit: "contain", display: "block" }}
            />
            <button
              type="button"
              onClick={() => setExpandedImage(null)}
              style={{
                position: "absolute",
                top: "-15px",
                right: "-15px",
                background: "var(--red)",
                color: "#fff",
                border: "2px solid #fff",
                borderRadius: "50%",
                width: "32px",
                height: "32px",
                cursor: "pointer",
                fontWeight: "bold",
                fontSize: "14px",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                boxShadow: "0 4px 6px rgba(0,0,0,0.3)"
              }}
            >
              ✕
            </button>
          </div>
        </div>
      )}

      {activeModal === "profile" && (
        <div className="modal-overlay">
          <div className="modal-card">
            <h2>Gerenciar Perfil</h2>
            <div className="form-group">
              <label>Foto</label>
              <div className="profile-photo">
                {(editPicture ?? user?.picture) ? (
                  <img src={editPicture ?? user?.picture} alt="Sua foto de perfil" />
                ) : (
                  <span className="profile-photo-empty" aria-hidden="true">{(editName || user?.name || "?").trim().charAt(0).toUpperCase()}</span>
                )}
                <div className="profile-photo-actions">
                  <label className="btn btn-ghost profile-photo-upload">
                    Trocar foto
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleProfilePicture} />
                  </label>
                  {(editPicture ?? user?.picture) && (
                    <button type="button" className="btn btn-danger" onClick={() => setEditPicture("")}>Remover</button>
                  )}
                </div>
              </div>

              <label>Nome</label>
              <input type="text" value={editName} onChange={(e) => setEditName(e.target.value)} maxLength={80} placeholder="Como você quer aparecer" />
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
              <button type="button" className="btn-primary" onClick={handleSaveProfile} disabled={saving}>{saving ? "Salvando..." : "Salvar"}</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "history" && (
        <div className="modal-overlay">
          <div className="modal-card modal-wide" style={{ padding: "24px", borderRadius: "14px", background: "var(--ink)", color: "var(--paper)", maxWidth: "580px", width: "100%" }}>
            <h2 style={{ fontSize: "20px", fontWeight: "700", marginBottom: "4px", color: "var(--paper)" }}>
              Meu Histórico de Atividades
            </h2>
            <p style={{ fontSize: "13px", color: "var(--muted)", marginTop: 0, marginBottom: "16px" }}>
              Log detalhado de todas as suas edições, criações, envios e exclusões no SkateZone
            </p>

            {userHistory.loading ? (
              <p style={{ fontSize: "13px", color: "var(--muted)" }}>Carregando histórico...</p>
            ) : userHistory.error ? (
              <p style={{ fontSize: "13px", color: "var(--red-text)" }}>Não foi possível carregar o histórico: {userHistory.error}</p>
            ) : (!userHistory.activities || userHistory.activities.length === 0) ? (
              <div style={{ background: "var(--panel-2)", padding: "20px", borderRadius: "10px", textAlign: "center", border: "1px solid var(--line-strong)" }}>
                <p style={{ fontSize: "14px", color: "var(--muted)", margin: 0 }}>Nenhuma atividade registrada ainda.</p>
                <small style={{ fontSize: "12px", color: "var(--muted-2)" }}>Suas interações e modificações serão listadas aqui.</small>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "10px", maxHeight: "340px", overflowY: "auto", paddingRight: "4px" }}>
                {userHistory.activities.map((act, idx) => (
                  <div key={act.id || idx} style={{ background: "var(--panel-2)", padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--line-strong)", display: "flex", alignItems: "center", gap: "12px" }}>
                    <div style={{ fontSize: "18px", width: "34px", height: "34px", background: "var(--ink)", borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
                      {act.icon}
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "3px" }}>
                        <span style={{ fontSize: "13px", fontWeight: "600", color: "var(--paper)" }}>{act.title}</span>
                        <span style={{ fontSize: "10px", fontWeight: "700", padding: "2px 8px", borderRadius: "4px", ...getBadgeStyle(act.type) }}>
                          {act.type}
                        </span>
                      </div>
                      {act.details && <p style={{ fontSize: "12px", color: "var(--muted)", margin: 0 }}>{act.details}</p>}
                      {act.when && <small style={{ fontSize: "11px", color: "var(--muted-2)" }}>{act.when}</small>}
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="modal-actions" style={{ marginTop: "20px", display: "flex", justifyContent: "flex-end" }}>
              <button type="button" className="btn-sec" style={{ padding: "8px 20px", background: "var(--line-strong)", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer", fontSize: "13px" }} onClick={() => setActiveModal(null)}>Fechar</button>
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

              <label>Estrutura disponível</label>
              <StructurePicker value={trackFormStructures} onChange={setTrackFormStructures} />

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
                  style={{ padding: "8px 12px", background: "var(--red)", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer", fontSize: "12px", whiteSpace: "nowrap" }}
                >
                  {geocodingLoading ? "Buscando..." : "🔍 Localizar"}
                </button>
              </div>

              <label style={{ marginTop: "10px" }}>Foto da Pista</label>
              <input type="file" accept="image/*" onChange={handleImageUpload} style={{ fontSize: "12px" }} />
              {trackFormImage && (
                <div style={{ marginTop: "8px", textAlign: "center" }}>
                  <img src={trackFormImage} alt="Preview da pista" style={{ width: "100%", maxHeight: "150px", objectFit: "cover", borderRadius: "6px", border: "1px solid #334155" }} />
                </div>
              )}
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-success" onClick={handleCreateTrack} disabled={saving}>{saving ? "Enviando..." : "Cadastrar Pista"}</button>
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

              <EventTypeAndOrganizer type={eventFormType} setType={setEventFormType} organizer={eventFormOrganizer} setOrganizer={setEventFormOrganizer} />

              <label>Local / Pista *</label>
              <input type="text" value={eventFormLocation} onChange={(e) => setEventFormLocation(e.target.value)} placeholder="Ex.: Pista Beira-Mar de São José" required />

              <label>Descrição *</label>
              <textarea value={eventFormDesc} onChange={(e) => setEventFormDesc(e.target.value)} placeholder="Detalhes da premiação, categorias..." rows="3" required></textarea>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" style={{ background: "var(--red)" }} onClick={handleCreateEvent} disabled={saving}>{saving ? "Enviando..." : "Cadastrar Evento"}</button>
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

              <EventTypeAndOrganizer type={eventFormType} setType={setEventFormType} organizer={eventFormOrganizer} setOrganizer={setEventFormOrganizer} />

              <label>Local / Pista *</label>
              <input type="text" value={eventFormLocation} onChange={(e) => setEventFormLocation(e.target.value)} required />

              <label>Descrição *</label>
              <textarea value={eventFormDesc} onChange={(e) => setEventFormDesc(e.target.value)} rows="3" required></textarea>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" onClick={handleUpdateEvent} disabled={saving}>{saving ? "Salvando..." : "Salvar Alterações"}</button>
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

              <label>Estrutura disponível</label>
              <StructurePicker value={trackFormStructures} onChange={setTrackFormStructures} />
              <label>Endereço / Referência *</label>
              <input type="text" value={trackFormAddress} onChange={(e) => setTrackFormAddress(e.target.value)} required />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-sec" onClick={() => setActiveModal(null)}>Cancelar</button>
              <button type="button" className="btn-primary" onClick={handleUpdateTrack} disabled={saving}>{saving ? "Salvando..." : "Salvar Alterações"}</button>
            </div>
          </div>
        </div>
      )}

      {activeModal === "track_details" && selectedTrack && (
        <div className="modal-overlay">
          <div className="modal-card modal-wide" style={{ padding: "24px", borderRadius: "14px", background: "var(--ink)", color: "var(--paper)" }}>
            
            {/* CABEÇALHO DA PISTA */}
            <div className="modal-header-flex" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "16px" }}>
              <div>
                <span style={{ fontSize: "11px", fontWeight: "700", textTransform: "uppercase", background: "var(--paper)", color: "var(--ink)", padding: "3px 8px", borderRadius: "4px", letterSpacing: "0.5px" }}>
                  {selectedTrack.type || selectedTrack.tipo || "Street"}
                </span>
                <h2 style={{ fontSize: "20px", fontWeight: "700", marginTop: "8px", marginBottom: "4px", color: "var(--paper)" }}>
                  {selectedTrack.name || selectedTrack.nome}
                </h2>
                <p style={{ fontSize: "13px", color: "var(--muted)", margin: 0, display: "flex", alignItems: "center", gap: "4px" }}>
                  📍 {selectedTrack.address || selectedTrack.endereco}
                </p>
                <p className={`card-rating${selectedTrack.ratingsCount ? "" : " card-rating--empty"}`} style={{ marginTop: "6px" }}>
                  {formatRating(selectedTrack)}
                </p>
                {selectedTrack.structures?.length > 0 && (
                  <ul className="structure-tags" aria-label="Estrutura disponível">
                    {selectedTrack.structures.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                )}
              </div>
              
              {canModifyItem(selectedTrack) && (
                <div className="action-btns-mini" style={{ display: "flex", gap: "6px" }}>
                  <button type="button" className="btn-edit" style={{ padding: "6px 12px", fontSize: "12px", background: "var(--line-strong)", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer" }} onClick={() => handleOpenEditTrack(selectedTrack)}>Editar</button>
                  <button type="button" className="btn-del" style={{ padding: "6px 12px", fontSize: "12px", background: "var(--red)", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer" }} onClick={() => handleDeleteTrack(selectedTrack)}>Excluir</button>
                </div>
              )}
            </div>

            {/* SEÇÃO GALERIA DE FOTOS */}
            <div style={{ background: "var(--panel-2)", padding: "16px", borderRadius: "10px", marginBottom: "20px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
                <h3 style={{ fontSize: "14px", fontWeight: "600", margin: 0, color: "var(--paper)", display: "flex", alignItems: "center", gap: "6px" }}>
                  📷 Galeria de Fotos
                </h3>
              </div>

              {(!selectedTrack.images || selectedTrack.images.length === 0) ? (
                <p style={{ fontSize: "13px", color: "var(--muted)", fontStyle: "italic", margin: "0 0 12px 0" }}>Nenhuma foto enviada para esta pista ainda.</p>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))", gap: "10px", marginBottom: "12px", maxHeight: "180px", overflowY: "auto", paddingRight: "4px" }}>
                  {selectedTrack.images.map((imgObj, idx) => {
                    const imgUrl = typeof imgObj === "string" ? imgObj : imgObj.url;
                    const canDelete = canDeleteImage(imgObj, selectedTrack);

                    return (
                      <div key={imgObj.id || imgUrl || idx} style={{ position: "relative", borderRadius: "8px", overflow: "hidden", border: "1px solid var(--line-strong)", cursor: "pointer" }}>
                        <img
                          src={imgUrl}
                          alt={`Foto ${idx + 1}`}
                          style={{ width: "100%", height: "90px", objectFit: "cover", display: "block" }}
                          onClick={() => setExpandedImage(imgUrl)}
                        />
                        {canDelete && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteTrackImage(imgObj);
                            }}
                            title="Excluir foto"
                            style={{
                              position: "absolute",
                              top: "4px",
                              right: "4px",
                              background: "rgba(239, 68, 68, 0.85)",
                              color: "#fff",
                              border: "none",
                              borderRadius: "50%",
                              width: "22px",
                              height: "22px",
                              cursor: "pointer",
                              fontSize: "12px",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              zIndex: 2
                            }}
                          >
                            ✕
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {/* UPLOAD DE FOTO GALERIA */}
              {user ? (
                <div style={{ marginTop: "8px" }}>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", background: "var(--line-strong)", color: "var(--paper)", padding: "8px 12px", borderRadius: "6px", fontSize: "12px", cursor: "pointer", fontWeight: "500" }}>
                    📤 Escolher imagem
                    <input type="file" accept="image/*" onChange={handleDetailImageUpload} style={{ display: "none" }} />
                  </label>
                  
                  {detailImageUpload && (
                    <div style={{ display: "flex", alignItems: "center", gap: "10px", marginTop: "10px" }}>
                      <span style={{ fontSize: "12px", color: "var(--ok)", fontWeight: "500" }}>✓ Imagem selecionada</span>
                      <button
                        type="button"
                        style={{ padding: "6px 14px", fontSize: "12px", background: "var(--paper)", color: "var(--ink)", border: "none", borderRadius: "6px", cursor: "pointer", fontWeight: "600" }}
                        onClick={handleAddTrackImage}
                        disabled={saving}
                      >
                        {saving ? "Enviando..." : "Enviar Foto"}
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <p style={{ fontSize: "12px", color: "var(--muted-2)", margin: 0 }}>Faça login para adicionar fotos a esta pista.</p>
              )}
            </div>

            {/* SEÇÃO AVALIAÇÕES */}
            <div style={{ marginBottom: "20px" }}>
              <h3 style={{ fontSize: "15px", fontWeight: "600", color: "var(--paper)", marginBottom: "12px" }}>
                Comentários e Avaliações
              </h3>

              {ratingsLoading ? (
                <p style={{ fontSize: "13px", color: "var(--muted)" }}>Carregando avaliações...</p>
              ) : trackRatings.length === 0 ? (
                <p style={{ fontSize: "13px", color: "var(--muted)", fontStyle: "italic" }}>Nenhuma avaliação cadastrada ainda. Seja o primeiro a opinar!</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "10px", maxHeight: "220px", overflowY: "auto", paddingRight: "4px" }}>
                  {trackRatings.map((item, idx) => {
                    const isMyComment = currentUserId && item.user_id && currentUserId === item.user_id;
                    const canDeleteRating = isMyComment || isAdmin;

                    return (
                      <div key={item.user_id || idx} style={{ background: "var(--panel-2)", padding: "12px", borderRadius: "8px", border: "1px solid var(--line-strong)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: item.comment ? "6px" : "0" }}>
                          <span style={{ fontSize: "13px", fontWeight: "600", color: "var(--paper)" }}>{item.user_name || "Skatista"}</span>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                            <span style={{ fontSize: "13px", color: "var(--paper)" }}>{"★".repeat(Number(item.rating) || 5)}</span>
                            {canDeleteRating && (
                              <button
                                type="button"
                                onClick={() => handleDeleteRating(item)}
                                title={isMyComment ? "Excluir minha avaliação" : "Excluir avaliação (admin)"}
                                style={{ background: "transparent", border: "none", color: "var(--red-text)", cursor: "pointer", fontSize: "14px", padding: "0 2px" }}
                              >
                                🗑️
                              </button>
                            )}
                          </div>
                        </div>

                        {item.comment && <p style={{ fontSize: "13px", color: "var(--text-2)", margin: 0 }}>"{item.comment}"</p>}

                        {item.image_url && (
                          <div style={{ marginTop: "8px" }}>
                            <img
                              src={item.image_url}
                              alt="Foto da avaliação"
                              style={{ width: "80px", height: "80px", objectFit: "cover", borderRadius: "6px", cursor: "pointer", border: "1px solid var(--line-strong)" }}
                              onClick={() => setExpandedImage(item.image_url)}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* FORMULÁRIO DE AVALIAÇÃO COM BOTÃO DE FOTO ESTILIZADO */}
            <div style={{ background: "var(--panel-2)", padding: "16px", borderRadius: "10px", marginBottom: "16px" }}>
              <h3 style={{ fontSize: "14px", fontWeight: "600", color: "var(--paper)", marginTop: 0, marginBottom: "12px" }}>
                Avaliar Pista
              </h3>

              {user ? (
                <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                  <div>
                    <label style={{ fontSize: "12px", color: "var(--muted)", display: "block", marginBottom: "4px" }}>Nota (1 a 5 estrelas)</label>
                    <select
                      value={ratingScore}
                      onChange={(e) => setRatingScore(e.target.value)}
                      style={{ width: "100%", padding: "8px 10px", background: "var(--ink)", color: "#fff", border: "1px solid var(--line-strong)", borderRadius: "6px", fontSize: "13px" }}
                    >
                      <option value="5">⭐⭐⭐⭐⭐ (5/5)</option>
                      <option value="4">⭐⭐⭐⭐ (4/5)</option>
                      <option value="3">⭐⭐⭐ (3/5)</option>
                      <option value="2">⭐⭐ (2/5)</option>
                      <option value="1">⭐ (1/5)</option>
                    </select>
                  </div>

                  <div>
                    <label style={{ fontSize: "12px", color: "var(--muted)", display: "block", marginBottom: "4px" }}>Comentário</label>
                    <textarea
                      value={ratingComment}
                      onChange={(e) => setRatingComment(e.target.value)}
                      placeholder="Como está o piso e os obstáculos?"
                      rows="2"
                      style={{ width: "100%", padding: "8px 10px", background: "var(--ink)", color: "#fff", border: "1px solid var(--line-strong)", borderRadius: "6px", fontSize: "13px", resize: "vertical" }}
                    ></textarea>
                  </div>

                  <div>
                    <label style={{ fontSize: "12px", color: "var(--muted)", display: "block", marginBottom: "6px" }}>Anexar foto à avaliação (Opcional)</label>
                    <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", background: "var(--line-strong)", color: "var(--paper)", padding: "8px 12px", borderRadius: "6px", fontSize: "12px", cursor: "pointer", fontWeight: "500" }}>
                      📷 Anexar foto
                      <input type="file" accept="image/*" onChange={handleRatingImageUpload} style={{ display: "none" }} />
                    </label>

                    {ratingImage && (
                      <div style={{ display: "flex", alignItems: "center", gap: "10px", marginTop: "8px" }}>
                        <img src={ratingImage} alt="Preview da foto do comentário" style={{ width: "50px", height: "50px", objectFit: "cover", borderRadius: "6px", border: "1px solid var(--line-strong)" }} />
                        <span style={{ fontSize: "12px", color: "var(--ok)", fontWeight: "500" }}>✓ Foto anexada</span>
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={handleRateTrack}
                    disabled={saving}
                    style={{ width: "100%", padding: "10px", background: "var(--paper)", color: "var(--ink)", border: "none", borderRadius: "6px", fontWeight: "700", fontSize: "13px", cursor: "pointer", marginTop: "4px" }}
                  >
                    {saving ? "Enviando..." : "Enviar Avaliação"}
                  </button>
                </div>
              ) : (
                <p style={{ fontSize: "12px", color: "var(--muted)", margin: 0 }}>Faça login com sua conta do Google para avaliar esta pista.</p>
              )}
            </div>

            <div className="modal-actions" style={{ display: "flex", justifyContent: "flex-end", marginTop: "12px" }}>
              <button
                type="button"
                onClick={() => setActiveModal(null)}
                style={{ padding: "8px 20px", background: "var(--line-strong)", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer", fontSize: "13px", fontWeight: "500" }}
              >
                Fechar
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}