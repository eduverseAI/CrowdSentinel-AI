import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type { AppRole } from "../../lib/auth";
import { communicationApi } from "../../lib/volunteerSync";
import type { DashboardAlert, Personnel } from "../../types/dashboard";
import BrandMark from "../BrandMark";
import { Icon, type IconName } from "./DashboardPrimitives";
import UrgentVolunteerAlertsPanel from "./UrgentVolunteerAlertsPanel";
import {
  isVolunteerOverviewPage,
  VolunteerUrgentAlertProvider,
  VolunteerUrgentSubpageBar,
} from "./VolunteerUrgentAlertBar";

const COMMITTEE_SECTION_HASHES = new Set([
  "#video-analysis",
  "#venue-map",
  "#crowd-status",
  "#feedback",
  "#environmental",
  "#alerts",
  "#incidents",
  "#analytics",
]);

export function isCommitteeOverviewPage(activeHref: string, hash = ""): boolean {
  const normalizedHref = activeHref.replace(/\/+$/, "") || "/";
  return (
    normalizedHref === "/dashboard/committee" &&
    !COMMITTEE_SECTION_HASHES.has(hash)
  );
}

export interface DashboardNavItem {
  label: string;
  href: string;
  icon: IconName;
}

interface DashboardLayoutProps {
  role: AppRole;
  person: Personnel;
  title: string;
  activeHref: string;
  nav: DashboardNavItem[];
  alerts: DashboardAlert[];
  onSignOut: () => void;
  signingOut: boolean;
  onSearch: (query: string) => void;
  unreadMessages?: number;
  children: ReactNode;
}

export const committeeNav: DashboardNavItem[] = [
  { label: "Overview", href: "/dashboard/committee", icon: "grid" },
  { label: "Video Analysis", href: "/dashboard/committee/video-analysis", icon: "video" },
  { label: "Live Map", href: "/dashboard/committee/map", icon: "map" },
  { label: "Crowd Status", href: "/dashboard/committee/crowd-status", icon: "shield" },
  { label: "Feedback", href: "/dashboard/committee/feedback", icon: "file" },
  { label: "Environmental", href: "/dashboard/committee/environmental", icon: "cloud" },
  { label: "Alerts", href: "/dashboard/committee/alerts", icon: "bell" },
  { label: "Incidents", href: "/dashboard/committee/incidents", icon: "alert" },
  { label: "Security Team", href: "/dashboard/committee/team", icon: "users" },
  { label: "Reports", href: "/dashboard/committee/reports", icon: "chart" },
  { label: "Communication Centre", href: "/dashboard/committee/communications", icon: "bell" },
  { label: "Analytics", href: "/dashboard/committee/analytics", icon: "chart" },
];

export const volunteerNav: DashboardNavItem[] = [
  { label: "My Duty", href: "/dashboard/volunteer", icon: "grid" },
  { label: "Area Monitoring", href: "/dashboard/volunteer/monitoring", icon: "chart" },
  { label: "Environmental", href: "/dashboard/volunteer/environmental", icon: "cloud" },
  { label: "Instructions & Shift", href: "/dashboard/volunteer/shift", icon: "clock" },
  { label: "Report Incident", href: "/dashboard/volunteer/report", icon: "alert" },
  { label: "Communication Centre", href: "/dashboard/volunteer/communications", icon: "bell" },
];

