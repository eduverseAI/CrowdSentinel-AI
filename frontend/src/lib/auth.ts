import type { User } from "@supabase/supabase-js";

export type AppRole = "volunteer" | "committee";

export function getDashboardRole(pathname: string): AppRole | null {
  if (
    pathname === "/dashboard/committee" ||
    pathname.startsWith("/dashboard/committee/")
  ) {
    return "committee";
  }
  if (
    pathname === "/dashboard/volunteer" ||
    pathname.startsWith("/dashboard/volunteer/")
  ) {
    return "volunteer";
  }
  return null;
}

export function canAccessDashboard(
  pathname: string,
  role: AppRole | null,
): boolean {
  const requiredRole = getDashboardRole(pathname);
  return requiredRole !== null && role === requiredRole;
}

export function getUserRole(user: User): AppRole | null {
  const appRole: unknown = user.app_metadata?.role;
  const venueId: unknown = user.app_metadata?.venue_id;

  if (
    (appRole === "volunteer" || appRole === "committee") &&
    typeof venueId === "string" &&
    venueId.trim()
  ) {
    return appRole;
  }

  return null;
}
