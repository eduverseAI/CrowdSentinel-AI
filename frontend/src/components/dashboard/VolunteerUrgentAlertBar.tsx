import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  canVolunteerSendUrgentAlert,
  urgentAlertsApi,
  type UrgentAlertRecord,
} from "../../lib/urgentAlerts";
import { subscribeToVenueChanges } from "../../lib/volunteerSync";
import { Card, Icon } from "./DashboardPrimitives";

const VOLUNTEER_SECTION_HASHES = new Set([
  "#monitoring",
  "#environmental",
  "#instructions",
  "#shift",
  "#report",
]);

export function isVolunteerOverviewPage(activeHref: string, hash = ""): boolean {
  const normalizedHref = activeHref.replace(/\/+$/, "") || "/";
  return (
    normalizedHref === "/dashboard/volunteer" &&
    !VOLUNTEER_SECTION_HASHES.has(hash)
  );
}

export function shouldClearUrgentSuccess(
  alerts: UrgentAlertRecord[],
  successAlertId: string | null,
): boolean {
  if (!successAlertId) return false;
  const tracked = alerts.find((alert) => alert.id === successAlertId);
  return tracked !== undefined && tracked.status !== "PENDING";
}

export interface VolunteerUrgentAlertContextValue {
  alerts: UrgentAlertRecord[];
  latestAlert: UrgentAlertRecord | null;
  canSendUrgent: boolean;
  submitting: boolean;
  success: string;
  openModal: () => void;
}

const VolunteerUrgentAlertContext =
  createContext<VolunteerUrgentAlertContextValue | null>(null);

export function useVolunteerUrgentAlert(): VolunteerUrgentAlertContextValue | null {
  return useContext(VolunteerUrgentAlertContext);
}

export function VolunteerUrgentAlertProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [alerts, setAlerts] = useState<UrgentAlertRecord[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [successAlertId, setSuccessAlertId] = useState<string | null>(null);
  const [toast, setToast] = useState("");
  const toastTimerRef = useRef<number | null>(null);

  const loadAlerts = useCallback(async () => {
    try {
      const response = await urgentAlertsApi.list();
      setAlerts(response.alerts);
      return response.venue_id;
    } catch {
      // Keep volunteer workspace operational if urgent_alerts API is temporarily unreachable.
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
          ["urgent_alerts"],
          () => {
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(() => {
              if (active) void loadAlerts();
            }, 150);
          },
          () => {},
        );
      } catch {
        // Polling fallback continues below.
      }
    }

    async function syncAndConnect() {
      const venueId = await loadAlerts();
      if (active && venueId) connect(venueId);
    }

    void syncAndConnect();
    const interval = window.setInterval(() => {
      if (document.visibilityState === "visible") void syncAndConnect();
    }, 12_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") void syncAndConnect();
    };
    window.addEventListener("online", onVisible);
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      active = false;
      window.clearInterval(interval);
      window.clearTimeout(refreshTimer);
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      unsubscribe?.();
      window.removeEventListener("online", onVisible);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [loadAlerts]);

  useEffect(() => {
    if (shouldClearUrgentSuccess(alerts, successAlertId)) {
      setSuccess("");
      setSuccessAlertId(null);
    }
  }, [alerts, successAlertId]);

  const canSendUrgent = canVolunteerSendUrgentAlert(alerts);
  const latestAlert = alerts[0] ?? null;

  const openModal = useCallback(() => {
    setError("");
    setModalOpen(true);
  }, []);

  async function submitAlert() {
    if (submitting || !canSendUrgent) return;
    setSubmitting(true);
    setError("");
    try {
      const created = await urgentAlertsApi.create(note);
      setAlerts((current) => [created, ...current.filter((a) => a.id !== created.id)]);
      setModalOpen(false);
      setNote("");
      setSuccessAlertId(created.id);
      setSuccess("Urgent alert sent and recorded for your venue committee.");
      setToast("Urgent alert sent to venue committee.");
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      toastTimerRef.current = window.setTimeout(() => setToast(""), 3500);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Urgent alert could not be sent.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <VolunteerUrgentAlertContext.Provider
      value={{
        alerts,
        latestAlert,
        canSendUrgent,
        submitting,
        success,
        openModal,
      }}
    >
      {children}
      {toast && (
        <div className="dashboard-toast" role="status">
          {toast}
        </div>
      )}
      {modalOpen && (
        <div
          className="dash-modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !submitting) {
              setModalOpen(false);
            }
          }}
        >
          <section
            className="dash-modal urgent-confirm-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="urgent-modal-title"
          >
            <button
              type="button"
              className="modal-close"
              aria-label="Close urgent alert dialog"
              onClick={() => {
                if (!submitting) setModalOpen(false);
              }}
            >
              ×
            </button>
            <span className="card-kicker urgent-kicker">
              HUMAN-REPORTED URGENT ALERT
            </span>
            <h2 id="urgent-modal-title">Send Urgent Alert to Committee?</h2>
            <p className="modal-description">
              This notifies venue committee officials for your assigned venue immediately. Confirm only when urgent committee attention is needed.
            </p>
            <label className="urgent-note-field">
              <span>Optional location or note</span>
              <input
                type="text"
                maxLength={300}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="e.g. Gate B congestion or medical escort needed"
                disabled={submitting}
              />
            </label>
            {error && (
              <p className="field-error" role="alert">
                {error}
              </p>
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setModalOpen(false)}
                disabled={submitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="urgent-confirm-btn"
                onClick={() => void submitAlert()}
                disabled={submitting || !canSendUrgent}
              >
                <Icon name="bell-ring" size={15} />
                <span>
                  {submitting ? "Sending alert…" : "Confirm Urgent Alert"}
                </span>
              </button>
            </div>
          </section>
        </div>
      )}
    </VolunteerUrgentAlertContext.Provider>
  );
}

