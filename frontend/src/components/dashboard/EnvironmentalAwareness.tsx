import { useEffect, useState } from "react";
import { videoAnalysisApi } from "../../lib/videoAnalysis";
import {
  formatWeatherFreshnessDetail,
  formatWeatherLastUpdated,
  getUnavailableWeatherHelp,
  isWeatherStale,
  toEnvironmentalAssessment,
} from "../../lib/weather";
import type {
  EnvironmentalWeatherResponse,
  EnvironmentalAssessmentResponse,
  EnvironmentalAdvisory,
} from "../../types/videoAnalysis";
import {
  Card,
  Icon,
  SectionHeader,
  StatusPill,
} from "./DashboardPrimitives";
import "./EnvironmentalAwareness.css";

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

export default function EnvironmentalAwareness({
  venueId,
}: { venueId: string }) {
  const [weather, setWeather] = useState<EnvironmentalWeatherResponse | null>(null);
  const [assessment, setAssessment] = useState<EnvironmentalAssessmentResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const w = await videoAnalysisApi.environmental.getWeather(venueId);
        if (!active) return;
        setWeather(w);
        setAssessment(toEnvironmentalAssessment(w));
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load environmental data.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, [venueId]);

  if (loading) return <div className="ea-loading">Loading environmental awareness…</div>;
  if (error) return <div className="ea-error" role="alert">{error}</div>;

  return (
    <section className="environmental-awareness" aria-labelledby="ea-title">
      <div className="ea-header">
        <SectionHeader
          title="Environmental Awareness"
          detail={weather?.venue_name || "Current conditions for your area"}
        />
      </div>

      {weather && <WeatherCard weather={weather} />}

      {assessment && <IndicatorsPanel assessment={assessment} />}

      {weather?.active_advisories?.length && <AdvisoriesPanel advisories={weather.active_advisories} />}
    </section>
  );
}

function WeatherCard({ weather }: { weather: EnvironmentalWeatherResponse }) {
  const c = weather.current_conditions;
  if (!c) return (
    <Card className="ea-card ea-weather-unavailable">
      <SectionHeader title="Current Weather" detail="Unavailable" />
      <p className="ea-unavailable">
        {getUnavailableWeatherHelp(weather)}
      </p>
      <p className="ea-indicators-note">Weather data by {weather.data_source || "WeatherAPI.com"}</p>
    </Card>
  );

  const stale = isWeatherStale(weather);
  const lastUpdated = formatWeatherLastUpdated(weather);

  return (
    <Card className="ea-card ea-weather">
      <SectionHeader
        title="Current Weather"
        detail={`${formatWeatherFreshnessDetail(weather)} · Weather data by ${weather.data_source || "WeatherAPI.com"}`}
      />
      {stale && (
        <p className="ea-unavailable" role="status">
          Showing cached conditions (stale){weather.error ? `: ${weather.error}` : "."}
        </p>
      )}
      <div className="ea-weather-grid">
        <div className="ea-weather-item">
          <Icon name="cloud" size={28} />
          <div>
            <strong>{c.weather_description}</strong>
            <span className="ea-temp">{c.temperature_celsius.toFixed(1)}°C</span>
            {c.apparent_temperature_celsius !== null && (
              <span className="ea-feels">Feels like {c.apparent_temperature_celsius.toFixed(1)}°C</span>
            )}
          </div>
        </div>
        <div className="ea-weather-item">
          <span style={{ transform: "rotate(90deg)", display: "inline-block" }}>
            <Icon name="cloud" size={28} />
          </span>
          <div>
            <span>Precipitation</span>
            <strong>{c.precipitation_mm.toFixed(1)} mm</strong>
            {c.precipitation_probability !== null && (
              <span>{c.precipitation_probability}% chance</span>
            )}
          </div>
        </div>
        <div className="ea-weather-item">
          <span style={{ transform: c.wind_direction_degrees ? `rotate(${c.wind_direction_degrees}deg)` : "none", display: "inline-block" }}>
            <Icon name="arrow" size={28} />
          </span>
          <div>
            <span>Wind</span>
            <strong>{c.wind_speed_kmh.toFixed(0)} km/h{c.wind_direction_compass ? ` (${c.wind_direction_compass})` : ""}</strong>
            {c.wind_gusts_kmh && c.wind_gusts_kmh > c.wind_speed_kmh && (
              <span>Gusts {c.wind_gusts_kmh.toFixed(0)} km/h</span>
            )}
          </div>
        </div>
        {(c.humidity_percent != null || c.uv_index != null || c.visibility_km != null) && (
          <div className="ea-weather-item">
            <Icon name="cloud" size={28} />
            <div>
              <span>Conditions</span>
              <strong>
                {c.humidity_percent != null ? `${c.humidity_percent}% humidity` : "Atmosphere"}
              </strong>
              <span>
                {[
                  c.cloud_cover_percent != null ? `${c.cloud_cover_percent}% cloud` : null,
                  c.visibility_km != null ? `Vis ${c.visibility_km.toFixed(1)} km` : null,
                  c.uv_index != null ? `UV ${c.uv_index}` : null,
                ].filter(Boolean).join(" · ")}
              </span>
            </div>
          </div>
        )}
        <div className="ea-weather-item">
          <Icon name="clock" size={28} />
          <div>
            <span>Last updated</span>
            <strong>{lastUpdated}</strong>
          </div>
        </div>
      </div>
    </Card>
  );
}

