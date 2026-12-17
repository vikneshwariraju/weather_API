
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./UserDashboard.css";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

function UserDashboard() {
  const navigate = useNavigate();

  const [user, setUser] = useState(null);
  const [apiKey, setApiKey] = useState("");
  const [copied, setCopied] = useState(false);
  const [activePage, setActivePage] = useState("Overview");

  useEffect(() => {
    const storedUser = sessionStorage.getItem("weatherhub_user");
    const storedKey = sessionStorage.getItem("weatherhub_api_key");

    if (!storedUser || !storedKey) {
      navigate("/login");
      return;
    }

    try {
      setUser(JSON.parse(storedUser));
      setApiKey(storedKey);
    } catch {
      sessionStorage.clear();
      navigate("/login");
    }
  }, [navigate]);

  const copyApiKey = async () => {
    try {
      await navigator.clipboard.writeText(apiKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      alert("Unable to copy API key. Please copy it manually.");
    }
  };

  const logout = () => {
    sessionStorage.removeItem("weatherhub_user");
    sessionStorage.removeItem("weatherhub_api_key");
    navigate("/login");
  };

  if (!user || !apiKey) {
    return <div className="dashboard-loading">Loading dashboard...</div>;
  }

  const userName = user.name || "Developer";

  return (
    <div className="developer-layout">

      {/* SIDEBAR */}
      <aside className="developer-sidebar">

        <div className="developer-brand">
          <div className="developer-brand-icon">W</div>
          <div>
            <h2>WeatherHub</h2>
            <p>Developer Portal</p>
          </div>
        </div>

        <div className="developer-nav-label">WORKSPACE</div>

        <nav className="developer-nav">
          <button
            className={activePage === "Overview" ? "selected" : ""}
            onClick={() => setActivePage("Overview")}
          >
            <span>▦</span> Overview
          </button>

          <button
            className={activePage === "API Access" ? "selected" : ""}
            onClick={() => setActivePage("API Access")}
          >
            <span>⌘</span> API Access
          </button>

          <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
            <span>▤</span> Documentation
          </a>
        </nav>

        <div className="developer-sidebar-bottom">
          <div className="developer-online-dot"></div>
          API Service Online
          <p>WeatherHub API v1.0</p>
        </div>

      </aside>

      {/* MAIN CONTENT */}
      <main className="developer-main">

        {/* TOPBAR */}
        <header className="developer-topbar">
          <div>
            <span className="topbar-label">DEVELOPER WORKSPACE</span>
            <h3>My Dashboard</h3>
          </div>

          <div className="developer-user">
            <div className="developer-avatar">
              {userName.charAt(0).toUpperCase()}
            </div>

            <div className="developer-user-details">
              <strong>{userName}</strong>
              <span>{user.email}</span>
            </div>

            <button className="logout-button" onClick={logout}>
              Logout ↗
            </button>
          </div>
        </header>

        <div className="developer-content">

          {/* WELCOME */}
          <section className="developer-welcome">
            <div>
              <span className="welcome-tag">YOUR DEVELOPER ACCOUNT</span>
              <h1>Welcome back, {userName}!</h1>
              <p>
                Manage your WeatherHub API access and start building
                applications using weather data.
              </p>
            </div>

            <div className="welcome-decoration">☁</div>
          </section>

          {activePage === "Overview" && (
            <>
              {/* STATS */}
              <section className="developer-stats">

                <div className="developer-stat-card">
                  <div className="developer-stat-icon blue">⌘</div>
                  <span>API Provider</span>
                  <h2>WeatherHub</h2>
                  <p>Your API service</p>
                </div>

                <div className="developer-stat-card">
                  <div className="developer-stat-icon green">✓</div>
                  <span>Access Status</span>
                  <h2 className="status-approved">Approved</h2>
                  <p>Your API access is active</p>
                </div>

                <div className="developer-stat-card">
                  <div className="developer-stat-icon purple">⌁</div>
                  <span>API Version</span>
                  <h2>Version 1.0</h2>
                  <p>Current API version: v1</p>
                </div>

              </section>

              {/* API KEY */}
              <section className="developer-panel api-key-panel">

                <div className="developer-panel-heading">
                  <div>
                    <span className="panel-eyebrow">AUTHENTICATION</span>
                    <h2>Your API Key</h2>
                    <p>
                      Use this key to authenticate your API requests.
                    </p>
                  </div>

                  <div className="key-icon">🔐</div>
                </div>

                <div className="api-key-display">
                  <div className="key-prefix">API KEY</div>

                  <code>{apiKey}</code>

                  <button onClick={copyApiKey}>
                    {copied ? "✓ Copied" : "Copy Key"}
                  </button>
                </div>

                <div className="key-warning">
                  <span>⚠</span>
                  <p>
                    Keep your API key private. Never expose it in
                    public frontend code or public repositories.
                  </p>
                </div>

              </section>

              {/* API INFORMATION */}
              <section className="developer-panel">

                <div className="developer-panel-heading">
                  <div>
                    <span className="panel-eyebrow">SERVICE DETAILS</span>
                    <h2>API Information</h2>
                    <p>Details required to integrate WeatherHub.</p>
                  </div>
                </div>

                <div className="api-info-grid">

                  <div className="api-info-item">
                    <span>API Provider</span>
                    <strong>WeatherHub</strong>
                  </div>

                  <div className="api-info-item">
                    <span>API Version</span>
                    <strong>v1</strong>
                  </div>

                  <div className="api-info-item">
                    <span>Authentication</span>
                    <strong>X-API-Key</strong>
                  </div>

                  <div className="api-info-item">
                    <span>API Base URL</span>
                    <strong>{API_BASE_URL}</strong>
                  </div>

                </div>

              </section>

              {/* DOCUMENTATION */}
              <section className="documentation-banner">
                <div className="documentation-icon">{"</>"}</div>

                <div>
                  <h2>Ready to integrate?</h2>
                  <p>
                    Explore API endpoints, request parameters and
                    response examples in the documentation.
                  </p>
                </div>

                <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
                  Explore API Docs →
                </a>
              </section>
            </>
          )}

          {activePage === "API Access" && (
            <section className="developer-panel">
              <span className="panel-eyebrow">API CREDENTIALS</span>
              <h2>API Access</h2>
              <p className="api-access-description">
                Your approved WeatherHub API credential.
              </p>

              <div className="api-key-display">
                <code>{apiKey}</code>
                <button onClick={copyApiKey}>
                  {copied ? "✓ Copied" : "Copy Key"}
                </button>
              </div>

              <div className="key-warning">
                <span>⚠</span>
                <p>Do not share your API key publicly.</p>
              </div>
            </section>
          )}

          <footer className="developer-footer">
            <span>© 2026 WeatherHub API</span>
            <span>Built for developers</span>
          </footer>

        </div>
      </main>
    </div>
  );
}

export default UserDashboard;