export function VolunteerUrgentButton() {
  const ctx = useVolunteerUrgentAlert();
  const canSendUrgent = ctx?.canSendUrgent ?? true;
  const submitting = ctx?.submitting ?? false;
  const openModal = ctx?.openModal ?? (() => {});

  return (
    <button
      type="button"
      className="urgent-alert-btn"
      onClick={openModal}
      disabled={submitting || !canSendUrgent}
      aria-label={
        canSendUrgent
          ? "Send urgent alert to committee"
          : "Urgent alert pending"
      }
    >
      <Icon name="bell-ring" size={16} />
      <span>{canSendUrgent ? "URGENT" : "URGENT PENDING"}</span>
    </button>
  );
}

export function VolunteerUrgentFeedback() {
  const ctx = useVolunteerUrgentAlert();
  if (!ctx) return null;

  const { latestAlert, success } = ctx;
  if (!success && !latestAlert) return null;

  return (
    <>
      {success && (
        <div className="urgent-volunteer-confirmation" role="status">
          <Icon name="check" size={15} />
          <span>{success}</span>
        </div>
      )}

      {latestAlert && (
        <div
          className={`urgent-volunteer-status urgent-status-${latestAlert.status.toLowerCase()}`}
          role="status"
        >
          <strong>Latest urgent alert: {latestAlert.status}</strong>
          <span>
            {latestAlert.status === "PENDING"
              ? `Sent ${new Date(latestAlert.created_at).toLocaleString()} · Waiting for committee acknowledgement`
              : latestAlert.status === "ACKNOWLEDGED" && latestAlert.acknowledged_at
                ? `Acknowledged by ${latestAlert.acknowledged_by_name ?? "Committee official"} at ${new Date(latestAlert.acknowledged_at).toLocaleString()}`
                : `Resolved${latestAlert.resolved_at ? ` at ${new Date(latestAlert.resolved_at).toLocaleString()}` : ""}`}
          </span>
        </div>
      )}
    </>
  );
}

export function VolunteerUrgentSubpageBar() {
  const ctx = useVolunteerUrgentAlert();
  if (!ctx) return null;

  return (
    <section
      className="urgent-volunteer-subpage-section"
      aria-label="Urgent committee escalation"
    >
      <Card className="urgent-volunteer-subpage-bar">
        <div className="urgent-subpage-copy">
          <div className="urgent-subpage-heading">
            <div>
              <span className="card-kicker urgent-kicker">
                VOLUNTEER URGENT ESCALATION
              </span>
              <p className="urgent-subpage-summary">
                Notify your venue committee immediately from any workspace, regardless of duty status.
              </p>
            </div>
            <VolunteerUrgentButton />
          </div>
          <VolunteerUrgentFeedback />
        </div>
      </Card>
    </section>
  );
}
