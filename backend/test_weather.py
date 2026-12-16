
import httpx

url = "https://api.open-meteo.com/v1/forecast"

params = {
    "latitude": 13.110721,
    "longitude": 80.2459,
    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
    "timezone": "Asia/Kolkata"
}

response = httpx.get(url, params=params, timeout=15)

response.raise_for_status()

data = response.json()

print("Weather Information")
print("-------------------")

print("Temperature:", data["current"]["temperature_2m"], "°C")
print("Humidity:", data["current"]["relative_humidity_2m"], "%")
print("Wind Speed:", data["current"]["wind_speed_10m"], "km/h")
print("Updated At:", data["current"]["time"])
