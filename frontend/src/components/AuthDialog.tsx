import { useEffect, useState, type FormEvent } from "react";
import { getUserRole, type AppRole } from "../lib/auth";
import { registerDemoCommittee } from "../lib/demoSignup";
import { getSupabaseClient } from "../lib/supabase";

interface AuthDialogProps {
  initialMode: "sign_in" | "sign_up";
  onClose: () => void;
  onAuthenticated: (role: AppRole) => void;
}

const demoCommitteeSignupEnabled =
  import.meta.env.VITE_ENABLE_DEMO_COMMITTEE_SIGNUP === "true";

export default function AuthDialog({
  initialMode,
  onClose,
  onAuthenticated,
}: AuthDialogProps) {
  const [mode, setMode] = useState(initialMode);
  const [role, setRole] = useState<AppRole>("volunteer");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  function changeMode(nextMode: "sign_in" | "sign_up") {
    setMode(nextMode);
    setErrorMessage("");
    setNotice("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setNotice("");
    setSubmitting(true);

    try {
      if (mode === "sign_up" && role === "committee") {
        if (!demoCommitteeSignupEnabled) {
          setErrorMessage(
            "Venue committee accounts are assigned by an administrator. Sign in with an assigned committee account.",
          );
          return;
        }

        const result = await registerDemoCommittee(
          fullName.trim(),
          email.trim(),
          password,
        );
        setNotice(result.message);
        setMode("sign_in");
        return;
      }

      const supabase = getSupabaseClient();

      if (mode === "sign_up") {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: {
              full_name: fullName.trim(),
              role: "volunteer",
            },
          },
        });

        if (error) {
          setErrorMessage(error.message);
          return;
        }

        if (
          data.session &&
          data.user &&
          getUserRole(data.user) === "volunteer"
        ) {
          onAuthenticated("volunteer");
          return;
        }

        setNotice("Account created. Check your email to confirm your address, then sign in.");
        setMode("sign_in");
        return;
      }

      const { data, error } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });

      if (error) {
        setErrorMessage(error.message);
        return;
      }

      if (getUserRole(data.user) !== role) {
        const { error: signOutError } = await supabase.auth.signOut({
          scope: "local",
        });
        setErrorMessage(
          signOutError
            ? `This account is not assigned the selected role. The session could not be cleared: ${signOutError.message}`
            : `This account is not assigned the ${role === "committee" ? "venue committee" : "volunteer"} role.`,
        );
        return;
      }
      onAuthenticated(role);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Authentication could not be completed. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  const isSignUp = mode === "sign_up";

  return (
    <div
      className="auth-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="auth-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-title"
      >
        <button
          className="auth-close"
          type="button"
          aria-label="Close authentication dialog"
          onClick={onClose}
        >
          ×
        </button>
        <span className="section-kicker">CROWDSENTINEL ACCOUNT</span>
        <h2 id="auth-title">
          {isSignUp ? "Create your account" : "Welcome back"}
        </h2>
        <p className="auth-intro">
          {isSignUp
            ? role === "committee"
              ? "Create a local development committee account. The backend assigns its role."
              : "Create a volunteer account to get started."
            : "Sign in with the account assigned to your role."}
        </p>

        <div
          className={`auth-role-tabs ${isSignUp && !demoCommitteeSignupEnabled ? "single-role" : ""}`}
          aria-label="Choose account role"
        >
          <button
            type="button"
            className={role === "volunteer" ? "selected" : ""}
            aria-pressed={role === "volunteer"}
            onClick={() => {
              setRole("volunteer");
              setErrorMessage("");
            }}
          >
            Volunteer
          </button>
          {(!isSignUp || demoCommitteeSignupEnabled) && (
            <button
              type="button"
              className={role === "committee" ? "selected" : ""}
              aria-pressed={role === "committee"}
              onClick={() => {
                setRole("committee");
                setErrorMessage("");
                setNotice("");
              }}
            >
              Venue committee
            </button>
          )}
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
            {isSignUp && (
              <label>
                Full name
                <input
                  type="text"
                  name="fullName"
                  autoComplete="name"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  required
                />
              </label>
            )}
            <label>
              Email
              <input
                type="email"
                name="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label>
              Password
              <input
                type="password"
                name="password"
                autoComplete={isSignUp ? "new-password" : "current-password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                minLength={8}
                required
              />
            </label>
            {errorMessage && (
              <p className="auth-message auth-error" role="alert">
                {errorMessage}
              </p>
            )}
            {notice && (
              <p className="auth-message auth-success" role="status">
                {notice}
              </p>
            )}
            <button
              className="button-primary auth-submit"
              type="submit"
              disabled={submitting}
            >
              {submitting
                ? "Please wait…"
                : isSignUp
                  ? role === "committee"
                    ? "Create committee demo account"
                    : "Create volunteer account"
                  : "Sign in"}
            </button>
          </form>

        <p className="auth-switch">
          {isSignUp ? "Already have an account?" : "New to CrowdSentinel?"}{" "}
          <button
            type="button"
            onClick={() => changeMode(isSignUp ? "sign_in" : "sign_up")}
          >
            {isSignUp ? "Sign in" : "Create a volunteer account"}
          </button>
        </p>
      </section>
    </div>
  );
}
