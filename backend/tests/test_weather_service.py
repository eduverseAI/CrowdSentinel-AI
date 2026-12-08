"""Tests for centralized cached/deduplicated WeatherAPI.com weather service."""

from __future__ import annotations

import asyncio
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.environmental.indicators import assess_severe_weather
from app.environmental.weather import VenueCoordinates, WeatherProvider
from app.main import app

TEST_API_KEY = "test-secret-weatherapi-key-999"


def _make_sample_weatherapi_json(
    temp: float = 29.4,
    *,
    condition_code: int = 1003,
    condition_text: str = "Partly cloudy",
) -> dict:
    return {
        "location": {
            "name": "Kolkata",
            "region": "West Bengal",
            "country": "India",
            "lat": 22.5726,
            "lon": 88.3639,
            "tz_id": "Asia/Kolkata",
            "localtime_epoch": 1796637600,
        },
        "current": {
            "last_updated_epoch": 1796637600,
            "last_updated": "2026-12-07 15:30",
            "temp_c": temp,
            "feelslike_c": temp + 1.5,
            "humidity": 68,
            "precip_mm": 0.2,
            "wind_kph": 12.0,
            "gust_kph": 18.0,
            "wind_degree": 140,
            "wind_dir": "SE",
            "cloud": 40,
            "vis_km": 9.5,
            "uv": 5.0,
            "condition": {
                "text": condition_text,
                "icon": "//cdn.weatherapi.com/weather/64x64/day/116.png",
                "code": condition_code,
            },
        },
        "forecast": {
            "forecastday": [
                {
                    "date": "2026-12-07",
                    "day": {
                        "maxtemp_c": 32.0,
                        "mintemp_c": 22.0,
                        "avgtemp_c": 27.0,
                        "totalprecip_mm": 1.2,
                        "daily_chance_of_rain": 20,
                        "maxwind_kph": 19.0,
                        "avghumidity": 65,
                        "uv": 6.0,
                        "condition": {
                            "text": "Partly cloudy",
                            "icon": "//cdn.weatherapi.com/weather/64x64/day/116.png",
                            "code": 1003,
                        },
                    },
                    "hour": [
                        {
                            "time": "2026-12-07 15:00",
                            "time_epoch": 1796635800,
                            "temp_c": temp,
                            "precip_mm": 0.2,
                            "chance_of_rain": 25,
                            "wind_kph": 12.0,
                            "humidity": 68,
                            "uv": 5.0,
                            "condition": {"text": condition_text, "code": condition_code},
                        }
                    ],
                },
                {
                    "date": "2026-12-08",
                    "day": {
                        "maxtemp_c": 31.0,
                        "mintemp_c": 21.5,
                        "avgtemp_c": 26.2,
                        "totalprecip_mm": 0.0,
                        "daily_chance_of_rain": 10,
                        "maxwind_kph": 15.0,
                        "avghumidity": 60,
                        "uv": 6.0,
                        "condition": {
                            "text": "Sunny",
                            "icon": "//cdn.weatherapi.com/weather/64x64/day/113.png",
                            "code": 1000,
                        },
                    },
                    "hour": [],
                },
                {
                    "date": "2026-12-09",
                    "day": {
                        "maxtemp_c": 30.0,
                        "mintemp_c": 21.0,
                        "avgtemp_c": 25.5,
                        "totalprecip_mm": 0.0,
                        "daily_chance_of_rain": 5,
                        "maxwind_kph": 14.0,
                        "avghumidity": 58,
                        "uv": 6.0,
                        "condition": {
                            "text": "Clear",
                            "icon": "//cdn.weatherapi.com/weather/64x64/day/113.png",
                            "code": 1000,
                        },
                    },
                    "hour": [],
                },
            ]
        },
    }


class _FakeAsyncClient:
    def __init__(self, handler):
        self._handler = handler
        self.calls = 0
        self.last_url: str | None = None
        self.last_params: dict | None = None
        self.is_closed = False

    async def get(self, url: str, params: dict | None = None):
        self.calls += 1
        self.last_url = url
        self.last_params = params
        return await self._handler(self.calls, url, params)

    async def aclose(self):
        self.is_closed = True


class WeatherProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coords_a = VenueCoordinates(
            latitude=22.5726,
            longitude=88.3639,
            venue_id="venue-a",
            venue_name="Venue Alpha",
        )
        self.coords_b = VenueCoordinates(
            latitude=28.6139,
            longitude=77.2090,
            venue_id="venue-b",
            venue_name="Venue Beta",
        )

    def test_successful_fetch_maps_all_fields_and_cache_hit(self) -> None:
        async def handler(call_idx, url, params):
            return httpx.Response(
                200,
                json=_make_sample_weatherapi_json(30.0),
                request=httpx.Request("GET", url, params=params),
            )

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            first = asyncio.run(provider.fetch_weather(self.coords_a))
            second = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 1)
        self.assertEqual(fake_client.last_url, "https://api.weatherapi.com/v1/forecast.json")
        self.assertEqual(fake_client.last_params["key"], TEST_API_KEY)
        self.assertEqual(fake_client.last_params["q"], "22.5726,88.3639")
        self.assertEqual(fake_client.last_params["days"], 3)
        self.assertNotEqual(fake_client.last_params["q"], "auto:ip")

        self.assertEqual(first.data_freshness, "fresh")
        self.assertFalse(first.is_stale)
        self.assertEqual(first.provider_status, "ok")
        self.assertIsNotNone(first.observed_at)
        self.assertIsNotNone(first.fetched_at)
        self.assertEqual(first.observation.source, "WeatherAPI.com")
        self.assertEqual(first.observation.humidity_percent, 68)
        self.assertEqual(first.observation.wind_direction_compass, "SE")
        self.assertEqual(first.observation.cloud_cover_percent, 40)
        self.assertEqual(first.observation.visibility_km, 9.5)
        self.assertEqual(first.observation.uv_index, 5.0)
        self.assertEqual(first.observation.precipitation_probability, 25)
        self.assertEqual(
            first.observation.condition_icon_url,
            "https://cdn.weatherapi.com/weather/64x64/day/116.png",
        )
        self.assertEqual(len(first.forecast.daily), 3)

        self.assertEqual(second.provider_status, "cached")
        self.assertFalse(second.is_stale)
        self.assertEqual(second.observation.temperature_celsius, 30.0)

    def test_missing_api_key_returns_unconfigured_without_upstream_call(self) -> None:
        async def handler(call_idx, url, params):
            raise AssertionError("Upstream should not be called when API key is missing")

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": ""}, clear=False):
            res = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 0)
        self.assertEqual(res.data_freshness, "unavailable")
        self.assertEqual(res.provider_status, "unconfigured")
        self.assertIn("WEATHERAPI_API_KEY", res.error)

    def test_auth_error_never_exposes_api_key(self) -> None:
        async def handler(call_idx, url, params):
            return httpx.Response(
                401,
                json={"error": {"code": 2006, "message": f"Invalid API key {TEST_API_KEY}"}},
                request=httpx.Request("GET", url, params=params),
            )

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            res = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 1)
        self.assertEqual(res.provider_status, "auth_error")
        self.assertEqual(res.data_freshness, "unavailable")
        self.assertNotIn(TEST_API_KEY, res.error or "")

    def test_cache_expiry_triggers_refresh(self) -> None:
        async def handler(call_idx, url, params):
            return httpx.Response(
                200,
                json=_make_sample_weatherapi_json(25.0 + call_idx),
                request=httpx.Request("GET", url, params=params),
            )

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            r1 = asyncio.run(provider.fetch_weather(self.coords_a))
            now[0] = 200.0
            r2 = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 2)
        self.assertEqual(r1.observation.temperature_celsius, 26.0)
        self.assertEqual(r2.observation.temperature_celsius, 27.0)

    def test_concurrent_same_venue_requests_deduplicate_upstream_call(self) -> None:
        async def handler(call_idx, url, params):
            await asyncio.sleep(0.05)
            return httpx.Response(
                200,
                json=_make_sample_weatherapi_json(28.5),
                request=httpx.Request("GET", url, params=params),
            )

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        async def run_concurrent():
            return await asyncio.gather(*[provider.fetch_weather(self.coords_a) for _ in range(5)])

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            results = asyncio.run(run_concurrent())
        self.assertEqual(fake_client.calls, 1)
        self.assertTrue(all(r.observation.temperature_celsius == 28.5 for r in results))

    def test_venue_isolation_between_different_venues(self) -> None:
        async def handler(call_idx, url, params):
            if params["q"] == f"{self.coords_a.latitude},{self.coords_a.longitude}":
                return httpx.Response(
                    200,
                    json=_make_sample_weatherapi_json(31.0),
                    request=httpx.Request("GET", url, params=params),
                )
            return httpx.Response(
                429,
                json={"error": {"code": 9999, "message": "Rate limit exceeded"}},
                request=httpx.Request("GET", url, params=params),
            )

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            res_a = asyncio.run(provider.fetch_weather(self.coords_a))
            res_b = asyncio.run(provider.fetch_weather(self.coords_b))

        self.assertEqual(res_a.venue_id, "venue-a")
        self.assertEqual(res_a.observation.temperature_celsius, 31.0)
        self.assertEqual(res_b.venue_id, "venue-b")
        self.assertIsNone(res_b.observation)
        self.assertEqual(res_b.data_freshness, "unavailable")
        self.assertEqual(res_b.provider_status, "rate_limited")

    def test_http_429_returns_stale_cache_when_available_and_honors_cooldown(self) -> None:
        async def handler(call_idx, url, params):
            if call_idx == 1:
                return httpx.Response(
                    200,
                    json=_make_sample_weatherapi_json(27.2),
                    request=httpx.Request("GET", url, params=params),
                )
            return httpx.Response(
                429,
                headers={"Retry-After": "90"},
                json={"error": {"code": 2007, "message": "API key has exceeded calls per month quota."}},
                request=httpx.Request("GET", url, params=params),
            )

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

        with patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}):
            fresh = asyncio.run(provider.fetch_weather(self.coords_a))
            now[0] = 200.0
            stale = asyncio.run(provider.fetch_weather(self.coords_a))
            now[0] = 210.0
            during_cooldown = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 2)  # 3rd call served from cooldown without hitting upstream
        self.assertFalse(fresh.is_stale)
        self.assertTrue(stale.is_stale)
        self.assertEqual(stale.data_freshness, "stale")
        self.assertEqual(stale.provider_status, "stale_rate_limited")
        self.assertIn("429", stale.error)
        self.assertEqual(stale.observation.temperature_celsius, 27.2)
        self.assertTrue(during_cooldown.is_stale)
        self.assertEqual(during_cooldown.provider_status, "stale_rate_limited")

    def test_timeout_returns_stale_cache_or_unavailable(self) -> None:
        async def handler(call_idx, url, params):
            if call_idx == 1:
                return httpx.Response(
                    200,
                    json=_make_sample_weatherapi_json(26.0),
                    request=httpx.Request("GET", url, params=params),
                )
            raise httpx.ReadTimeout("timed out")

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

        with (
            patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}),
            patch("app.environmental.weather.asyncio.sleep", return_value=None),
        ):
            asyncio.run(provider.fetch_weather(self.coords_a))
            now[0] = 200.0
            stale_timeout = asyncio.run(provider.fetch_weather(self.coords_a))
            no_cache_timeout = asyncio.run(provider.fetch_weather(self.coords_b))

        self.assertTrue(stale_timeout.is_stale)
        self.assertEqual(stale_timeout.data_freshness, "stale")
        self.assertEqual(stale_timeout.provider_status, "stale_timeout")
        self.assertEqual(no_cache_timeout.data_freshness, "unavailable")
        self.assertEqual(no_cache_timeout.provider_status, "timeout")
        self.assertIsNone(no_cache_timeout.observation)

    def test_severe_weather_indicator_detects_weatherapi_thunder_code(self) -> None:
        provider = WeatherProvider(cache_ttl_seconds=600)
        obs = provider._parse_observation(
            _make_sample_weatherapi_json(29.0, condition_code=1276, condition_text="Moderate or heavy rain with thunder"),
            22.5726,
            88.3639,
            "Riverfront Stadium",
        )
        indicators = assess_severe_weather(obs)
        self.assertEqual(len(indicators), 1)
        self.assertEqual(indicators[0].concern_type, "severe_weather")


