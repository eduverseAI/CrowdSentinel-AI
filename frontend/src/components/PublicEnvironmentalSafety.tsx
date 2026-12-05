import { useEffect, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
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

  const { current_conditions, active_advisories, data_freshness, venue_name } = data;

  return (
    <section className="public-environmental-safety" id="environmental-safety" aria-labelledby="pes-title">
      <div className="container">
        <header className="pes-header">
          <h2 id="pes-title">Environmental Safety</h2>
          <p className="pes-subtitle">
            Current conditions and committee advisories for {venue_name}.
            {data_freshness !== "fresh" && <span className="pes-freshness"> ({data_freshness})</span>}
          </p>
        </header>

        {current_conditions && <WeatherCard conditions={current_conditions} />}

        {active_advisories.length > 0 && <AdvisoriesList advisories={active_advisories} />}

        <div className="pes-disclaimer">
          <strong>Important:</strong> This information is provided for general awareness only.
          It is not a substitute for official weather warnings or instructions from authorised event personnel.
          In an emergency, contact local emergency services directly.
        </div>
      </div>
    </section>
  );
}

function WeatherCard({ conditions }: { conditions: EnvironmentalWeatherResponse["current_conditions"] }) {
  if (!conditions) return null;
  return (
    <div className="pes-weather-card">
      <div className="pes-weather-main">
        <div className="pes-weather-icon" aria-hidden="true">
          {getWeatherIcon(conditions.weather_code)}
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
          <span className="pes-value">{conditions.wind_speed_kmh.toFixed(0)} km/h</span>
          {conditions.wind_gusts_kmh && conditions.wind_gusts_kmh > conditions.wind_speed_kmh && (
            <span className="pes-gusts">Gusts {conditions.wind_gusts_kmh.toFixed(0)} km/h</span>
          )}
        </div>
        <div className="pes-weather-item">
          <span className="pes-label">Observed</span>
          <span className="pes-value">{new Date(conditions.observation_time).toLocaleString()}</span>
        </div>
      </div>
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
  if (code === 0) return "☀️";
  if (code <= 3) return "🌤️";
  if (code <= 48) return "🌫️";
  if (code <= 57) return "🌦️";
  if (code <= 67) return "🌧️";
  if (code <= 77) return "🌨️";
  if (code <= 82) return "🌦️";
  if (code <= 86) return "🌨️";
  if (code >= 95) return "⛈️";
  return "🌡️";
}