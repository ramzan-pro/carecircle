"""Weather Agent: local weather + GENERAL precautions only (PRD §6 safety restriction)."""
from __future__ import annotations

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Family
from .base import RunTracker


class WeatherAgent:
    name = "weather"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t

    def fetch(self, family: Family) -> dict | None:
        s = get_settings()
        if family.latitude is None or family.longitude is None:
            self.t.tool("weather.fetch", {}, "no location configured")
            return None
        if s.weather_provider == "mock":
            data = {"temp_max": 41.0, "temp_min": 29.0, "precipitation_mm": 0.0, "uv_index_max": 9.0, "provider": "mock"}
            self.t.tool("weather.fetch", {"provider": "mock"}, data)
            return data
        try:
            r = httpx.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": family.latitude, "longitude": family.longitude, "timezone": "auto", "forecast_days": 1,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,uv_index_max"}, timeout=15)
            r.raise_for_status()
            d = r.json()["daily"]
            data = {"temp_max": d["temperature_2m_max"][0], "temp_min": d["temperature_2m_min"][0],
                    "precipitation_mm": d["precipitation_sum"][0], "uv_index_max": d["uv_index_max"][0],
                    "provider": "open-meteo"}
            self.t.tool("weather.fetch", {"provider": "open-meteo", "location": family.location_name}, data)
            return data
        except Exception as e:
            self.t.tool("weather.fetch", {"provider": "open-meteo"}, f"error: {e}")
            return None

    def precautions(self, w: dict, family: Family) -> list[dict]:
        """General precautions only. Never predicts illness."""
        out = []
        loc = family.location_name or "your area"
        if w["temp_max"] is not None and w["temp_max"] >= 38:
            out.append({"key": "heat", "title": f"Hot day in {loc} ({round(w['temp_max'])}°C)",
                        "body": "Drink water through the day, keep children and older family members out of the midday sun, and wear light clothing."})
        if w["temp_min"] is not None and w["temp_min"] <= 5:
            out.append({"key": "cold", "title": f"Cold weather in {loc} ({round(w['temp_min'])}°C)",
                        "body": "Dress in warm layers, especially infants and older family members."})
        if w.get("uv_index_max") and w["uv_index_max"] >= 8:
            out.append({"key": "uv", "title": "Very high UV today",
                        "body": "Use shade, hats and sunscreen between 11 am and 3 pm."})
        if w.get("precipitation_mm") and w["precipitation_mm"] >= 20:
            out.append({"key": "rain", "title": "Heavy rain expected",
                        "body": "Use safe drinking water and keep food covered."})
        self.t.tool("weather.general_precautions", {}, [x["key"] for x in out])
        return out
