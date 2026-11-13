import type { AppRole } from "../lib/auth";

export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type AlertStatus = "New" | "Acknowledged" | "Escalated" | "Resolved";
export type DensityLevel = "Low" | "Moderate" | "High" | "Critical";
export type DutyStatus = "On Duty" | "On Break" | "Off Duty";
export type IncidentCategory =
  | "Overcrowding"
  | "Medical"
  | "Fire/Smoke"
  | "Suspicious Activity"
  | "Lost Person"
  | "Gate Blockage"
  | "Other";

export interface Zone {
  id: string;
  name: string;
  density: number;
  level: DensityLevel;
  movement: "Inflow" | "Outflow" | "Stable";
  risk: Severity;
  gate: string;
  people: number;
}

export interface DashboardAlert {
  id: string;
  title: string;
  location: string;
  time: string;
  severity: Severity;
  status: AlertStatus;
  category?: IncidentCategory;
  priority?: Severity;
}

export interface Incident {
  id: string;
  title: string;
  location: string;
  time: string;
  category: IncidentCategory;
  status: "Open" | "Monitoring" | "Resolved";
  severity: Severity;
}

export interface Personnel {
  name: string;
  role: AppRole;
  email: string;
}

export interface VolunteerInstruction {
  id: string;
  title: string;
  detail: string;
  priority: "Routine" | "Important" | "Urgent";
}
