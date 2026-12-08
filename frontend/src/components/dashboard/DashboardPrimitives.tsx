import type { ReactNode } from "react";
import type { Severity } from "../../types/dashboard";

export type IconName =
  | "grid"
  | "map"
  | "bell"
  | "bell-ring"
  | "alert"
  | "users"
  | "chart"
  | "settings"
  | "clipboard"
  | "help"
  | "clock"
  | "menu"
  | "close"
  | "search"
  | "logout"
  | "chevron"
  | "plus"
  | "check"
  | "arrow"
  | "cloud"
  | "video"
  | "shield"
  | "file";

const iconContent: Record<IconName, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
  map: <><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Z" /><path d="M9 3v15m6-12v15" /></>,
  bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
  "bell-ring": <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /><path d="M4.2 4.2a9 9 0 0 0-2 4.8" /><path d="M19.8 4.2a9 9 0 0 1 2 4.8" /></>,
  alert: <><path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" /><path d="M12 9v4m0 4h.01" /></>,
  users: <><path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="10" cy="7" r="4" /><path d="M20 21v-2a4 4 0 0 0-3-3.9m-1-12a4 4 0 0 1 0 7.8" /></>,
  chart: <><path d="M3 3v18h18" /><path d="m7 14 4-4 4 3 6-7" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.7a8 8 0 0 1-1.7 1l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.7-1l-1.7.7-1.4-2.4L7.3 15a8 8 0 0 1 0-2l-1.4-1.1 1.4-2.4 1.7.7a8 8 0 0 1 1.7-1l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.7 1l1.7-.7 1.4 2.4-1.4 1.1a8 8 0 0 1-.1 2Z" /></>,
  clipboard: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4.5h6v3H9zM9 12h6m-6 4h6" /></>,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.6 9a2.5 2.5 0 1 1 4.2 1.8c-1.2 1.1-1.8 1.4-1.8 3m0 3h.01" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  menu: <><path d="M4 6h16M4 12h16M4 18h16" /></>,
  close: <><path d="m6 6 12 12M18 6 6 18" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  logout: <><path d="M10 17l5-5-5-5m5 5H3" /><path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" /></>,
  chevron: <path d="m7 10 5 5 5-5" />,
  plus: <><path d="M12 5v14M5 12h14" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>,
  cloud: <><path d="M18 10h-1.26a8 8 0 1 0-11.48 10" /><path d="M4 13.5h16" /><path d="M12 18v-6" /></>,
  video: <><rect x="2" y="6" width="14" height="12" rx="2" /><path d="m22 8-6 4 6 4V8Z" /></>,
  shield: <><path d="M12 2 4 5v6c0 5.25 3.4 10.15 8 11 4.6-.85 8-5.75 8-11V5l-8-3Z" /><path d="m9 12 2 2 4-4" /></>,
  file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" /><path d="M14 2v6h6M8 13h8M8 17h5" /></>,
};

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {iconContent[name]}
    </svg>
  );
}

export function Card({
  children,
  className = "",
  id,
}: {
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return <section className={`dash-card ${className}`} id={id}>{children}</section>;
}

export function SectionHeader({
  title,
  detail,
  action,
}: {
  title: string;
  detail?: string;
  action?: ReactNode;
}) {
  return (
    <div className="dash-section-header">
      <div>
        <h2>{title}</h2>
        {detail && <p>{detail}</p>}
      </div>
      {action}
    </div>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`severity-badge severity-${severity}`}>{severity}</span>;
}

export function StatusPill({ children }: { children: ReactNode }) {
  const status = String(children).toLowerCase().replaceAll(" ", "-");
  return <span className={`status-pill status-${status}`}>{children}</span>;
}

export function StatCard({
  label,
  value,
  note,
  icon,
  tone = "purple",
}: {
  label: string;
  value: string;
  note: string;
  icon: IconName;
  tone?: "purple" | "blue" | "amber" | "green";
}) {
  return (
    <Card className="stat-card">
      <div className="stat-card-copy">
        <span className="stat-card-label">{label}</span>
        <strong>{value}</strong>
        <span className="stat-card-note">{note}</span>
      </div>
      <span className={`stat-icon tone-${tone}`}><Icon name={icon} size={20} /></span>
    </Card>
  );
}

export function WorkspaceNavCard({
  title,
  description,
  href,
  icon,
  badge,
  tone = "blue",
}: {
  title: string;
  description: string;
  href: string;
  icon: IconName;
  badge?: string;
  tone?: "purple" | "blue" | "amber" | "green";
}) {
  return (
    <a className="workspace-nav-card glass-surface glass-surface-interactive" href={href}>
      <div className="workspace-nav-card-top">
        <span className={`stat-icon tone-${tone}`}>
          <Icon name={icon} size={20} />
        </span>
        {badge && <span className="workspace-nav-badge">{badge}</span>}
      </div>
      <div className="workspace-nav-card-body">
        <h3>{title}</h3>
        <p>{description}</p>
      </div>
      <span className="workspace-nav-card-cta">
        Open workspace <Icon name="arrow" size={15} />
      </span>
    </a>
  );
}
