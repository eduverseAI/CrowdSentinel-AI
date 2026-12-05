import { useState, type FormEvent } from "react";
import { demoPersonnel } from "../../data/demoDashboard";
import { createStaffInvitation } from "../../lib/staffInvitations";
import type { DashboardAlert, Incident, Personnel, Severity } from "../../types/dashboard";
import type { AppRole } from "../../lib/auth";
import DashboardLayout, { committeeNav } from "./DashboardLayout";
import {
  Card,
  Icon,
  SectionHeader,
  SeverityBadge,
  StatCard,
  StatusPill,
} from "./DashboardPrimitives";

type Workspace = "team" | "reports";
type RecordType = "all" | "alert" | "incident";

interface WorkspaceRecord {
  id: string;
  type: Exclude<RecordType, "all">;
  title: string;
  location: string;
  time: string;
  severity: Severity;
  status: string;
  category: string;
}

interface CommitteeWorkspaceProps {
  workspace: Workspace;
  person: Personnel;
  title: string;
  activeHref: string;
  alerts: DashboardAlert[];
  incidents: Incident[];
  onSignOut: () => void;
  signingOut: boolean;
}

function csvCell(value: string) {
  return `"${value.replaceAll('"', '""')}"`;
}

export default function CommitteeWorkspace({
  workspace,
  person,
  title,
  activeHref,
  alerts,
  incidents,
  onSignOut,
  signingOut,
}: CommitteeWorkspaceProps) {
  const securityShare = `${(demoPersonnel.security / demoPersonnel.total) * 100}%`;
  const volunteerShare = `${(demoPersonnel.volunteers / demoPersonnel.total) * 100}%`;
  const [query, setQuery] = useState("");
  const [recordType, setRecordType] = useState<RecordType>("all");
  const [staffingNote, setStaffingNote] = useState("");
  const [savedNotes, setSavedNotes] = useState<string[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<AppRole>("volunteer");
  const [inviteLink, setInviteLink] = useState("");
  const [inviteError, setInviteError] = useState("");
  const [creatingInvite, setCreatingInvite] = useState(false);

  const records: WorkspaceRecord[] = [
    ...alerts.map((alert) => ({
      id: alert.id,
      type: "alert" as const,
      title: alert.title,
      location: alert.location,
      time: alert.time,
      severity: alert.severity,
      status: alert.status,
      category: alert.category ?? "Uncategorized",
    })),
    ...incidents.map((incident) => ({
      id: incident.id,
      type: "incident" as const,
      title: incident.title,
      location: incident.location,
      time: incident.time,
      severity: incident.severity,
      status: incident.status,
      category: incident.category,
    })),
  ];
  const filteredRecords = records.filter((record) => {
    const matchesType = recordType === "all" || record.type === recordType;
    const searchable = `${record.title} ${record.location} ${record.category} ${record.status}`.toLowerCase();
    return matchesType && searchable.includes(query.toLowerCase());
  });
  const visibleNotes = savedNotes.filter((note) => note.toLowerCase().includes(query.toLowerCase()));

  function exportReport() {
    const columns = ["Type", "Title", "Location", "Time", "Category", "Severity", "Status"];
    const rows = filteredRecords.map((record) => [
      record.type,
      record.title,
      record.location,
      record.time,
      record.category,
      record.severity,
      record.status,
    ]);
    const csv = [columns, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n");
    const downloadUrl = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = downloadUrl;
    link.download = "crowdsentinel-illustrative-report.csv";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 0);
  }

  function saveStaffingNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const note = staffingNote.trim();
    if (!note) return;
    setSavedNotes((current) => [note, ...current]);
    setStaffingNote("");
  }

  async function createInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setInviteError("");
    setInviteLink("");
    setCreatingInvite(true);
    try {
      const invitation = await createStaffInvitation(inviteEmail, inviteRole);
      const link = new URL("/accept-invitation", window.location.origin);
      link.hash = new URLSearchParams({ token: invitation.token }).toString();
      setInviteLink(link.toString());
      setInviteEmail("");
    } catch (error) {
      setInviteError(
        error instanceof Error
          ? error.message
          : "The staff invitation could not be created.",
      );
    } finally {
      setCreatingInvite(false);
    }
  }

  return (
    <DashboardLayout
      role="committee"
      person={person}
      title={title}
      activeHref={activeHref}
      nav={committeeNav}
      alerts={alerts}
      onSignOut={onSignOut}
      signingOut={signingOut}
      onSearch={setQuery}
    >
      <div className="dashboard-page-intro">
        <div>
          <h2>{workspace === "reports" ? "Illustrative operations report" : "Security team workspace"}</h2>
          <p>
            {workspace === "reports"
              ? "Review and export the prototype alert and incident sample."
              : "Review aggregate demo staffing and keep local coordination notes."}
          </p>
        </div>
        <span className="event-chip">ILLUSTRATIVE DATA · NOT LIVE</span>
      </div>

      {workspace === "reports" ? (
        <>
          <div className="stats-grid">
            <StatCard label="Alert samples" value={String(alerts.length)} note="Illustrative records" icon="bell" tone="amber" />
            <StatCard label="Incident samples" value={String(incidents.length)} note="Illustrative records" icon="alert" tone="purple" />
            <StatCard label="Records shown" value={String(filteredRecords.length)} note="Based on current search and filter" icon="chart" tone="blue" />
          </div>
          <Card className="workspace-card">
            <SectionHeader
              title="Alert and incident log"
              detail="Sample values only. These records are not connected to a live venue feed."
              action={
                <button className="solid-button" type="button" onClick={exportReport}>
                  <Icon name="arrow" size={15} /> Export CSV
                </button>
              }
            />
            <label className="workspace-filter">
              Show
              <select value={recordType} onChange={(event) => setRecordType(event.target.value as RecordType)}>
                <option value="all">All record types</option>
                <option value="alert">Alerts</option>
                <option value="incident">Incidents</option>
              </select>
            </label>
            {filteredRecords.length ? (
              <div className="workspace-record-list">
                {filteredRecords.map((record) => (
                  <article className="workspace-record" key={`${record.type}-${record.id}`}>
                    <div className={`alert-indicator indicator-${record.severity}`} />
                    <div className="workspace-record-main">
                      <div className="workspace-record-heading">
                        <strong>{record.title}</strong>
                        <span className="workspace-record-type">{record.type}</span>
                      </div>
                      <p>{record.location} · {record.category} · {record.time}</p>
                    </div>
                    <SeverityBadge severity={record.severity} />
                    <StatusPill>{record.status}</StatusPill>
                  </article>
                ))}
              </div>
            ) : (
              <div className="empty-state">
                <Icon name="chart" />
                <strong>No matching records</strong>
                <span>Try another record type or search term.</span>
              </div>
            )}
          </Card>
          <p className="workspace-footnote">Exported data contains only the illustrative records displayed here; no backend request is made.</p>
        </>
      ) : (
        <>
          <Card className="workspace-card">
            <SectionHeader
              title="Invite authorised staff"
              detail="The invitation is limited to this committee’s trusted venue and expires after 24 hours."
            />
            <form className="staffing-note-form" onSubmit={createInvitation}>
              <label htmlFor="staff-invite-email">Staff email</label>
              <input
                id="staff-invite-email"
                type="email"
                autoComplete="email"
                value={inviteEmail}
                onChange={(event) => setInviteEmail(event.target.value)}
                required
              />
              <label htmlFor="staff-invite-role">Account type</label>
              <select
                id="staff-invite-role"
                value={inviteRole}
                onChange={(event) =>
                  setInviteRole(
                    event.target.value === "committee"
                      ? "committee"
                      : "volunteer",
                  )
                }
              >
                <option value="volunteer">Volunteer</option>
                <option value="committee">Venue committee</option>
              </select>
              {inviteError && (
                <p className="sync-error" role="alert">{inviteError}</p>
              )}
              <button
                className="solid-button"
                type="submit"
                disabled={creatingInvite || !inviteEmail.trim()}
              >
                {creatingInvite ? "Creating invitation…" : "Create invitation"}
              </button>
            </form>
            {inviteLink && (
              <div className="staffing-notes" aria-live="polite">
                <label htmlFor="staff-invite-link">Share this one-time link securely</label>
                <input
                  id="staff-invite-link"
                  type="text"
                  value={inviteLink}
                  readOnly
                  onFocus={(event) => event.currentTarget.select()}
                />
                <p className="workspace-footnote">
                  Anyone with this link can create the invited account before it expires. Do not post it publicly.
                </p>
              </div>
            )}
          </Card>
          <div className="stats-grid">
            <StatCard label="Security on duty" value={String(demoPersonnel.security)} note="Aggregate illustrative count" icon="users" tone="purple" />
            <StatCard label="Volunteers on duty" value={String(demoPersonnel.volunteers)} note="Aggregate illustrative count" icon="clipboard" tone="green" />
            <StatCard label="Total personnel" value={String(demoPersonnel.total)} note="Aggregate illustrative count" icon="chart" tone="blue" />
          </div>
          <div className="workspace-grid">
            <Card className="workspace-card">
              <SectionHeader title="Staffing overview" detail="Aggregate prototype figures only." />
              <div className="staffing-breakdown">
                <div><span>Security</span><strong>{demoPersonnel.security}</strong><span className="staffing-meter"><i style={{ width: securityShare }} /></span></div>
                <div><span>Volunteers</span><strong>{demoPersonnel.volunteers}</strong><span className="staffing-meter"><i style={{ width: volunteerShare }} /></span></div>
              </div>
              <p className="workspace-footnote">No individual roster, assignments, or real-time availability is connected in this prototype.</p>
            </Card>
            <Card className="workspace-card">
              <SectionHeader title="Local coordination notes" detail="Visible only in this workspace view; not sent to a team." />
              <form className="staffing-note-form" onSubmit={saveStaffingNote}>
                <label htmlFor="staffing-note">Add a note</label>
                <textarea
                  id="staffing-note"
                  value={staffingNote}
                  onChange={(event) => setStaffingNote(event.target.value)}
                  placeholder="Enter a coordination note..."
                  rows={3}
                />
                <button className="solid-button" type="submit" disabled={!staffingNote.trim()}>
                  <Icon name="plus" size={15} /> Add note
                </button>
              </form>
              <div className="staffing-notes" aria-live="polite">
                {visibleNotes.map((note, index) => <p key={`${index}-${note}`}>{note}</p>)}
                {!visibleNotes.length && <p className="empty-copy">{savedNotes.length ? "No notes match your search." : "No local notes added."}</p>}
              </div>
            </Card>
          </div>
        </>
      )}
    </DashboardLayout>
  );
}
