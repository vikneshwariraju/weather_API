# Weather API

A lightweight Node.js HTTP proxy for the OpenWeather Current Weather API that keeps your `OPENWEATHER_API_KEY` on the server and never exposes it in responses.

## Endpoints

- `GET /health`
  - Returns `200 OK`:
    ```json
    { "status": "ok" }
    ```
- `GET /api/weather/current?lat=<lat>&lon=<lon>&units=<units>`
  - `lat` (required): Latitude between `-90` and `90`.
  - `lon` (required): Longitude between `-180` and `180`.
  - `units` (optional): `standard`, `metric`, or `imperial` (defaults to `metric`).
  - Returns `400` for missing or invalid coordinates or `units`.
  - Returns `502` if the OpenWeather request fails or cannot be reached.
  - Returns `404` for any unknown path or unsupported HTTP method.

## Environment Variables

- `OPENWEATHER_API_KEY` (required): Your OpenWeather API key.
- `PORT` (optional): Port to listen on. Defaults to `3000`.

## Run Locally

1. Ensure Node.js 18+ is installed.
2. Set `OPENWEATHER_API_KEY` and start the server with `npm start`:

   **PowerShell (Windows):**
   ```powershell
   $env:OPENWEATHER_API_KEY="your_openweather_api_key"
   npm start
   ```

   **macOS / Linux:**
   ```bash
   OPENWEATHER_API_KEY="your_openweather_api_key" npm start
   ```

3. Test the endpoints:
   ```bash
   curl http://localhost:3000/health
   curl "http://localhost:3000/api/weather/current?lat=13.0827&lon=80.2707&units=metric"
   ```

## Deploy on Render

1. Push this project (`package.json`, `server.js`, and `README.md`) to a GitHub/GitLab repository.
2. Log in to [Render](https://render.com) and click **New +** -> **Web Service**.
3. Connect your repository and configure the service:
   - **Runtime**: `Node`
   - **Build Command**: *(leave empty, or `npm install` — no external packages are required)*
   - **Start Command**: `npm start`
4. Open **Environment** (Environment Variables) and add:
   - **Key**: `OPENWEATHER_API_KEY`
   - **Value**: your OpenWeather API key
   *(Render automatically sets `PORT` at runtime, and `server.js` listens on `process.env.PORT`.)*
5. Click **Create Web Service** and wait for the deploy to finish.
6. Copy the public service URL shown at the top of the Render dashboard (for example, `https://your-service-name.onrender.com`) and share/use your public endpoints:
   - Health check: `https://your-service-name.onrender.com/health`
   - Current weather: `https://your-service-name.onrender.com/api/weather/current?lat=13.0827&lon=80.2707&units=metric`