function IndicatorsPanel({ assessment }: { assessment: EnvironmentalAssessmentResponse }) {
  if (assessment.indicators.length === 0) return (
    <Card className="ea-card ea-indicators-none">
      <SectionHeader title="Environmental Indicators" detail="No concerns detected" />
      <p className="ea-no-indicators">Current conditions show no environmental concerns at this time.</p>
    </Card>
  );

  return (
    <Card className="ea-card ea-indicators">
      <SectionHeader
        title="Environmental Indicators"
        detail={`${assessment.indicators.length} concern${assessment.indicators.length !== 1 ? "s" : ""}`}
      />
      <div className="ea-indicators-list">
        {assessment.indicators.map((ind, idx) => (
          <div key={`${ind.concern_type}-${idx}`} className="ea-indicator">
            <div className="ea-indicator-main">
              <span className="ea-indicator-type">{CATEGORY_LABELS[ind.concern_type] || ind.concern_type}</span>
              <h4>{ind.title}</h4>
              <p>{ind.description}</p>
            </div>
            <div className="ea-indicator-precaution">
              <Icon name="check" size={16} />
              <span>{ind.precaution}</span>
            </div>
            <div className="ea-indicator-meta">
              <span className={`ea-severity ea-severity-${ind.severity}`}>{ind.severity}</span>
              <span className="ea-source">{ind.source === "weather_observation" ? "Weather observation" : "Verified report"}</span>
            </div>
          </div>
        ))}
      </div>
      <p className="ea-indicators-note">
        <strong>Note:</strong> Indicators are based on {assessment.data_source}.
        They are advisory only — not predictions or emergency declarations.
        Always follow instructions from authorised event personnel and emergency services.
      </p>
    </Card>
  );
}

function AdvisoriesPanel({ advisories }: { advisories: EnvironmentalAdvisory[] }) {
  const active = advisories.filter(a => a.status === "active");
  if (active.length === 0) return null;

  return (
    <Card className="ea-card ea-advisories">
      <SectionHeader title="Active Advisories" detail={`${active.length} from the committee`} />
      <div className="ea-advisories-list">
        {active.map(adv => (
          <div key={adv.id} className="ea-advisory-item">
            <div className="ea-advisory-header">
              <h4>{adv.title}</h4>
              <StatusPill>{adv.status}</StatusPill>
            </div>
            <p className="ea-advisory-desc">{adv.description}</p>
            {adv.location_area && <p className="ea-advisory-location"><Icon name="map" size={14} /> {adv.location_area}</p>}
            <div className="ea-advisory-precautions">
              <strong>Recommended precautions:</strong> {adv.recommended_precautions}
            </div>
            <div className="ea-advisory-meta">
              <span>Category: {CATEGORY_LABELS[adv.concern_category] || adv.concern_category}</span>
              {adv.expires_at && <span>Expires: {new Date(adv.expires_at).toLocaleString()}</span>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}