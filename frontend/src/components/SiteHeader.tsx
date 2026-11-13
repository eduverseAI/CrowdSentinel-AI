import BrandMark from "./BrandMark";
import type { AppRole } from "../lib/auth";

interface SiteHeaderProps {
  role: AppRole | null;
  onSignIn: () => void;
  onSignUp: () => void;
  onSignOut: () => void;
  signingOut: boolean;
}

export default function SiteHeader({
  role,
  onSignIn,
  onSignUp,
  onSignOut,
  signingOut,
}: SiteHeaderProps) {
  return (
    <header className="site-header">
      <BrandMark />
      <nav className="header-nav" aria-label="Main navigation">
        <a href="#approach">Our approach</a>
        {role ? (
          <>
            <span className="account-role">
              {role === "committee" ? "Venue committee" : "Volunteer"}
            </span>
            <a className="dashboard-link" href={`/dashboard/${role}`}>
              Open dashboard
            </a>
            <button
              className="nav-button"
              type="button"
              onClick={onSignOut}
              disabled={signingOut}
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </>
        ) : (
          <>
            <button className="nav-button" type="button" onClick={onSignIn}>
              Sign in
            </button>
            <button
              className="nav-cta"
              type="button"
              onClick={onSignUp}
            >
              Create account
            </button>
          </>
        )}
      </nav>
    </header>
  );
}
