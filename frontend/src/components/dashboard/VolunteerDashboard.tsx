import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  demoAlerts,
  demoEmergencyAlert,
  demoInstructions,
  demoVenue,
  demoVolunteerAssignment,
  demoZones,
} from "../../data/demoDashboard";
import type { DutyStatus, IncidentCategory, Personnel, Severity } from "../../types/dashboard";
import {
  formatDetectionConfidence,
  formatFrameDetectionConfidence,
  formatVideoDuration,
} from "../../lib/videoAnalysis";
import type { VolunteerSpatialConcentrationSummary } from "../../types/videoAnalysis";
import {
  subscribeToVenueChanges,
  volunteerSyncApi,
  type SyncConnection,
  type SyncActivity,
  type VolunteerSyncSnapshot,
} from "../../lib/volunteerSync";
import EnvironmentalAwareness from "./EnvironmentalAwareness";
import DashboardLayout, { volunteerNav } from "./DashboardLayout";
import { Card, Icon, SectionHeader, SeverityBadge, StatusPill, WorkspaceNavCard } from "./DashboardPrimitives";
import {
  shouldClearUrgentSuccess,
  VolunteerUrgentButton,
  VolunteerUrgentFeedback,
} from "./VolunteerUrgentAlertBar";

export { shouldClearUrgentSuccess };

interface VolunteerDashboardProps {
  person: Personnel;
  onSignOut: () => void;
  signingOut: boolean;
  section?: "monitoring" | "environmental" | "shift" | "report";
}

interface Report {
  id: string;
  title: string;
  location: string;
  category: string;
  severity: Severity;
  time: string;
}

type AssistanceType = "Medical" | "Security" | "Crowd Control" | "Supervisor";

