import type { User } from "@supabase/supabase-js";

export type AppRole = "volunteer" | "committee";

export function getUserRole(user: User): AppRole | null {
  const appRole: unknown = user.app_metadata?.role;

  if (appRole === "volunteer" || appRole === "committee") {
    return appRole;
  }

  return null;
}
