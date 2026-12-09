"""Look up a city's current air quality using Open-Meteo."""

import math

from tool_utils import fetch_json, parse_args


async def run(context: dict) -> str:
    args = parse_args(context) or context.get("args") or []
    query = " ".join(str(arg) for arg in args).strip()
    query = query or str(context.get("raw_extra") or context.get("user_message") or "").strip()
    if not query:
        return "Please provide a city name, for example: air London."

    city, separator, region = query.partition(",")
    city = city.strip()
    region = region.strip().casefold() if separator else ""
    if not city or (separator and not region):
        return "Please provide a city name and, optionally, a country or region."
    geo, status = await fetch_json(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 10, "language": "en", "format": "json"},
    )
    if status != 200 or not isinstance(geo, dict):
        return f"Geocoding failed (HTTP {status})."
    results = geo.get("results")
    if not isinstance(results, list):
        return f"City not found: '{query}'. Try a more specific name."
    matches = [
        item for item in results if isinstance(item, dict) and (
            not region or any(
                str(item.get(key) or "").casefold() == region
                for key in ("country", "country_code", "admin1")
            )
        )
    ]
    if not matches:
        return f"City not found: '{query}'. Try a more specific name."
    place = matches[0]
    latitude, longitude = place.get("latitude"), place.get("longitude")
    if (isinstance(latitude, bool) or isinstance(longitude, bool)
            or not isinstance(latitude, (int, float))
            or not isinstance(longitude, (int, float))
            or not math.isfinite(latitude) or not math.isfinite(longitude)):
        return "Geocoding API returned invalid coordinates."
    data, status = await fetch_json(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={"latitude": latitude, "longitude": longitude,
                "current": "us_aqi,pm2_5,pm10,ozone", "timezone": "auto"},
    )
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("current"), dict):
        return f"Air quality request failed or returned invalid data (HTTP {status})."
    current = data["current"]

    def number(value, digits=1):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return "N/A"
        return f"{value:.{digits}f}"

    aqi = current.get("us_aqi")
    if isinstance(aqi, bool) or not isinstance(aqi, (int, float)) or not math.isfinite(aqi):
        category = "Unknown"
        guidance = "If air looks hazy or smells smoky, reduce prolonged outdoor exertion."
    elif aqi <= 50:
        category = "Good"
        guidance = "Air quality is satisfactory. Normal outdoor activities are fine."
    elif aqi <= 100:
        category = "Moderate"
        guidance = "Unusually sensitive people should consider reducing prolonged heavy outdoor exertion."
    elif aqi <= 150:
        category = "Unhealthy for Sensitive Groups"
        guidance = "Children, older adults, and people with heart or lung disease should limit prolonged outdoor exertion."
    elif aqi <= 200:
        category = "Unhealthy"
        guidance = "Everyone may begin to experience health effects; reduce outdoor exertion."
    elif aqi <= 300:
        category = "Very Unhealthy"
        guidance = "Health alert: avoid prolonged outdoor activity; sensitive groups should stay indoors."
    else:
        category = "Hazardous"
        guidance = "Emergency conditions: avoid outdoor activity and keep windows closed if possible."
    location = ", ".join(
        value for value in (place.get("name"), place.get("admin1"), place.get("country"))
        if isinstance(value, str) and value.strip()
    ) or query
    return "\n".join([
        f"Air quality for *{location}*",
        f"Coordinates: {latitude:.4f}, {longitude:.4f}",
        f"Observed at: {current.get('time') or 'N/A'}",
        "",
        f"• US AQI: *{number(aqi, 0)}* ({category})",
        f"• PM2.5: *{number(current.get('pm2_5'))}* µg/m³",
        f"• PM10: *{number(current.get('pm10'))}* µg/m³",
        f"• Ozone (O₃): *{number(current.get('ozone'))}* µg/m³",
        "",
        f"Health guidance: {guidance}",
    ])
