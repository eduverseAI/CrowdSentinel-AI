import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  demoAlerts,
  demoIncidents,
  demoPersonnel,
  demoRisk,
  demoVenue,
  demoZones,
} from "../../data/demoDashboard";
import type {
  AlertStatus,
  DashboardAlert,
  Incident,
  IncidentCategory,
  Severity,
  Zone,
} from "../../types/dashboard";
import DashboardLayout, { committeeNav } from "./DashboardLayout";
import {
  Card,
  Icon,
  SectionHeader,
  SeverityBadge,
  StatCard,
  StatusPill,
} from "./DashboardPrimitives";
import type { Personnel } from "../../types/dashboard";
import GeospatialModule from "./GeospatialModule";
import VideoAnalysisModule from "./VideoAnalysisModule";
import VolunteerActivityFeed from "./VolunteerActivityFeed";

const categories: IncidentCategory[] = [
  "Overcrowding",
  "Medical",
  "Fire/Smoke",
  "Suspicious Activity",
  "Lost Person",
  "Gate Blockage",
  "Other",
];
const severityFilters: (Severity | "all")[] = [
  "all",
  "info",
  "low",
  "medium",
  "high",
  "critical",
];
const statusFilters: (AlertStatus | "all")[] = [
  "all",
  "New",
  "Acknowledged",
  "Escalated",
  "Resolved",
];

interface CommitteeDashboardProps {
  person: Personnel;
  onSignOut: () => void;
  signingOut: boolean;
  section?: "video-analysis" | "venue-map" | "alerts" | "incidents";
}

