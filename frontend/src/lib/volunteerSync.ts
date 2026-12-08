import { getSupabaseClient } from "./supabase";
import type { SharedVideoAnalysisSnapshot } from "../types/videoAnalysis";

const apiUrl = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

export type DutyStatus = "On Duty" | "On Break" | "Off Duty";
export type SyncConnection = "connecting" | "realtime" | "polling" | "offline";

export interface SyncActivity {
  id: string;
  volunteer_id: string;
  venue_id: string;
  event_type: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface VolunteerStatusRecord {
  volunteer_id: string;
  venue_id: string;
  status: DutyStatus | null;
  assignment: string | null;
  zone_id: string | null;
  event_type: string;
  updated_at: string;
}

export interface VolunteerSyncSnapshot {
  venue_id: string;
  venue_name: string | null;
  volunteer_id: string;
  assigned_zone_id: string | null;
  assigned_assignment: string | null;
  area_crowd_monitoring: AreaCrowdMonitoring;
  latest_video_analysis: SharedVideoAnalysisSnapshot | null;
  status: VolunteerStatusRecord | null;
  activities: SyncActivity[];
  synced_at: string;
}

export interface AreaCrowdMonitoring {
  area: {
    id: string;
    name: string;
    area_m2: number | null;
  } | null;
  density_per_m2: number | null;
  observation: {
    observed_count: number;
    source: string;
    status: string;
    created_at: string;
  } | null;
}

export interface CommitteeSyncSnapshot {
  venue_id: string;
  volunteers: Array<Record<string, unknown>>;
  statuses: VolunteerStatusRecord[];
  activities: SyncActivity[];
  incidents: Array<Record<string, unknown>>;
  observations: Array<Record<string, unknown>>;
  synced_at: string;
}

export interface CommunicationUser {
  user_id: string;
  full_name: string;
  zone_id: string | null;
  assignment: string | null;
}

export interface ConversationRecord {
  id: string;
  venue_id: string;
  volunteer_id: string;
  assigned_committee_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface MessageRecord {
  id: string;
  conversation_id: string;
  sender_id: string;
  recipient_id: string;
  body: string;
  created_at: string;
  delivered_at: string;
  read_at: string | null;
}

export interface NotificationRecord {
  id: string;
  event_type: string;
  title: string;
  payload: Record<string, unknown>;
  created_at: string;
  read_at: string | null;
}

export interface TaskRecord {
  id: string;
  volunteer_id: string;
  zone_id: string | null;
  title: string;
  instructions: string;
  status: "Assigned" | "Accepted" | "Completed" | "Cancelled";
  created_at: string;
}

function isTerminalRefreshError(error: { status?: number; code?: string }) {
  return (
    error.status === 400 ||
    error.status === 401 ||
    error.status === 403 ||
    error.code === "refresh_token_not_found" ||
    error.code === "refresh_token_already_used"
  );
}

async function clearExpiredSession() {
  const { error } = await getSupabaseClient().auth.signOut({ scope: "local" });
  if (error) {
    throw new Error(
      `Your session expired and could not be cleared locally: ${error.message}. Sign in again.`,
    );
  }
}

let pendingTokenRefresh: Promise<string> | null = null;

function refreshAccessToken(): Promise<string> {
  if (!pendingTokenRefresh) {
    pendingTokenRefresh = (async () => {
      const { data, error } = await getSupabaseClient().auth.refreshSession();
      if (error || !data.session?.access_token) {
        if (!error || isTerminalRefreshError(error)) {
          await clearExpiredSession();
          throw new Error("Your session expired. Sign in again to continue.");
        }
        throw new Error(`Could not renew the current sign-in session: ${error.message}`);
      }
      return data.session.access_token;
    })().finally(() => {
      pendingTokenRefresh = null;
    });
  }
  return pendingTokenRefresh;
}

async function getAccessToken(): Promise<string> {
  const { data, error } = await getSupabaseClient().auth.getSession();
  if (error) {
    throw new Error(`Could not read the current sign-in session: ${error.message}`);
  }
  if (!data.session?.access_token) {
    throw new Error("Sign in to synchronize volunteer activity and messages.");
  }
  if (
    data.session.expires_at !== undefined &&
    data.session.expires_at <= Math.floor(Date.now() / 1000) + 60
  ) {
    return refreshAccessToken();
  }
  return data.session.access_token;
}

export async function apiRequest<T>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  let token = await getAccessToken();
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      method: options.method ?? "GET",
      headers: {
        Authorization: `Bearer ${token}`,
        ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
    });
  } catch {
    throw new Error(
      `The CrowdSentinel API at ${apiUrl} could not be reached. Check the backend and network connection.`,
    );
  }

  if (response.status === 401) {
    token = await refreshAccessToken();
    try {
      response = await fetch(`${apiUrl}${path}`, {
        method: options.method ?? "GET",
        headers: {
          Authorization: ["Bearer", token].join(" "),
          ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
        },
        ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
      });
    } catch {
      throw new Error(
        `The CrowdSentinel API at ${apiUrl} could not be reached. Check the backend and network connection.`,
      );
    }
    if (response.status === 401) {
      await clearExpiredSession();
      throw new Error("Your session expired. Sign in again to continue.");
    }
  }

  if (!response.ok) {
    let detail = `The CrowdSentinel API returned HTTP ${response.status}.`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        detail = body.detail;
      }
    } catch {
      detail = `The CrowdSentinel API returned HTTP ${response.status}.`;
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const volunteerSyncApi = {
  volunteer: () => apiRequest<VolunteerSyncSnapshot>("/sync/volunteer"),
  committee: (filters: {
    volunteer_id?: string;
    zone_id?: string;
    event_type?: string;
    status?: string;
  } = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    const query = params.toString();
    return apiRequest<CommitteeSyncSnapshot>(
      `/sync/committee${query ? `?${query}` : ""}`,
    );
  },
  createEvent: (event: Record<string, string>) =>
    apiRequest<SyncActivity>("/sync/volunteer/events", {
      method: "POST",
      body: event,
    }),
};

export const communicationApi = {
  users: () => apiRequest<CommunicationUser[]>("/communication/users"),
  conversations: () =>
    apiRequest<ConversationRecord[]>("/communication/conversations"),
  createConversation: (other_user_id: string) =>
    apiRequest<ConversationRecord>("/communication/conversations", {
      method: "POST",
      body: { other_user_id },
    }),
  messages: (conversationId: string) =>
    apiRequest<MessageRecord[]>(
      `/communication/conversations/${encodeURIComponent(conversationId)}/messages`,
    ),
  sendMessage: (conversationId: string, body: string) =>
    apiRequest<MessageRecord>(
      `/communication/conversations/${encodeURIComponent(conversationId)}/messages`,
      { method: "POST", body: { body } },
    ),
  markConversationRead: (conversationId: string) =>
    apiRequest<{ read_messages: number }>(
      `/communication/conversations/${encodeURIComponent(conversationId)}/read`,
      { method: "POST" },
    ),
  notifications: () =>
    apiRequest<{
      notifications: NotificationRecord[];
      unread_messages: number;
      unread_notifications: number;
    }>("/communication/notifications"),
  markNotificationRead: (notificationId: string) =>
    apiRequest<NotificationRecord>(
      `/communication/notifications/${encodeURIComponent(notificationId)}/read`,
      { method: "POST" },
    ),
  announce: (title: string, body: string, zone_id?: string) =>
    apiRequest<{ delivered_to: number }>("/communication/announcements", {
      method: "POST",
      body: { title, body, zone_id: zone_id || null },
    }),
  tasks: () => apiRequest<TaskRecord[]>("/communication/tasks"),
  assignTask: (task: {
    volunteer_id: string;
    zone_id?: string;
    title: string;
    instructions: string;
  }) =>
    apiRequest<TaskRecord>("/communication/tasks", {
      method: "POST",
      body: task,
    }),
  updateTaskStatus: (taskId: string, status: "Accepted" | "Completed" | "Cancelled") =>
    apiRequest<TaskRecord>(
      `/communication/tasks/${encodeURIComponent(taskId)}/status`,
      { method: "POST", body: { status } },
    ),
};

export function subscribeToVenueChanges(
  venueId: string,
  tables: string[],
  onChange: () => void,
  onStatus: (status: string) => void,
): () => void {
  const client = getSupabaseClient();
  let channel = client.channel(`crowdsentinel-${venueId}-${crypto.randomUUID()}`);
  for (const table of tables) {
    channel = channel.on(
      "postgres_changes",
      {
        event: "*",
        schema: "public",
        table,
        ...(table === "messages" ? {} : { filter: `venue_id=eq.${venueId}` }),
      },
      onChange,
    );
  }
  channel.subscribe((status) => {
    onStatus(status);
  });
  return () => {
    void client.removeChannel(channel);
  };
}