export default function VolunteerDashboard({
  person,
  onSignOut,
  signingOut,
  section,
}: VolunteerDashboardProps) {
  const [currentHash, setCurrentHash] = useState(window.location.hash);
  const [dutyStatus, setDutyStatus] = useState<DutyStatus | null>(null);
  const [dutyChangedAt, setDutyChangedAt] = useState<string | null>(null);
  const [acknowledged, setAcknowledged] = useState<string[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [reportCategory, setReportCategory] = useState<IncidentCategory>("Overcrowding");
  const [reportSeverity, setReportSeverity] = useState<Severity>("medium");
  const [reportLocation, setReportLocation] = useState<string>(demoVolunteerAssignment.gate);
  const [reportDescription, setReportDescription] = useState("");
  const [reportError, setReportError] = useState("");
  const [photoName, setPhotoName] = useState("");
  const [quickReportOpen, setQuickReportOpen] = useState(false);
  const [quickMovement, setQuickMovement] = useState("Surge");
  const [quickLocation, setQuickLocation] = useState<string>(demoVolunteerAssignment.gate);
  const [quickNotes, setQuickNotes] = useState("");
  const [toast, setToast] = useState("");
  const [pendingAssistance, setPendingAssistance] = useState<AssistanceType | null>(null);
  const [assistanceStatuses, setAssistanceStatuses] = useState<Partial<Record<AssistanceType, string>>>({});
  const [checkedTasks, setCheckedTasks] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [emergencyDismissed, setEmergencyDismissed] = useState(false);
  const [syncConnection, setSyncConnection] = useState<SyncConnection>("connecting");
  const [lastSync, setLastSync] = useState<string | null>(null);
  const [syncError, setSyncError] = useState("");
  const [syncLoading, setSyncLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [syncedAssignment, setSyncedAssignment] = useState<string | null>(null);
  const [syncedZone, setSyncedZone] = useState<string | null>(null);
  const [syncedVenueName, setSyncedVenueName] = useState<string | null>(null);
  const [syncedVenueId, setSyncedVenueId] = useState<string | null>(null);
  const [areaCrowdMonitoring, setAreaCrowdMonitoring] = useState<VolunteerSyncSnapshot["area_crowd_monitoring"] | null>(null);
  const [latestVideoAnalysis, setLatestVideoAnalysis] = useState<VolunteerSyncSnapshot["latest_video_analysis"]>(null);
  const [volunteerSpatialConcentration, setVolunteerSpatialConcentration] = useState<VolunteerSpatialConcentrationSummary | null>(null);

  useEffect(() => {
    function updateHash() {
      setCurrentHash(window.location.hash);
    }
    window.addEventListener("hashchange", updateHash);
    return () => window.removeEventListener("hashchange", updateHash);
  }, []);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    let refreshTimer: number | undefined;
    function hydrateActivities(activities: SyncActivity[]) {
      setReports(
        activities
          .filter((activity) => activity.event_type === "incident_report" || activity.event_type === "blocked_pathway")
          .map((activity) => {
            const details = activity.details;
            const rawCategory = details.incident_type;
            return {
              id: activity.id,
              title: typeof details.description === "string" ? details.description : activity.event_type,
              location: typeof details.location === "string" ? details.location : "Location not recorded",
              category: typeof rawCategory === "string" ? rawCategory : "Blocked Pathway",
              severity: details.severity === "low" || details.severity === "high" || details.severity === "critical"
                ? details.severity
                : "medium",
              time: activity.created_at,
            };
          }),
      );
      setSyncLoading(false);
    }

    async function refresh() {
      try {
        const snapshot = await volunteerSyncApi.volunteer();
        if (!active) return null;
        setDutyStatus(snapshot.status?.status ?? null);
        setDutyChangedAt(snapshot.status?.updated_at ?? null);
        setSyncedAssignment(snapshot.assigned_assignment);
        setSyncedZone(snapshot.assigned_zone_id);
        setSyncedVenueName(snapshot.venue_name);
        setSyncedVenueId(snapshot.venue_id);
        setAreaCrowdMonitoring(snapshot.area_crowd_monitoring);
        setLatestVideoAnalysis(snapshot.latest_video_analysis);
        setVolunteerSpatialConcentration(snapshot.latest_video_analysis?.volunteer_spatial_concentration ?? null);
        hydrateActivities(snapshot.activities);
        setLastSync(snapshot.synced_at);
        setSyncConnection((current) =>
          current === "offline" || current === "connecting" ? "polling" : current,
        );
        setSyncError("");
        return snapshot.venue_id;
      } catch (caught) {
        if (active) {
          setSyncError(caught instanceof Error ? caught.message : "Volunteer activity could not be synchronized.");
          setSyncConnection("offline");
          setSyncLoading(false);
        }
        return null;
      }
    }

    function connect(venueId: string) {
      if (!active || unsubscribe) return;
      try {
        unsubscribe = subscribeToVenueChanges(
          venueId,
          ["volunteer_status", "activity_logs", "incident_reports", "crowd_observations", "notifications", "task_assignments"],
          () => {
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(() => {
              if (active) void refresh();
            }, 150);
          },
          (status) => {
            if (!active) return;
            if (status === "SUBSCRIBED") {
              setSyncConnection("realtime");
            } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") {
              setSyncConnection("polling");
            }
          },
        );
      } catch (caught) {
        setSyncConnection("polling");
        setSyncError(caught instanceof Error ? caught.message : "Realtime is unavailable; polling will continue.");
      }
    }

    async function refreshAndConnect() {
      const venueId = await refresh();
      if (venueId) connect(venueId);
    }

    setSyncConnection("connecting");
    void refreshAndConnect();
    const interval = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshAndConnect();
    }, 12_000);
    function reconnect() {
      if (document.visibilityState === "visible") void refreshAndConnect();
    }
    window.addEventListener("online", reconnect);
    document.addEventListener("visibilitychange", reconnect);
    return () => {
      active = false;
      window.clearInterval(interval);
      window.clearTimeout(refreshTimer);
      unsubscribe?.();
      window.removeEventListener("online", reconnect);
      document.removeEventListener("visibilitychange", reconnect);
    };
  }, []);

  const volunteerHashToSection: Record<string, NonNullable<VolunteerDashboardProps["section"]>> = {
    monitoring: "monitoring",
    environmental: "environmental",
    instructions: "shift",
    shift: "shift",
    report: "report",
  };
  const selectedSection = section ?? volunteerHashToSection[currentHash.slice(1)];
  const volunteerSectionTitles: Record<NonNullable<VolunteerDashboardProps["section"]>, string> = {
    monitoring: "Area & Spatial Monitoring",
    environmental: "Environmental Awareness",
    shift: "Instructions & Shift",
    report: "Report Incident",
  };
  const selectedSectionTitle = selectedSection ? volunteerSectionTitles[selectedSection] : "My duty";

  const visibleInstructions = useMemo(
    () => demoInstructions.filter((item) => `${item.title} ${item.detail}`.toLowerCase().includes(query.toLowerCase())),
    [query],
  );
  const areaObservation = areaCrowdMonitoring?.observation ?? null;
  const countCandidate = areaObservation?.observed_count;
  const observedCount = typeof countCandidate === "number" && Number.isInteger(countCandidate) && countCandidate >= 0
    ? countCandidate
    : null;
  const measuredArea = areaCrowdMonitoring?.area?.area_m2;
  const usableArea = typeof measuredArea === "number" && Number.isFinite(measuredArea) && measuredArea > 0
    ? measuredArea
    : null;
  const densityCandidate = areaCrowdMonitoring?.density_per_m2;
  const hasGenericVideoAnalysis = latestVideoAnalysis?.origin === "generic_video_analysis";
  const videoCountCandidate = latestVideoAnalysis?.summary.maximum_observed_count;
  const videoObservedCount = typeof videoCountCandidate === "number"
    && Number.isInteger(videoCountCandidate)
    && videoCountCandidate >= 0
    ? videoCountCandidate
    : null;
  const displayedObservedCount = hasGenericVideoAnalysis
    ? videoObservedCount
    : observedCount;
  const crowdDensity = !hasGenericVideoAnalysis
    && observedCount !== null && usableArea !== null
    && typeof densityCandidate === "number" && Number.isFinite(densityCandidate) && densityCandidate >= 0
    ? densityCandidate.toFixed(2)
    : null;
  const videoAnalysisTime = latestVideoAnalysis?.analysis_time;
  const parsedVideoAnalysisTime = videoAnalysisTime ? new Date(videoAnalysisTime) : null;
  const formattedVideoAnalysisTime = parsedVideoAnalysisTime
    && !Number.isNaN(parsedVideoAnalysisTime.getTime())
    ? parsedVideoAnalysisTime.toLocaleString()
    : "Unavailable";

  function showToast(message: string) {
    setToast(message);
    window.setTimeout(() => setToast(""), 3500);
  }

  async function changeDuty(next: DutyStatus) {
    setSubmitting(true);
    try {
      const saved = await volunteerSyncApi.createEvent({ event_type: "duty_status", status: next });
      setDutyStatus(next);
      setDutyChangedAt(saved.created_at);
      setSyncError("");
      showToast(`Duty status synchronized as ${next}.`);
    } catch (caught) {
      setSyncError(caught instanceof Error ? caught.message : "Duty status could not be saved.");
    } finally {
      setSubmitting(false);
    }
  }

  async function submitReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reportDescription.trim().length < 8) {
      setReportError("Add a short description with at least 8 characters.");
      return;
    }
    setSubmitting(true);
    try {
      const saved = await volunteerSyncApi.createEvent({
        event_type: "incident_report",
        incident_type: reportCategory,
        severity: reportSeverity,
        location: reportLocation,
        description: reportDescription.trim(),
      });
      setReports((current) => [{
        id: saved.id,
        title: reportDescription.trim(),
        location: reportLocation,
        category: reportCategory,
        severity: reportSeverity,
        time: saved.created_at,
      }, ...current]);
      setReportDescription("");
      setReportError("");
      setPhotoName("");
      setSyncError("");
      showToast("Incident report saved and synchronized with the venue.");
    } catch (caught) {
      setReportError(caught instanceof Error ? caught.message : "Incident report could not be saved.");
    } finally {
      setSubmitting(false);
    }
  }

  async function submitQuickReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (quickNotes.trim().length < 5) return;
    setSubmitting(true);
    const isBlockedPathway = quickMovement === "Blocked pathway";
    try {
      const saved = await volunteerSyncApi.createEvent(isBlockedPathway
        ? {
            event_type: "blocked_pathway",
            location: quickLocation,
            description: quickNotes.trim(),
          }
        : {
            event_type: "crowd_observation",
            observation_type: quickMovement,
            location: quickLocation,
            description: quickNotes.trim(),
          });
      if (isBlockedPathway) {
        setReports((current) => [{
          id: saved.id,
          title: quickNotes.trim(),
          location: quickLocation,
          category: "Blocked Pathway",
          severity: "medium",
          time: saved.created_at,
        }, ...current]);
      }
      setQuickReportOpen(false);
      setQuickNotes("");
      setSyncError("");
      showToast(isBlockedPathway ? "Blocked pathway report synchronized." : "Crowd observation synchronized.");
    } catch (caught) {
      setSyncError(caught instanceof Error ? caught.message : "The report could not be synchronized.");
    } finally {
      setSubmitting(false);
    }
  }

  async function confirmAssistance() {
    if (!pendingAssistance) return;
    const type = pendingAssistance;
    setSubmitting(true);
    try {
      const saved = await volunteerSyncApi.createEvent({
        event_type: "assistance_request",
        request_type: type,
      });
      setAssistanceStatuses((current) => ({ ...current, [type]: `Saved · ${new Date(saved.created_at).toLocaleTimeString()}` }));
      setPendingAssistance(null);
      setSyncError("");
      showToast(`${type} assistance request saved for venue staff.`);
    } catch (caught) {
      setSyncError(caught instanceof Error ? caught.message : "Assistance request could not be saved.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <DashboardLayout
      role="volunteer"
      person={person}
      title={selectedSectionTitle}
      activeHref={selectedSection ? `/dashboard/volunteer/${selectedSection}` : "/dashboard/volunteer"}
      nav={volunteerNav}
      alerts={demoAlerts}
      onSignOut={onSignOut}
      signingOut={signingOut}
      onSearch={setQuery}
    >
      <div className="sync-toolbar" role="status">
        <span className={`sync-connection sync-${syncConnection}`}>
          <i />
          {syncConnection === "realtime" ? "Realtime connected" : syncConnection === "polling" ? "Polling fallback · 12 sec" : syncConnection === "offline" ? "Synchronization unavailable" : "Connecting"}
        </span>
        <span>Last successful sync: {lastSync ? new Date(lastSync).toLocaleString() : "None yet"}</span>
        <span>Backend assignment: {syncedAssignment ?? "Not configured"} · Zone: {syncedZone ?? "Not configured"}</span>
      </div>
      {syncError && <p className="sync-error" role="alert">{syncError}</p>}

      {!selectedSection && (
        <>
          <div className="dashboard-page-intro volunteer-intro">
            <div><h2>Your event shift</h2><p>Welcome in, {person.name.split(" ")[0]}. Manage your duty status or open a workspace below.</p></div>
            <StatusPill>{dutyStatus ?? "Not synchronized"}</StatusPill>
          </div>

          {!emergencyDismissed && <div className="emergency-banner"><span className="emergency-banner-icon"><Icon name="alert" size={20} /></span><div><strong>Demo alert · {demoEmergencyAlert.title}</strong><p>{demoEmergencyAlert.detail}</p></div><button type="button" aria-label="Dismiss demo alert" onClick={() => setEmergencyDismissed(true)}>×</button></div>}

          <div className="volunteer-action-row" id="assistance">
            <Card className="volunteer-duty-card">
              <div className="duty-card-heading">
                <div>
                  <span className="card-kicker">DUTY STATUS</span>
                  <h2>Set your availability</h2>
                </div>
                <div className="duty-status-controls">
                  <StatusPill>{dutyStatus ?? "Not synchronized"}</StatusPill>
                  <VolunteerUrgentButton />
                </div>
              </div>
              <div className="duty-toggle" role="group" aria-label="Duty status">
                {(["On Duty", "On Break", "Off Duty"] as const).map((status) => <button type="button" key={status} className={dutyStatus === status ? "selected" : ""} aria-pressed={dutyStatus === status} disabled={submitting || syncLoading} onClick={() => void changeDuty(status)}>{status}</button>)}
              </div>
              <p className="last-updated">{dutyChangedAt ? `Last synchronized at ${new Date(dutyChangedAt).toLocaleString()}` : "No duty status has been synchronized for this account."}</p>
              <VolunteerUrgentFeedback />
            </Card>
            <Card className="quick-action-card">
              <span className="card-kicker">QUICK ACTIONS</span><h2>Need assistance?</h2><p>Requests are saved for venue staff; confirm only for real operational needs.</p>
              <div className="assistance-buttons">{(["Medical", "Security", "Crowd Control", "Supervisor"] as const).map((type) => <button type="button" key={type} onClick={() => setPendingAssistance(type)}><span className={`assistance-icon assistance-${type.toLowerCase().replace(" ", "-")}`}><Icon name={type === "Medical" ? "plus" : type === "Supervisor" ? "users" : "help"} size={16} /></span><span>{type}{assistanceStatuses[type] && <small>{assistanceStatuses[type]}</small>}</span><Icon name="arrow" size={15} /></button>)}</div>
            </Card>
          </div>

          <section className="workspace-hub" aria-label="Volunteer workspaces">
            <SectionHeader title="Volunteer workspaces" detail="Open any focused section in its own clean view." />
            <div className="workspace-nav-grid">
              <WorkspaceNavCard
                title="Area & Spatial Monitoring"
                description="View latest area crowd counts, video analysis snapshots and spatial concentration."
                href="/dashboard/volunteer/monitoring"
                icon="chart"
                badge={displayedObservedCount !== null ? `${displayedObservedCount} observed` : "Snapshot"}
                tone="blue"
              />
              <WorkspaceNavCard
                title="Environmental Awareness"
                description="Check live venue weather, environmental indicators and active committee advisories."
                href="/dashboard/volunteer/environmental"
                icon="cloud"
                tone="green"
              />
              <WorkspaceNavCard
                title="Instructions & Shift"
                description="Review your assigned zone, committee instructions and today’s shift checklist."
                href="/dashboard/volunteer/shift"
                icon="clock"
                badge={demoVolunteerAssignment.gate}
                tone="purple"
              />
              <WorkspaceNavCard
                title="Report Incident"
                description="Submit an incident report, quick crowd-movement note or view your submitted reports."
                href="/dashboard/volunteer/report"
                icon="alert"
                badge={`${reports.length} saved`}
                tone="amber"
              />
              <WorkspaceNavCard
                title="Communication Centre"
                description="Message venue committee officials, read zone announcements and track tasks."
                href="/dashboard/volunteer/communications"
                icon="bell"
                tone="blue"
              />
            </div>
          </section>
        </>
      )}

      {selectedSection === "monitoring" && (
        <div className="workspace-stack">
          <Card className="area-crowd-card">
            <SectionHeader
              title="Area Crowd Monitoring"
              detail={hasGenericVideoAnalysis
                ? "Generic video analysis · not recorded at this venue or linked to an area"
                : `${syncedVenueName ?? "Venue unavailable"} · ${areaCrowdMonitoring?.area?.name ?? "Area unavailable"}`}
              action={
                <span className={`area-observation-status ${areaObservation && !hasGenericVideoAnalysis ? "verified" : "unavailable"}`} role="status">
                  <i />
                  {hasGenericVideoAnalysis
                    ? "Generic video analysis"
                    : areaObservation
                      ? "Verified area observation"
                      : "No verified observation"}
                </span>
              }
            />
            {hasGenericVideoAnalysis ? (
              <>
                <div className="area-monitor-grid area-video-analysis-grid">
                  <div className="area-monitor-stat"><span>Maximum observed in a sampled frame</span><strong>{displayedObservedCount ?? "Unavailable"}</strong></div>
                  <div className="area-monitor-stat"><span>Average observed per sampled frame</span><strong>{latestVideoAnalysis.summary.average_observed_count.toFixed(2)}</strong></div>
                  <div className="area-monitor-stat"><span>Sampled frames</span><strong>{latestVideoAnalysis.summary.sampled_frames}</strong></div>
                  <div className="area-monitor-stat"><span>Processing duration</span><strong>{formatVideoDuration(latestVideoAnalysis.summary.processing_duration_seconds)}</strong></div>
                  <div className="area-monitor-stat"><span>Average detection confidence</span><strong>{formatDetectionConfidence(latestVideoAnalysis.summary.average_detection_confidence)}</strong></div>
                  <div className="area-monitor-stat"><span>Input video duration</span><strong>{formatVideoDuration(latestVideoAnalysis.summary.video_duration_seconds)}</strong></div>
                  <div className="area-monitor-stat"><span>Analysis completed</span><strong>{formattedVideoAnalysisTime}</strong></div>
                  <div className="area-monitor-stat"><span>Measured area</span><strong>{usableArea !== null ? `${usableArea} m²` : "Unavailable"}</strong></div>
                  <div className="area-monitor-stat"><span>Crowd density</span><strong>Unavailable</strong></div>
                </div>
                <div className="area-video-frame-table-wrap">
                  <table className="area-video-frame-table">
                    <caption>Observed detections at sampled timestamps</caption>
                    <thead>
                      <tr>
                        <th scope="col">Timestamp</th>
                        <th scope="col">Observed people</th>
                        <th scope="col">Mean box confidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {latestVideoAnalysis.frames.map((frame) => (
                        <tr key={frame.timestamp_seconds}>
                          <td>{formatVideoDuration(frame.timestamp_seconds)}</td>
                          <td>{frame.person_count}</td>
                          <td>{formatFrameDetectionConfidence(frame)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <div className="area-monitor-grid">
                <div className="area-monitor-stat"><span>People observed</span><strong>{displayedObservedCount ?? "Unavailable"}{displayedObservedCount !== null && <small> people</small>}</strong></div>
                <div className="area-monitor-stat"><span>Crowd density</span><strong>{crowdDensity ?? "Unavailable"}{crowdDensity !== null && <small> people/m²</small>}</strong></div>
                <div className="area-monitor-stat"><span>Measured area</span><strong>{usableArea !== null ? `${usableArea} m²` : "Unavailable"}</strong></div>
                <div className="area-monitor-stat"><span>Observation timestamp</span><strong>{areaObservation ? new Date(areaObservation.created_at).toLocaleString() : "Unavailable"}</strong></div>
              </div>
            )}
            <div className="area-monitor-meta">
              <span>{hasGenericVideoAnalysis ? "Existing area-observation source" : "Data source"} <strong>{areaObservation?.source ?? "Unavailable"}</strong></span>
              <span>{hasGenericVideoAnalysis ? "Existing area-observation status" : "Observation status"} <strong>{areaObservation?.status ?? "Unavailable"}</strong></span>
            </div>
            <p className="area-monitor-note">
              {hasGenericVideoAnalysis
                ? `Generic video analysis only. Sampled-frame counts are not a live count or unique-person total. Average observed per sampled frame is not crowd density. No persons-per-square-metre calculation is available without a known physical area. The analysis is not a registered-area observation; existing area measurements and observations remain separate.`
                : areaObservation
                  ? "Recorded snapshot; this observation is not live or real-time."
                  : syncLoading
                    ? "Loading assigned area observations…"
                    : "Area counts are unavailable until a verified area-specific observation is recorded."}
            </p>
          </Card>

          {volunteerSpatialConcentration && (
            <Card className="spatial-concentration-card">
              <SectionHeader title="Relative Spatial Concentration" />
              <div className="spatial-concentration-stats">
                {volunteerSpatialConcentration.highest_percentage !== null && (
                  <div className="spatial-concentration-stat"><span className="stat-label">Highest</span><strong className="stat-value">{volunteerSpatialConcentration.highest_percentage.toFixed(1)}%</strong></div>
                )}
                {volunteerSpatialConcentration.second_highest_percentage !== null && (
                  <div className="spatial-concentration-stat"><span className="stat-label">Second highest</span><strong className="stat-value">{volunteerSpatialConcentration.second_highest_percentage.toFixed(1)}%</strong></div>
                )}
                {volunteerSpatialConcentration.third_highest_percentage !== null && (
                  <div className="spatial-concentration-stat"><span className="stat-label">Third highest</span><strong className="stat-value">{volunteerSpatialConcentration.third_highest_percentage.toFixed(1)}%</strong></div>
                )}
                {volunteerSpatialConcentration.highest_percentage === null && (
                  <p className="spatial-concentration-unavailable">Spatial concentration data is unavailable for this analysis.</p>
                )}
              </div>
              <p className="spatial-concentration-disclaimer">{volunteerSpatialConcentration.disclaimer}</p>
            </Card>
          )}
        </div>
      )}

      {selectedSection === "environmental" && (
        <EnvironmentalAwareness venueId={syncedVenueId ?? demoVenue.id} />
      )}

      {selectedSection === "shift" && (
        <div className="workspace-stack">
          <Card className="volunteer-profile-card">
            <SectionHeader title="My assignment" detail="Volunteer profile · demo details" />
            <div className="assignment-profile"><div className="assignment-avatar">{person.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase()}</div><div><h3>{person.name}</h3><p>Volunteer ID <strong>{demoVolunteerAssignment.id}</strong> <span>·</span> {demoVolunteerAssignment.assignment}</p></div><span className="assignment-tag">DEMO PROFILE</span></div>
            <div className="assignment-details"><div><span>Assigned venue</span><strong>{syncedVenueName ?? "Unavailable"}</strong></div><div><span>Contact</span><strong>{person.email}</strong></div><div><span>Supervisor</span><strong>{demoVolunteerAssignment.supervisor} · {demoVolunteerAssignment.supervisorPhone}</strong></div></div>
          </Card>
          <Card className="assigned-zone-card">
            <SectionHeader title="Your assigned zone" detail={`${demoVolunteerAssignment.gate} · ${demoVolunteerAssignment.zone}`} action={<span className="zone-status-tag">{demoVolunteerAssignment.crowd.toUpperCase()} CROWD</span>} />
            <div className="assigned-zone-visual"><div className="mini-venue"><span className="mini-zone mini-north">N</span><span className="mini-zone mini-east">{demoVolunteerAssignment.gate.replace("Gate ", "")}</span><span className="mini-zone mini-field">FIELD</span><span className="mini-zone mini-south">S</span><span className="mini-zone mini-west">W</span><i className="you-marker">YOU</i></div><div className="assigned-zone-info"><span className="card-kicker">ASSIGNMENT</span><h3>{demoVolunteerAssignment.zone}</h3><p>Welcome guests at {demoVolunteerAssignment.gate} and keep the accessible walkway clear.</p><div><span>Expected crowd</span><strong>{demoVolunteerAssignment.crowd}</strong></div><div><span>Gate status</span><strong className="gate-open">● Open · demo</strong></div></div></div>
          </Card>
          <Card className="instructions-card" id="instructions">
            <SectionHeader title="Current instructions" detail="From the committee · demo" />
            <div className="instruction-list">{visibleInstructions.map((instruction) => <article className="instruction-item" key={instruction.id}><span className={`instruction-priority priority-${instruction.priority.toLowerCase()}`}>{instruction.priority}</span><div><h3>{instruction.title}</h3><p>{instruction.detail}</p></div><button type="button" disabled={acknowledged.includes(instruction.id)} onClick={() => { setAcknowledged((current) => [...current, instruction.id]); showToast("Instruction acknowledged."); }}>{acknowledged.includes(instruction.id) ? <><Icon name="check" size={15} /> Done</> : "Acknowledge"}</button></article>)}{!visibleInstructions.length && <div className="empty-state"><strong>No matching instructions</strong></div>}</div>
          </Card>
          <Card className="shift-card" id="shift">
            <SectionHeader title="Shift information" detail="Illustrative schedule for today." />
            <div className="shift-stats"><div><span>SHIFT START</span><strong>{demoVolunteerAssignment.shiftStart}</strong></div><div><span>SHIFT END</span><strong>{demoVolunteerAssignment.shiftEnd}</strong></div><div><span>TIME REMAINING</span><strong>{demoVolunteerAssignment.timeRemaining}</strong></div><div><span>BREAK</span><strong>{dutyStatus === "On Break" ? "In progress" : demoVolunteerAssignment.scheduledBreak}</strong></div></div>
            <div className="shift-progress"><span><i style={{ width: `${demoVolunteerAssignment.progressPercent}%` }} /></span><small>{demoVolunteerAssignment.elapsed} elapsed · schedule is demo-only</small></div>
            <div className="duty-checklist"><strong>Duty checklist</strong>{["Check in with gate lead", "Review emergency exits", "Keep walkway accessible"].map((task) => <label key={task}><input type="checkbox" checked={checkedTasks.includes(task)} onChange={() => setCheckedTasks((current) => current.includes(task) ? current.filter((entry) => entry !== task) : [...current, task])} />{task}</label>)}</div>
          </Card>
        </div>
      )}

      {selectedSection === "report" && (
        <div className="volunteer-grid">
          <div className="volunteer-primary">
            <Card className="incident-report-card" id="report">
              <SectionHeader title="Report an incident" detail="Your report stays in this demo session." />
              <form className="incident-form" onSubmit={submitReport} noValidate>
                <label>Incident type<select value={reportCategory} onChange={(event) => setReportCategory(event.target.value as IncidentCategory)}>{["Overcrowding", "Medical", "Fire/Smoke", "Suspicious Activity", "Lost Person", "Gate Blockage", "Other"].map((category) => <option key={category}>{category}</option>)}</select></label>
                <label>Severity<select value={reportSeverity} onChange={(event) => setReportSeverity(event.target.value as Severity)}>{["low", "medium", "high", "critical"].map((severity) => <option key={severity}>{severity}</option>)}</select></label>
                <label>Location<select value={reportLocation} onChange={(event) => setReportLocation(event.target.value)}>{[...demoVenue.gates, ...demoZones.map((zone) => zone.name)].map((location) => <option key={location}>{location}</option>)}</select></label>
                <label>Description<textarea value={reportDescription} onChange={(event) => { setReportDescription(event.target.value); setReportError(""); }} placeholder="Briefly describe what you observed..." rows={3} /></label>
                {reportError && <p className="field-error" role="alert">{reportError}</p>}
                <label className="photo-upload">Photo evidence <span className="photo-picker"><Icon name="plus" size={15} />{photoName || "Add a photo (not uploaded)"}</span><input type="file" accept="image/*" onChange={(event) => setPhotoName(event.target.files?.[0]?.name ?? "")} /></label>
                <button type="submit" className="solid-button report-submit" disabled={submitting}><Icon name="plus" size={16} /> {submitting ? "Saving…" : "Submit report"}</button>
              </form>
            </Card>
            <Card className="quick-report-card">
              <div className="quick-report-heading"><span className="quick-report-icon"><Icon name="arrow" size={18} /></span><div><strong>Notice unusual movement?</strong><p>Send a quick demo report to the committee.</p></div></div>
              {!quickReportOpen ? <button className="outline-button" type="button" onClick={() => setQuickReportOpen(true)}>Report crowd movement <Icon name="arrow" size={15} /></button> : <form className="quick-report-form" onSubmit={submitQuickReport}><label>Observation type<select value={quickMovement} onChange={(event) => setQuickMovement(event.target.value)}>{["Surge", "Bottleneck", "Counter-flow", "Unusual gathering", "Blocked pathway"].map((movement) => <option key={movement}>{movement}</option>)}</select></label><label>Location<select value={quickLocation} onChange={(event) => setQuickLocation(event.target.value)}>{[...demoVenue.gates, ...demoZones.map((zone) => zone.name)].map((location) => <option key={location}>{location}</option>)}</select></label><label>Notes<input required minLength={5} value={quickNotes} onChange={(event) => setQuickNotes(event.target.value)} placeholder="What are you seeing?" /></label><div className="form-button-row"><button type="button" className="secondary-button" onClick={() => setQuickReportOpen(false)}>Cancel</button><button type="submit" className="solid-button" disabled={submitting}>{submitting ? "Saving…" : "Send report"}</button></div></form>}
            </Card>
          </div>
          <aside className="volunteer-rail">
            <Card className="my-reports-card">
              <SectionHeader title="My incident reports" detail={`${reports.length} synchronized report(s)`} />
              {reports.length ? <div className="my-report-list">{reports.map((report) => <article key={report.id}><span className="my-report-icon"><Icon name="clipboard" size={16} /></span><div><strong>{report.category}</strong><p>{report.title}</p><small>{report.location} · {new Date(report.time).toLocaleString()}</small></div><SeverityBadge severity={report.severity} /></article>)}</div> : <div className="empty-state compact-empty"><Icon name="clipboard" /><strong>No synchronized reports</strong><span>Submitted reports will appear here after the API confirms they were saved.</span></div>}
            </Card>
          </aside>
        </div>
      )}

      <div className="volunteer-footer-note"><Icon name="help" size={16} /> For real emergencies, follow venue procedures and contact your supervisor directly. This prototype does not send requests to responders.</div>
      {toast && <div className="dashboard-toast" role="status">{toast}</div>}
      {pendingAssistance && <div className="dash-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setPendingAssistance(null); }}><section className="dash-modal assistance-modal" role="dialog" aria-modal="true" aria-labelledby="assistance-title"><button type="button" className="modal-close" aria-label="Close dialog" onClick={() => setPendingAssistance(null)}>×</button><span className="card-kicker">VENUE ASSISTANCE REQUEST</span><h2 id="assistance-title">Request {pendingAssistance.toLowerCase()} assistance?</h2><p className="modal-description">Your authenticated request will be stored and notify committee officials for the assigned venue.</p><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setPendingAssistance(null)}>Cancel</button><button type="button" className="solid-button" onClick={() => void confirmAssistance()} disabled={submitting}>{submitting ? "Sending…" : "Confirm request"}</button></div></section></div>}
    </DashboardLayout>
  );
}