export default function DashboardLayout({
  role,
  person,
  title,
  activeHref,
  nav,
  alerts,
  onSignOut,
  signingOut,
  onSearch,
  unreadMessages,
  children,
}: DashboardLayoutProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [unreadCommunication, setUnreadCommunication] = useState(unreadMessages ?? 0);
  const [communicationError, setCommunicationError] = useState("");
  const [currentHash, setCurrentHash] = useState(window.location.hash);
  const [urgentToast, setUrgentToast] = useState("");
  const urgentToastTimerRef = useRef<number | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const unread = alerts.filter((alert) => alert.status === "New").length;
  const initials = person.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase();
  const hashHref = currentHash ? `${activeHref}${currentHash}` : "";
  const hashTargetsNavItem = nav.some((item) => item.href === hashHref);
  const showVolunteerSubpageUrgentBar =
    role === "volunteer" && !isVolunteerOverviewPage(activeHref, currentHash);
  const isCommitteeOverview = isCommitteeOverviewPage(activeHref, currentHash);

  const showUrgentToast = useCallback((message: string) => {
    setUrgentToast(message);
    if (urgentToastTimerRef.current !== null) {
      window.clearTimeout(urgentToastTimerRef.current);
    }
    urgentToastTimerRef.current = window.setTimeout(() => setUrgentToast(""), 3200);
  }, []);

  useEffect(() => {
    let active = true;
    async function refreshCommunicationCount() {
      try {
        const result = await communicationApi.notifications();
        if (!active) return;
        setUnreadCommunication(result.unread_messages);
        setCommunicationError("");
      } catch (error) {
        if (!active) return;
        setCommunicationError(
          error instanceof Error ? error.message : "Communication synchronization is unavailable.",
        );
      }
    }
    void refreshCommunicationCount();
    const interval = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshCommunicationCount();
    }, 12_000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [role]);

  useEffect(() => {
    if (unreadMessages !== undefined) setUnreadCommunication(unreadMessages);
  }, [unreadMessages]);

  useEffect(() => {
    function updateHash() {
      setCurrentHash(window.location.hash);
    }
    function closePopovers(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setDrawerOpen(false);
        setNotificationsOpen(false);
        setProfileOpen(false);
      }
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("hashchange", updateHash);
    window.addEventListener("keydown", closePopovers);
    return () => {
      window.removeEventListener("hashchange", updateHash);
      window.removeEventListener("keydown", closePopovers);
      if (urgentToastTimerRef.current !== null) {
        window.clearTimeout(urgentToastTimerRef.current);
      }
    };
  }, []);

  const shell = (
    <div className="dashboard-shell">
      {drawerOpen && <button className="sidebar-overlay" aria-label="Close navigation" onClick={() => setDrawerOpen(false)} />}
      <aside className={`dashboard-sidebar ${drawerOpen ? "drawer-open" : ""}`}>
        <div className="sidebar-brand">
          <BrandMark href="/" />
          <span className="sidebar-brand-sub">EVENT SAFETY</span>
        </div>
        <div className="sidebar-workspace">
          <span className="workspace-avatar">{role === "committee" ? "VC" : initials}</span>
          <span><strong>{role === "committee" ? "Venue operations" : "Volunteer hub"}</strong><small>{role === "committee" ? "Committee workspace" : "My workspace"}</small></span>
          <Icon name="chevron" size={15} />
        </div>
        <nav className="dashboard-nav" aria-label={`${role} dashboard navigation`}>
          <span className="nav-caption">WORKSPACE</span>
          {nav.map((item) => {
            const isActive = hashTargetsNavItem
              ? item.href === hashHref
              : activeHref === item.href;
            return (
              <a
                key={item.href}
                href={item.href}
                aria-label={item.label}
                title={item.label}
                className={isActive ? "active" : ""}
                aria-current={isActive ? "page" : undefined}
                onClick={() => setDrawerOpen(false)}
              >
                <Icon name={item.icon} size={18} /><span>{item.label}</span>
                {item.label === "Alerts" && unread > 0 && <small className="nav-count">{unread}</small>}
                {item.label === "Communication Centre" && unreadCommunication > 0 && <small className="nav-count">{unreadCommunication}</small>}
              </a>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-demo-note"><span className="demo-dot" /> Demo environment</div>
          <button type="button" className="sidebar-signout" onClick={onSignOut} disabled={signingOut}>
            <Icon name="logout" /><span>{signingOut ? "Signing out…" : "Sign out"}</span>
          </button>
          <span className="sidebar-version">CrowdSentinel · Prototype</span>
        </div>
      </aside>
      <div className="dashboard-main">
        <header className="dashboard-topbar">
          <button className="icon-button mobile-menu" type="button" aria-label="Open navigation menu" onClick={() => setDrawerOpen(true)}><Icon name="menu" /></button>
          <div className="topbar-title">
            <div className="topbar-title-meta">
              <span>EVENT OPERATIONS</span>
              {activeHref !== `/dashboard/${role}` && (
                <a className="topbar-back-link" href={`/dashboard/${role}`}>
                  ← Back to overview
                </a>
              )}
            </div>
            <h1>{title}</h1>
          </div>
          <label className="dashboard-search">
            <Icon name="search" size={17} />
            <input ref={searchRef} aria-label="Search this dashboard" type="search" placeholder="Search dashboard..." onChange={(event) => onSearch(event.target.value)} />
            <kbd>⌘ K</kbd>
          </label>
          <div className="topbar-actions">
            <div className="topbar-popover-wrap">
              <button className="icon-button notification-button" type="button" aria-label={`Notifications, ${unread} unread`} aria-expanded={notificationsOpen} onClick={() => { setNotificationsOpen(!notificationsOpen); setProfileOpen(false); }}>
                <Icon name="bell" /><span className="notification-dot">{unread}</span>
              </button>
              {notificationsOpen && <div className="topbar-popover notifications-popover">
                <div className="popover-heading"><strong>Recent alerts</strong><span>DEMO</span></div>
                {alerts.slice(0, 3).map((alert) => <div className="mini-alert" key={alert.id}><span className={`mini-alert-dot severity-bg-${alert.severity}`} /><div><strong>{alert.title}</strong><small>{alert.location} · {alert.time}</small></div></div>)}
                {!alerts.length && <p className="popover-empty">No recent alerts.</p>}
              </div>}
            </div>
            <div className="topbar-popover-wrap profile-wrap">
              <button className="profile-button" type="button" aria-expanded={profileOpen} onClick={() => { setProfileOpen(!profileOpen); setNotificationsOpen(false); }}>
                <span className="profile-avatar">{initials}</span><span className="profile-info"><strong>{person.name}</strong><small>{role === "committee" ? "Venue committee" : "Volunteer"}</small></span><Icon name="chevron" size={15} />
              </button>
              {profileOpen && <div className="topbar-popover profile-popover"><strong>{person.name}</strong><small>{person.email}</small><span className="profile-role">{role === "committee" ? "Venue committee" : "Volunteer"} · Demo data</span><button type="button" onClick={onSignOut} disabled={signingOut}><Icon name="logout" size={16} />{signingOut ? "Signing out…" : "Sign out"}</button></div>}
            </div>
          </div>
        </header>
        <div className="dashboard-content">
          <div className="demo-banner"><span className="demo-dot" /> DEMO DATA <span>Illustrative values only — not live venue information.</span></div>
          {communicationError && <p className="sync-error" role="status">Communication service unavailable: {communicationError}</p>}
          {role === "committee" && (
            <UrgentVolunteerAlertsPanel
              compact={!isCommitteeOverview}
              onToast={showUrgentToast}
            />
          )}
          {showVolunteerSubpageUrgentBar && <VolunteerUrgentSubpageBar />}
          {children}
        </div>
      </div>
      {urgentToast && (
        <div className="dashboard-toast" role="status">
          {urgentToast}
        </div>
      )}
    </div>
  );

  if (role === "volunteer") {
    return (
      <VolunteerUrgentAlertProvider>{shell}</VolunteerUrgentAlertProvider>
    );
  }
  return shell;
}
