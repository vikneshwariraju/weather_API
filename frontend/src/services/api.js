import axios from "axios";

const api = axios.create({
  baseURL:
    import.meta.env.VITE_API_BASE_URL ||
    "http://127.0.0.1:8000",
  timeout: 10000,
});

// Automatically attach the logged-in developer's API key
api.interceptors.request.use((config) => {
  const apiKey = sessionStorage.getItem("weatherhub_api_key");

  if (apiKey) {
    config.headers["X-API-Key"] = apiKey;
  }

  return config;
});

export default api;