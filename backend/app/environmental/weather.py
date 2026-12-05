"""Weather data provider using Open-Meteo (no API key required).

Open-Meteo provides free weather data with generous rate limits:
- Current weather + forecast
- No API key required
- Supports hourly/daily forecasts
- Rate limit: 10,000 requests/day (sufficient for demo)

This module provides a clean interface for fetching weather data
and handling provider errors, rate limits, and stale data.
"""

import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.api.supabase_rest import SupabaseRestError, supabase_request


@dataclass
class VenueCoordinates:
    """Venue location for weather queries."""
    latitude: float
    longitude: float
    venue_id: str
    venue_name: str


@dataclass
class WeatherObservation:
    """Current observed weather conditions."""
    temperature_celsius: float
    apparent_temperature_celsius: Optional[float]
    precipitation_mm: float
    precipitation_probability: Optional[int]
    wind_speed_kmh: float
    wind_gusts_kmh: Optional[float]
    wind_direction_degrees: Optional[int]
    weather_code: int
    weather_description: str
    observation_time: datetime
    source: str = "Open-Meteo"
    location_used: str = ""


@dataclass
class WeatherForecast:
    """Short-term weather forecast (next 24-48 hours)."""
    hourly: list[dict]  # Raw hourly data from provider
    daily: list[dict]   # Raw daily data from provider
    generated_at: datetime
    source: str = "Open-Meteo"
    location_used: str = ""


@dataclass
class WeatherResponse:
    """Complete weather response with metadata."""
    observation: Optional[WeatherObservation]
    forecast: Optional[WeatherForecast]
    venue_id: str
    venue_name: str
    latitude: float
    longitude: float
    last_successful_update: Optional[datetime]
    data_freshness: str  # "fresh", "stale", "unavailable"
    error: Optional[str] = None


