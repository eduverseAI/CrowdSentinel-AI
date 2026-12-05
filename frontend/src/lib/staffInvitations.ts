import type { AppRole } from "./auth";
import { getSupabaseClient } from "./supabase";

const apiUrl = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

export interface CreatedStaffInvitation {
  email: string;
  role: AppRole;
  venue_id: string;
  token: string;
  expires_at: string;
}

export interface PendingStaffInvitation {
  email: string;
  message: string;
}

export interface CompletedStaffInvitation {
  role: AppRole;
  venue_id: string;
  message: string;
}

async function request(
  path: string,
  payload: Record<string, string>,
  accessToken?: string,
): Promise<unknown> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  const response = await fetch(`${apiUrl}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  let result: unknown;
  try {
    result = await response.json();
  } catch {
    throw new Error("The authentication service returned an invalid response.");
  }

  if (!response.ok) {
    const detail =
      typeof result === "object" &&
      result !== null &&
      "detail" in result &&
      typeof result.detail === "string"
        ? result.detail
        : `The authentication service returned HTTP ${response.status}.`;
    throw new Error(detail);
  }
  return result;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export async function createStaffInvitation(
  email: string,
  role: AppRole,
): Promise<CreatedStaffInvitation> {
  const {
    data: { session },
    error,
  } = await getSupabaseClient().auth.getSession();
  if (error) throw new Error(error.message);
  if (!session?.access_token) {
    throw new Error("Sign in with a committee account before inviting staff.");
  }
  const result = await request(
    `/auth/invitations/${role}`,
    { email },
    session.access_token,
  );
  if (
    !isRecord(result) ||
    typeof result.email !== "string" ||
    (result.role !== "committee" && result.role !== "volunteer") ||
    typeof result.venue_id !== "string" ||
    typeof result.token !== "string" ||
    typeof result.expires_at !== "string"
  ) {
    throw new Error("The authentication service returned an invalid invitation.");
  }
  return {
    email: result.email,
    role: result.role,
    venue_id: result.venue_id,
    token: result.token,
    expires_at: result.expires_at,
  };
}

export function redeemStaffInvitation(
  token: string,
  fullName: string,
): Promise<PendingStaffInvitation> {
  return request("/auth/invitations/redeem", {
    token,
    full_name: fullName,
  }).then((result) => {
    if (
      !isRecord(result) ||
      typeof result.email !== "string" ||
      typeof result.message !== "string"
    ) {
      throw new Error("The authentication service returned an invalid response.");
    }
    return {
      email: result.email,
      message: result.message,
    };
  });
}

export async function completeStaffInvitation(): Promise<CompletedStaffInvitation> {
  const {
    data: { session },
    error,
  } = await getSupabaseClient().auth.getSession();
  if (error) throw new Error(error.message);
  if (!session?.access_token) {
    throw new Error("Verify the invited email address before continuing.");
  }

  const result = await request(
    "/auth/invitations/complete",
    {},
    session.access_token,
  );
  if (
    !isRecord(result) ||
    (result.role !== "committee" && result.role !== "volunteer") ||
    typeof result.venue_id !== "string" ||
    typeof result.message !== "string"
  ) {
    throw new Error("The authentication service returned an invalid response.");
  }
  return {
    role: result.role,
    venue_id: result.venue_id,
    message: result.message,
  };
}
