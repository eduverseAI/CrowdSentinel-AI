import { lazy, Suspense, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import AuthDialog from "./components/AuthDialog";
import CrowdSimulation from "./components/CrowdSimulation";
import FeatureCard from "./components/FeatureCard";
import InvitationAcceptance from "./components/InvitationAcceptance";
import PublicCrowdStatus from "./components/PublicCrowdStatus";
import PublicFeedback from "./components/PublicFeedback";
import HelpCentre from "./components/HelpCentre";
import SiteHeader from "./components/SiteHeader";
import PublicSafetyGuide from "./components/PublicSafetyGuide";
import PublicEnvironmentalSafety from "./components/PublicEnvironmentalSafety";
import DashboardLayout, {
  committeeNav,
  volunteerNav,
} from "./components/dashboard/DashboardLayout";
import { features } from "./data/features";
import { demoAlerts, demoIncidents, demoVenue } from "./data/demoDashboard";
import {
  canAccessDashboard,
  getDashboardRole,
  getUserRole,
  type AppRole,
} from "./lib/auth";
import { getSupabaseClient } from "./lib/supabase";
import "./components/dashboard/dashboard.css";

const CommitteeDashboard = lazy(
  () => import("./components/dashboard/CommitteeDashboard"),
);
const VolunteerDashboard = lazy(
  () => import("./components/dashboard/VolunteerDashboard"),
);
const CommitteeWorkspace = lazy(
  () => import("./components/dashboard/CommitteeWorkspace"),
);
const CommunicationCentre = lazy(
  () => import("./components/dashboard/CommunicationCentre"),
);

const committeeSectionRoutes = {
  "video-analysis": "video-analysis",
  map: "venue-map",
  "crowd-status": "crowd-status",
  feedback: "feedback",
  environmental: "environmental",
  alerts: "alerts",
  incidents: "incidents",
  analytics: "analytics",
} as const;

const volunteerSectionRoutes = {
  monitoring: "monitoring",
  environmental: "environmental",
  shift: "shift",
  report: "report",
} as const;

function SignalGraphic() {
  return (
    <div className="signal-graphic" aria-label="Illustrative crowd movement graphic">
      <div className="graphic-topline">
        <span><i /> LIVE-STYLE DEMO</span>
        <span>VENUE OVERVIEW</span>
      </div>
      <div className="graphic-grid">
        <div className="graphic-stat">
          <span className="stat-label">CROWD DENSITY</span>
          <strong>In focus</strong>
          <span className="stat-note">Illustrative indicator</span>
        </div>
        <div className="graphic-stat">
          <span className="stat-label">MOVEMENT</span>
          <strong>Patterns</strong>
          <span className="stat-note">Aggregate view</span>
        </div>
      </div>
      <div className="graphic-map">
        <div className="map-line map-line-one" />
        <div className="map-line map-line-two" />
        <div className="map-line map-line-three" />
        <div className="map-path path-one" />
        <div className="map-path path-two" />
        <div className="map-path path-three" />
        <span className="map-node node-one" />
        <span className="map-node node-two" />
        <span className="map-node node-three" />
        <span className="map-node node-four" />
        <span className="map-label label-one">GATE A</span>
        <span className="map-label label-two">CENTRAL ZONE</span>
        <span className="map-label label-three">PATHWAY</span>
      </div>
      <div className="graphic-footer">
        <span><i className="legend-dot green" /> Illustrative pathways</span>
        <span><i className="legend-dot amber" /> Sample data only</span>
      </div>
    </div>
  );
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [authDialogOpen, setAuthDialogOpen] = useState(false);
  const [authError, setAuthError] = useState("");
  const [signingOut, setSigningOut] = useState(false);
  const [authReady, setAuthReady] = useState(false);
  const role: AppRole | null = session ? getUserRole(session.user) : null;

  useEffect(() => {
    let active = true;
    let unsubscribe = () => {};

    try {
      const supabase = getSupabaseClient();
      const {
        data: { subscription },
      } = supabase.auth.onAuthStateChange((_event, nextSession) => {
        if (!active) return;
        if (nextSession && !getUserRole(nextSession.user)) {
          if (
            window.location.pathname.replace(/\/+$/, "") ===
            "/accept-invitation/complete"
          ) {
            setSession(nextSession);
            return;
          }
          setSession(null);
          setAuthError(
            "This account has no trusted CrowdSentinel role and venue assignment. Contact an administrator.",
          );
          window.setTimeout(() => {
            if (active) {
              void supabase.auth.signOut({ scope: "local" }).then(({ error }) => {
                if (active && error) {
                  setAuthError(
                    `The unassigned session could not be cleared: ${error.message}`,
                  );
                }
              });
            }
          }, 0);
          return;
        }
        setSession(nextSession);
      });
      unsubscribe = () => subscription.unsubscribe();

      supabase.auth
        .getSession()
        .then(async ({ data, error }) => {
          if (!active) return;
          if (error) {
            setAuthError(error.message);
            setAuthReady(true);
            return;
          }

          if (data.session && !getUserRole(data.session.user)) {
            if (
              window.location.pathname.replace(/\/+$/, "") ===
              "/accept-invitation/complete"
            ) {
              setSession(data.session);
              setAuthReady(true);
              return;
            }
            const { error: signOutError } = await supabase.auth.signOut({
              scope: "local",
            });
            if (!active) return;
            setSession(null);
            setAuthError(
              signOutError
                ? `This account has no assigned CrowdSentinel role, and its local session could not be cleared: ${signOutError.message}`
                : "This account has no trusted CrowdSentinel role and venue assignment. Contact an administrator.",
            );
            setAuthReady(true);
            return;
          }

          setSession(data.session);
          setAuthReady(true);
        })
        .catch((error: unknown) => {
          if (active) {
            setAuthError(
              error instanceof Error
                ? error.message
                : "The saved session could not be restored.",
            );
            setAuthReady(true);
          }
        });
    } catch (error) {
      setAuthError(
        error instanceof Error
          ? `Authentication is unavailable: ${error.message}`
          : "Authentication is unavailable because its configuration could not be loaded.",
      );
      setAuthReady(true);
    }

    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (role) {
      setAuthDialogOpen(false);
      setAuthError("");
    }
  }, [role]);

  async function handleSignOut() {
    setSigningOut(true);
    setAuthError("");

    try {
      const supabase = getSupabaseClient();
      const { error } = await supabase.auth.signOut();
      if (error) setAuthError(error.message);
    } catch (error) {
      setAuthError(
        error instanceof Error ? error.message : "Sign out could not be completed.",
      );
    } finally {
      setSigningOut(false);
    }
  }

  function handleAuthenticated(authenticatedRole: AppRole) {
    window.location.assign(`/dashboard/${authenticatedRole}`);
  }

  const pathname = window.location.pathname.replace(/\/+$/, "") || "/";
  if (
    pathname === "/accept-invitation" ||
    pathname === "/accept-invitation/complete"
  ) {
    const token = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
    return (
      <InvitationAcceptance
        token={token}
        completion={pathname === "/accept-invitation/complete"}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  const dashboardRole = getDashboardRole(pathname);

  if (dashboardRole) {
    if (!authReady) {
      return <main className="dashboard-gate"><p>Checking your CrowdSentinel session…</p></main>;
    }

    if (!role) {
      return (
        <main className="dashboard-gate">
          <div className="dashboard-gate-card">
            <span className="section-kicker">AUTHENTICATION REQUIRED</span>
            <h1>Sign in to continue</h1>
            <p>Dashboards are available to signed-in CrowdSentinel accounts. All dashboard content is demo data.</p>
            <button type="button" className="button-primary" onClick={() => setAuthDialogOpen(true)}>Sign in</button>
            <a href="/">Return to CrowdSentinel home</a>
          </div>
          {authError && <p className="global-auth-error" role="alert">{authError}</p>}
          {authDialogOpen && <AuthDialog onClose={() => setAuthDialogOpen(false)} onAuthenticated={handleAuthenticated} />}
        </main>
      );
    }

    if (!canAccessDashboard(pathname, role)) {
      const correctPath = `/dashboard/${role}`;
      return (
        <main className="dashboard-gate">
          <div className="dashboard-gate-card">
            <span className="section-kicker">ROLE MISMATCH</span>
            <h1>This view is for {dashboardRole === "committee" ? "venue committee" : "volunteers"}.</h1>
            <p>Continue to your assigned dashboard. This frontend check is for navigation only and is not an authorization boundary.</p>
            <a className="button-primary" href={correctPath}>Open my dashboard</a>
            <button type="button" className="gate-signout" onClick={handleSignOut} disabled={signingOut}>{signingOut ? "Signing out…" : "Sign out"}</button>
          </div>
        </main>
      );
    }

    const person = {
      name: String(session?.user.user_metadata?.full_name || session?.user.email?.split("@")[0] || "CrowdSentinel user"),
      role,
      email: session?.user.email ?? "Signed-in account",
    };
    const subPath = pathname.replace(`/dashboard/${role}`, "");

    if (subPath && subPath !== "/") {
      const nav = role === "committee" ? committeeNav : volunteerNav;
      const title = nav.find((item) => item.href === pathname)?.label ?? "Page not found";
      const workspace = role === "committee"
        ? subPath === "/team" ? "team" : subPath === "/reports" ? "reports" : null
        : null;
      if (subPath === "/communications") {
        return (
          <Suspense fallback={<main className="dashboard-gate"><p>Loading communication centre…</p></main>}>
            <CommunicationCentre
              role={role}
              person={person}
              onSignOut={handleSignOut}
              signingOut={signingOut}
            />
          </Suspense>
        );
      }
      const sectionRoute = Object.entries(committeeSectionRoutes)
        .find(([route]) => route === subPath.slice(1));
      const section = role === "committee" ? sectionRoute?.[1] : undefined;
      const volunteerSectionRoute = Object.entries(volunteerSectionRoutes)
        .find(([route]) => route === subPath.slice(1));
      const volunteerSection = role === "volunteer" ? volunteerSectionRoute?.[1] : undefined;

      if (workspace) {
        return (
          <Suspense fallback={<main className="dashboard-gate"><p>Loading workspace…</p></main>}>
            <CommitteeWorkspace
              workspace={workspace}
              person={person}
              title={title}
              activeHref={pathname}
              alerts={demoAlerts}
              incidents={demoIncidents}
              onSignOut={handleSignOut}
              signingOut={signingOut}
            />
          </Suspense>
        );
      }

      if (section) {
        return (
          <Suspense fallback={<main className="dashboard-gate"><p>Loading dashboard…</p></main>}>
            <CommitteeDashboard
              person={person}
              onSignOut={handleSignOut}
              signingOut={signingOut}
              section={section}
            />
          </Suspense>
        );
      }

      if (volunteerSection) {
        return (
          <Suspense fallback={<main className="dashboard-gate"><p>Loading dashboard…</p></main>}>
            <VolunteerDashboard
              person={person}
              onSignOut={handleSignOut}
              signingOut={signingOut}
              section={volunteerSection}
            />
          </Suspense>
        );
      }

      return (
        <DashboardLayout
          role={role}
          person={person}
          title={title}
          activeHref={pathname}
          nav={nav}
          alerts={demoAlerts}
          onSignOut={handleSignOut}
          signingOut={signingOut}
          onSearch={() => {}}
        >
          <div className="coming-soon-card">
            <span className="coming-soon-icon"><span aria-hidden="true">✦</span></span>
            <span className="card-kicker">{title === "Settings" ? "NOT AVAILABLE IN THIS PROTOTYPE" : "ROUTE NOT FOUND"}</span>
            <h2>{title === "Settings" ? "Settings are not interactive yet" : "This dashboard page does not exist"}</h2>
            <p>{title === "Settings" ? "Settings navigation is present, but no settings controls are implemented in this prototype." : "Choose a destination from the dashboard navigation or return to the overview."}</p>
            <a className="solid-button" href={`/dashboard/${role}`}>Back to overview</a>
          </div>
        </DashboardLayout>
      );
    }

    return (
      <Suspense fallback={<main className="dashboard-gate"><p>Loading dashboard…</p></main>}>
        {role === "committee"
          ? <CommitteeDashboard person={person} onSignOut={handleSignOut} signingOut={signingOut} />
          : <VolunteerDashboard person={person} onSignOut={handleSignOut} signingOut={signingOut} />}
      </Suspense>
    );
  }

  const isSafetyGuidePage = pathname === "/safety-guide";
  const isReportIssuePage = pathname === "/report-issue";

  return (
    <div className="page-shell">
      <SiteHeader
        role={role}
        activePath={pathname}
        onSignIn={() => setAuthDialogOpen(true)}
        onSignOut={handleSignOut}
        signingOut={signingOut}
      />
      {role && (
        <div className="account-status glass-surface" role="status">
          Signed in with {role === "committee" ? "venue committee" : "volunteer"} access.
        </div>
      )}
      {authError && (
        <p className="global-auth-error" role="alert">
          {authError}
        </p>
      )}
      <main>
        {isSafetyGuidePage ? (
          <PublicSafetyGuide />
        ) : isReportIssuePage ? (
          <PublicFeedback />
        ) : (
          <>
            <section className="hero glass-surface" id="platform">
              <div className="hero-backdrop" aria-hidden="true">
                <img
                  src="/hero-crowd-3d.jpg"
                  alt=""
                  className="hero-backdrop-image"
                />
                <div className="hero-backdrop-scrim" />
              </div>

              <div className="hero-copy">
                <div className="eyebrow"><span /> REGIONAL EXHIBITION 2026–27 · RESEARCH &amp; DEMONSTRATION</div>
                <h1>
                  Safer spaces.
                  <br />
                  <span>Clearer insight.</span>
                </h1>
                <p className="hero-description">
                  A responsible crowd-safety intelligence platform bringing
                  together public assistance, issue reporting, video insights
                  and human judgement.
                </p>
                <div className="hero-actions">
                  <a className="cs-btn-primary" href="#help-centre">
                    Open Help Centre <span aria-hidden="true">↗</span>
                  </a>
                  {!role && (
                    <button
                      className="cs-btn-glass hero-sign-in"
                      type="button"
                      onClick={() => setAuthDialogOpen(true)}
                    >
                      Staff sign in
                    </button>
                  )}
                </div>

                <div className="hero-info-strip">
                  <div className="invitation-info-card glass-surface">
                    <span className="invitation-info-icon" aria-hidden="true">✦</span>
                    <div className="invitation-info-content">
                      <strong>Invitation-only staff access</strong>
                      <p>Committee and volunteer accounts are provisioned by invitation only.</p>
                    </div>
                  </div>
                  <div className="privacy-note glass-surface">
                    <span className="privacy-icon" aria-hidden="true">✳</span>
                    <p>
                      <strong>Privacy by design</strong>
                      <span>No face recognition. No persistent identity tracking.</span>
                    </p>
                  </div>
                </div>
              </div>

              <div className="hero-visual">
                <SignalGraphic />
                <div className="visual-caption">
                  <span>01 — Spatial awareness</span>
                  <span>Indicative 3D telemetry view</span>
                </div>
              </div>
            </section>

            {/* Interactive Educational Simulation */}
            <CrowdSimulation venueId={demoVenue.id} />

            {/* Primary Public Actions */}
            <HelpCentre />

            {/* Secondary Public Information */}
            <div id="crowd-status">
              <PublicCrowdStatus venueId={demoVenue.id} />
            </div>

            <PublicEnvironmentalSafety />

            <section className="approach-section" id="approach">
              <div className="section-heading">
                <div>
                  <span className="section-kicker">A MORE CONSIDERED VIEW</span>
                  <h2>Insight that keeps people at the centre.</h2>
                </div>
                <p>
                  CrowdSentinel is a research prototype for exploring how
                  responsible technology can support safer, more informed
                  decisions.
                </p>
              </div>
              <div className="feature-grid">
                {features.map((feature) => (
                  <FeatureCard key={feature.number} feature={feature} />
                ))}
              </div>
              <p className="disclaimer glass-surface">
                Demonstration prototype only. Indicators are not emergency
                guidance, predictions or a substitute for trained human judgement.
              </p>
            </section>
          </>
        )}
      </main>
      <footer className="site-footer">
        <div className="footer-brand">
          <span className="footer-mark" aria-hidden="true">✳</span>
          <span>CrowdSentinel</span>
        </div>
        <span>Research with responsibility · Regional Exhibition 2026–27</span>
        <span>© 2026 CrowdSentinel</span>
      </footer>
      {authDialogOpen && (
        <AuthDialog
          onClose={() => setAuthDialogOpen(false)}
          onAuthenticated={handleAuthenticated}
        />
      )}
    </div>
  );
}