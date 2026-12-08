import { apiRequest } from "./volunteerSync";

export type UrgentAlertStatus = "PENDING" | "ACKNOWLEDGED" | "RESOLVED";

export interface UrgentAlertRecord {
  id: string;
  venue_id: string;
  venue_name?: string;
  volunteer_id: string;
  volunteer_name: string | null;
  zone_id: string | null;
  assignment: string | null;
  note: string | null;
  status: UrgentAlertStatus;
  created_at: string;
  updated_at?: string;
  acknowledged_by: string | null;
  acknowledged_by_name: string | null;
  acknowledged_at: string | null;
  resolved_by: string | null;
  resolved_by_name: string | null;
  resolved_at: string | null;
}

export interface UrgentAlertListResponse {
  venue_id: string;
  venue_name: string;
  pending_count: number;
  alerts: UrgentAlertRecord[];
}

export function getPendingUrgentAlerts(alerts: UrgentAlertRecord[]): UrgentAlertRecord[] {
  return alerts.filter((alert) => alert.status === "PENDING");
}

export function getAlertHistory(alerts: UrgentAlertRecord[]): UrgentAlertRecord[] {
  return alerts.filter((alert) => alert.status !== "PENDING");
}

export function hasPendingUrgentAlert(alerts: UrgentAlertRecord[]): boolean {
  return getPendingUrgentAlerts(alerts).length > 0;
}

export function canVolunteerSendUrgentAlert(alerts: UrgentAlertRecord[]): boolean {
  return !hasPendingUrgentAlert(alerts);
}

export const urgentAlertsApi = {
  list: (status?: UrgentAlertStatus) => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return apiRequest<UrgentAlertListResponse>(`/urgent-alerts${query}`);
  },
  create: (note?: string) =>
    apiRequest<UrgentAlertRecord>("/urgent-alerts", {
      method: "POST",
      body: note?.trim() ? { note: note.trim() } : {},
    }),
  acknowledge: (alertId: string) =>
    apiRequest<UrgentAlertRecord>(
      `/urgent-alerts/${encodeURIComponent(alertId)}/acknowledge`,
      { method: "POST" },
    ),
  resolve: (alertId: string) =>
    apiRequest<UrgentAlertRecord>(
      `/urgent-alerts/${encodeURIComponent(alertId)}/resolve`,
      { method: "POST" },
    ),
};
