import { useCallback, useEffect, useMemo, useState } from "react";
import {
  subscribeToVenueChanges,
  volunteerSyncApi,
  type CommitteeSyncSnapshot,
  type SyncActivity,
  type SyncConnection,
} from "../../lib/volunteerSync";
import { Card, Icon, SectionHeader, StatusPill } from "./DashboardPrimitives";

function text(value: unknown, fallback = "—") {
  return typeof value === "string" && value.trim() ? value : fallback;
}

function formatTime(value: unknown) {
  if (typeof value !== "string") return "Time unavailable";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export default function VolunteerActivityFeed() {
  const [data, setData] = useState<CommitteeSyncSnapshot | null>(null);
  const [connection, setConnection] = useState<SyncConnection>("connecting");
  const [lastSync, setLastSync] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [volunteerFilter, setVolunteerFilter] = useState("");
  const [zoneFilter, setZoneFilter] = useState("");
  const [eventFilter, setEventFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const refresh = useCallback(async () => {
    try {
      const snapshot = await volunteerSyncApi.committee();
      setData(snapshot);
      setLastSync(snapshot.synced_at);
      setConnection((current) =>
        current === "offline" || current === "connecting" ? "polling" : current,
      );
      setError("");
      setLoading(false);
      return snapshot.venue_id;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Volunteer activity could not be synchronized.");
      setConnection("offline");
      setLoading(false);
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    let refreshTimer: number | undefined;

    function connect(venueId: string) {
      if (!active || unsubscribe) return;
      try {
        unsubscribe = subscribeToVenueChanges(
          venueId,
          ["volunteer_status", "activity_logs", "incident_reports", "crowd_observations"],
          () => {
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(() => {
              if (active) void refresh();
            }, 150);
          },
          (status) => {
            if (!active) return;
            if (status === "SUBSCRIBED") {
              setConnection("realtime");
            } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") {
              setConnection("polling");
            }
          },
        );
      } catch (caught) {
        setConnection("polling");
        setError(caught instanceof Error ? caught.message : "Realtime is unavailable; polling will continue.");
      }
    }

    async function refreshAndConnect() {
      const venueId = await refresh();
      if (venueId) connect(venueId);
    }

    setConnection("connecting");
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
  }, [refresh]);

  const volunteers = (data?.volunteers ?? []) as Array<Record<string, unknown>>;
  const activities = data?.activities ?? [];
  const incidents = data?.incidents ?? [];
  const incidentByActivity = new Map(
    incidents.map((incident) => [String(incident.activity_id), incident]),
  );
  const zones = [...new Set(volunteers.map((volunteer) => text(volunteer.zone_id, "")).filter(Boolean))].sort();
  const eventTypes = [...new Set([
    ...activities.map((activity) => activity.event_type),
    ...activities.map((activity) => text(activity.details.incident_type, "")),
  ].filter(Boolean))].sort();
  const statuses = [...new Set([
    ...volunteers.map((volunteer) => text(volunteer.status, "")),
    ...incidents.map((incident) => text(incident.status, "")),
    ...activities.map((activity) => text(activity.details.status, "")),
  ].filter(Boolean))].sort();

  const visibleVolunteers = volunteers.filter((volunteer) =>
    (!volunteerFilter || volunteer.user_id === volunteerFilter)
    && (!zoneFilter || volunteer.zone_id === zoneFilter)
    && (!statusFilter || volunteer.status === statusFilter),
  );
  const visibleActivities = activities.filter((activity) => {
    const incident = incidentByActivity.get(activity.id);
    const category = text(activity.details.incident_type, "");
    const eventStatus = text(incident?.status ?? activity.details.status, "");
    return (!volunteerFilter || activity.volunteer_id === volunteerFilter)
      && (!zoneFilter || activity.details.zone_id === zoneFilter)
      && (!eventFilter || activity.event_type === eventFilter || category === eventFilter)
      && (!statusFilter || eventStatus === statusFilter);
  });

  const rosterById = useMemo(
    () => new Map(volunteers.map((volunteer) => [String(volunteer.user_id), volunteer])),
    [volunteers],
  );

  return (
    <Card className="volunteer-sync-feed">
      <SectionHeader
        title="Volunteer activity"
        detail="Venue-scoped activity from authenticated volunteer accounts."
        action={
          <div className={`sync-connection sync-${connection}`}>
            <i />
            {connection === "realtime" ? "Realtime connected" : connection === "polling" ? "Polling fallback · 12 sec" : connection === "offline" ? "Synchronization unavailable" : "Connecting"}
          </div>
        }
      />
      <div className="sync-feed-toolbar">
        <span>Last successful sync: {formatTime(lastSync)}</span>
        <button type="button" className="outline-button" onClick={() => void refresh()} disabled={loading}>
          <Icon name="arrow" size={14} /> Refresh
        </button>
      </div>
      {error && <p className="sync-error" role="alert">{error}</p>}

      <div className="sync-filter-grid">
        <label>Volunteer<select value={volunteerFilter} onChange={(event) => setVolunteerFilter(event.target.value)}><option value="">All volunteers</option>{volunteers.map((volunteer) => <option key={String(volunteer.user_id)} value={String(volunteer.user_id)}>{text(volunteer.full_name)}</option>)}</select></label>
        <label>Zone<select value={zoneFilter} onChange={(event) => setZoneFilter(event.target.value)}><option value="">All zones</option>{zones.map((zone) => <option key={zone}>{zone}</option>)}</select></label>
        <label>Incident / activity type<select value={eventFilter} onChange={(event) => setEventFilter(event.target.value)}><option value="">All types</option>{eventTypes.map((type) => <option key={type}>{type}</option>)}</select></label>
        <label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="">All statuses</option>{statuses.map((status) => <option key={status}>{status}</option>)}</select></label>
      </div>

      <div className="sync-roster">
        <h3>Current volunteer availability and assignments</h3>
        {loading ? <p className="empty-copy">Loading venue volunteer records…</p> : visibleVolunteers.length ? (
          <div className="sync-roster-list">
            {visibleVolunteers.map((volunteer) => (
              <article key={String(volunteer.user_id)}>
                <div><strong>{text(volunteer.full_name, "Volunteer")}</strong><small>{text(volunteer.assignment, "Assignment not recorded")} · {text(volunteer.zone_id, "Zone not assigned")}</small></div>
                <StatusPill>{text(volunteer.status, "Not synchronized")}</StatusPill>
                <small>{volunteer.updated_at ? formatTime(volunteer.updated_at) : "No status update recorded"}</small>
              </article>
            ))}
          </div>
        ) : <div className="empty-state compact-empty"><strong>No matching volunteer records</strong><span>Roster data requires a trusted venue assignment and an installed synchronization schema.</span></div>}
      </div>

      <div className="sync-activity">
        <h3>Latest reports and activity</h3>
        {loading ? <p className="empty-copy">Loading activity…</p> : visibleActivities.length ? (
          <div className="sync-activity-list">
            {visibleActivities.map((activity: SyncActivity) => {
              const volunteer = rosterById.get(activity.volunteer_id);
              const incident = incidentByActivity.get(activity.id);
              const details = activity.details;
              return (
                <article key={activity.id}>
                  <span className={`activity-event-icon activity-${activity.event_type}`}><Icon name="alert" size={15} /></span>
                  <div>
                    <strong>{text(volunteer?.full_name, "Volunteer")} · {activity.event_type.replaceAll("_", " ")}</strong>
                    <p>{text(details.incident_type ?? details.observation_type ?? details.request_type ?? details.status, "Activity recorded")} · {text(details.location ?? details.zone_id)}</p>
                    {typeof details.description === "string" && <p>{details.description}</p>}
                    <small>{formatTime(activity.created_at)}{incident ? ` · ${text(incident.status)}` : ""}{details.severity ? ` · ${text(details.severity)}` : ""}</small>
                  </div>
                </article>
              );
            })}
          </div>
        ) : <div className="empty-state compact-empty"><strong>No synchronized activity yet</strong><span>New duty changes, reports, observations, and assistance requests will appear here.</span></div>}
      </div>
    </Card>
  );
}
