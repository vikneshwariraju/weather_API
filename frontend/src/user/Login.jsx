import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../services/api";
import "./Auth.css";

function Login() {
  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    email: "",
    password: "",
  });

  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!formData.email.trim() || !formData.password) {
      setError("Please enter your email and password.");
      return;
    }

    try {
      setLoading(true);

      const response = await api.post("/api/v1/auth/login", {
        email: formData.email.trim().toLowerCase(),
        password: formData.password,
      });

      sessionStorage.setItem(
        "weatherhub_user",
        JSON.stringify(response.data.consumer)
      );

      // The server returns the developer's API key after a successful login
      sessionStorage.setItem(
        "weatherhub_api_key",
        response.data.api_key
      );

      navigate("/dashboard");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Login failed. Please check your email and password."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">

      <div className="auth-background-shape shape-one"></div>
      <div className="auth-background-shape shape-two"></div>

      <header className="auth-header">
        <Link to="/login" className="auth-brand">
          <div className="auth-brand-icon">W</div>
          <div>
            <h2>WeatherHub</h2>
            <span>Developer Portal</span>
          </div>
        </Link>

        <a
          href={`${api.defaults.baseURL}/docs`}
          target="_blank"
          rel="noreferrer"
          className="auth-header-link"
        >
          API Documentation ↗
        </a>
      </header>

      <main className="auth-main">

        <section className="auth-intro">
          <span className="auth-intro-tag">WEATHER DATA API PLATFORM</span>

          <h1>
            Build smarter
            <br />
            applications with
            <br />
            <span>WeatherHub API.</span>
          </h1>

          <p>
            Access reliable weather data and integrate powerful
            weather information into your applications.
          </p>

          <div className="auth-feature-list">
            <div><span>✓</span> Developer-friendly API</div>
            <div><span>✓</span> Secure API key authentication</div>
            <div><span>✓</span> Easy API documentation</div>
          </div>
        </section>

        <section className="auth-card">

          <div className="auth-card-icon">↗</div>

          <span className="auth-card-eyebrow">WELCOME BACK</span>
          <h2>Sign in to your account</h2>
          <p className="auth-card-description">
            Enter your registered email and password to continue.
          </p>

          {error && (
            <div className="auth-error">
              <span>!</span>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>

            <div className="auth-form-group">
              <label htmlFor="login-email">Email address</label>
              <input
                id="login-email"
                type="email"
                name="email"
                placeholder="you@example.com"
                value={formData.email}
                onChange={handleChange}
                autoComplete="email"
                required
              />
            </div>

            <div className="auth-form-group">
              <label htmlFor="login-password">Password</label>

              <div className="auth-password-wrapper">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Enter your password"
                  value={formData.password}
                  onChange={handleChange}
                  autoComplete="current-password"
                  required
                />

                <button
                  type="button"
                  className="auth-show-button"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>

              <small className="auth-input-hint">
                Use the password you chose when you requested access. Your API key appears on the dashboard after you sign in.
              </small>
            </div>

            <button
              type="submit"
              className="auth-submit-button"
              disabled={loading}
            >
              {loading ? "Signing in..." : "Sign in to Dashboard →"}
            </button>

          </form>

          <div className="auth-card-footer">
            Don't have API access?
            <Link to="/register"> Request access</Link>
          </div>

        </section>
      </main>

      <footer className="auth-footer">
        © 2026 WeatherHub API. Built for developers.
      </footer>

    </div>
  );
}

export default Login;