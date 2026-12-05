import { useEffect, useState, type FormEvent } from "react";
import { getUserRole, type AppRole } from "../lib/auth";
import {
  completeStaffInvitation,
  redeemStaffInvitation,
} from "../lib/staffInvitations";
import { getSupabaseClient } from "../lib/supabase";

interface InvitationAcceptanceProps {
  token: string;
  completion?: boolean;
  onAuthenticated: (role: AppRole) => void;
}

export default function InvitationAcceptance({
  token,
  completion = false,
  onAuthenticated,
}: InvitationAcceptanceProps) {
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [pendingEmail, setPendingEmail] = useState("");
  const [verificationSent, setVerificationSent] = useState(false);
  const [verifiedEmail, setVerifiedEmail] = useState("");

  useEffect(() => {
    if (token && !completion) {
      window.history.replaceState(null, "", window.location.pathname);
    }
  }, [completion, token]);

  useEffect(() => {
    if (!completion) return;
    let active = true;

    getSupabaseClient()
      .auth.getSession()
      .then(({ data, error }) => {
        if (!active) return;
        if (error) throw new Error(error.message);
        const user = data.session?.user;
        if (!user?.email || !user.email_confirmed_at) {
          throw new Error(
            "Open the verification link sent to the invited email address to continue.",
          );
        }
        setVerifiedEmail(user.email);
      })
      .catch((error: unknown) => {
        if (active) {
          setErrorMessage(
            error instanceof Error
              ? error.message
              : "The verified invitation session could not be loaded.",
          );
        }
      });

    return () => {
      active = false;
    };
  }, [completion]);

  async function sendVerificationEmail(email: string) {
    const { error } = await getSupabaseClient().auth.signInWithOtp({
      email,
      options: {
        shouldCreateUser: false,
        emailRedirectTo: `${window.location.origin}/accept-invitation/complete`,
      },
    });
    if (error) throw new Error(error.message);
    setVerificationSent(true);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setSubmitting(true);

    try {
      if (completion) {
        const invitation = await completeStaffInvitation();
        const supabase = getSupabaseClient();
        const { data: refreshed, error: refreshError } =
          await supabase.auth.refreshSession();
        if (refreshError) throw new Error(refreshError.message);
        if (!refreshed.session) {
          throw new Error("The verified invitation session has expired.");
        }
        if (
          getUserRole(refreshed.session.user) !== invitation.role ||
          refreshed.session.user.app_metadata?.venue_id !== invitation.venue_id
        ) {
          throw new Error(
            "The verified account did not receive the invited role and venue.",
          );
        }
        const { data, error } = await supabase.auth.updateUser({ password });
        if (error) throw new Error(error.message);
        if (getUserRole(data.user) !== invitation.role) {
          throw new Error("The verified account role could not be confirmed.");
        }
        onAuthenticated(invitation.role);
      } else {
        const invitation = await redeemStaffInvitation(token, fullName.trim());
        setPendingEmail(invitation.email);
        await sendVerificationEmail(invitation.email);
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "The invitation could not be accepted. Contact the person who invited you.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-overlay">
      <section
        className="auth-dialog"
        role="region"
        aria-labelledby="invitation-title"
      >
        <span className="section-kicker">CROWDSENTINEL STAFF INVITATION</span>
        <h1 id="invitation-title">
          {completion ? "Finish your account setup" : "Create your authorised account"}
        </h1>
        {completion ? (
          verifiedEmail ? (
            <form className="auth-form" onSubmit={handleSubmit}>
              <p className="auth-intro">
                Verified email: <strong>{verifiedEmail}</strong>. Choose a
                password to finish setting up your account.
              </p>
              <label>
                Password
                <input
                  type="password"
                  name="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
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
                {submitting ? "Finishing setup…" : "Set password"}
              </button>
            </form>
          ) : (
            <>
              {errorMessage && (
                <p className="auth-message auth-error" role="alert">
                  {errorMessage}
                </p>
              )}
              <p className="auth-intro">
                Checking the verified invitation email session…
              </p>
            </>
          )
        ) : pendingEmail ? (
          <>
            <p className="auth-intro" role="status">
              {verificationSent
                ? `A verification link was sent to ${pendingEmail}. Open it to set your password and activate your staff account.`
                : `Send a verification link to ${pendingEmail} to continue.`}
            </p>
            {errorMessage && (
              <p className="auth-message auth-error" role="alert">
                {errorMessage}
              </p>
            )}
            <button
              className="button-primary auth-submit"
              type="button"
              onClick={() => {
                setErrorMessage("");
                setSubmitting(true);
                void sendVerificationEmail(pendingEmail)
                  .catch((error: unknown) => {
                    setErrorMessage(
                      error instanceof Error
                        ? error.message
                        : "The verification email could not be sent.",
                    );
                  })
                  .finally(() => setSubmitting(false));
              }}
              disabled={submitting}
            >
              {submitting ? "Sending…" : "Send verification link"}
            </button>
          </>
        ) : !token ? (
          <p className="auth-message auth-error" role="alert">
            This invitation link is missing its token. Ask your committee contact for a new invitation.
          </p>
        ) : (
          <>
            <p className="auth-intro">
              Invitations are single-use and expire after 24 hours. You must
              verify the invited email address before trusted access is assigned.
            </p>
            <form className="auth-form" onSubmit={handleSubmit}>
              <label>
                Full name
                <input
                  type="text"
                  name="fullName"
                  autoComplete="name"
                  minLength={2}
                  maxLength={100}
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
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
                {submitting ? "Sending verification…" : "Accept invitation"}
              </button>
            </form>
          </>
        )}
        <a href="/">Return to public home</a>
      </section>
    </main>
  );
}
