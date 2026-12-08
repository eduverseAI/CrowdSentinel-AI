import { useEffect, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import {
  formatWeatherFreshnessDetail,
  formatWeatherLastUpdated,
  getUnavailableWeatherHelp,
  isWeatherStale,
} from "../lib/weather";
import type { EnvironmentalWeatherResponse } from "../types/videoAnalysis";
import "./PublicEnvironmentalSafety.css";

const CATEGORY_LABELS: Record<string, string> = {
  rain: "Rain",
  heavy_rain: "Heavy Rain",
  heat: "Heat",
  wind: "Wind",
  severe_weather: "Severe Weather",
  waterlogging: "Waterlogging",
  poor_drainage: "Poor Drainage",
  slippery_pathway: "Slippery Pathway",
  excessive_heat: "Excessive Heat",
  strong_wind: "Strong Wind",
  fallen_object: "Fallen Object",
  unstable_structure: "Unstable Structure",
  environmental_hazard: "Environmental Hazard",
  other: "Other",
};

export default function PublicEnvironmentalSafety() {
  const [data, setData] = useState<EnvironmentalWeatherResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        // Use the demo venue ID
        const response = await videoAnalysisApi.environmental.getWeather("demo-riverfront-stadium");
        if (active) setData(response);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load data");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, []);

  if (loading) return <div className="pes-loading">Loading environmental safety information…</div>;
  if (error || !data) return (
    <div className="pes-error" role="alert">
      Environmental safety information unavailable. {error ? `Error: ${error}` : ""}
    </div>
  );

  const { current_conditions, active_advisories, venue_name } = data;
  const stale = isWeatherStale(data);
  const lastUpdated = formatWeatherLastUpdated(data);
  const indicators = data.indicators ?? [];

  return (
    <section className="public-environmental-safety" id="environmental-safety" aria-labelledby="pes-title">
      <div className="container">
        <header className="pes-header">
          <h2 id="pes-title">Environmental Safety</h2>
          <p className="pes-subtitle">
            {formatWeatherFreshnessDetail(data)} for {venue_name}. Weather data by{" "}
            {data.data_source || "WeatherAPI.com"}.
          </p>
        </header>

        {stale && (
          <div className="pes-disclaimer" role="status">
            <strong>Cached weather shown:</strong> Live weather refresh is temporarily rate-limited
            or unavailable{data.error ? ` (${data.error})` : ""}. Showing cached conditions from{" "}
            {lastUpdated}.
          </div>
        )}

        {current_conditions ? (
          <WeatherCard
            conditions={current_conditions}
            lastUpdated={lastUpdated}
            dataSource={data.data_source}
            forecastDays={data.forecast_days}
          />
        ) : (
          <div className="pes-error" role="alert">
            Current weather temporarily unavailable: {getUnavailableWeatherHelp(data)}
          </div>
        )}

        {indicators.length > 0 && (
          <div className="pes-advisories">
            <h3>Environmental Indicators</h3>
            <ul className="pes-advisories-list">
              {indicators.map((ind, idx) => (
                <li key={`${ind.concern_type}-${idx}`} className="pes-advisory-item">
                  <h4>{ind.title}</h4>
                  <p>{ind.description}</p>
                  <div className="pes-precautions">
                    <strong>Suggested precaution:</strong> {ind.precaution}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {active_advisories.length > 0 && <AdvisoriesList advisories={active_advisories} />}

        <div className="pes-disclaimer">
          <strong>Important:</strong> Weather data by WeatherAPI.com for general
          awareness only. It is not a substitute for official weather warnings or instructions from
          authorised event personnel. In an emergency, contact local emergency services directly.
        </div>
      </div>
    </section>
  );
}

function WeatherCard({
  conditions,
  lastUpdated,
  dataSource,
  forecastDays,
}: {
  conditions: EnvironmentalWeatherResponse["current_conditions"];
  lastUpdated: string;
  dataSource: string;
  forecastDays?: EnvironmentalWeatherResponse["forecast_days"];
}) {
  if (!conditions) return null;
  const windDir = conditions.wind_direction_compass
    ? ` (${conditions.wind_direction_compass})`
    : "";
  return (
    <div className="pes-weather-card">
      <div className="pes-weather-main">
        <div className="pes-weather-icon" aria-hidden="true">
          {conditions.condition_icon_url ? (
            <img
              src={conditions.condition_icon_url}
              alt=""
              width={48}
              height={48}
              style={{ display: "block" }}
            />
          ) : (
            getWeatherIcon(conditions.weather_code)
          )}
        </div>
        <div className="pes-weather-details">
          <h3>{conditions.weather_description}</h3>
          <div className="pes-temp">
            <span className="pes-temp-value">{conditions.temperature_celsius.toFixed(1)}°C</span>
            {conditions.apparent_temperature_celsius !== null && (
              <span className="pes-feels">Feels like {conditions.apparent_temperature_celsius.toFixed(1)}°C</span>
            )}
          </div>
        </div>
      </div>
      <div className="pes-weather-grid">
        <div className="pes-weather-item">
          <span className="pes-label">Precipitation</span>
          <span className="pes-value">{conditions.precipitation_mm.toFixed(1)} mm</span>
          {conditions.precipitation_probability !== null && (
            <span className="pes-prob">{conditions.precipitation_probability}% chance</span>
          )}
        </div>
        <div className="pes-weather-item">
          <span className="pes-label">Wind</span>
          <span className="pes-value">{conditions.wind_speed_kmh.toFixed(0)} km/h{windDir}</span>
          {conditions.wind_gusts_kmh && conditions.wind_gusts_kmh > conditions.wind_speed_kmh && (
            <span className="pes-gusts">Gusts {conditions.wind_gusts_kmh.toFixed(0)} km/h</span>
          )}
        </div>
        {(conditions.humidity_percent != null || conditions.uv_index != null) && (
          <div className="pes-weather-item">
            <span className="pes-label">Atmosphere</span>
            <span className="pes-value">
              {conditions.humidity_percent != null ? `${conditions.humidity_percent}% humidity` : ""}
              {conditions.humidity_percent != null && conditions.cloud_cover_percent != null ? " · " : ""}
              {conditions.cloud_cover_percent != null ? `${conditions.cloud_cover_percent}% cloud` : ""}
            </span>
            <span className="pes-prob">
              {conditions.visibility_km != null ? `Vis ${conditions.visibility_km.toFixed(1)} km` : ""}
              {conditions.visibility_km != null && conditions.uv_index != null ? " · " : ""}
              {conditions.uv_index != null ? `UV ${conditions.uv_index}` : ""}
            </span>
          </div>
        )}
        <div className="pes-weather-item">
          <span className="pes-label">Last updated</span>
          <span className="pes-value">{lastUpdated}</span>
          <span className="pes-prob">Weather data by {dataSource || "WeatherAPI.com"}</span>
        </div>
      </div>
      {forecastDays && forecastDays.length > 0 && (
        <div className="pes-weather-grid" style={{ marginTop: "0.75rem" }}>
          {forecastDays.slice(0, 3).map((day) => (
            <div key={day.date} className="pes-weather-item">
              <span className="pes-label">{day.date}</span>
              <span className="pes-value">
                {day.min_temp_c != null && day.max_temp_c != null
                  ? `${day.min_temp_c.toFixed(0)}–${day.max_temp_c.toFixed(0)}°C`
                  : day.condition_text || "Forecast"}
              </span>
              <span className="pes-prob">
                {day.condition_text || "Weather"}
                {day.chance_of_rain != null ? ` · ${day.chance_of_rain}% rain` : ""}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AdvisoriesList({ advisories }: { advisories: EnvironmentalWeatherResponse["active_advisories"] }) {
  return (
    <div className="pes-advisories">
      <h3>Active Advisories</h3>
      <ul className="pes-advisories-list">
        {advisories.map(adv => (
          <li key={adv.id} className="pes-advisory-item">
            <h4>{adv.title}</h4>
            {adv.location_area && <p className="pes-location">Area: {adv.location_area}</p>}
            <p>{adv.description}</p>
            <div className="pes-precautions">
              <strong>Recommended precautions:</strong> {adv.recommended_precautions}
            </div>
            <div className="pes-advisory-meta">
              <span>Category: {CATEGORY_LABELS[adv.concern_category] || adv.concern_category}</span>
              {adv.expires_at && <span>Expires: {new Date(adv.expires_at).toLocaleString()}</span>}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function getWeatherIcon(code: number): string {
  if (code === 1000) return "☀️";
  if (code === 1003) return "🌤️";
  if (code === 1006 || code === 1009) return "☁️";
  if (code === 1030 || code === 1135 || code === 1147) return "🌫️";
  if (code === 1087 || (code >= 1273 && code <= 1282)) return "⛈️";
  if (
    code === 1066 ||
    code === 1069 ||
    code === 1072 ||
    code === 1114 ||
    code === 1117 ||
    (code >= 1204 && code <= 1237) ||
    (code >= 1249 && code <= 1264)
  ) {
    return "🌨️";
  }
  if (
    code === 1063 ||
    (code >= 1150 && code <= 1195) ||
    (code >= 1240 && code <= 1246)
  ) {
    return "🌧️";
  }
  return "🌡️";
}