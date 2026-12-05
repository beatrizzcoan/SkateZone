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
    <header className="sz-header">
      <a className="sz-brand" href="/" aria-label="SkateZone, página inicial">
        <img src="/logo.png" alt="SkateZone" />
      </a>

      <nav className="sz-tabs" aria-label="Seções do site">
        <button
          type="button"
          className={`sz-tab ${activeTab === "tracks" ? "active" : ""}`}
          aria-current={activeTab === "tracks" ? "page" : undefined}
          onClick={() => setActiveTab("tracks")}
        >
          Pistas e spots <span className="sz-count">{tracksCount}</span>
        </button>
        <button
          type="button"
          className={`sz-tab ${activeTab === "events" ? "active" : ""}`}
          aria-current={activeTab === "events" ? "page" : undefined}
          onClick={() => setActiveTab("events")}
        >
          Agenda de eventos <span className="sz-count">{eventsCount}</span>
        </button>
      </nav>

      <div className="sz-actions">
        <button type="button" className="btn btn-red" onClick={onOpenCreateModal}>
          {activeTab === "tracks" ? "Nova pista" : "Novo evento"}
        </button>

        {user ? (
          <div className="sz-user">
            {user.picture ? (
              <img src={user.picture} alt="" />
            ) : (
              <span className="sz-user-initial" aria-hidden="true">{(user.name || "?").trim().charAt(0).toUpperCase()}</span>
            )}
            <div className="sz-user-info">
              <span className="sz-user-name">{user.name}</span>
              <span className="sz-user-role">{user.role === "admin" ? "Administrador" : "Skatista"}</span>
            </div>
            <button type="button" className="btn btn-sec" onClick={onOpenProfile}>Perfil</button>
            <button type="button" className="btn btn-sec" onClick={onFetchHistory}>Histórico</button>
            <button type="button" className="btn btn-logout" onClick={onLogout}>Sair</button>
          </div>
        ) : (
          <GoogleLogin onSuccess={onGoogleSuccess} onError={() => setStatusMsg("Falha no login")} theme="filled_black" shape="rectangular" />
        )}
      </div>
    </header>
  );
}
