import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createAlertBuzzer,
  shouldPlayAlertBuzzer,
  type AlertBuzzerController,
  type BuzzerAudioState,
} from "../../lib/alertBuzzer";
import {
  getAlertHistory,
  getPendingUrgentAlerts,
  urgentAlertsApi,
  type UrgentAlertRecord,
} from "../../lib/urgentAlerts";
import { subscribeToVenueChanges } from "../../lib/volunteerSync";
import { Card, Icon } from "./DashboardPrimitives";

interface UrgentVolunteerAlertsPanelProps {
  onToast?: (message: string) => void;
  compact?: boolean;
}

export default function UrgentVolunteerAlertsPanel({
  onToast,
  compact = false,
}: UrgentVolunteerAlertsPanelProps) {
  const [alerts, setAlerts] = useState<UrgentAlertRecord[]>([]);
  const [venueId, setVenueId] = useState<string | null>(null);
  const [venueName, setVenueName] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [buzzerMuted, setBuzzerMuted] = useState(false);
  const [buzzerState, setBuzzerState] = useState<BuzzerAudioState>("idle");
  const [connectionMode, setConnectionMode] = useState<"connecting" | "realtime" | "polling">("connecting");

  const buzzerRef = useRef<AlertBuzzerController | null>(null);
  const buzzerRunningRef = useRef(false);

  const pendingAlerts = useMemo(() => getPendingUrgentAlerts(alerts), [alerts]);
  const hasPendingAlerts = pendingAlerts.length > 0;
  const historyAlerts = useMemo(() => getAlertHistory(alerts), [alerts]);

  const loadAlerts = useCallback(async () => {
    try {
      const response = await urgentAlertsApi.list();
      setVenueId(response.venue_id);
      setVenueName(response.venue_name);
      setAlerts(response.alerts);
      setError("");
      setLoading(false);
      return response.venue_id;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load urgent volunteer alerts.");
      setLoading(false);
      return null;
    }
  }, []);

  useEffect(() => {
    const controller = createAlertBuzzer((nextState) => {
      setBuzzerState(nextState);
    });
    buzzerRef.current = controller;
    setBuzzerState(controller.getState());

    const handleGestureUnlock = () => {
      void controller.unlock();
    };
    document.addEventListener("pointerdown", handleGestureUnlock, { passive: true });
    document.addEventListener("keydown", handleGestureUnlock, { passive: true });

    return () => {
      document.removeEventListener("pointerdown", handleGestureUnlock);
      document.removeEventListener("keydown", handleGestureUnlock);
      buzzerRunningRef.current = false;
      controller.dispose();
      buzzerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const controller = buzzerRef.current;
    if (!controller) return;
    if (
      hasPendingAlerts &&
      !buzzerMuted &&
      buzzerState !== "unsupported"
    ) {
      if (!buzzerRunningRef.current) {
        buzzerRunningRef.current = true;
        void controller.start();
      }
    } else {
      buzzerRunningRef.current = false;
      controller.stop();
    }
  }, [hasPendingAlerts, buzzerMuted, buzzerState]);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    let refreshTimer: number | undefined;

    function connectRealtime(activeVenueId: string) {
      if (!active || unsubscribe) return;
      try {
        unsubscribe = subscribeToVenueChanges(
          activeVenueId,
          ["urgent_alerts"],
          () => {
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(() => {
              if (active) void loadAlerts();
            }, 120);
          },
          (status) => {
            if (!active) return;
            if (status === "SUBSCRIBED") {
              setConnectionMode("realtime");
            } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") {
              setConnectionMode("polling");
            }
          },
        );
      } catch {
        setConnectionMode("polling");
      }
    }

    async function syncAndSubscribe() {
      const resolvedVenueId = await loadAlerts();
      if (resolvedVenueId) connectRealtime(resolvedVenueId);
    }

    void syncAndSubscribe();
    const pollInterval = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void syncAndSubscribe();
      }
    }, 12_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        void syncAndSubscribe();
      }
    };
    window.addEventListener("online", onVisible);
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      active = false;
      window.clearInterval(pollInterval);
      window.clearTimeout(refreshTimer);
      unsubscribe?.();
      window.removeEventListener("online", onVisible);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [loadAlerts]);

  async function handleAcknowledge(alertId: string) {
    if (busyId) return;
    setBusyId(alertId);
    setError("");
    try {
      const updated = await urgentAlertsApi.acknowledge(alertId);
      setAlerts((current) => {
        const next = current.map((item) => (item.id === updated.id ? updated : item));
        if (getPendingUrgentAlerts(next).length === 0) {
          buzzerRunningRef.current = false;
          buzzerRef.current?.stop();
        }
        return next;
      });
      onToast?.("Urgent alert acknowledged. Buzzer silenced.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to acknowledge urgent alert.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleResolve(alertId: string) {
    if (busyId) return;
    setBusyId(alertId);
    setError("");
    try {
      const updated = await urgentAlertsApi.resolve(alertId);
      setAlerts((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      onToast?.("Urgent alert marked resolved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to resolve urgent alert.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleEnableSound() {
    setBuzzerMuted(false);
    const nextState = await buzzerRef.current?.unlock();
    if (nextState === "unlocked" && hasPendingAlerts && !buzzerRunningRef.current) {
      buzzerRunningRef.current = true;
      void buzzerRef.current?.start();
    }
  }

  const audioPlaying = shouldPlayAlertBuzzer({
    pendingCount: pendingAlerts.length,
    muted: buzzerMuted,
    audioState: buzzerState,
  });

  return (
    <section
      className={`urgent-committee-section${pendingAlerts.length > 0 ? " has-pending-alerts" : ""}`}
      aria-labelledby="urgent-volunteer-alert-title"
    >
      <Card className="urgent-committee-card">
        <div className="urgent-committee-header">
          <div>
            <span className="card-kicker urgent-kicker">
              URGENT VOLUNTEER ALERT · {connectionMode === "realtime" ? "REALTIME ACTIVE" : "LIVE SYNC"}
            </span>
            <h2 id="urgent-volunteer-alert-title">
              {pendingAlerts.length > 0
                ? `${pendingAlerts.length} Pending Urgent Alert${pendingAlerts.length > 1 ? "s" : ""}`
                : "No Pending Urgent Volunteer Alerts"}
            </h2>
            <p>
              Human-reported urgent notifications from venue volunteers{venueName || venueId ? ` for ${venueName || venueId}` : ""}.
            </p>
          </div>

          <div className="urgent-audio-controls">
            {buzzerState === "locked" ? (
              <button
                type="button"
                className="urgent-sound-enable-btn"
                onClick={() => void handleEnableSound()}
              >
                <Icon name="bell-ring" size={15} />
                <span>Enable Alert Sound</span>
              </button>
            ) : buzzerState === "unsupported" ? (
              <span className="urgent-audio-status">Audio alerts unsupported in browser</span>
            ) : (
              <button
                type="button"
                className="secondary-button urgent-sound-toggle-btn"
                onClick={() => {
                  if (buzzerMuted) {
                    void handleEnableSound();
                    } else {
                      buzzerRunningRef.current = false;
                      setBuzzerMuted(true);
                      buzzerRef.current?.stop();
                    }
                }}
              >
                <Icon name="bell-ring" size={15} />
                <span>
                  {buzzerMuted
                    ? "Sound Muted (Unmute)"
                    : audioPlaying
                      ? "Buzzer Active · Mute"
                      : "Alert Sound Armed"}
                </span>
              </button>
            )}

            {historyAlerts.length > 0 && (
              <button
                type="button"
                className="secondary-button"
                onClick={() => setHistoryOpen((open) => !open)}
              >
                {historyOpen ? "Hide History" : `Alert History (${historyAlerts.length})`}
              </button>
            )}
          </div>
        </div>

        {pendingAlerts.length > 0 && buzzerState === "locked" && (
          <div className="urgent-autoplay-notice" role="status">
            <Icon name="alert" size={16} />
            <span>
              Browser autoplay policy blocked the alert buzzer. Click <strong>Enable Alert Sound</strong> to activate audible alerts.
            </span>
          </div>
        )}

        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}

        {pendingAlerts.length > 0 && (
          <div className="urgent-warning-banner-list" role="alert" aria-live="assertive">
            {pendingAlerts.map((alert) => (
              <article key={alert.id} className="urgent-warning-banner">
                <div className="urgent-warning-icon" aria-hidden="true">
                  <Icon name="bell-ring" size={20} />
                </div>
                <div className="urgent-warning-body">
                  <div className="urgent-warning-meta">
                    <span className="urgent-status-badge status-pending">{alert.status}</span>
                    <strong>{alert.volunteer_name ?? `Volunteer ${alert.volunteer_id.slice(0, 8)}`}</strong>
                    <span>· {alert.venue_name ?? alert.venue_id}</span>
                    {alert.zone_id && <span>· Zone {alert.zone_id}</span>}
                  </div>
                  <p className="urgent-warning-note">
                    {alert.note || "Volunteer triggered an urgent committee attention alert."}
                  </p>
                  <div className="urgent-warning-timestamps">
                    <span>Alerted: {new Date(alert.created_at).toLocaleString()}</span>
                    <span>Acknowledgement: Waiting for committee acknowledgement</span>
                  </div>
                </div>
                <div className="urgent-warning-actions">
                  <button
                    type="button"
                    className="urgent-acknowledge-btn"
                    onClick={() => void handleAcknowledge(alert.id)}
                    disabled={busyId === alert.id}
                  >
                    <Icon name="check" size={15} />
                    <span>{busyId === alert.id ? "Acknowledging…" : "Acknowledge Alert"}</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}

        {!loading && alerts.length === 0 && !error && !compact && (
          <p className="urgent-empty-note">
            No volunteer urgent alerts have been recorded for this venue yet.
          </p>
        )}

        {(historyOpen || (!compact && pendingAlerts.length === 0 && historyAlerts.length > 0)) && (
          <div className="urgent-history-section">
            <div className="urgent-history-header">
              <strong>Recent Alert History</strong>
              <span>{historyAlerts.length} recorded</span>
            </div>
            <div className="urgent-history-list">
              {(historyOpen ? historyAlerts : historyAlerts.slice(0, 3)).map((alert) => (
                <article key={alert.id} className="urgent-history-item">
                  <div className="urgent-history-main">
                    <div className="urgent-warning-meta">
                      <span className={`urgent-status-badge status-${alert.status.toLowerCase()}`}>
                        {alert.status}
                      </span>
                      <strong>{alert.volunteer_name ?? `Volunteer ${alert.volunteer_id.slice(0, 8)}`}</strong>
                      <span>· {alert.venue_name ?? alert.venue_id}</span>
                    </div>
                    {alert.note && <p className="urgent-history-note">{alert.note}</p>}
                    <div className="urgent-warning-timestamps">
                      <span>Sent: {new Date(alert.created_at).toLocaleString()}</span>
                      <span>
                        {alert.acknowledged_at
                          ? `Acknowledged by ${alert.acknowledged_by_name ?? "Committee official"} at ${new Date(alert.acknowledged_at).toLocaleString()}`
                          : "Not acknowledged"}
                      </span>
                      {alert.resolved_at && (
                        <span>
                          Resolved by {alert.resolved_by_name ?? "Committee official"} at{" "}
                          {new Date(alert.resolved_at).toLocaleString()}
                        </span>
                      )}
                    </div>
                  </div>
                  {alert.status === "ACKNOWLEDGED" && (
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => void handleResolve(alert.id)}
                      disabled={busyId === alert.id}
                    >
                      {busyId === alert.id ? "Resolving…" : "Mark Resolved"}
                    </button>
                  )}
                </article>
              ))}
            </div>
          </div>
        )}
      </Card>
    </section>
  );
}
