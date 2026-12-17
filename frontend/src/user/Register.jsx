
import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import "./Auth.css";

function Register() {
  const [formData, setFormData] = useState({
    name: "",
    email: "",
    organization: "",
    purpose: "",
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    try {
      setLoading(true);

      await api.post("/api/v1/access-requests", {
        ...formData,
        name: formData.name.trim(),
        email: formData.email.trim().toLowerCase(),
        organization: formData.organization.trim(),
        purpose: formData.purpose.trim(),
      });

      setSuccess(true);
    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        typeof detail === "string"
          ? detail
          : "Unable to submit your request. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  if (success) {
    return (
      <div className="auth-page">

        <header className="auth-header">
          <Link to="/login" className="auth-brand">
            <div className="auth-brand-icon">W</div>
            <div>
              <h2>WeatherHub</h2>
              <span>Developer Portal</span>
            </div>
          </Link>
        </header>

        <main className="auth-success-container">
          <section className="auth-card auth-success-card">
            <div className="success-icon">✓</div>

            <span className="auth-card-eyebrow">REQUEST SUBMITTED</span>

            <h2>You're one step closer!</h2>

            <p>
              Your WeatherHub API access request has been submitted
              successfully. Our administrator will review your request.
            </p>

            <div className="request-status-box">
              <span>Request status</span>
              <strong>Pending approval</strong>
            </div>

            <Link to="/login" className="auth-submit-button auth-link-button">
              Go to Login →
            </Link>

            <p className="auth-success-note">
              Once approved, you will receive your API key from the administrator.
            </p>
          </section>
        </main>

        <footer className="auth-footer">
          © 2026 WeatherHub API. Built for developers.
        </footer>

      </div>
    );
  }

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

        <div className="auth-header-text">
          Already have access?
          <Link to="/login"> Sign in</Link>
        </div>
      </header>

      <main className="auth-main register-main">

        <section className="auth-intro">
          <span className="auth-intro-tag">JOIN OUR DEVELOPER COMMUNITY</span>

          <h1>
            Start building
            <br />
            with <span>weather data.</span>
          </h1>

          <p>
            Request access to WeatherHub API and start integrating
            weather information into your applications.
          </p>

          <div className="auth-feature-list">
            <div><span>✓</span> Simple API integration</div>
            <div><span>✓</span> Developer documentation</div>
            <div><span>✓</span> Secure API access approval</div>
          </div>
        </section>

        <section className="auth-card register-card">

          <div className="auth-card-icon">+</div>

          <span className="auth-card-eyebrow">CREATE DEVELOPER ACCESS</span>
          <h2>Request API access</h2>
          <p className="auth-card-description">
            Tell us a little about yourself and how you plan to use the API.
          </p>

          {error && (
            <div className="auth-error">
              <span>!</span>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>

            <div className="auth-form-group">
              <label htmlFor="register-name">Full name</label>
              <input
                id="register-name"
                type="text"
                name="name"
                placeholder="Enter your full name"
                value={formData.name}
                onChange={handleChange}
                autoComplete="name"
                required
              />
            </div>

            <div className="auth-form-group">
              <label htmlFor="register-email">Email address</label>
              <input
                id="register-email"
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
              <label htmlFor="register-organization">
                Organization / Company
              </label>
              <input
                id="register-organization"
                type="text"
                name="organization"
                placeholder="Your company or organization"
                value={formData.organization}
                onChange={handleChange}
                required
              />
            </div>

            <div className="auth-form-group">
              <label htmlFor="register-purpose">
                How will you use WeatherHub API?
              </label>
              <textarea
                id="register-purpose"
                name="purpose"
                placeholder="Describe your application or project..."
                rows="3"
                value={formData.purpose}
                onChange={handleChange}
                required
              />
            </div>

            <button
              type="submit"
              className="auth-submit-button"
              disabled={loading}
            >
              {loading ? "Submitting request..." : "Submit Access Request →"}
            </button>

          </form>

          <div className="auth-card-footer">
            Already have an API key?
            <Link to="/login"> Sign in</Link>
          </div>

        </section>
      </main>

      <footer className="auth-footer">
        © 2026 WeatherHub API. Built for developers.
      </footer>

    </div>
  );
}

export default Register;
