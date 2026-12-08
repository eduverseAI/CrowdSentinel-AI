import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import Module from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const typescript = require("typescript");
const filename = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../src/lib/weather.ts",
);
const source = readFileSync(filename, "utf8");
const compiled = typescript.transpileModule(source, {
  compilerOptions: {
    module: typescript.ModuleKind.CommonJS,
    target: typescript.ScriptTarget.ES2020,
  },
}).outputText;

const weatherModule = new Module(filename);
weatherModule.filename = filename;
weatherModule.paths = Module._nodeModulePaths(dirname(filename));
weatherModule._compile(compiled, filename);

const {
  formatWeatherFreshnessDetail,
  formatWeatherLastUpdated,
  getUnavailableWeatherHelp,
  isWeatherStale,
  toEnvironmentalAssessment,
} = weatherModule.exports;

const baseWeather = {
  venue_id: "demo-riverfront-stadium",
  venue_name: "Riverfront Stadium",
  coordinates: { latitude: 22.5726, longitude: 88.3639 },
  current_conditions: {
    temperature_celsius: 31.2,
    apparent_temperature_celsius: 33.0,
    precipitation_mm: 0,
    precipitation_probability: 10,
    wind_speed_kmh: 11,
    wind_gusts_kmh: 16,
    wind_direction_degrees: 120,
    wind_direction_compass: "SE",
    humidity_percent: 65,
    cloud_cover_percent: 25,
    visibility_km: 10,
    uv_index: 5,
    condition_icon_url: "https://cdn.weatherapi.com/weather/64x64/day/116.png",
    weather_code: 1003,
    weather_description: "Partly cloudy",
    observation_time: "2026-12-07T10:00:00Z",
  },
  forecast_available: true,
  data_source: "WeatherAPI.com",
  last_update: "2026-12-07T10:05:00Z",
  observed_at: "2026-12-07T10:00:00Z",
  fetched_at: "2026-12-07T10:05:00Z",
  is_stale: false,
  provider_status: "ok",
  data_freshness: "fresh",
  error: null,
  active_advisories: [],
  indicators: [],
  verified_observations: [],
};

test("weather helpers distinguish stale cached data and preserve last updated timestamp", () => {
  assert.equal(isWeatherStale(baseWeather), false);
  const staleWeather = {
    ...baseWeather,
    is_stale: true,
    data_freshness: "stale",
    provider_status: "stale_rate_limited",
    error: "WeatherAPI rate limit exceeded (HTTP 429)",
  };
  assert.equal(isWeatherStale(staleWeather), true);
  assert.ok(formatWeatherFreshnessDetail(staleWeather).startsWith("Cached (stale)"));
  assert.notEqual(formatWeatherLastUpdated(staleWeather), "Unavailable");
});

test("getUnavailableWeatherHelp reports provider 429 error instead of missing coordinates", () => {
  const unavailable = {
    ...baseWeather,
    current_conditions: null,
    data_freshness: "unavailable",
    provider_status: "rate_limited",
    error: "WeatherAPI rate limit exceeded (HTTP 429: API quota exceeded.)",
  };
  const msg = getUnavailableWeatherHelp(unavailable);
  assert.ok(msg.includes("429"));
  assert.ok(!msg.toLowerCase().includes("configure latitude/longitude"));
});

test("toEnvironmentalAssessment maps unified weather response consistently", () => {
  const assessment = toEnvironmentalAssessment({
    ...baseWeather,
    indicators: [
      {
        concern_type: "heat",
        title: "Warm conditions",
        description: "Warm",
        precaution: "Hydrate",
        severity: "advisory",
        source: "weather_observation",
        details: {},
      },
    ],
  });
  assert.equal(assessment.venue_id, "demo-riverfront-stadium");
  assert.ok(assessment.data_source.includes("WeatherAPI.com"));
  assert.equal(assessment.indicators.length, 1);
  assert.equal(assessment.weather_freshness, "fresh");
});
