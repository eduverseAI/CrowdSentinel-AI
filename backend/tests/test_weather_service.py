"""Tests for centralized cached/deduplicated Open-Meteo weather service."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.environmental.weather import VenueCoordinates, WeatherProvider
from app.main import app


def _make_sample_open_meteo_json(temp: float = 29.4) -> dict:
    return {
        "latitude": 22.5726,
        "longitude": 88.3639,
        "current": {
            "time": "2026-12-07T10:00",
            "temperature_2m": temp,
            "apparent_temperature": temp + 1.5,
            "precipitation": 0.0,
            "precipitation_probability": 10,
            "wind_speed_10m": 12.0,
            "wind_gusts_10m": 18.0,
            "wind_direction_10m": 140,
            "weather_code": 1,
        },
    }


class _FakeAsyncClient:
    def __init__(self, handler):
        self._handler = handler
        self.calls = 0
        self.is_closed = False

    async def get(self, url: str, params: dict | None = None):
        self.calls += 1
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

    def test_successful_fetch_and_cache_hit(self) -> None:
        async def handler(call_idx, url, params):
            return httpx.Response(200, json=_make_sample_open_meteo_json(30.0), request=httpx.Request("GET", url))

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        first = asyncio.run(provider.fetch_weather(self.coords_a))
        second = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 1)
        self.assertEqual(first.data_freshness, "fresh")
        self.assertFalse(first.is_stale)
        self.assertEqual(first.provider_status, "ok")
        self.assertIsNotNone(first.observed_at)
        self.assertIsNotNone(first.fetched_at)
        self.assertEqual(second.provider_status, "cached")
        self.assertFalse(second.is_stale)
        self.assertEqual(second.observation.temperature_celsius, 30.0)

    def test_cache_expiry_triggers_refresh(self) -> None:
        async def handler(call_idx, url, params):
            return httpx.Response(
                200,
                json=_make_sample_open_meteo_json(25.0 + call_idx),
                request=httpx.Request("GET", url),
            )

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

        r1 = asyncio.run(provider.fetch_weather(self.coords_a))
        now[0] = 200.0
        r2 = asyncio.run(provider.fetch_weather(self.coords_a))

        self.assertEqual(fake_client.calls, 2)
        self.assertEqual(r1.observation.temperature_celsius, 26.0)
        self.assertEqual(r2.observation.temperature_celsius, 27.0)

    def test_concurrent_same_venue_requests_deduplicate_upstream_call(self) -> None:
        async def handler(call_idx, url, params):
            await asyncio.sleep(0.05)
            return httpx.Response(200, json=_make_sample_open_meteo_json(28.5), request=httpx.Request("GET", url))

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

        async def run_concurrent():
            return await asyncio.gather(*[provider.fetch_weather(self.coords_a) for _ in range(5)])

        results = asyncio.run(run_concurrent())
        self.assertEqual(fake_client.calls, 1)
        self.assertTrue(all(r.observation.temperature_celsius == 28.5 for r in results))

    def test_venue_isolation_between_different_venues(self) -> None:
        async def handler(call_idx, url, params):
            if params["latitude"] == self.coords_a.latitude:
                return httpx.Response(200, json=_make_sample_open_meteo_json(31.0), request=httpx.Request("GET", url))
            return httpx.Response(429, json={"reason": "Rate limit exceeded"}, request=httpx.Request("GET", url))

        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=600)
        provider._client = fake_client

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
                return httpx.Response(200, json=_make_sample_open_meteo_json(27.2), request=httpx.Request("GET", url))
            return httpx.Response(
                429,
                headers={"Retry-After": "90"},
                json={"error": True, "reason": "Minutely API request limit exceeded."},
                request=httpx.Request("GET", url),
            )

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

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
                return httpx.Response(200, json=_make_sample_open_meteo_json(26.0), request=httpx.Request("GET", url))
            raise httpx.ReadTimeout("timed out")

        now = [100.0]
        fake_client = _FakeAsyncClient(handler)
        provider = WeatherProvider(cache_ttl_seconds=60, clock=lambda: now[0])
        provider._client = fake_client

        with patch("app.environmental.weather.asyncio.sleep", return_value=None):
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


class EnvironmentalWeatherRouteTests(unittest.TestCase):
    def test_missing_venue_coordinates_returns_404(self) -> None:
        client = TestClient(app)
        with patch("app.api.routes.environmental.get_venue_coordinates", return_value=None):
            resp = client.get("/environmental/weather?venue_id=unknown-venue")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("coordinates not configured", resp.json()["detail"].lower())

    def test_unified_weather_endpoint_exposes_freshness_timestamps_and_indicators(self) -> None:
        client = TestClient(app)
        coords = VenueCoordinates(
            latitude=22.5726,
            longitude=88.3639,
            venue_id="demo-riverfront-stadium",
            venue_name="Riverfront Stadium",
        )
        provider = WeatherProvider(cache_ttl_seconds=600)

        async def handler(call_idx, url, params):
            return httpx.Response(200, json=_make_sample_open_meteo_json(35.0), request=httpx.Request("GET", url))

        provider._client = _FakeAsyncClient(handler)

        with (
            patch("app.api.routes.environmental.get_venue_coordinates", return_value=coords),
            patch("app.api.routes.environmental.get_weather_provider", return_value=provider),
            patch("app.api.routes.environmental.supabase_request", return_value=[]),
        ):
            resp = client.get("/environmental/weather?venue_id=demo-riverfront-stadium")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["data_source"], "Open-Meteo")
        self.assertFalse(body["is_stale"])
        self.assertEqual(body["provider_status"], "ok")
        self.assertIsNotNone(body["observed_at"])
        self.assertIsNotNone(body["fetched_at"])
        self.assertTrue(len(body["indicators"]) >= 1)