export default function CommitteeDashboard({
  person,
  onSignOut,
  signingOut,
  section,
}: CommitteeDashboardProps) {
  const [currentHash, setCurrentHash] = useState(window.location.hash);
  const [alerts, setAlerts] = useState(demoAlerts);
  const [incidents, setIncidents] = useState(demoIncidents);
  const [selectedZone, setSelectedZone] = useState<Zone>(demoZones[3]);
  const [severityFilter, setSeverityFilter] = useState<Severity | "all">("all");
  const [statusFilter, setStatusFilter] = useState<AlertStatus | "all">("all");
  const [query, setQuery] = useState("");
  const [categorizing, setCategorizing] = useState<DashboardAlert | null>(null);
  const [category, setCategory] = useState<IncidentCategory>("Overcrowding");
  const [priority, setPriority] = useState<Severity>("medium");
  const [activity, setActivity] = useState<string[]>([]);
  const [toast, setToast] = useState("");

  useEffect(() => {
    function updateHash() {
      setCurrentHash(window.location.hash);
    }
    window.addEventListener("hashchange", updateHash);
    return () => window.removeEventListener("hashchange", updateHash);
  }, []);

  useEffect(() => {
    if (!section) return;
    document.getElementById(section)?.scrollIntoView({ block: "start" });
  }, [section]);

  const sectionByHash: Record<string, NonNullable<CommitteeDashboardProps["section"]>> = {
    "video-analysis": "video-analysis",
    "venue-map": "venue-map",
    alerts: "alerts",
    incidents: "incidents",
  };
  const hashSection = Object.entries(sectionByHash)
    .find(([hash]) => hash === currentHash.slice(1))?.[1];
  const selectedSection = section ?? hashSection;
  const sectionTitles: Record<NonNullable<CommitteeDashboardProps["section"]>, string> = {
    "video-analysis": "Video Analysis",
    "venue-map": "Live Map",
    alerts: "Alerts",
    incidents: "Incidents",
  };
  const sectionPaths: Record<NonNullable<CommitteeDashboardProps["section"]>, string> = {
    "video-analysis": "/dashboard/committee/video-analysis",
    "venue-map": "/dashboard/committee/map",
    alerts: "/dashboard/committee/alerts",
    incidents: "/dashboard/committee/incidents",
  };

  const filteredAlerts = useMemo(() => alerts.filter((alert) => {
    const matchesSeverity = severityFilter === "all" || alert.severity === severityFilter;
    const matchesStatus = statusFilter === "all" || alert.status === statusFilter;
    const searchText = `${alert.title} ${alert.location} ${alert.status}`.toLowerCase();
    return matchesSeverity && matchesStatus && searchText.includes(query.toLowerCase());
  }), [alerts, query, severityFilter, statusFilter]);

  function updateAlert(id: string, status: AlertStatus, message: string) {
    setAlerts((current) => current.map((alert) => alert.id === id ? { ...alert, status } : alert));
    setActivity((current) => [`${message} · just now`, ...current]);
    setToast(message);
    window.setTimeout(() => setToast(""), 3200);
  }

  function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!categorizing) return;
    const currentAlert = categorizing;
    setAlerts((current) => current.map((alert) => alert.id === currentAlert.id
      ? { ...alert, category, priority }
      : alert));
    const created: Incident = {
      id: `i-${Date.now()}`,
      title: currentAlert.title,
      location: currentAlert.location,
      time: "just now",
      category,
      status: "Open",
      severity: priority,
    };
    setIncidents((current) => [created, ...current]);
    setActivity((current) => [`Categorized ${currentAlert.title} as ${category} · just now`, ...current]);
    setCategorizing(null);
    setToast("Incident categorized and added to the activity timeline.");
  }

  const riskLabel = selectedZone.risk === "critical" ? "Immediate review" : selectedZone.risk === "high" ? "Elevated" : "Within demo range";

  return (
    <DashboardLayout
      role="committee"
      person={person}
      title={selectedSection ? sectionTitles[selectedSection] : "Operations overview"}
      activeHref={selectedSection ? sectionPaths[selectedSection] : "/dashboard/committee"}
      nav={committeeNav}
      alerts={alerts}
      onSignOut={onSignOut}
      signingOut={signingOut}
      onSearch={setQuery}
    >
      <div className="dashboard-page-intro">
        <div><h2>Good afternoon, {person.name.split(" ")[0]}</h2><p>Here’s the illustrative picture for today’s event.</p></div>
        <div className="event-chip"><span className="event-chip-dot" /> EVENT IN PROGRESS <span>·</span> Demo only</div>
      </div>

      <div className="stats-grid">
        <StatCard label="People currently present" value={demoVenue.present.toLocaleString()} note={`↑ ${demoVenue.previousCheckTrendPercent}% from the previous check · demo`} icon="users" tone="purple" />
        <StatCard label="Estimated visitors" value={demoVenue.visitors.toLocaleString()} note={`Demo estimate · event capacity ${demoVenue.capacity.toLocaleString()}`} icon="chart" tone="blue" />
        <StatCard label="Security on duty" value={String(demoPersonnel.total)} note={`${demoPersonnel.security} security · ${demoPersonnel.volunteers} volunteers`} icon="clipboard" tone="green" />
      </div>

      <VolunteerActivityFeed />

      <div className="committee-main-grid">
        <div className="committee-primary">
          <Card className="venue-card">
            <div className="venue-card-top">
              <div><span className="card-kicker">VENUE OVERVIEW</span><h2>{demoVenue.name}</h2><p>{demoVenue.event} <span>·</span> {demoVenue.eventTime}</p></div>
              <span className="venue-location-tag"><Icon name="map" size={15} /> {demoVenue.location}</span>
            </div>
            <div className="venue-stats-row">
              <div><span>OCCUPANCY</span><strong>{demoVenue.occupancy}%</strong><small>{demoVenue.present.toLocaleString()} / {demoVenue.capacity.toLocaleString()} capacity</small></div>
              <div className="occupancy-progress"><span><i style={{ width: `${demoVenue.occupancy}%` }} /></span><small>Comfortable capacity range · demo</small></div>
              <div className="gate-count"><span>GATES OPEN</span><strong>{demoVenue.openGates} <small>/ {demoVenue.totalGates}</small></strong><small>{demoVenue.closedGate} temporarily closed</small></div>
            </div>
          </Card>

          <Card className="venue-map-card" >
            <SectionHeader title="Venue density map" detail="Select a zone to inspect its illustrative conditions." action={<span className="map-live-tag"><i /> DEMO MAP</span>} />
            <div className="map-and-detail" id="live-map">
              <div className="stadium-map" aria-label="Interactive illustrative stadium zones">
                <div className="stadium-label stadium-north">NORTH STAND</div>
                <div className="stadium-label stadium-south">SOUTH STAND</div>
                <button className={`zone-shape zone-north density-${demoZones[0].level.toLowerCase()}`} aria-label={`${demoZones[0].name}, ${demoZones[0].density}% density`} onClick={() => setSelectedZone(demoZones[0])}>NORTH</button>
                <button className={`zone-shape zone-east density-${demoZones[1].level.toLowerCase()}`} aria-label={`${demoZones[1].name}, ${demoZones[1].density}% density`} onClick={() => setSelectedZone(demoZones[1])}>EAST</button>
                <button className={`zone-shape zone-field density-${demoZones[2].level.toLowerCase()}`} aria-label={`${demoZones[2].name}, ${demoZones[2].density}% density`} onClick={() => setSelectedZone(demoZones[2])}>FIELD</button>
                <button className={`zone-shape zone-south density-${demoZones[3].level.toLowerCase()}`} aria-label={`${demoZones[3].name}, ${demoZones[3].density}% density`} onClick={() => setSelectedZone(demoZones[3])}>SOUTH</button>
                <button className={`zone-shape zone-west density-${demoZones[4].level.toLowerCase()}`} aria-label={`${demoZones[4].name}, ${demoZones[4].density}% density`} onClick={() => setSelectedZone(demoZones[4])}>WEST</button>
                <span className="map-gate gate-a">A</span><span className="map-gate gate-b">B</span><span className="map-gate gate-c">C</span><span className="map-gate gate-d">D</span><span className="map-gate gate-e">E</span>
              </div>
              <div className="zone-detail-panel">
                <span className="card-kicker">SELECTED ZONE</span>
                <h3>{selectedZone.name}</h3>
                <div className="zone-density-value">{selectedZone.density}<span>%</span></div>
                <div className="zone-progress"><i className={`density-fill-${selectedZone.level.toLowerCase()}`} style={{ width: `${selectedZone.density}%` }} /></div>
                <div className="zone-detail-row"><span>Density</span><strong>{selectedZone.level}</strong></div>
                <div className="zone-detail-row"><span>Movement</span><strong>{selectedZone.movement === "Inflow" ? "↓ Inflow" : selectedZone.movement === "Outflow" ? "↑ Outflow" : "↔ Stable"}</strong></div>
                <div className="zone-detail-row"><span>Demo risk</span><strong className={`risk-text-${selectedZone.risk}`}>{riskLabel}</strong></div>
                <div className="zone-detail-row"><span>People estimate</span><strong>{selectedZone.people.toLocaleString()}</strong></div>
              </div>
            </div>
            <div className="density-legend"><span>Density</span>{(["Low", "Moderate", "High", "Critical"] as const).map((level) => <span key={level}><i className={`legend-${level.toLowerCase()}`} />{level}</span>)}</div>
            <div className="zone-bars">{demoZones.filter((zone) => `${zone.name} ${zone.gate}`.toLowerCase().includes(query.toLowerCase())).map((zone) => <button key={zone.id} className="zone-bar-row" onClick={() => setSelectedZone(zone)}><span>{zone.name}</span><span className="zone-bar-track"><i className={`density-fill-${zone.level.toLowerCase()}`} style={{ width: `${zone.density}%` }} /></span><strong>{zone.density}%</strong></button>)}</div>
          </Card>

          <Card className="risk-card">
            <SectionHeader title="Crowd movement & risk" detail="Illustrative, non-predictive indicators." />
            <div className="risk-overview">
              <div className="risk-score-wrap"><div className="risk-score"><strong>{demoRisk.score}</strong><span>/100</span></div><small>DEMO RISK SCORE</small></div>
              <div className="risk-factors"><div><i className="factor-dot factor-amber" /><span>Elevated density</span><strong>{demoZones[3].name}</strong></div><div><i className="factor-dot factor-green" /><span>Movement pattern</span><strong>Mostly steady · demo</strong></div><div><i className="factor-dot factor-purple" /><span>Gate status</span><strong>{demoVenue.openGates} of {demoVenue.totalGates} open</strong></div></div>
              <div className="flow-tile"><span>ENTRY FLOW · DEMO</span><strong>↓ {demoRisk.entryPerTenMinutes.toLocaleString()}</strong><small>estimated people / 10 min</small></div>
              <div className="flow-tile"><span>EXIT FLOW · DEMO</span><strong>↑ {demoRisk.exitPerTenMinutes.toLocaleString()}</strong><small>estimated people / 10 min</small></div>
            </div>
          </Card>
        </div>

        <aside className="committee-rail">
          <Card className="alerts-card" id="alerts">
            <SectionHeader title="Active alerts" detail={`${alerts.filter((alert) => alert.status !== "Resolved").length} open · demo feed`} action={<span className="alert-count">{alerts.filter((alert) => alert.status === "New").length} new</span>} />
            <div className="alert-filters">
              <label>Severity<select value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value as Severity | "all")}>{severityFilters.map((severity) => <option value={severity} key={severity}>{severity === "all" ? "All" : severity}</option>)}</select></label>
              <label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as AlertStatus | "all")}>{statusFilters.map((status) => <option value={status} key={status}>{status === "all" ? "All" : status}</option>)}</select></label>
            </div>
            <div className="alert-list">
              {filteredAlerts.map((alert) => <article className="alert-item" key={alert.id}>
                <div className={`alert-indicator indicator-${alert.severity}`} />
                <div className="alert-item-main"><div className="alert-item-title"><h3>{alert.title}</h3><SeverityBadge severity={alert.severity} /></div><p>{alert.location}</p><div className="alert-item-meta"><span>{alert.time}</span><StatusPill>{alert.status}</StatusPill></div>
                  {alert.category && <p className="alert-category">Category: {alert.category} · Priority: {alert.priority}</p>}
                  <div className="alert-actions">
                    {alert.status === "New" && <button type="button" onClick={() => updateAlert(alert.id, "Acknowledged", `Acknowledged ${alert.title}`)}><Icon name="check" size={14} /> Acknowledge</button>}
                    {alert.status !== "Resolved" && alert.status !== "Escalated" && <button type="button" className="text-action" onClick={() => updateAlert(alert.id, "Escalated", `Escalated ${alert.title}`)}>Escalate</button>}
                    <button type="button" className="text-action" onClick={() => { setCategorizing(alert); setCategory(alert.category ?? "Overcrowding"); setPriority(alert.priority ?? alert.severity); }}>Categorize</button>
                    {alert.status !== "Resolved" && <button type="button" className="text-action" onClick={() => updateAlert(alert.id, "Resolved", `Resolved ${alert.title}`)}>Resolve</button>}
                  </div>
                </div>
              </article>)}
              {!filteredAlerts.length && <div className="empty-state"><Icon name="bell" /><strong>No matching alerts</strong><span>Try changing the filters or search.</span></div>}
            </div>
          </Card>
          <Card className="activity-card" id="incidents">
            <SectionHeader title="Recent activity" detail="Incident timeline · demo" />
            <div className="activity-timeline">
              {activity.map((item, index) => <div className="activity-event" key={`${item}-${index}`}><span className="activity-icon"><Icon name="check" size={15} /></span><div><p>{item}</p><small>Operations · just now</small></div></div>)}
              {incidents.map((incident) => <div className="activity-event" key={incident.id}><span className={`activity-icon activity-${incident.severity}`}><Icon name="alert" size={15} /></span><div><p><strong>{incident.title}</strong> · {incident.location}</p><small>{incident.time} · {incident.category} · {incident.status}</small></div></div>)}
            </div>
            {!incidents.length && !activity.length && <p className="empty-copy">No recent activity to show.</p>}
          </Card>
          <Card className="team-summary">
            <div className="team-summary-icon"><Icon name="users" size={19} /></div><div><strong>{demoPersonnel.total} personnel on duty</strong><p>{demoPersonnel.security} security · {demoPersonnel.volunteers} volunteers</p></div><a href="/dashboard/committee/team" title="Open security team workspace" aria-label="Open security team workspace"><Icon name="arrow" size={16} /></a>
            <small>Open illustrative staffing workspace</small>
          </Card>
        </aside>
      </div>
      <VideoAnalysisModule />
      <GeospatialModule />
      {toast && <div className="dashboard-toast" role="status">{toast}</div>}
      {categorizing && <div className="dash-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCategorizing(null); }}>
        <section className="dash-modal" role="dialog" aria-modal="true" aria-labelledby="categorize-title">
          <button type="button" className="modal-close" aria-label="Close dialog" onClick={() => setCategorizing(null)}>×</button>
          <span className="card-kicker">ALERT MANAGEMENT</span><h2 id="categorize-title">Categorize incident</h2><p className="modal-description">{categorizing.title} · {categorizing.location}</p>
          <form onSubmit={saveCategory} className="modal-form">
            <label>Incident category<select value={category} onChange={(event) => setCategory(event.target.value as IncidentCategory)}>{categories.map((option) => <option key={option}>{option}</option>)}</select></label>
            <label>Priority<select value={priority} onChange={(event) => setPriority(event.target.value as Severity)}>{severityFilters.filter((value): value is Severity => value !== "all").map((option) => <option key={option}>{option}</option>)}</select></label>
            <div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setCategorizing(null)}>Cancel</button><button type="submit" className="solid-button">Save category</button></div>
          </form>
        </section>
      </div>}
    </DashboardLayout>
  );
}
