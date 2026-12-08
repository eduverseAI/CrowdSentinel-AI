"""Weather data provider using WeatherAPI.com.

Provides a single shared, venue-isolated, cached, and in-flight-deduplicated
WeatherAPI.com client with controlled retry/backoff and stale-cache fallback
during upstream rate limits or transient outages.
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.api.supabase_rest import SupabaseRestError, supabase_request

_MIN_CACHE_TTL_SECONDS = 60
_MAX_CACHE_TTL_SECONDS = 3600
_DEFAULT_CACHE_TTL_SECONDS = 600  # 10 minutes
_DEFAULT_COOLDOWN_SECONDS = 120.0
_MAX_COOLDOWN_SECONDS = 300.0
_RETRY_BACKOFF_SECONDS = 0.4
_KEY_PARAM_RE = re.compile(r"(?i)(key=)[^&\s\"']+")


def _configured_cache_ttl() -> int:
    raw = os.environ.get("WEATHER_CACHE_TTL_SECONDS", "").strip()
    if raw:
        try:
            parsed = int(raw)
            return max(_MIN_CACHE_TTL_SECONDS, min(_MAX_CACHE_TTL_SECONDS, parsed))
        except ValueError:
            pass
    return _DEFAULT_CACHE_TTL_SECONDS


def _normalize_icon_url(raw_icon: Any) -> Optional[str]:
    if not raw_icon:
        return None
    icon = str(raw_icon).strip()
    if not icon:
        return None
    if icon.startswith("//"):
        return f"https:{icon}"
    if icon.startswith("https://") or icon.startswith("http://"):
        return icon
    return None


def _safe_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _redact_api_key(text: str, api_key: str = "") -> str:
    redacted = _KEY_PARAM_RE.sub(r"\1[REDACTED]", text)
    if api_key:
        redacted = redacted.replace(api_key, "[REDACTED]")
    return redacted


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
    source: str = "WeatherAPI.com"
    location_used: str = ""
    humidity_percent: Optional[int] = None
    wind_direction_compass: Optional[str] = None
    cloud_cover_percent: Optional[int] = None
    visibility_km: Optional[float] = None
    uv_index: Optional[float] = None
    condition_icon_url: Optional[str] = None


@dataclass
class WeatherForecast:
    """Multi-day weather forecast (3-day daily summary and hourly details)."""

    hourly: list[dict]
    daily: list[dict]
    generated_at: datetime
    source: str = "WeatherAPI.com"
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


class WeatherProvider:
    """WeatherAPI.com weather provider with venue caching, deduplication, and stale fallback."""

    BASE_URL = "https://api.weatherapi.com/v1/forecast.json"
    FORECAST_DAYS = 3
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

    def _get_api_key(self) -> str:
        return os.environ.get("WEATHERAPI_API_KEY", "").strip()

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

    def _derive_precip_probability(self, data: dict, current: dict) -> Optional[int]:
        forecast_days = (data.get("forecast") or {}).get("forecastday") or []
        if not isinstance(forecast_days, list) or not forecast_days:
            return None

        first_day = forecast_days[0] if isinstance(forecast_days[0], dict) else {}
        current_epoch = _safe_int(current.get("last_updated_epoch"))
        hours = first_day.get("hour") or []
        if current_epoch is not None and isinstance(hours, list) and hours:
            best_hour = None
            best_delta = None
            for hour in hours:
                if not isinstance(hour, dict):
                    continue
                hour_epoch = _safe_int(hour.get("time_epoch"))
                if hour_epoch is None:
                    continue
                delta = abs(hour_epoch - current_epoch)
                if best_delta is None or delta < best_delta:
                    best_delta = delta
                    best_hour = hour
            if best_hour is not None:
                prob = _safe_int(best_hour.get("chance_of_rain"))
                if prob is not None:
                    return prob

        day_summary = first_day.get("day") or {}
        if isinstance(day_summary, dict):
            return _safe_int(day_summary.get("daily_chance_of_rain"))
        return None

    def _parse_observation(
        self,
        data: dict,
        lat: float,
        lon: float,
        venue_name: str,
    ) -> WeatherObservation:
        """Parse current weather from WeatherAPI.com forecast.json response."""
        current = data.get("current") or {}
        condition = current.get("condition") or {}
        weather_code = _safe_int(condition.get("code")) or 1000
        weather_description = str(condition.get("text") or "Unknown").strip() or "Unknown"

        epoch = _safe_int(current.get("last_updated_epoch"))
        if epoch is not None:
            obs_time = datetime.fromtimestamp(epoch, tz=timezone.utc)
        elif current.get("last_updated"):
            try:
                obs_time = datetime.strptime(
                    str(current["last_updated"]).strip(), "%Y-%m-%d %H:%M"
                ).replace(tzinfo=timezone.utc)
            except ValueError:
                obs_time = datetime.now(timezone.utc)
        else:
            obs_time = datetime.now(timezone.utc)

        return WeatherObservation(
            temperature_celsius=float(current.get("temp_c") or 0.0),
            apparent_temperature_celsius=_safe_float(current.get("feelslike_c")),
            precipitation_mm=float(current.get("precip_mm") or 0.0),
            precipitation_probability=self._derive_precip_probability(data, current),
            wind_speed_kmh=float(current.get("wind_kph") or 0.0),
            wind_gusts_kmh=_safe_float(current.get("gust_kph")),
            wind_direction_degrees=_safe_int(current.get("wind_degree")),
            weather_code=weather_code,
            weather_description=weather_description,
            observation_time=obs_time,
            source="WeatherAPI.com",
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
            humidity_percent=_safe_int(current.get("humidity")),
            wind_direction_compass=(
                str(current["wind_dir"]).strip() if current.get("wind_dir") else None
            ),
            cloud_cover_percent=_safe_int(current.get("cloud")),
            visibility_km=_safe_float(current.get("vis_km")),
            uv_index=_safe_float(current.get("uv")),
            condition_icon_url=_normalize_icon_url(condition.get("icon")),
        )

    def _parse_forecast(
        self, data: dict, lat: float, lon: float, venue_name: str
    ) -> WeatherForecast:
        forecast_root = data.get("forecast") or {}
        raw_days = forecast_root.get("forecastday") or []
        daily_items: list[dict] = []
        hourly_items: list[dict] = []

        if isinstance(raw_days, list):
            for day_entry in raw_days[: self.FORECAST_DAYS]:
                if not isinstance(day_entry, dict):
                    continue
                day_info = day_entry.get("day") or {}
                day_cond = day_info.get("condition") or {}
                daily_items.append(
                    {
                        "date": day_entry.get("date"),
                        "max_temp_c": _safe_float(day_info.get("maxtemp_c")),
                        "min_temp_c": _safe_float(day_info.get("mintemp_c")),
                        "avg_temp_c": _safe_float(day_info.get("avgtemp_c")),
                        "total_precip_mm": _safe_float(day_info.get("totalprecip_mm")),
                        "chance_of_rain": _safe_int(day_info.get("daily_chance_of_rain")),
                        "max_wind_kph": _safe_float(day_info.get("maxwind_kph")),
                        "avg_humidity": _safe_int(day_info.get("avghumidity")),
                        "uv_index": _safe_float(day_info.get("uv")),
                        "condition_text": str(day_cond.get("text") or "").strip() or None,
                        "condition_code": _safe_int(day_cond.get("code")),
                        "condition_icon_url": _normalize_icon_url(day_cond.get("icon")),
                    }
                )
                for hour_entry in day_entry.get("hour") or []:
                    if not isinstance(hour_entry, dict):
                        continue
                    hour_cond = hour_entry.get("condition") or {}
                    hourly_items.append(
                        {
                            "time": hour_entry.get("time"),
                            "time_epoch": _safe_int(hour_entry.get("time_epoch")),
                            "temp_c": _safe_float(hour_entry.get("temp_c")),
                            "precip_mm": _safe_float(hour_entry.get("precip_mm")),
                            "chance_of_rain": _safe_int(hour_entry.get("chance_of_rain")),
                            "wind_kph": _safe_float(hour_entry.get("wind_kph")),
                            "humidity": _safe_int(hour_entry.get("humidity")),
                            "uv_index": _safe_float(hour_entry.get("uv")),
                            "condition_text": str(hour_cond.get("text") or "").strip() or None,
                            "condition_code": _safe_int(hour_cond.get("code")),
                        }
                    )

        return WeatherForecast(
            hourly=hourly_items,
            daily=daily_items,
            generated_at=datetime.now(timezone.utc),
            source="WeatherAPI.com",
            location_used=f"{venue_name} ({lat:.4f}, {lon:.4f})",
        )

    def _parse_retry_after(self, response: httpx.Response) -> float:
        raw = response.headers.get("Retry-After", "").strip()
        if raw.isdigit():
            return max(30.0, min(_MAX_COOLDOWN_SECONDS, float(raw)))
        return _DEFAULT_COOLDOWN_SECONDS

    def _extract_provider_reason(self, response: httpx.Response, api_key: str = "") -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                err = payload.get("error")
                if isinstance(err, dict) and err.get("message"):
                    return _redact_api_key(str(err["message"]).strip()[:160], api_key)
                if payload.get("message"):
                    return _redact_api_key(str(payload["message"]).strip()[:160], api_key)
        except Exception:
            pass
        return f"HTTP {response.status_code}"

    async def _fetch_upstream(
        self,
        key: str,
        coordinates: VenueCoordinates,
    ) -> WeatherResponse:
        api_key = self._get_api_key()
        if not api_key:
            return self._get_stale_fallback(
                key,
                coordinates,
                provider_status="unconfigured",
                error="Weather service is not configured (WEATHERAPI_API_KEY missing).",
            )

        client = await self._get_client()
        params = {
            "key": api_key,
            "q": f"{coordinates.latitude},{coordinates.longitude}",
            "days": self.FORECAST_DAYS,
            "aqi": "no",
            "alerts": "no",
        }

        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                response = await client.get(self.BASE_URL, params=params)
                if response.status_code in (401, 403):
                    reason = self._extract_provider_reason(response, api_key)
                    msg = f"WeatherAPI authentication or quota error (HTTP {response.status_code}: {reason})"
                    return self._get_stale_fallback(
                        key,
                        coordinates,
                        provider_status="auth_error",
                        error=msg,
                    )

                if response.status_code == 429:
                    cooldown = self._parse_retry_after(response)
                    reason = self._extract_provider_reason(response, api_key)
                    msg = f"WeatherAPI rate limit exceeded (HTTP 429: {reason})"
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
                if isinstance(data, dict) and isinstance(data.get("current"), dict):
                    observation = self._parse_observation(
                        data,
                        coordinates.latitude,
                        coordinates.longitude,
                        coordinates.venue_name,
                    )

                forecast = None
                if isinstance(data, dict) and isinstance(data.get("forecast"), dict):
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
                        error="WeatherAPI request timed out",
                    )
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=f"WeatherAPI network error: {type(exc).__name__}",
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code >= 500 and attempt == 0:
                    last_error = exc
                    await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                reason = self._extract_provider_reason(exc.response, api_key)
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=_redact_api_key(
                        f"WeatherAPI HTTP {exc.response.status_code}: {reason}", api_key
                    ),
                )
            except Exception as exc:
                return self._get_stale_fallback(
                    key,
                    coordinates,
                    provider_status="error",
                    error=_redact_api_key(f"WeatherAPI error: {type(exc).__name__}", api_key),
                )

        return self._get_stale_fallback(
            key,
            coordinates,
            provider_status="error",
            error=f"WeatherAPI error: {type(last_error).__name__ if last_error else 'Unknown'}",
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
