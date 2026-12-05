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
  WorkspaceNavCard,
} from "./DashboardPrimitives";
import type { Personnel } from "../../types/dashboard";
import GeospatialModule from "./GeospatialModule";
import VideoAnalysisModule from "./VideoAnalysisModule";
import VolunteerActivityFeed from "./VolunteerActivityFeed";
import type { PublicCrowdStatus, PublicCrowdStatusStatus, PublicCrowdStatusCreate, PublicCrowdStatusApproval, VideoAnalysisJob } from "../../types/videoAnalysis";
import { videoAnalysisApi } from "../../lib/videoAnalysis";
import FeedbackManagement from "../FeedbackManagement";
import AnalyticsWorkspace from "./AnalyticsWorkspace";
import EnvironmentalRiskIntelligence from "./EnvironmentalRiskIntelligence";

const categories: IncidentCategory[] = [
  "Overcrowding",
  "Medical",
  "Fire/Smoke",
  "Suspicious Activity",
  "Lost Person",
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
  section?:
    | "video-analysis"
    | "venue-map"
    | "crowd-status"
    | "feedback"
    | "environmental"
    | "alerts"
    | "incidents"
    | "analytics";
}

export default function CommitteeDashboard({person, onSignOut, signingOut, section}: CommitteeDashboardProps) {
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

  // Public Crowd Status (Phase 4C.1)
  const [publicCrowdStatuses, setPublicCrowdStatuses] = useState<PublicCrowdStatus[]>([]);
  const [reviewQueue, setReviewQueue] = useState<PublicCrowdStatus[]>([]);
  const [pcsLoading, setPcsLoading] = useState(false);
  const [pcsError, setPcsError] = useState("");
  const [editingStatus, setEditingStatus] = useState<PublicCrowdStatus | null>(null);
  const [editForm, setEditForm] = useState<Partial<PublicCrowdStatusCreate & PublicCrowdStatusApproval>>({});

  // Video Analysis history for "Create from Video Analysis"
  const [videoAnalyses, setVideoAnalyses] = useState<VideoAnalysisJob[]>([]);
  const [videoAnalysesLoading, setVideoAnalysesLoading] = useState(false);

  useEffect(() => {
    function updateHash() {
      setCurrentHash(window.location.hash);
    }
    window.addEventListener("hashchange", updateHash);
    return () => window.removeEventListener("hashchange", updateHash);
  }, []);

  useEffect(() => {
    void loadPublicCrowdStatuses();
    void loadVideoAnalyses();
  }, []);

  const sectionByHash: Record<string, NonNullable<CommitteeDashboardProps["section"]>> = {
    "video-analysis": "video-analysis",
    "venue-map": "venue-map",
    "crowd-status": "crowd-status",
    feedback: "feedback",
    environmental: "environmental",
    alerts: "alerts",
    incidents: "incidents",
    analytics: "analytics",
  };
  const hashSection = Object.entries(sectionByHash)
    .find(([hash]) => hash === currentHash.slice(1))?.[1];
  const selectedSection = section ?? hashSection;
  const sectionTitles: Record<NonNullable<CommitteeDashboardProps["section"]>, string> = {
    "video-analysis": "Video Analysis",
    "venue-map": "Live Map",
    "crowd-status": "Crowd Status",
    feedback: "Feedback Management",
    environmental: "Environmental Intelligence",
    alerts: "Alerts",
    incidents: "Incidents",
    analytics: "Analytics",
  };
  const sectionPaths: Record<NonNullable<CommitteeDashboardProps["section"]>, string> = {
    "video-analysis": "/dashboard/committee/video-analysis",
    "venue-map": "/dashboard/committee/map",
    "crowd-status": "/dashboard/committee/crowd-status",
    feedback: "/dashboard/committee/feedback",
    environmental: "/dashboard/committee/environmental",
    alerts: "/dashboard/committee/alerts",
    incidents: "/dashboard/committee/incidents",
    analytics: "/dashboard/committee/analytics",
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

  // Public Crowd Status functions (Phase 4C.1)
  async function loadPublicCrowdStatuses() {
    setPcsLoading(true);
    setPcsError("");
    try {
      const [all, review] = await Promise.all([videoAnalysisApi.publicCrowdStatus.getAll(), videoAnalysisApi.publicCrowdStatus.getReviewQueue()]);
      setPublicCrowdStatuses(all);
      setReviewQueue(review);
    } catch (error) {
      setPcsError(error instanceof Error ? error.message : "Failed to load public crowd statuses.");
    } finally {
      setPcsLoading(false);
    }
  }

  async function loadVideoAnalyses() {
    setVideoAnalysesLoading(true);
    try {
      const jobs = await videoAnalysisApi.list();
      // Filter to only completed analyses for the dropdown
      // Do not filter by job.summary — some completed jobs may have summary=null
      // (e.g., if the analysis result lacks a summary). Show them but disable creation.
      const completed = jobs.filter((job) => job.status === "completed");
      setVideoAnalyses(completed);
    } catch (error) {
      // Error is handled by the component's own error state
      console.error("Failed to load video analyses:", error);
    } finally {
      setVideoAnalysesLoading(false);
    }
  }

  function showToast(message: string) {
    setToast(message);
    window.setTimeout(() => setToast(""), 3200);
  }

  function startEditStatus(status: PublicCrowdStatus, action: "approve" | "reject" | "withdraw" | "submit_for_review" | "update") {
    // Set the appropriate movement status based on the action
    let movementStatus: PublicCrowdStatusStatus = status.unusual_movement_status;
    if (action === "approve") {
      movementStatus = "APPROVED";
    } else if (action === "reject") {
      movementStatus = "REJECTED";
    } else if (action === "submit_for_review") {
      movementStatus = "PENDING_REVIEW";
    }
    // For withdraw and update, keep the current status

    setEditingStatus(status);
    setEditForm({
      video_job_id: status.video_job_id,
      crowd_count: status.crowd_count,
      crowd_density_per_m2: status.crowd_density_per_m2,
      unusual_movement_status: movementStatus,
      pathway_area_m2: status.pathway_area_m2,
      pathway_width_m: status.pathway_width_m,
      expires_at: status.expires_at ? status.expires_at.slice(0, 16) : "",
      action,
    });
  }

  function cancelEditStatus() {
    setEditingStatus(null);
    setEditForm({});
  }

  async function submitEditStatus(action: "approve" | "reject" | "withdraw" | "submit_for_review" | "update") {
    if (!editingStatus) return;
    setPcsLoading(true);
    setPcsError("");
    try {
      const body: PublicCrowdStatusApproval = {
        action,
        video_job_id: editingStatus.video_job_id,
        crowd_count: editForm.crowd_count ?? editingStatus.crowd_count,
        crowd_density_per_m2: editForm.crowd_density_per_m2,
        unusual_movement_status: editForm.unusual_movement_status,
        pathway_area_m2: editForm.pathway_area_m2,
        pathway_width_m: editForm.pathway_width_m,
        expires_at: editForm.expires_at,
      };
      let updated: PublicCrowdStatus;
      if (action === "approve") {
        updated = await videoAnalysisApi.publicCrowdStatus.approve(body);
      } else if (action === "reject") {
        updated = await videoAnalysisApi.publicCrowdStatus.reject(body);
      } else if (action === "withdraw") {
        updated = await videoAnalysisApi.publicCrowdStatus.withdraw(body);
      } else if (action === "submit_for_review") {
        updated = await videoAnalysisApi.publicCrowdStatus.submitForReview(body);
      } else if (action === "update") {
        updated = await videoAnalysisApi.publicCrowdStatus.update(body);
      } else {
        throw new Error("Unknown action");
      }
      setPublicCrowdStatuses((current) =>
        current.map((s) => (s.id === updated.id ? updated : s))
      );
      setReviewQueue((current) =>
        current.map((s) => (s.id === updated.id ? updated : s))
      );
      cancelEditStatus();
      showToast(`Public crowd status ${action}d.`);
      await loadPublicCrowdStatuses();
    } catch (error) {
      setPcsError(error instanceof Error ? error.message : `Failed to ${action} status.`);
    } finally {
      setPcsLoading(false);
    }
  }

  async function createFromVideoJob(videoJobId: string, crowdCount: number) {
    setPcsLoading(true);
    setPcsError("");
    try {
      const body: PublicCrowdStatusCreate = {
        video_job_id: videoJobId,
        crowd_count: crowdCount,
        crowd_density_per_m2: null,
        unusual_movement_status: "NOT_ASSESSED",
        pathway_area_m2: null,
        pathway_width_m: null,
        expires_at: null,
      };
      await videoAnalysisApi.publicCrowdStatus.create(body);
      showToast("Public crowd status created for review.");
      await loadPublicCrowdStatuses();
    } catch (error) {
      setPcsError(error instanceof Error ? error.message : "Failed to create public crowd status.");
    } finally {
      setPcsLoading(false);
    }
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
      {!selectedSection && (
        <>
          <div className="dashboard-page-intro">
            <div><h2>Good afternoon, {person.name.split(" ")[0]}</h2><p>Select a dedicated workspace below or review today’s venue overview.</p></div>
            <div className="event-chip"><span className="event-chip-dot" /> EVENT IN PROGRESS <span>·</span> Demo only</div>
          </div>

          <div className="stats-grid">
            <StatCard label="People currently present" value={demoVenue.present.toLocaleString()} note={`↑ ${demoVenue.previousCheckTrendPercent}% from the previous check · demo`} icon="users" tone="purple" />
            <StatCard label="Estimated visitors" value={demoVenue.visitors.toLocaleString()} note={`Demo estimate · event capacity ${demoVenue.capacity.toLocaleString()}`} icon="chart" tone="blue" />
            <StatCard label="Security on duty" value={String(demoPersonnel.total)} note={`${demoPersonnel.security} security · ${demoPersonnel.volunteers} volunteers`} icon="clipboard" tone="green" />
          </div>

          <section className="workspace-hub" aria-label="Committee workspaces">
            <SectionHeader title="Operations workspaces" detail="Open any focused module in its own dedicated view." />
            <div className="workspace-nav-grid">
              <WorkspaceNavCard
                title="Video Analysis & CV"
                description="Upload event video, inspect YOLO11n counts, 16×16 spatial concentration and opt-in optical flow."
                href="/dashboard/committee/video-analysis"
                icon="video"
                badge={`${videoAnalyses.length} completed`}
                tone="blue"
              />
              <WorkspaceNavCard
                title="Live Geospatial Map"
                description="Interactive Leaflet venue map, pathway routing and stadium zone density overview."
                href="/dashboard/committee/map"
                icon="map"
                badge={`${demoVenue.openGates}/${demoVenue.totalGates} gates`}
                tone="green"
              />
              <WorkspaceNavCard
                title="Public Crowd Status"
                description="Review, approve, or withdraw crowd status snapshots published to the public portal."
                href="/dashboard/committee/crowd-status"
                icon="shield"
                badge={reviewQueue.length > 0 ? `${reviewQueue.length} in queue` : "Up to date"}
                tone="purple"
              />
              <WorkspaceNavCard
                title="Feedback Management"
                description="Triage public issue reports, filter by status or category and record resolutions."
                href="/dashboard/committee/feedback"
                icon="file"
                tone="amber"
              />
              <WorkspaceNavCard
                title="Environmental Intelligence"
                description="Monitor live venue weather, environmental indicators and committee safety advisories."
                href="/dashboard/committee/environmental"
                icon="cloud"
                tone="blue"
              />
              <WorkspaceNavCard
                title="Active Alerts"
                description="Acknowledge, escalate, categorize and resolve live demo operational alerts."
                href="/dashboard/committee/alerts"
                icon="bell"
                badge={`${alerts.filter((alert) => alert.status !== "Resolved").length} open`}
                tone="amber"
              />
              <WorkspaceNavCard
                title="Incident Timeline"
                description="Review categorized incidents, recent operations activity and staffing summary."
                href="/dashboard/committee/incidents"
                icon="alert"
                badge={`${incidents.length} logged`}
                tone="purple"
              />
              <WorkspaceNavCard
                title="Security Team"
                description="Manage staffing distribution, shift notes and staff invitation links."
                href="/dashboard/committee/team"
                icon="users"
                badge={`${demoPersonnel.total} staff`}
                tone="green"
              />
              <WorkspaceNavCard
                title="Reports & Export"
                description="Search operational alert/incident records and export CSV reports."
                href="/dashboard/committee/reports"
                icon="chart"
                tone="blue"
              />
              <WorkspaceNavCard
                title="Communication Centre"
                description="Direct messages, zone announcements, volunteer tasks and notifications."
                href="/dashboard/committee/communications"
                icon="bell"
                tone="purple"
              />
              <WorkspaceNavCard
                title="Analytics"
                description="Historical crowd-count line charts, calibrated density bars and movement trends."
                href="/dashboard/committee/analytics"
                icon="chart"
                badge={`${publicCrowdStatuses.length} records`}
                tone="blue"
              />
            </div>
          </section>

          <VolunteerActivityFeed />

          <div className="committee-overview-secondary">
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
        </>
      )}

      {selectedSection === "video-analysis" && <VideoAnalysisModule />}

      {selectedSection === "venue-map" && (
        <div className="workspace-stack">
          <GeospatialModule />
          <Card className="venue-map-card" id="venue-map">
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
        </div>
      )}

      {selectedSection === "crowd-status" && (
        <Card className="public-crowd-status-card" id="public-crowd-status">
          <SectionHeader
            title="Public Crowd Status Approval"
            detail="Review and approve crowd information for public release."
          />
          {pcsError && <p className="pcs-error" role="alert">{pcsError}</p>}
          {pcsLoading && <p className="pcs-loading">Loading…</p>}

          {reviewQueue.length > 0 && (
            <section className="pcs-section">
              <h3 className="pcs-section-title">Review Queue ({reviewQueue.length})</h3>
              <div className="pcs-list">
                {reviewQueue.map((status) => (
                  <div key={status.id} className={`pcs-item status-${status.unusual_movement_status}`}>
                    <div className="pcs-item-header">
                      <span className="pcs-video-job">{status.video_job_id}</span>
                      <StatusPill>{status.unusual_movement_status}</StatusPill>
                    </div>
                    <div className="pcs-item-details">
                      <span>Crowd count: <strong>{status.crowd_count}</strong></span>
                      <span>Density: <strong>{status.crowd_density_per_m2 !== null ? `${status.crowd_density_per_m2.toFixed(2)} people/m²` : "Unavailable"}</strong></span>
                      <span>Pathway area: <strong>{status.pathway_area_m2 !== null ? `${status.pathway_area_m2} m²` : "Unavailable"}</strong></span>
                      <span>Pathway width: <strong>{status.pathway_width_m !== null ? `${status.pathway_width_m} m` : "Unavailable"}</strong></span>
                    </div>
                    <div className="pcs-item-actions">
                      {status.unusual_movement_status === "NOT_ASSESSED" && (
                        <button type="button" className="pcs-action-btn submit-review" onClick={() => startEditStatus(status, "submit_for_review")}>
                          Submit for Review
                        </button>
                      )}
                      {status.unusual_movement_status === "PENDING_REVIEW" && (
                        <>
                          <button type="button" className="pcs-action-btn approve" onClick={() => startEditStatus(status, "approve")}>Approve</button>
                          <button type="button" className="pcs-action-btn reject" onClick={() => startEditStatus(status, "reject")}>Reject</button>
                        </>
                      )}
                      {status.unusual_movement_status === "APPROVED" && (
                        <button type="button" className="pcs-action-btn withdraw" onClick={() => startEditStatus(status, "approve")}>Withdraw</button>
                      )}
                      {status.unusual_movement_status === "REJECTED" && <span className="pcs-rejected">Rejected</span>}
                      {status.unusual_movement_status === "WITHDRAWN" && <span className="pcs-withdrawn">Withdrawn</span>}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {publicCrowdStatuses.length > 0 && (
            <section className="pcs-section">
              <h3 className="pcs-section-title">History ({publicCrowdStatuses.length})</h3>
              <div className="pcs-list">
                {publicCrowdStatuses.map((status) => (
                  <div key={status.id} className={`pcs-item status-${status.unusual_movement_status}`}>
                    <div className="pcs-item-header">
                      <span className="pcs-video-job">{status.video_job_id}</span>
                      <StatusPill>{status.unusual_movement_status}</StatusPill>
                    </div>
                    <div className="pcs-item-details">
                      <span>Crowd count: <strong>{status.crowd_count}</strong></span>
                      <span>Density: <strong>{status.crowd_density_per_m2 !== null ? `${status.crowd_density_per_m2.toFixed(2)} people/m²` : "Unavailable"}</strong></span>
                      <span>Pathway area: <strong>{status.pathway_area_m2 !== null ? `${status.pathway_area_m2} m²` : "Unavailable"}</strong></span>
                      <span>Pathway width: <strong>{status.pathway_width_m !== null ? `${status.pathway_width_m} m` : "Unavailable"}</strong></span>
                      <span>Approved at: <strong>{status.approved_at ? new Date(status.approved_at).toLocaleString() : "N/A"}</strong></span>
                    </div>
                    <div className="pcs-item-actions">
                      {status.unusual_movement_status === "APPROVED" && (
                        <button type="button" className="pcs-action-btn withdraw" onClick={() => startEditStatus(status, "approve")}>Withdraw</button>
                      )}
                      {status.unusual_movement_status !== "APPROVED" && status.unusual_movement_status !== "WITHDRAWN" && (
                        <button type="button" className="pcs-action-btn edit" onClick={() => startEditStatus(status, "update")}>Edit</button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="pcs-section">
            <h3 className="pcs-section-title">Create from Video Analysis</h3>
            <p className="pcs-hint">Select a completed video analysis to create a public crowd status entry for review.</p>
            <div className="pcs-create-form">
              <select
                id="pcs-video-job-select"
                onChange={(e) => {
                  const [jobId, count] = e.target.value.split("|");
                  setEditForm((prev) => ({ ...prev, video_job_id: jobId, crowd_count: parseInt(count, 10) }));
                }}
                defaultValue=""
                disabled={videoAnalysesLoading}
              >
                <option value="">Choose a completed analysis…</option>
                {videoAnalysesLoading && <option value="" disabled>Loading…</option>}
                {videoAnalyses.length === 0 && !videoAnalysesLoading && (
                  <option value="" disabled>No completed analyses available</option>
                )}
                {videoAnalyses.map((job) => (
                  <option key={job.job_id} value={`${job.job_id}|${job.summary?.maximum_observed_count ?? 0}`} disabled={!job.summary}>
                    {job.filename}
                    {job.summary ? <> — max observed: {job.summary.maximum_observed_count} people</> : <> — no crowd count available</>}
                  </option>
                ))}
              </select>
              {editForm.video_job_id && !videoAnalyses.find((j) => j.job_id === editForm.video_job_id)?.summary && (
                <p className="pcs-warning">Selected analysis has no crowd count — creation disabled until a valid analysis is chosen.</p>
              )}
              <button
                type="button"
                className="solid-button"
                onClick={() => {
                  const jobId = editForm.video_job_id;
                  const count = editForm.crowd_count;
                  if (jobId && count) createFromVideoJob(jobId, count);
                }}
                disabled={
                  !editForm.video_job_id ||
                  !editForm.crowd_count ||
                  pcsLoading ||
                  videoAnalysesLoading ||
                  !videoAnalyses.find((j) => j.job_id === editForm.video_job_id)?.summary
                }
              >
                Create for Review
              </button>
            </div>
          </section>
        </Card>
      )}

      {selectedSection === "feedback" && <FeedbackManagement venueId={demoVenue.id} />}

      {selectedSection === "environmental" && <EnvironmentalRiskIntelligence venueId={demoVenue.id} />}

      {selectedSection === "analytics" && <AnalyticsWorkspace />}

      {selectedSection === "alerts" && (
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
      )}

      {selectedSection === "incidents" && (
        <div className="workspace-stack">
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
        </div>
      )}

      {editingStatus && (
        <div className="dash-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) cancelEditStatus(); }}>
          <section className="dash-modal" role="dialog" aria-modal="true" aria-labelledby="pcs-edit-title">
            <button type="button" className="modal-close" aria-label="Close dialog" onClick={cancelEditStatus}>×</button>
            <span className="card-kicker">PUBLIC CROWD STATUS</span>
            <h2 id="pcs-edit-title">{editingStatus.unusual_movement_status === "NOT_ASSESSED" ? "Submit for Review" : editingStatus.unusual_movement_status === "PENDING_REVIEW" ? "Approve / Reject" : "Withdraw Approval"}</h2>
            <p className="modal-description">Video job: <strong>{editingStatus.video_job_id}</strong></p>
            <form onSubmit={(e) => { e.preventDefault(); void submitEditStatus(editForm.action as "approve" | "reject" | "withdraw" | "submit_for_review"); }}>
              <div className="modal-form">
                <label>Crowd count<input type="number" min="0" value={editForm.crowd_count ?? ""} onChange={(e) => setEditForm((prev) => ({ ...prev, crowd_count: parseInt(e.target.value, 10) || 0 }))} required /></label>
                <label>Crowd density (people/m²) — only if calibrated physical measurement exists<input type="number" min="0" step="0.01" value={editForm.crowd_density_per_m2 ?? ""} onChange={(e) => setEditForm((prev) => ({ ...prev, crowd_density_per_m2: parseFloat(e.target.value) || null }))} placeholder="Leave blank if unavailable" /></label>
                <label>Unusual movement status
                  <select value={editForm.unusual_movement_status ?? "NOT_ASSESSED"} onChange={(e) => setEditForm((prev) => ({ ...prev, unusual_movement_status: e.target.value as PublicCrowdStatusStatus }))}>
                    <option value="NOT_ASSESSED">Not Assessed</option>
                    <option value="PENDING_REVIEW">Review Pending</option>
                    <option value="APPROVED">Yes — Unusual movement observed</option>
                    <option value="REJECTED">No — No unusual movement</option>
                  </select>
                </label>
                <label>Pathway area (m²) — only if verified<input type="number" min="0" step="0.01" value={editForm.pathway_area_m2 ?? ""} onChange={(e) => setEditForm((prev) => ({ ...prev, pathway_area_m2: parseFloat(e.target.value) || null }))} placeholder="Leave blank if unavailable" /></label>
                <label>Pathway width (m) — only if verified<input type="number" min="0" step="0.01" value={editForm.pathway_width_m ?? ""} onChange={(e) => setEditForm((prev) => ({ ...prev, pathway_width_m: parseFloat(e.target.value) || null }))} placeholder="Leave blank for default 24h" /></label>
                <label>Expires at (ISO timestamp) — optional, defaults to 24h from approval<input type="datetime-local" value={editForm.expires_at ? editForm.expires_at.slice(0, 16) : ""} onChange={(e) => setEditForm((prev) => ({ ...prev, expires_at: e.target.value ? new Date(e.target.value).toISOString() : null }))} placeholder="Leave blank for default 24h" /></label>
                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={cancelEditStatus}>Cancel</button>
                  <button type="submit" className="solid-button" disabled={pcsLoading}>{pcsLoading ? "Saving…" : "Save"}</button>
                </div>
              </div>
            </form>
          </section>
        </div>
      )}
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
