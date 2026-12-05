import BrandMark from "./BrandMark";
import type { AppRole } from "../lib/auth";

interface SiteHeaderProps {
  role: AppRole | null;
  activePath?: string;
  onSignIn: () => void;
  onSignOut: () => void;
  signingOut: boolean;
}

export default function SiteHeader({
  role,
  activePath = "/",
  onSignIn,
  onSignOut,
  signingOut,
}: SiteHeaderProps) {
  const isSafetyGuide = activePath === "/safety-guide";
  const isReportIssue = activePath === "/report-issue";
  return (
    <header className="site-header glass-surface">
      <BrandMark href="/" />
      <nav className="header-nav" aria-label="Main navigation">
        <a href="/#simulation">Simulation</a>
        <a href="/#help-centre">Help Centre</a>
        <a
          href="/report-issue"
          className={isReportIssue ? "nav-link-active" : undefined}
          aria-current={isReportIssue ? "page" : undefined}
        >
          Report an issue
        </a>
        <a href="/#crowd-status">Crowd status</a>
        <a href="/#approach">Our approach</a>
        <a
          href="/safety-guide"
          className={isSafetyGuide ? "nav-link-active" : undefined}
          aria-current={isSafetyGuide ? "page" : undefined}
        >
          Safety guide
        </a>
        {role ? (
          <>
            <span className="account-role">
              {role === "committee" ? "Venue committee" : "Volunteer"}
            </span>
            <a className="dashboard-link cs-btn-primary" href={`/dashboard/${role}`}>
              Open dashboard
            </a>
            <button
              className="nav-button cs-btn-glass"
              type="button"
              onClick={onSignOut}
              disabled={signingOut}
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </>
        ) : (
          <button className="nav-button cs-btn-glass" type="button" onClick={onSignIn}>
            Sign in
          </button>
        )}
      </nav>
    </header>
  );
}
