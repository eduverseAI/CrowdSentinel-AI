"""Weather data provider using Open-Meteo (no API key required).

Provides a single shared, venue-isolated, cached, and in-flight-deduplicated
Open-Meteo weather client with controlled retry/backoff and stale-cache
fallback during upstream HTTP 429 or transient outages.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.api.supabase_rest import SupabaseRestError, supabase_request

_MIN_CACHE_TTL_SECONDS = 60
_MAX_CACHE_TTL_SECONDS = 3600
_DEFAULT_CACHE_TTL_SECONDS = 600  # 10 minutes
_DEFAULT_COOLDOWN_SECONDS = 120.0
_MAX_COOLDOWN_SECONDS = 300.0
_RETRY_BACKOFF_SECONDS = 0.4


def _configured_cache_ttl() -> int:
    raw = os.environ.get("WEATHER_CACHE_TTL_SECONDS", "").strip()
    if raw:
        try:
            parsed = int(raw)
            return max(_MIN_CACHE_TTL_SECONDS, min(_MAX_CACHE_TTL_SECONDS, parsed))
        except ValueError:
            pass
    return _DEFAULT_CACHE_TTL_SECONDS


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

    hourly: list[dict]
    daily: list[dict]
    generated_at: datetime
    source: str = "Open-Meteo"
    location_used: str = ""


@dataclass
class WeatherResponse:
    """Complete weather response with freshness, timestamp, and provider status."""

    observation: Optional[WeatherObservation]
    forecast: Optional[WeatherForecast]
    venue_id: str
    venue_name: str
    latitude: float
    longitude: float
    last_successful_update: Optional[datetime]
    data_freshness: str  # "fresh", "stale", "unavailable"
    error: Optional[str] = None
    observed_at: Optional[datetime] = None
    fetched_at: Optional[datetime] = None
    is_stale: bool = False
    provider_status: str = "ok"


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
    """Open-Meteo weather provider with venue caching, deduplication, and stale fallback."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"
    CACHE_TTL_SECONDS = _configured_cache_ttl()
    REQUEST_TIMEOUT = 10.0

    def __init__(self, cache_ttl_seconds: Optional[int] = None, clock=time.monotonic) -> None:
        self.CACHE_TTL_SECONDS = (
            cache_ttl_seconds
            if cache_ttl_seconds is not None
            else _configured_cache_ttl()
        )
        self._clock = clock
        # Retain last successful entry beyond TTL so temporary outages can serve stale cache.
        self._cache: dict[str, tuple[WeatherResponse, float]] = {}
        self._cooldown_until: dict[str, tuple[float, str]] = {}
        self._inflight: dict[str, asyncio.Task[WeatherResponse]] = {}
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.REQUEST_TIMEOUT)
        return self._client

    async def close(self) -> None:
        for task in list(self._inflight.values()):
            if not task.done():
                task.cancel()
        self._inflight.clear()
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _cache_key(self, coordinates: VenueCoordinates) -> str:
        return f"{coordinates.venue_id}:{coordinates.latitude:.4f},{coordinates.longitude:.4f}"

    def _clone_cached(
        self,
        entry: WeatherResponse,
        *,
        is_stale: bool,
        provider_status: str,
        error: Optional[str] = None,
    ) -> WeatherResponse:
        return replace(
            entry,
            data_freshness="stale" if is_stale else "fresh",
            is_stale=is_stale,
            provider_status=provider_status,
            error=error,
        )

    def _get_fresh_cached(self, key: str, now: float) -> Optional[WeatherResponse]:
        cached = self._cache.get(key)
        if not cached:
            return None
        entry, saved_at = cached
        if now - saved_at < self.CACHE_TTL_SECONDS:
            return self._clone_cached(entry, is_stale=False, provider_status="cached")
        return None

    def _get_stale_fallback(
        self,
        key: str,
        coordinates: VenueCoordinates,
        *,
        provider_status: str,
        error: str,
    ) -> WeatherResponse:
        cached = self._cache.get(key)
        if cached:
            entry, _ = cached
            stale_status = (
                "stale_rate_limited"
                if provider_status == "rate_limited"
                else "stale_timeout"
                if provider_status == "timeout"
                else "stale_error"
            )
            return self._clone_cached(
                entry,
                is_stale=True,
                provider_status=stale_status,
                error=error,
            )
        return WeatherResponse(
            observation=None,
            forecast=None,
            venue_id=coordinates.venue_id,
            venue_name=coordinates.venue_name,
            latitude=coordinates.latitude,
            longitude=coordinates.longitude,
            last_successful_update=None,
            data_freshness="unavailable",
            error=error,
            observed_at=None,
            fetched_at=None,
            is_stale=False,
            provider_status=provider_status,
        )

    def _set_cache(self, key: str, response: WeatherResponse, now: float) -> None:
        self._cache[key] = (response, now)
        self._cooldown_until.pop(key, None)

    def _parse_observation(
        self,
        current: dict,
        lat: float,
        lon: float,
        venue_name: str,
    ) -> WeatherObservation:
        """Parse current weather from Open-Meteo response."""
        weather_code = current.get("weather_code", 0)
        obs_time = (
            datetime.fromisoformat(current["time"].replace("Z", "+00:00"))
            if current.get("time")
            else datetime.now(timezone.utc)
        )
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
            observation_time=obs_time,
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
        )

    def _parse_forecast(
        self, data: dict, lat: float, lon: float, venue_name: str
    ) -> WeatherForecast:
        return WeatherForecast(
            hourly=data.get("hourly", []),
            daily=data.get("daily", []),
            generated_at=datetime.now(timezone.utc),
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
        )

    def _parse_retry_after(self, response: httpx.Response) -> float:
        raw = response.headers.get("Retry-After", "").strip()
        if raw.isdigit():
            return max(30.0, min(_MAX_COOLDOWN_SECONDS, float(raw)))
        return _DEFAULT_COOLDOWN_SECONDS

    def _extract_provider_reason(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict) and payload.get("reason"):
                return str(payload["reason"]).strip()[:160]
        except Exception:
            pass
        return f"HTTP {response.status_code}"

    async def _fetch_upstream(
        self,
        key: str,
        coordinates: VenueCoordinates,
    ) -> WeatherResponse:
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
            "timezone": "UTC",
        }

        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                response = await client.get(self.BASE_URL, params=params)
                if response.status_code == 429:
                    cooldown = self._parse_retry_after(response)
                    reason = self._extract_provider_reason(response)
                    msg = f"Open-Meteo rate limit exceeded (HTTP 429: {reason})"
                    self._cooldown_until[key] = (self._clock() + cooldown, msg)
                    return self._get_stale_fallback(
                        key,
                        coordinates,
                        provider_status="rate_limited",
                        error=msg,
                    )

                response.raise_for_status()
                data = response.json()

                observation = None
                if "current" in data:
                    observation = self._parse_observation(
                        data["current"],
                        coordinates.latitude,
                        coordinates.longitude,
                        coordinates.venue_name,
                    )

                forecast = None
                if "hourly" in data or "daily" in data:
                    forecast = self._parse_forecast(
                        data,
                        coordinates.latitude,
                        coordinates.longitude,
                        coordinates.venue_name,
                    )

                fetched_at = datetime.now(timezone.utc)
                result = WeatherResponse(
                    observation=observation,
                    forecast=forecast,
                    venue_id=coordinates.venue_id,
                    venue_name=coordinates.venue_name,
                    latitude=coordinates.latitude,
                    longitude=coordinates.longitude,
                    last_successful_update=fetched_at,
                    data_freshness="fresh",
                    error=None,
                    observed_at=observation.observation_time if observation else None,
                    fetched_at=fetched_at,
                    is_stale=False,
                    provider_status="ok",
                )
                self._set_cache(key, result, self._clock())
                return result

            except (httpx.TimeoutException, httpx.RequestError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                if isinstance(exc, httpx.TimeoutException):
                    return self._get_stale_fallback(
                        key,
                        coordinates,
                        provider_status="timeout",
                        error="Weather provider request timed out",
                    )
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=f"Weather provider network error: {type(exc).__name__}",
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code >= 500 and attempt == 0:
                    last_error = exc
                    await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=f"Weather provider HTTP {exc.response.status_code}",
                )
            except Exception as exc:
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=f"Weather provider error: {type(exc).__name__}",
                )

        return self._get_stale_fallback(
            key,
            coordinates,
            provider_status="error",
            error=f"Weather provider error: {type(last_error).__name__ if last_error else 'Unknown'}",
        )

    async def fetch_weather(
        self,
        coordinates: VenueCoordinates,
        use_cache: bool = True,
    ) -> WeatherResponse:
        """Fetch weather for a venue using cache, cooldown protection, and in-flight deduplication."""
        key = self._cache_key(coordinates)
        now = self._clock()

        if use_cache:
            cached = self._get_fresh_cached(key, now)
            if cached is not None:
                return cached

            cooldown_entry = self._cooldown_until.get(key)
            if cooldown_entry is not None:
                until, reason = cooldown_entry
                if now < until:
                    return self._get_stale_fallback(
                        key,
                        coordinates,
                        provider_status="rate_limited",
                        error=reason,
                    )
                self._cooldown_until.pop(key, None)

        existing_task = self._inflight.get(key)
        if existing_task is not None and not existing_task.done():
            return await existing_task

        task = asyncio.create_task(self._fetch_upstream(key, coordinates))
        self._inflight[key] = task
        try:
            return await task
        finally:
            if self._inflight.get(key) is task:
                self._inflight.pop(key, None)


_weather_provider: Optional[WeatherProvider] = None


def get_weather_provider() -> WeatherProvider:
    """Get or create the singleton weather provider."""
    global _weather_provider
    if _weather_provider is None:
        _weather_provider = WeatherProvider()
    return _weather_provider


async def close_weather_provider() -> None:
    """Close the weather provider client."""
    global _weather_provider
    if _weather_provider is not None:
        await _weather_provider.close()
        _weather_provider = None


def get_venue_coordinates(venue_id: str) -> Optional[VenueCoordinates]:
    """Get venue coordinates from the database, demo default, or env vars."""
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
    except (SupabaseRestError, Exception):
        pass

    if venue_id == "demo-riverfront-stadium":
        return VenueCoordinates(
            latitude=22.5726,
            longitude=88.3639,
            venue_id=venue_id,
            venue_name="Riverfront Stadium",
        )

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
