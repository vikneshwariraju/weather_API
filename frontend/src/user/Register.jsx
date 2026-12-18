
import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import "../App.css";


function Register() {
  const [formData, setFormData] = useState({
    name: "",
    email: "",
    organization: "",
    purpose: "",
    password: ""
  });

  const [loading, setLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const handleChange = (e) => {
    const { name, value } = e.target;

    setFormData((previousData) => ({
      ...previousData,
      [name]: value
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    setLoading(true);
    setSuccessMessage("");
    setErrorMessage("");

    try {
      const response = await api.post(
        "/api/v1/access-requests",
        {
          name: formData.name.trim(),
          email: formData.email.trim(),
          organization: formData.organization.trim(),
          purpose: formData.purpose.trim(),
          password: formData.password
        }
      );

      setSuccessMessage(
        response.data.message ||
        "Access request submitted successfully!"
      );

      setFormData({
        name: "",
        email: "",
        organization: "",
        purpose: "",
        password: ""
      });

    } catch (error) {
      console.error("Registration error:", error);

      const detail = error.response?.data?.detail;

      if (Array.isArray(detail)) {
        setErrorMessage(
          detail.map((item) => item.msg).join(", ")
        );
      } else if (typeof detail === "string") {
        setErrorMessage(detail);
      } else if (detail?.message) {
        setErrorMessage(detail.message);
      } else {
        setErrorMessage(
          "Unable to submit your request. Please try again."
        );
      }

    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        background: "#f4f7ff",
        padding: "25px"
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: "450px",
          background: "#ffffff",
          padding: "30px",
          borderRadius: "18px",
          boxShadow: "0 8px 30px rgba(0,0,0,0.08)"
        }}
      >
        <h2 style={{ textAlign: "center", color: "#2563eb" }}>
          WeatherHub API
        </h2>

        <h3 style={{ textAlign: "center" }}>
          Request API Access
        </h3>

        <p style={{ textAlign: "center", color: "#777" }}>
          Register to start using WeatherHub API.
        </p>

        {successMessage && (
          <div
            style={{
              background: "#dcfce7",
              color: "#166534",
              padding: "12px",
              borderRadius: "8px",
              marginBottom: "15px"
            }}
          >
            {successMessage}
          </div>
        )}

        {errorMessage && (
          <div
            style={{
              background: "#fee2e2",
              color: "#b91c1c",
              padding: "12px",
              borderRadius: "8px",
              marginBottom: "15px"
            }}
          >
            {errorMessage}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div style={{ marginBottom: "15px" }}>
            <label>Full Name</label>
            <input
              type="text"
              name="name"
              placeholder="Enter your full name"
              value={formData.name}
              onChange={handleChange}
              minLength={2}
              maxLength={100}
              required
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: "15px" }}>
            <label>Email Address</label>
            <input
              type="email"
              name="email"
              placeholder="Enter your email"
              value={formData.email}
              onChange={handleChange}
              maxLength={150}
              required
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: "15px" }}>
            <label>Organization</label>
            <input
              type="text"
              name="organization"
              placeholder="Enter your organization"
              value={formData.organization}
              onChange={handleChange}
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: "15px" }}>
            <label>Purpose of API Usage</label>
            <textarea
              name="purpose"
              placeholder="Why do you want to use WeatherHub API?"
              value={formData.purpose}
              onChange={handleChange}
              minLength={5}
              maxLength={500}
              required
              rows={3}
              style={{
                ...inputStyle,
                resize: "vertical"
              }}
            />
          </div>

          <div style={{ marginBottom: "20px" }}>
            <label>Create Password</label>
            <input
              type="password"
              name="password"
              placeholder="Minimum 8 characters"
              value={formData.password}
              onChange={handleChange}
              minLength={8}
              maxLength={128}
              autoComplete="new-password"
              required
              style={inputStyle}
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            style={{
              width: "100%",
              padding: "15px",
              background: loading ? "#93b4f5" : "#3478e5",
              color: "#ffffff",
              border: "none",
              borderRadius: "8px",
              fontWeight: "bold",
              cursor: loading ? "not-allowed" : "pointer"
            }}
          >
            {loading
              ? "Submitting..."
              : "Submit Access Request →"}
          </button>
        </form>

        <hr style={{ margin: "25px 0" }} />

        <p style={{ textAlign: "center", color: "#777" }}>
          Already have an API key?{" "}
          <Link
            to="/login"
            style={{
              color: "#3478e5",
              fontWeight: "bold",
              textDecoration: "none"
            }}
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}

const inputStyle = {
  width: "100%",
  boxSizing: "border-box",
  padding: "12px",
  marginTop: "7px",
  border: "1px solid #d1d5db",
  borderRadius: "7px",
  outline: "none",
  fontSize: "14px"
};

export default Register;
