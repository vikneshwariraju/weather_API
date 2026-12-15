import { createServer } from "node:http";

const PORT = Number(process.env.PORT) || 3000;
const OPENWEATHER_API_KEY = process.env.OPENWEATHER_API_KEY;
const VALID_UNITS = new Set(["standard", "metric", "imperial"]);

function sendJson(res, statusCode, payload) {
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
  });
  res.end(JSON.stringify(payload, null, 2));
}

function parseCoordinate(rawValue, min, max, name) {
  if (rawValue === null || rawValue.trim() === "") {
    return { error: `${name} query parameter is required` };
  }

  const parsed = Number(rawValue);

  if (!Number.isFinite(parsed) || parsed < min || parsed > max) {
    return { error: `${name} must be a number from ${min} to ${max}` };
  }

  return { value: parsed };
}

const server = createServer(async (req, res) => {
  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    });
    return res.end();
  }

  let url;

  try {
    url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);
  } catch {
    return sendJson(res, 400, { error: "Invalid request URL" });
  }

  if (req.method === "GET" && url.pathname === "/") {
    return sendJson(res, 200, {
      name: "Weather API",
      endpoints: [
        "GET /health",
        "GET /api/weather/current?lat=13.0827&lon=80.2707&units=metric",
      ],
    });
  }

  if (req.method === "GET" && url.pathname === "/health") {
    return sendJson(res, 200, { status: "ok" });
  }

  if (req.method !== "GET" || url.pathname !== "/api/weather/current") {
    return sendJson(res, 404, {
      error: "Endpoint not found",
      try: "/api/weather/current?lat=13.0827&lon=80.2707&units=metric",
    });
  }

  const latResult = parseCoordinate(url.searchParams.get("lat"), -90, 90, "lat");
  if (latResult.error) {
    return sendJson(res, 400, { error: latResult.error });
  }

  const lonResult = parseCoordinate(url.searchParams.get("lon"), -180, 180, "lon");
  if (lonResult.error) {
    return sendJson(res, 400, { error: lonResult.error });
  }

  const units = url.searchParams.get("units") || "metric";
  if (!VALID_UNITS.has(units)) {
    return sendJson(res, 400, {
      error: "units must be standard, metric, or imperial",
    });
  }

  if (!OPENWEATHER_API_KEY) {
    return sendJson(res, 500, {
      error: "Server API key is missing",
      help: "Set OPENWEATHER_API_KEY in the terminal before starting the server.",
    });
  }

  const weatherUrl = new URL("https://api.openweathermap.org/data/2.5/weather");
  weatherUrl.searchParams.set("lat", String(latResult.value));
  weatherUrl.searchParams.set("lon", String(lonResult.value));
  weatherUrl.searchParams.set("appid", OPENWEATHER_API_KEY);
  weatherUrl.searchParams.set("units", units);

  try {
    const response = await fetch(weatherUrl, {
      signal: AbortSignal.timeout(10000),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      console.error("OpenWeather error:", response.status, data.message || "No message");

      return sendJson(res, 502, {
        error: "OpenWeather request failed",
        providerStatus: response.status,
        providerMessage: data.message || "No message from provider",
      });
    }

    return sendJson(res, 200, data);
  } catch (error) {
    console.error("Weather request error:", error.message);

    return sendJson(res, 502, {
      error: "Could not reach OpenWeather",
      details: error.name === "TimeoutError" ? "Request timed out" : "Network error",
    });
  }
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`Weather API running at http://localhost:${PORT}`);
});