# Open-Meteo weather code descriptions (WMO codes)
WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class WeatherProvider:
    """Open-Meteo weather provider with caching and error handling."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"
    CACHE_TTL_SECONDS = 600  # 10 minutes cache
    REQUEST_TIMEOUT = 10.0

    def __init__(self):
        self._cache: dict[str, tuple[WeatherResponse, float]] = {}
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.REQUEST_TIMEOUT)
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _cache_key(self, lat: float, lon: float) -> str:
        return f"{lat:.4f},{lon:.4f}"

    def _get_cached(self, key: str) -> Optional[WeatherResponse]:
        if key in self._cache:
            response, timestamp = self._cache[key]
            if time.time() - timestamp < self.CACHE_TTL_SECONDS:
                return response
            else:
                del self._cache[key]
        return None

    def _set_cache(self, key: str, response: WeatherResponse):
        self._cache[key] = (response, time.time())

    def _parse_observation(
        self,
        current: dict,
        lat: float,
        lon: float,
        venue_name: str,
    ) -> WeatherObservation:
        """Parse current weather from Open-Meteo response."""
        weather_code = current.get("weather_code", 0)
        return WeatherObservation(
            temperature_celsius=current.get("temperature_2m", 0.0),
            apparent_temperature_celsius=current.get("apparent_temperature"),
            precipitation_mm=current.get("precipitation", 0.0),
            precipitation_probability=current.get("precipitation_probability"),
            wind_speed_kmh=current.get("wind_speed_10m", 0.0),
            wind_gusts_kmh=current.get("wind_gusts_10m"),
            wind_direction_degrees=current.get("wind_direction_10m"),
            weather_code=weather_code,
            weather_description=WEATHER_CODES.get(weather_code, "Unknown"),
            observation_time=datetime.fromisoformat(
                current.get("time", "").replace("Z", "+00:00")
            )
            if current.get("time")
            else datetime.now(timezone.utc),
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
        )

    def _parse_forecast(self, data: dict, lat: float, lon: float, venue_name: str) -> WeatherForecast:
        """Parse forecast from Open-Meteo response."""
        return WeatherForecast(
            hourly=data.get("hourly", []),
            daily=data.get("daily", []),
            generated_at=datetime.now(timezone.utc),
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
        )

    async def fetch_weather(
        self,
        coordinates: VenueCoordinates,
        use_cache: bool = True,
    ) -> WeatherResponse:
        """Fetch current weather and short-term forecast for a venue."""
        key = self._cache_key(coordinates.latitude, coordinates.longitude)

        # Check cache first
        if use_cache:
            cached = self._get_cached(key)
            if cached:
                cached.data_freshness = "fresh"
                return cached

        client = await self._get_client()

        params = {
            "latitude": coordinates.latitude,
            "longitude": coordinates.longitude,
            "current": [
                "temperature_2m",
                "apparent_temperature",
                "precipitation",
                "precipitation_probability",
                "wind_speed_10m",
                "wind_gusts_10m",
                "wind_direction_10m",
                "weather_code",
            ],
            "hourly": [
                "temperature_2m",
                "apparent_temperature",
                "precipitation_probability",
                "precipitation",
                "weather_code",
                "wind_speed_10m",
                "wind_gusts_10m",
            ],
            "daily": [
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "precipitation_probability_max",
                "wind_speed_10m_max",
                "wind_gusts_10m_max",
            ],
            "timezone": "UTC",
            "forecast_hours": 48,
            "forecast_days": 2,
        }

        try:
            response = await client.get(self.BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()

            observation = None
            forecast = None

            if "current" in data:
                observation = self._parse_observation(
                    data["current"],
                    coordinates.latitude,
                    coordinates.longitude,
                    coordinates.venue_name,
                )

            if "hourly" in data or "daily" in data:
                forecast = self._parse_forecast(
                    data,
                    coordinates.latitude,
                    coordinates.longitude,
                    coordinates.venue_name,
                )

            result = WeatherResponse(
                observation=observation,
                forecast=forecast,
                venue_id=coordinates.venue_id,
                venue_name=coordinates.venue_name,
                latitude=coordinates.latitude,
                longitude=coordinates.longitude,
                last_successful_update=datetime.now(timezone.utc),
                data_freshness="fresh",
            )

            self._set_cache(key, result)
            return result

        except httpx.TimeoutException:
            return WeatherResponse(
                observation=None,
                forecast=None,
                venue_id=coordinates.venue_id,
                venue_name=coordinates.venue_name,
                latitude=coordinates.latitude,
                longitude=coordinates.longitude,
                last_successful_update=None,
                data_freshness="unavailable",
                error="Weather provider request timed out",
            )
        except httpx.HTTPStatusError as e:
            return WeatherResponse(
                observation=None,
                forecast=None,
                venue_id=coordinates.venue_id,
                venue_name=coordinates.venue_name,
                latitude=coordinates.latitude,
                longitude=coordinates.longitude,
                last_successful_update=None,
                data_freshness="unavailable",
                error=f"Weather provider HTTP {e.response.status_code}",
            )
        except httpx.RequestError as e:
            return WeatherResponse(
                observation=None,
                forecast=None,
                venue_id=coordinates.venue_id,
                venue_name=coordinates.venue_name,
                latitude=coordinates.latitude,
                longitude=coordinates.longitude,
                last_successful_update=None,
                data_freshness="unavailable",
                error=f"Weather provider network error: {type(e).__name__}",
            )
        except Exception as e:
            return WeatherResponse(
                observation=None,
                forecast=None,
                venue_id=coordinates.venue_id,
                venue_name=coordinates.venue_name,
                latitude=coordinates.latitude,
                longitude=coordinates.longitude,
                last_successful_update=None,
                data_freshness="unavailable",
                error=f"Weather provider error: {type(e).__name__}",
            )


# Singleton instance
_weather_provider: Optional[WeatherProvider] = None


def get_weather_provider() -> WeatherProvider:
    """Get or create the singleton weather provider."""
    global _weather_provider
    if _weather_provider is None:
        _weather_provider = WeatherProvider()
    return _weather_provider


async def close_weather_provider():
    """Close the weather provider client."""
    global _weather_provider
    if _weather_provider is not None:
        await _weather_provider.close()
        _weather_provider = None


def get_venue_coordinates(venue_id: str) -> Optional[VenueCoordinates]:
    """Get venue coordinates from the database.

    Queries the venues table for latitude and longitude.
    Falls back to environment variables for testing.

    Returns None if coordinates are not configured for the venue.
    """
    # Query the database for venue coordinates
    try:
        result = supabase_request(
            "venues",
            params={
                "select": "id,name,latitude,longitude",
                "id": f"eq.{venue_id}",
                "limit": "1",
            },
        )
        rows = result if result else []
        if rows:
            row = rows[0]
            lat = row.get("latitude")
            lon = row.get("longitude")
            name = row.get("name", venue_id)
            if lat is not None and lon is not None:
                return VenueCoordinates(
                    latitude=float(lat),
                    longitude=float(lon),
                    venue_id=venue_id,
                    venue_name=name,
                )
    except SupabaseRestError:
        # If database query fails, fall back to other methods
        pass
    except Exception:
        # Any other error, fall back
        pass

    # Demo venue coordinates (Riverfront Stadium, Kolkata) - fallback
    if venue_id == "demo-riverfront-stadium":
        return VenueCoordinates(
            latitude=22.5726,
            longitude=88.3639,
            venue_id=venue_id,
            venue_name="Riverfront Stadium",
        )

    # Check for environment variable override (for testing other venues)
    env_lat = os.environ.get(f"VENUE_{venue_id.upper()}_LAT")
    env_lon = os.environ.get(f"VENUE_{venue_id.upper()}_LON")
    env_name = os.environ.get(f"VENUE_{venue_id.upper()}_NAME", venue_id)

    if env_lat and env_lon:
        try:
            return VenueCoordinates(
                latitude=float(env_lat),
                longitude=float(env_lon),
                venue_id=venue_id,
                venue_name=env_name,
            )
        except ValueError:
            pass

    return None


def is_weather_available(venue_id: str) -> bool:
    """Check if weather data can be fetched for a venue."""
    return get_venue_coordinates(venue_id) is not None