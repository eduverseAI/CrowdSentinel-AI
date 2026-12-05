import { useEffect, useState, type FormEvent } from "react";
import { getUserRole, type AppRole } from "../lib/auth";
import { getSupabaseClient } from "../lib/supabase";

interface AuthDialogProps {
  onClose: () => void;
  onAuthenticated: (role: AppRole) => void;
}

export default function AuthDialog({
  onClose,
  onAuthenticated,
}: AuthDialogProps) {
  const [role, setRole] = useState<AppRole>("volunteer");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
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

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setSubmitting(true);

    try {
      const supabase = getSupabaseClient();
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
        <h2 id="auth-title">Welcome back</h2>
        <p className="auth-intro">
          Sign in with your authorised CrowdSentinel staff account.
        </p>

        <div className="auth-role-tabs" aria-label="Choose account role">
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
          <button
            type="button"
            className={role === "committee" ? "selected" : ""}
            aria-pressed={role === "committee"}
            onClick={() => {
              setRole("committee");
              setErrorMessage("");
            }}
          >
            Venue committee
          </button>
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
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
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          {errorMessage && (
            <p className="auth-message auth-error" role="alert">
              {errorMessage}
            </p>
          )}
          <button
            className="button-primary auth-submit"
            type="submit"
            disabled={submitting}
          >
            {submitting ? "Please wait…" : "Sign in"}
          </button>
        </form>
                <p className="auth-alternative">
                  Have an invitation? <a href="/accept-invitation">Accept invitation</a>
                </p>
      </section>
    </div>
  );
}