class EnvironmentalWeatherRouteTests(unittest.TestCase):
    def test_missing_venue_coordinates_returns_404(self) -> None:
        client = TestClient(app)
        with patch("app.api.routes.environmental.get_venue_coordinates", return_value=None):
            resp = client.get("/environmental/weather?venue_id=unknown-venue")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("coordinates not configured", resp.json()["detail"].lower())

    def test_unified_weather_endpoint_exposes_weatherapi_fields_and_indicators(self) -> None:
        client = TestClient(app)
        coords = VenueCoordinates(
            latitude=22.5726,
            longitude=88.3639,
            venue_id="demo-riverfront-stadium",
            venue_name="Riverfront Stadium",
        )
        provider = WeatherProvider(cache_ttl_seconds=600)

        async def handler(call_idx, url, params):
            return httpx.Response(
                200,
                json=_make_sample_weatherapi_json(35.0),
                request=httpx.Request("GET", url, params=params),
            )

        provider._client = _FakeAsyncClient(handler)

        with (
            patch.dict(os.environ, {"WEATHERAPI_API_KEY": TEST_API_KEY}),
            patch("app.api.routes.environmental.get_venue_coordinates", return_value=coords),
            patch("app.api.routes.environmental.get_weather_provider", return_value=provider),
            patch("app.api.routes.environmental.supabase_request", return_value=[]),
        ):
            resp = client.get("/environmental/weather?venue_id=demo-riverfront-stadium")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["data_source"], "WeatherAPI.com")
        self.assertFalse(body["is_stale"])
        self.assertEqual(body["provider_status"], "ok")
        self.assertIsNotNone(body["observed_at"])
        self.assertIsNotNone(body["fetched_at"])
        self.assertTrue(body["forecast_available"])
        self.assertEqual(len(body["forecast_days"]), 3)
        self.assertEqual(body["current_conditions"]["humidity_percent"], 68)
        self.assertEqual(body["current_conditions"]["wind_direction_compass"], "SE")
        self.assertEqual(body["current_conditions"]["uv_index"], 5.0)
        self.assertTrue(len(body["indicators"]) >= 1)
        self.assertNotIn(TEST_API_KEY, resp.text)
