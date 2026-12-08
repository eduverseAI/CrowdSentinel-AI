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
  EnvironmentalAdvisoryCreate,
  EnvironmentalReport,
} from "../../types/videoAnalysis";
import {
  Card,
  Icon,
  SectionHeader,
  StatusPill,
} from "./DashboardPrimitives";
import "./EnvironmentalRiskIntelligence.css";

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

export default function EnvironmentalRiskIntelligence({
  venueId,
}: { venueId: string }) {
  const [weather, setWeather] = useState<EnvironmentalWeatherResponse | null>(null);
  const [assessment, setAssessment] = useState<EnvironmentalAssessmentResponse | null>(null);
  const [advisories, setAdvisories] = useState<EnvironmentalAdvisory[]>([]);
  const [reports, setReports] = useState<EnvironmentalReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creatingAdvisory, setCreatingAdvisory] = useState(false);
  const [editingAdvisory, setEditingAdvisory] = useState<EnvironmentalAdvisory | null>(null);
  const [formData, setFormData] = useState<EnvironmentalAdvisoryCreate>({
    title: "",
    description: "",
    concern_category: "rain",
    location_area: "",
    recommended_precautions: "",
    expires_at: "",
  });
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [w, adv, r] = await Promise.all([
          videoAnalysisApi.environmental.getWeather(venueId),
          videoAnalysisApi.environmental.listAdvisories(),
          videoAnalysisApi.environmental.listReports(),
        ]);
        if (!active) return;
        setWeather(w);
        setAssessment(toEnvironmentalAssessment(w));
        setAdvisories(adv);
        setReports(r);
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

  function resetForm() {
    setFormData({
      title: "",
      description: "",
      concern_category: "rain",
      location_area: "",
      recommended_precautions: "",
      expires_at: "",
    });
    setFormError(null);
  }

  function startCreateAdvisory() {
    resetForm();
    setCreatingAdvisory(true);
    setEditingAdvisory(null);
  }

  function startEditAdvisory(advisory: EnvironmentalAdvisory) {
    setFormData({
      title: advisory.title,
      description: advisory.description,
      concern_category: advisory.concern_category,
      location_area: advisory.location_area || "",
      recommended_precautions: advisory.recommended_precautions,
      expires_at: advisory.expires_at ? advisory.expires_at.slice(0, 16) : "",
    });
    setEditingAdvisory(advisory);
    setCreatingAdvisory(false);
    setFormError(null);
  }

  async function submitAdvisory(event: React.FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!formData.title.trim() || !formData.description.trim() || !formData.recommended_precautions.trim()) {
      setFormError("Title, description, and recommended precautions are required.");
      return;
    }
    try {
      const payload = {
        title: formData.title,
        description: formData.description,
        concern_category: formData.concern_category,
        location_area: formData.location_area || undefined,
        recommended_precautions: formData.recommended_precautions,
        expires_at: formData.expires_at || undefined,
      };
      if (editingAdvisory) {
        await videoAnalysisApi.environmental.updateAdvisory(editingAdvisory.id, payload);
      } else {
        await videoAnalysisApi.environmental.createAdvisory(payload);
      }
      resetForm();
      setEditingAdvisory(null);
      setCreatingAdvisory(false);
      // Reload
      const adv = await videoAnalysisApi.environmental.listAdvisories();
      setAdvisories(adv);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to save advisory.");
    }
  }

  async function withdrawAdvisory(advisoryId: string) {
    if (!window.confirm("Withdraw this advisory? It will no longer be shown to volunteers or the public.")) return;
    try {
      await videoAnalysisApi.environmental.withdrawAdvisory(advisoryId);
      const adv = await videoAnalysisApi.environmental.listAdvisories();
      setAdvisories(adv);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to withdraw advisory.");
    }
  }

  async function verifyReport(reportId: string) {
    try {
      await videoAnalysisApi.environmental.verifyReport(reportId);
      const r = await videoAnalysisApi.environmental.listReports();
      setReports(r);
      // Also refresh assessment since verified reports affect it
      const a = await videoAnalysisApi.environmental.getAssessment(venueId);
      setAssessment(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to verify report.");
    }
  }

  async function rejectReport(reportId: string) {
    try {
      await videoAnalysisApi.environmental.rejectReport(reportId);
      const r = await videoAnalysisApi.environmental.listReports();
      setReports(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject report.");
    }
  }

  if (loading) return <div className="eri-loading">Loading environmental intelligence…</div>;
  if (error) return <div className="eri-error" role="alert">{error}</div>;

  return (
    <section className="environmental-risk-intelligence" aria-labelledby="eri-title">
      <div className="eri-header">
        <SectionHeader
          title="Environmental Risk Intelligence"
          detail={weather?.venue_name || "Venue environmental conditions"}
        />
      </div>

      {weather && <WeatherSummaryCard weather={weather} />}

      {assessment && <IndicatorsPanel assessment={assessment} />}

      <AdvisoriesPanel
        advisories={advisories}
        onCreate={startCreateAdvisory}
        onEdit={startEditAdvisory}
        onWithdraw={withdrawAdvisory}
        creating={creatingAdvisory}
        editing={editingAdvisory}
        formData={formData}
        setFormData={setFormData}
        formError={formError}
        onCancel={() => { resetForm(); setCreatingAdvisory(false); setEditingAdvisory(null); }}
        onSubmit={submitAdvisory}
      />

      <ReportsPanel
        reports={reports}
        onVerify={verifyReport}
        onReject={rejectReport}
      />
    </section>
  );
}

function WeatherSummaryCard({ weather }: { weather: EnvironmentalWeatherResponse }) {
  const c = weather.current_conditions;
  if (!c) return (
    <Card className="eri-card eri-weather-unavailable">
      <SectionHeader title="Current Weather" detail="Unavailable" />
      <p className="eri-unavailable">
        {getUnavailableWeatherHelp(weather)}
      </p>
      <p className="eri-indicators-note">Weather data by {weather.data_source || "WeatherAPI.com"}</p>
    </Card>
  );

  const stale = isWeatherStale(weather);
  const lastUpdated = formatWeatherLastUpdated(weather);

  return (
    <Card className="eri-card eri-weather-summary">
      <SectionHeader
        title="Current Weather"
        detail={`${weather.venue_name} · ${formatWeatherFreshnessDetail(weather)}`}
      />
      {stale && (
        <p className="eri-unavailable" role="status">
          Showing cached conditions (stale){weather.error ? `: ${weather.error}` : "."}
        </p>
      )}
      <div className="eri-weather-grid">
        <div className="eri-weather-item">
          <Icon name="cloud" size={24} />
          <div>
            <strong>{c.weather_description}</strong>
            <span>{c.temperature_celsius.toFixed(1)}°C</span>
            {c.apparent_temperature_celsius !== null && (
              <span className="eri-feels-like">Feels like {c.apparent_temperature_celsius.toFixed(1)}°C</span>
            )}
          </div>
        </div>
        <div className="eri-weather-item">
          <span style={{ transform: "rotate(90deg)", display: "inline-block" }}>
            <Icon name="cloud" size={24} />
          </span>
          <div>
            <span>Precipitation</span>
            <strong>{c.precipitation_mm.toFixed(1)} mm</strong>
            {c.precipitation_probability !== null && (
              <span>{c.precipitation_probability}% chance</span>
            )}
          </div>
        </div>
        <div className="eri-weather-item">
          <span style={{ transform: c.wind_direction_degrees ? `rotate(${c.wind_direction_degrees}deg)` : "none", display: "inline-block" }}>
            <Icon name="arrow" size={24} />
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
          <div className="eri-weather-item">
            <Icon name="cloud" size={24} />
            <div>
              <span>Atmosphere</span>
              <strong>
                {c.humidity_percent != null ? `${c.humidity_percent}% humidity` : "Live conditions"}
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
        <div className="eri-weather-item">
          <Icon name="clock" size={24} />
          <div>
            <span>Last updated</span>
            <strong>{lastUpdated}</strong>
            <span className="eri-source">Weather data by {weather.data_source || "WeatherAPI.com"}</span>
          </div>
        </div>
      </div>
    </Card>
  );
}

function IndicatorsPanel({ assessment }: { assessment: EnvironmentalAssessmentResponse }) {
  if (assessment.indicators.length === 0) return (
    <Card className="eri-card eri-indicators-none">
      <SectionHeader title="Environmental Indicators" detail="No concerns detected" />
      <p className="eri-no-indicators">Current conditions and verified reports show no environmental concerns at this time.</p>
    </Card>
  );

  return (
    <Card className="eri-card eri-indicators">
      <SectionHeader
        title="Environmental Indicators"
        detail={`${assessment.indicators.length} concern${assessment.indicators.length !== 1 ? "s" : ""} detected`}
      />
      <div className="eri-indicators-list">
        {assessment.indicators.map((ind, idx) => (
          <div key={`${ind.concern_type}-${idx}`} className="eri-indicator">
            <div className="eri-indicator-main">
              <span className="eri-indicator-type">{CATEGORY_LABELS[ind.concern_type] || ind.concern_type}</span>
              <h4>{ind.title}</h4>
              <p>{ind.description}</p>
            </div>
            <div className="eri-indicator-precaution">
              <Icon name="check" size={16} />
              <span>{ind.precaution}</span>
            </div>
            <div className="eri-indicator-meta">
              <span className={`eri-severity eri-severity-${ind.severity}`}>{ind.severity}</span>
              <span className="eri-source">{ind.source === "weather_observation" ? "Weather observation" : "Verified report"}</span>
            </div>
          </div>
        ))}
      </div>
      <p className="eri-indicators-note">
        <strong>Note:</strong> Indicators are based on {assessment.data_source}.
        They are advisory only — not predictions or emergency declarations.
        Always follow instructions from authorised event personnel and emergency services.
      </p>
    </Card>
  );
}

function AdvisoriesPanel({
  advisories,
  onCreate,
  onEdit,
  onWithdraw,
  creating,
  editing,
  formData,
  setFormData,
  formError,
  onCancel,
  onSubmit,
}: {
  advisories: EnvironmentalAdvisory[];
  onCreate: () => void;
  onEdit: (a: EnvironmentalAdvisory) => void;
  onWithdraw: (id: string) => void;
  creating: boolean;
  editing: EnvironmentalAdvisory | null;
  formData: EnvironmentalAdvisoryCreate;
  setFormData: React.Dispatch<React.SetStateAction<EnvironmentalAdvisoryCreate>>;
  formError: string | null;
  onCancel: () => void;
  onSubmit: (e: React.FormEvent) => void;
}) {
  return (
    <Card className="eri-card eri-advisories">
      <SectionHeader
        title="Committee Advisories"
        detail={`${advisories.filter(a => a.status === "active").length} active`}
        action={<button type="button" className="eri-btn-primary" onClick={onCreate}>+ Create Advisory</button>}
      />

      {(creating || editing) && (
        <form className="eri-advisory-form" onSubmit={onSubmit}>
          <h3>{editing ? "Edit Advisory" : "Create Advisory"}</h3>
          {formError && <p className="eri-form-error" role="alert">{formError}</p>}
          <label>
            Title
            <input type="text" value={formData.title} onChange={e => setFormData({ ...formData, title: e.target.value })} required />
          </label>
          <label>
            Concern Category
            <select value={formData.concern_category} onChange={e => setFormData({ ...formData, concern_category: e.target.value })}>
              <option value="rain">Rain</option>
              <option value="heavy_rain">Heavy Rain</option>
              <option value="heat">Heat</option>
              <option value="wind">Wind</option>
              <option value="severe_weather">Severe Weather</option>
              <option value="waterlogging">Waterlogging</option>
              <option value="poor_drainage">Poor Drainage</option>
              <option value="slippery_pathway">Slippery Pathway</option>
              <option value="excessive_heat">Excessive Heat</option>
              <option value="strong_wind">Strong Wind</option>
              <option value="fallen_object">Fallen Object</option>
              <option value="unstable_structure">Unstable Structure</option>
              <option value="environmental_hazard">Environmental Hazard</option>
              <option value="other">Other</option>
            </select>
          </label>
          <label>
            Location / Pathway (optional)
            <input type="text" value={formData.location_area} onChange={e => setFormData({ ...formData, location_area: e.target.value })} placeholder="e.g., East Concourse, Gate B pathway" />
          </label>
          <label>
            Description
            <textarea value={formData.description} onChange={e => setFormData({ ...formData, description: e.target.value })} rows={3} required placeholder="Describe the environmental concern..." />
          </label>
          <label>
            Recommended Precautions
            <textarea value={formData.recommended_precautions} onChange={e => setFormData({ ...formData, recommended_precautions: e.target.value })} rows={3} required placeholder="What should volunteers and attendees do?" />
          </label>
          <label>
            Expires At (optional)
            <input type="datetime-local" value={formData.expires_at} onChange={e => setFormData({ ...formData, expires_at: e.target.value })} />
          </label>
          <div className="eri-form-actions">
            <button type="button" className="eri-btn-secondary" onClick={onCancel}>Cancel</button>
            <button type="submit" className="eri-btn-primary">{editing ? "Save Changes" : "Create Advisory"}</button>
          </div>
        </form>
      )}

      {advisories.length === 0 && !creating && !editing && (
        <p className="eri-empty">No advisories yet. Create one to communicate environmental precautions.</p>
      )}

      <div className="eri-advisories-list">
        {advisories.map(adv => (
          <div key={adv.id} className={`eri-advisory-item eri-status-${adv.status}`}>
            <div className="eri-advisory-header">
              <h4>{adv.title}</h4>
              <StatusPill>{adv.status}</StatusPill>
            </div>
            <div className="eri-advisory-body">
              <p>{adv.description}</p>
              {adv.location_area && <p className="eri-location"><Icon name="map" size={14} /> {adv.location_area}</p>}
            </div>
            <div className="eri-advisory-precautions">
              <strong>Precautions:</strong> {adv.recommended_precautions}
            </div>
            <div className="eri-advisory-meta">
              <span>Category: {CATEGORY_LABELS[adv.concern_category] || adv.concern_category}</span>
              {adv.expires_at && <span>Expires: {new Date(adv.expires_at).toLocaleString()}</span>}
              <span>Created: {new Date(adv.created_at).toLocaleString()}</span>
            </div>
            <div className="eri-advisory-actions">
              {adv.status === "active" && (
                <button type="button" className="eri-btn-danger" onClick={() => onWithdraw(adv.id)}>
                  <Icon name="arrow" size={14} /> Withdraw
                </button>
              )}
              <button type="button" className="eri-btn-secondary" onClick={() => onEdit(adv)}>
                <Icon name="chevron" size={14} /> Edit
              </button>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function ReportsPanel({
  reports,
  onVerify,
  onReject,
}: {
  reports: EnvironmentalReport[];
  onVerify: (id: string) => void;
  onReject: (id: string) => void;
}) {
  if (reports.length === 0) return (
    <Card className="eri-card eri-reports-empty">
      <SectionHeader title="Environmental Reports" detail="No reports submitted" />
      <p>Environmental reports submitted by visitors will appear here.</p>
    </Card>
  );

  return (
    <Card className="eri-card eri-reports">
      <SectionHeader title="Environmental Reports" detail={`${reports.length} total`} />
      <div className="eri-reports-list">
        {reports.map(report => (
          <div key={report.id} className={`eri-report-item eri-status-${report.status}`}>
            <div className="eri-report-header">
              <span className="eri-report-status">{report.status}</span>
              <span className="eri-report-time">{new Date(report.created_at).toLocaleString()}</span>
            </div>
            {report.location_area && <p className="eri-report-location"><Icon name="map" size={14} /> {report.location_area}</p>}
            <p className="eri-report-desc">{report.description}</p>
            {report.image_url && <p className="eri-report-image">📷 Image attached</p>}
            <div className="eri-report-actions">
              {report.status === "submitted" && (
                <>
                  <button type="button" className="eri-btn-primary" onClick={() => onVerify(report.id)}>
                    <Icon name="check" size={14} /> Verify
                  </button>
                  <button type="button" className="eri-btn-secondary" onClick={() => onReject(report.id)}>
                    <Icon name="close" size={14} /> Reject
                  </button>
                </>
              )}
              {report.status === "verified" && (
                <span className="eri-verified-badge">Verified — included in assessment</span>
              )}
              {report.status === "rejected" && (
                <span className="eri-rejected-badge">Rejected — not included in assessment</span>
              )}
              {report.internal_notes && <p className="eri-internal-notes"><strong>Internal notes:</strong> {report.internal_notes}</p>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}