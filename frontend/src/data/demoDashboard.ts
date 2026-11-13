import type {
  DashboardAlert,
  Incident,
  VolunteerInstruction,
  Zone,
} from "../types/dashboard";

export const demoZones: Zone[] = [
  { id: "north", name: "North Stand", density: 42, level: "Moderate", movement: "Inflow", risk: "low", gate: "Gate A", people: 2640 },
  { id: "east", name: "East Concourse", density: 68, level: "High", movement: "Inflow", risk: "medium", gate: "Gate B", people: 4180 },
  { id: "field", name: "Central Field", density: 31, level: "Low", movement: "Stable", risk: "low", gate: "Gate C", people: 1920 },
  { id: "south", name: "South Stand", density: 84, level: "Critical", movement: "Outflow", risk: "critical", gate: "Gate D", people: 5060 },
  { id: "west", name: "West Plaza", density: 56, level: "Moderate", movement: "Outflow", risk: "medium", gate: "Gate E", people: 3520 },
];

export const demoAlerts: DashboardAlert[] = [
  { id: "a-1", title: "Crowd density rising", location: "South Stand · Gate D", time: "2 min ago", severity: "critical", status: "New" },
  { id: "a-2", title: "Bottleneck reported", location: "East Concourse · Gate B", time: "8 min ago", severity: "high", status: "New" },
  { id: "a-3", title: "First-aid support requested", location: "West Plaza", time: "14 min ago", severity: "medium", status: "Acknowledged" },
  { id: "a-4", title: "Gate A entry flow steady", location: "North Stand · Gate A", time: "21 min ago", severity: "low", status: "Resolved" },
];

export const demoIncidents: Incident[] = [
  { id: "i-1", title: "Queue congestion", location: "East Concourse", time: "16:42", category: "Overcrowding", status: "Monitoring", severity: "medium" },
  { id: "i-2", title: "Medical assistance", location: "West Plaza", time: "16:28", category: "Medical", status: "Open", severity: "high" },
  { id: "i-3", title: "Gate access cleared", location: "North Stand", time: "16:10", category: "Gate Blockage", status: "Resolved", severity: "low" },
];

export const demoInstructions: VolunteerInstruction[] = [
  { id: "ins-1", title: "Keep the east walkway clear", detail: "Guide guests toward the marked concourse and avoid blocking the accessible route.", priority: "Urgent" },
  { id: "ins-2", title: "Check in at Gate B", detail: "Coordinate entry questions with the gate lead before the next arrival period.", priority: "Important" },
  { id: "ins-3", title: "Stay hydrated", detail: "Water and first aid are available at the volunteer hub.", priority: "Routine" },
];

export const demoVenue = {
  id: "demo-riverfront-stadium",
  name: "Riverfront Stadium",
  location: "Kolkata, WB",
  event: "Summer Sound Festival",
  eventTime: "Today, 4:00 PM – 10:30 PM",
  capacity: 32000,
  present: 17320,
  visitors: 24850,
  occupancy: 54.1,
  openGates: 4,
  totalGates: 5,
  closedGate: "Gate E",
  gates: ["Gate A", "Gate B", "Gate C", "Gate D", "Gate E"],
  previousCheckTrendPercent: 8,
} as const;

export const demoPersonnel = {
  security: 36,
  volunteers: 6,
  total: 42,
} as const;

export const demoRisk = {
  score: 38,
  entryPerTenMinutes: 1240,
  exitPerTenMinutes: 860,
} as const;

export const demoVolunteerAssignment = {
  id: "VOL-2048",
  assignment: "Gate support",
  venue: "Riverfront Stadium",
  supervisor: "Ananya Sen",
  supervisorPhone: "+91 90000 12345 (demo)",
  zone: "East Concourse",
  gate: "Gate B",
  crowd: "Moderate",
  shiftStart: "3:00 PM",
  shiftEnd: "9:00 PM",
  timeRemaining: "3h 12m",
  elapsed: "2h 48m",
  progressPercent: 47,
  scheduledBreak: "15 min · due 6:30 PM",
  lastDutyChange: "4:08 PM",
} as const;

export const demoEmergencyAlert = {
  title: "Crowd building near South Stand",
  detail: "Follow your assigned lead’s instructions. This is sample information, not a live safety alert.",
} as const;
