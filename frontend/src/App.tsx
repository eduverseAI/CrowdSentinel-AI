import { lazy, Suspense, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import AuthDialog from "./components/AuthDialog";
import FeatureCard from "./components/FeatureCard";
import SiteHeader from "./components/SiteHeader";
import DashboardLayout, {
  committeeNav,
  volunteerNav,
} from "./components/dashboard/DashboardLayout";
import { features } from "./data/features";
import { demoAlerts, demoIncidents } from "./data/demoDashboard";
import { getUserRole, type AppRole } from "./lib/auth";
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
  alerts: "alerts",
  incidents: "incidents",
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
  const [authDialogMode, setAuthDialogMode] = useState<
    "sign_in" | "sign_up" | null
  >(null);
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
        if (active) setSession(nextSession);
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
            const { error: signOutError } = await supabase.auth.signOut({
              scope: "local",
            });
            if (!active) return;
            setSession(null);
            setAuthError(
              signOutError
                ? `This account has no assigned CrowdSentinel role, and its local session could not be cleared: ${signOutError.message}`
                : "This account has no assigned CrowdSentinel role. Contact an administrator.",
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
      setAuthDialogMode(null);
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
  const dashboardRole: AppRole | null = pathname === "/dashboard/committee" || pathname.startsWith("/dashboard/committee/")
    ? "committee"
    : pathname === "/dashboard/volunteer" || pathname.startsWith("/dashboard/volunteer/")
      ? "volunteer"
      : null;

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
            <button type="button" className="button-primary" onClick={() => setAuthDialogMode("sign_in")}>Sign in</button>
            <a href="/">Return to CrowdSentinel home</a>
          </div>
          {authError && <p className="global-auth-error" role="alert">{authError}</p>}
          {authDialogMode && <AuthDialog key={authDialogMode} initialMode={authDialogMode} onClose={() => setAuthDialogMode(null)} onAuthenticated={handleAuthenticated} />}
        </main>
      );
    }

    if (role !== dashboardRole) {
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

  return (
    <div className="page-shell">
      <SiteHeader
        role={role}
        onSignIn={() => setAuthDialogMode("sign_in")}
        onSignUp={() => setAuthDialogMode("sign_up")}
        onSignOut={handleSignOut}
        signingOut={signingOut}
      />
      {role && (
        <div className="account-status" role="status">
          Signed in with {role === "committee" ? "venue committee" : "volunteer"} access.
        </div>
      )}
      {authError && (
        <p className="global-auth-error" role="alert">
          {authError}
        </p>
      )}
      <main>
        <section className="hero" id="platform">
          <div className="hero-copy">
            <div className="eyebrow"><span /> RESEARCH &amp; DEMONSTRATION</div>
            <h1>
              Safer spaces.
              <br />
              <span>Clearer insight.</span>
            </h1>
            <p className="hero-description">
              A thoughtful approach to crowd-safety intelligence. Bring
              together video insights, venue context and human judgement.
            </p>
            <div className="hero-actions">
              <button
                className="button-primary"
                type="button"
                onClick={() => setAuthDialogMode("sign_up")}
              >
                Get started <span aria-hidden="true">↗</span>
              </button>
              <button
                className="hero-sign-in"
                type="button"
                onClick={() => setAuthDialogMode("sign_in")}
              >
                Sign in
              </button>
              <span className="hero-note">Built for research. Guided by people.</span>
            </div>
            <div className="privacy-note">
              <span className="privacy-icon" aria-hidden="true">✳</span>
              <p>
                <strong>Privacy by design</strong>
                <span>No face recognition. No persistent identity tracking.</span>
              </p>
            </div>
          </div>
          <div className="hero-visual">
            <div className="visual-orbit orbit-outer" />
            <div className="visual-orbit orbit-inner" />
            <SignalGraphic />
            <div className="visual-caption">
              <span>01 — A clearer picture</span>
              <span>Indicative interface</span>
            </div>
          </div>
        </section>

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
          <p className="disclaimer">
            Demonstration prototype only. Indicators are not emergency
            guidance, predictions or a substitute for trained human judgement.
          </p>
        </section>
      </main>
      <footer className="site-footer">
        <div className="footer-brand">
          <span className="footer-mark" aria-hidden="true">✳</span>
          <span>CrowdSentinel AI</span>
        </div>
        <span>Research with responsibility.</span>
        <span>© 2026 CrowdSentinel AI</span>
      </footer>
      {authDialogMode && (
        <AuthDialog
          key={authDialogMode}
          initialMode={authDialogMode}
          onClose={() => setAuthDialogMode(null)}
          onAuthenticated={handleAuthenticated}
        />
      )}
    </div>
  );
}