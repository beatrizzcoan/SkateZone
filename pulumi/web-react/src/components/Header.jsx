import { GoogleLogin } from "@react-oauth/google";

export default function Header({
  activeTab,
  setActiveTab,
  tracksCount,
  eventsCount,
  user,
  onOpenCreateModal,
  onOpenProfile,
  onFetchHistory,
  onLogout,
  onGoogleSuccess,
  setStatusMsg
}) {
  return (
    <header className="skatezone-header">
      <div className="header-brand">
        <div className="logo-badge">SZ</div>
        <div>
          <h1>SkateZone</h1>
          <p>Plataforma da Comunidade de Skate — Grande Florianópolis</p>
        </div>
      </div>

      <nav className="header-tabs">
        <button
          type="button"
          className={`tab-btn ${activeTab === "tracks" ? "active" : ""}`}
          onClick={() => setActiveTab("tracks")}
        >
          🛹 Pistas e Spots ({tracksCount})
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === "events" ? "active" : ""}`}
          onClick={() => setActiveTab("events")}
        >
          🏆 Agenda de Eventos ({eventsCount})
        </button>
      </nav>

      <div className="header-actions">
        {activeTab === "tracks" ? (
          <button type="button" className="btn-create-track" onClick={onOpenCreateModal}>
            + Nova Pista
          </button>
        ) : (
          <button
            type="button"
            className="btn-create-track"
            style={{ background: "#3b82f6" }}
            onClick={onOpenCreateModal}
          >
            + Novo Evento
          </button>
        )}

        {user ? (
          <div className="user-profile">
            {user.picture && <img src={user.picture} alt={user.name} className="user-avatar" />}
            <div className="user-info">
              <span className="user-name">{user.name}</span>
              <span className="user-role">{user.role === "admin" ? "Administrador" : "Skatista"}</span>
            </div>
            <button type="button" className="btn-sec" onClick={onOpenProfile}>Perfil</button>
            <button type="button" className="btn-sec" onClick={onFetchHistory}>Histórico</button>
            <button type="button" className="btn-logout" onClick={onLogout}>Sair</button>
          </div>
        ) : (
          <GoogleLogin onSuccess={onGoogleSuccess} onError={() => setStatusMsg("Falha no login")} />
        )}
      </div>
    </header>
  );
}