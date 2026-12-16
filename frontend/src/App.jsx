
import { useState } from "react";
import api from "./services/api";
import "./App.css";

function App() {
  const [adminSecret, setAdminSecret] = useState("");
  const [connected, setConnected] = useState(false);
  const [activePage, setActivePage] = useState("Overview");

  const [consumers, setConsumers] = useState([]);
  const [apiKeys, setApiKeys] = useState([]);
  const [usage, setUsage] = useState(null);
  const [cities, setCities] = useState([]);

  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [generatedKey, setGeneratedKey] = useState("");

  const [form, setForm] = useState({
    name: "",
    email: "",
    organization: "",
  });

  const adminConfig = {
    headers: {
      "X-Admin-Secret": adminSecret,
    },
  };

  const loadPublicData = async () => {
    try {
      const response = await api.get("/api/v1/cities");
      setCities(response.data.cities || []);
    } catch (err) {
      console.error("Could not load cities:", err);
    }
  };

  const loadAdminData = async () => {
    setLoading(true);
    setError("");

    try {
      const [consumerResponse, keyResponse, usageResponse] =
        await Promise.all([
          api.get("/api/v1/consumers", adminConfig),
          api.get("/api/v1/api-keys", adminConfig),
          api.get("/api/v1/usage", adminConfig),
        ]);

      setConsumers(consumerResponse.data.consumers || []);
      setApiKeys(keyResponse.data.api_keys || []);
      setUsage(usageResponse.data);
      setConnected(true);
    } catch (err) {
      setConnected(false);
      setError(
        err.response?.data?.detail || err.message ||
        "Could not connect to admin API"
      );
    } finally {
      setLoading(false);
    }
  };

  const connectAdmin = async (e) => {
    e.preventDefault();

    if (!adminSecret.trim()) {
      setError("Please enter your admin secret.");
      return;
    }

    await loadAdminData();
  };

  const registerConsumer = async (e) => {
    e.preventDefault();
    setMessage("");
    setError("");

    try {
      await api.post(
        "/api/v1/consumers",
        form,
        adminConfig
      );

      setForm({
        name: "",
        email: "",
        organization: "",
      });

      setMessage("Consumer registered successfully.");
      await loadAdminData();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Could not register consumer."
      );
    }
  };

  const generateKey = async (consumerId) => {
    setMessage("");
    setError("");
    setGeneratedKey("");

    try {
      const response = await api.post(
        `/api/v1/consumers/${consumerId}/api-keys`,
        {},
        adminConfig
      );

      setGeneratedKey(response.data.api_key);
      setMessage("API key generated. Copy it now; it cannot be viewed again.");

      await loadAdminData();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Could not generate API key."
      );
    }
  };

  const revokeKey = async (keyId) => {
    const confirmed = window.confirm(
      "Are you sure you want to revoke this API key? The teammate using it will lose API access."
    );

    if (!confirmed) return;

    setMessage("");
    setError("");

    try {
      await api.delete(
        `/api/v1/api-keys/${keyId}`,
        adminConfig
      );

      setMessage("API key revoked successfully.");
      await loadAdminData();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Could not revoke API key."
      );
    }
  };

  const copyKey = async () => {
    try {
      await navigator.clipboard.writeText(generatedKey);
      setMessage("API key copied successfully.");
    } catch {
      setError("Could not copy automatically. Select and copy the key manually.");
    }
  };

  const copyBaseUrl = async () => {
    try {
      await navigator.clipboard.writeText(
        import.meta.env.VITE_API_BASE_URL
      );
      setMessage("API base URL copied.");
    } catch {
      setError("Could not copy the URL.");
    }
  };

  const activeKeys = apiKeys.filter((key) => key.is_active).length;
  const totalRequests = usage?.total_requests ?? 0;

  const navigation = [
    { name: "Overview", icon: "▦" },
    { name: "Consumers", icon: "♙" },
    { name: "API Keys", icon: "⚿" },
    { name: "Analytics", icon: "▥" },
    { name: "Request Logs", icon: "☷" },
    { name: "Documentation", icon: "▤" },
  ];

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">☀</div>
          <div>
            <h2>WeatherHub</h2>
            <p>Developer Portal</p>
          </div>
        </div>

        <p className="nav-label">WORKSPACE</p>

        <nav>
          {navigation.map((item) => (
            <button
              key={item.name}
              className={`nav-item ${
                activePage === item.name ? "active" : ""
              }`}
              onClick={() => setActivePage(item.name)}
            >
              <span>{item.icon}</span>
              {item.name}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <span className="status-dot"></span>
          Admin Portal
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace / <strong>{activePage}</strong>
          </div>
          <div className="admin-profile">
            <span className="profile-icon">A</span>
            <div>
              <strong>Admin</strong>
              <small>API Owner</small>
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          <section className="page-heading">
            <div>
              <span className="eyebrow">WEATHERHUB WORKSPACE</span>
              <h1>{activePage}</h1>
              <p>Manage and monitor your WeatherHub API service.</p>
            </div>

            <span className={`connection-status ${connected ? "connected" : ""}`}>
              ● {connected ? "Admin connected" : "Admin not connected"}
            </span>
          </section>

          {!connected ? (
            <section className="panel login-panel">
              <div className="large-icon">🔐</div>
              <h2>Admin Authentication</h2>
              <p>
                Enter your ADMIN_SECRET to manage consumers and API keys.
              </p>

              <form onSubmit={connectAdmin}>
                <label>Admin Secret</label>
                <input
                  type="password"
                  value={adminSecret}
                  onChange={(e) => setAdminSecret(e.target.value)}
                  placeholder="Enter your admin secret"
                  required
                />
                <button className="primary-button" disabled={loading}>
                  {loading ? "Connecting..." : "Connect Admin"}
                </button>
              </form>
            </section>
          ) : (
            <>
              <div className="toolbar">
                <span>Welcome, API Owner</span>
                <button
                  className="secondary-button"
                  onClick={loadAdminData}
                  disabled={loading}
                >
                  ↻ Refresh Data
                </button>
              </div>

              {activePage === "Overview" && (
                <>
                  <section className="stats-grid">
                    <StatCard
                      title="Total API Requests"
                      value={totalRequests}
                      description="All recorded requests"
                      icon="↗"
                    />
                    <StatCard
                      title="Registered Consumers"
                      value={consumers.length}
                      description="Registered developers"
                      icon="◎"
                    />
                    <StatCard
                      title="Active API Keys"
                      value={activeKeys}
                      description="Keys currently allowed"
                      icon="⚿"
                    />
                    <StatCard
                      title="Available Cities"
                      value={cities.length}
                      description="Configured locations"
                      icon="☀"
                    />
                  </section>

                  <div className="content-grid">
                    <section className="panel">
                      <h3>API Information</h3>
                      <InfoRow label="API Name" value="WeatherHub" />
                      <InfoRow label="Version" value="1.0.0" />
                      <InfoRow label="Framework" value="FastAPI" />
                      <InfoRow label="Weather Provider" value="Open-Meteo" />
                      <InfoRow label="Database" value="PostgreSQL" />
                      <InfoRow
                        label="Rate Limit"
                        value="10 requests / 60 seconds per key"
                      />
                    </section>

                    <section className="panel">
                      <h3>API Connection</h3>
                      <p className="muted">Your API base URL</p>
                      <div className="url-box">
                        <span>{import.meta.env.VITE_API_BASE_URL}</span>
                        <button onClick={copyBaseUrl}>Copy</button>
                      </div>
                      <h4>Supported Cities</h4>
                      <div className="city-list">
                        {cities.map((city) => (
                          <span className="city-chip" key={city}>
                            {city}
                          </span>
                        ))}
                      </div>
                    </section>
                  </div>

                  <section className="panel">
                    <div className="section-heading">
                      <div>
                        <h3>Recent API Requests</h3>
                        <p className="muted">Latest recorded activity</p>
                      </div>
                      <button
                        className="text-button"
                        onClick={() => setActivePage("Request Logs")}
                      >
                        View all
                      </button>
                    </div>
                    <RequestTable requests={usage?.recent_requests || []} />
                  </section>
                </>
              )}

              {activePage === "Consumers" && (
                <>
                  <section className="panel">
                    <h3>Register New Consumer</h3>
                    <p className="muted">
                      Add a teammate or organization before generating their API key.
                    </p>

                    <form className="consumer-form" onSubmit={registerConsumer}>
                      <div>
                        <label>Full Name</label>
                        <input
                          value={form.name}
                          onChange={(e) =>
                            setForm({ ...form, name: e.target.value })
                          }
                          placeholder="Enter name"
                          required
                        />
                      </div>

                      <div>
                        <label>Email</label>
                        <input
                          type="email"
                          value={form.email}
                          onChange={(e) =>
                            setForm({ ...form, email: e.target.value })
                          }
                          placeholder="Enter email"
                          required
                        />
                      </div>

                      <div>
                        <label>Organization</label>
                        <input
                          value={form.organization}
                          onChange={(e) =>
                            setForm({ ...form, organization: e.target.value })
                          }
                          placeholder="Optional"
                        />
                      </div>

                      <button className="primary-button">
                        + Register Consumer
                      </button>
                    </form>
                  </section>

                  <section className="panel">
                    <h3>Registered Consumers ({consumers.length})</h3>
                    <div className="table-wrapper">
                      <table>
                        <thead>
                          <tr>
                            <th>ID</th>
                            <th>Name</th>
                            <th>Email</th>
                            <th>Organization</th>
                            <th>Access</th>
                            <th>Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {consumers.map((consumer) => {
                            const hasActiveKey = apiKeys.some(
                              (key) =>
                                key.consumer_id === consumer.id &&
                                key.is_active
                            );

                            return (
                              <tr key={consumer.id}>
                                <td>#{consumer.id}</td>
                                <td>{consumer.name}</td>
                                <td>{consumer.email}</td>
                                <td>{consumer.organization || "—"}</td>
                                <td>
                                  <span className={`badge ${
                                    hasActiveKey ? "success" : "warning"
                                  }`}>
                                    {hasActiveKey ? "Has Access" : "No Active Key"}
                                  </span>
                                </td>
                                <td>
                                  <button
                                    className="small-button"
                                    onClick={() => generateKey(consumer.id)}
                                  >
                                    Generate Key
                                  </button>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                      {consumers.length === 0 && (
                        <p className="empty-state">No consumers registered yet.</p>
                      )}
                    </div>
                  </section>
                </>
              )}

              {activePage === "API Keys" && (
                <section className="panel">
                  <h3>API Key Management</h3>
                  <p className="muted">
                    View key prefixes and revoke access when necessary.
                    Full secret keys are never stored or displayed here.
                  </p>
                  <div className="table-wrapper">
                    <table>
                      <thead>
                        <tr>
                          <th>Key ID</th>
                          <th>Consumer</th>
                          <th>Key Prefix</th>
                          <th>Last Used</th>
                          <th>Status</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {apiKeys.map((key) => (
                          <tr key={key.id}>
                            <td>#{key.id}</td>
                            <td>{key.consumer_name}</td>
                            <td><code>{key.key_prefix}...</code></td>
                            <td>
                              {key.last_used_at
                                ? new Date(key.last_used_at).toLocaleString()
                                : "Never"}
                            </td>
                            <td>
                              <span className={`badge ${
                                key.is_active ? "success" : "danger"
                              }`}>
                                {key.is_active ? "Active" : "Revoked"}
                              </span>
                            </td>
                            <td>
                              {key.is_active && (
                                <button
                                  className="danger-button"
                                  onClick={() => revokeKey(key.id)}
                                >
                                  Revoke
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {apiKeys.length === 0 && (
                      <p className="empty-state">No API keys generated yet.</p>
                    )}
                  </div>
                </section>
              )}

              {activePage === "Analytics" && (
                <section className="panel">
                  <h3>Usage Analytics</h3>
                  <div className="analytics-total">
                    <span>Total API Requests</span>
                    <strong>{totalRequests}</strong>
                  </div>
                  <div className="table-wrapper">
                    <table>
                      <thead>
                        <tr>
                          <th>Consumer</th>
                          <th>Email</th>
                          <th>Total Requests</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(usage?.consumer_usage || []).map((item) => (
                          <tr key={item.consumer_id}>
                            <td>{item.consumer_name}</td>
                            <td>{item.email}</td>
                            <td>{item.total_requests}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {activePage === "Request Logs" && (
                <section className="panel">
                  <h3>Recent Request Logs</h3>
                  <p className="muted">
                    Monitor requests recorded by the API.
                  </p>
                  <RequestTable requests={usage?.recent_requests || []} />
                </section>
              )}

              {activePage === "Documentation" && (
                <section className="panel">
                  <h3>API Documentation</h3>
                  <p className="muted">
                    Explore the endpoints and test requests using FastAPI Swagger.
                  </p>
                  <a
                    className="primary-link"
                    href={`${import.meta.env.VITE_API_BASE_URL}/docs`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open Swagger Documentation ↗
                  </a>
                  <div className="endpoint-list">
                    <InfoRow label="GET" value="/api/v1/cities" />
                    <InfoRow label="GET" value="/api/v1/weather?city=chennai" />
                    <InfoRow label="GET" value="/api/v1/forecast?city=chennai" />
                  </div>
                </section>
              )}
            </>
          )}

          {generatedKey && (
            <div className="key-modal-backdrop">
              <div className="key-modal">
                <h2>API Key Generated</h2>
                <p>Copy this key now. You cannot retrieve the full key again.</p>
                <div className="generated-key">{generatedKey}</div>
                <button className="primary-button" onClick={copyKey}>
                  Copy API Key
                </button>
                <button
                  className="secondary-button"
                  onClick={() => setGeneratedKey("")}
                >
                  Close
                </button>
              </div>
            </div>
          )}

          {message && <div className="toast success-toast">{message}</div>}
          {error && <div className="toast error-toast">{String(error)}</div>}
        </div>
      </main>
    </div>
  );
}

function StatCard({ title, value, description, icon }) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <span>{title}</span>
        <span className="stat-icon">{icon}</span>
      </div>
      <h2>{value}</h2>
      <p>{description}</p>
    </div>
  );
}

function InfoRow({ label, value }) {
  return (
    <div className="info-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function RequestTable({ requests }) {
  return (
    <div className="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>Consumer ID</th>
            <th>API Key ID</th>
            <th>Endpoint</th>
            <th>Method</th>
            <th>Status Code</th>
            <th>Time</th>
          </tr>
        </thead>
        <tbody>
          {requests.map((request, index) => (
            <tr key={`${request.api_key_id}-${index}`}>
              <td>#{request.consumer_id}</td>
              <td>#{request.api_key_id}</td>
              <td>{request.endpoint}</td>
              <td>{request.method}</td>
              <td>
                <span className={`badge ${
                  request.status_code < 400 ? "success" : "danger"
                }`}>
                  {request.status_code}
                </span>
              </td>
              <td>
                {request.created_at
                  ? new Date(request.created_at).toLocaleString()
                  : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {requests.length === 0 && (
        <p className="empty-state">No API requests recorded yet.</p>
      )}
    </div>
  );
}

export default App;
