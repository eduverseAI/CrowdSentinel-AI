# Staff authentication setup

CrowdSentinel public pages do not require a login. Volunteer and committee
accounts are created only from short-lived invitations. The browser never
selects trusted role, venue, or assignment claims; the backend sets the role
for the selected invitation endpoint and takes the venue from the inviting
committee member's verified `app_metadata`.

## Supabase dashboard actions

The current Supabase Auth dashboard settings were not inspected because this
work deliberately does not connect to or change the live project. Before
deployment, an authorised project administrator must:

1. In **Authentication → Settings** (the exact UI label may vary), disable
   **Allow new users to sign up** / public self-service signup. Keep the
   email/password provider enabled for sign-in. The backend's Auth Admin
   `create user` operation is used for invited accounts and must remain
   available to the backend service-role credential.
2. Set the project password policy to at least 12 characters, consistent with
   invitation redemption validation.
3. Keep the service-role/secret key only in the backend environment. The
   frontend uses only the project's publishable key.

Disabling signup in the dashboard is still required: removing the frontend
signup form is not a substitute for disabling the Supabase public signup API.
An account created outside this invite flow has no trusted CrowdSentinel
`app_metadata` role and venue, and the backend denies staff endpoints to it.

## Inviting staff

After an authorised committee member signs in, open **Security Team** in the
committee dashboard, select Volunteer or Venue committee, and create an
invitation. The backend stores only a SHA-256 digest of a random 256-bit
token. The invitation is bound to the committee member's trusted venue,
expires after 24 hours, and can be redeemed once. The endpoint selected by
the backend determines the role; request bodies cannot specify role, venue,
or assignment. On redemption, the backend creates an unconfirmed, unassigned
Supabase Auth user. Trusted role and venue metadata are applied only after the
verified-email completion transition succeeds.

The current UI displays the invitation link to the committee member but does
not send email. Share it directly with the intended person over a private
channel. Redeeming the link creates an unconfirmed, unassigned Auth account
with a random server-generated password. Supabase sends a verification link to
the invitation's stored email. The verified session must match that exact
email before the backend assigns the role and venue from the invitation; the
invitee then sets their own password. Configure
`<frontend-origin>/accept-invitation/complete` in Supabase's allowed
redirect URLs and ensure Auth email delivery is enabled. An Auth Admin or
network failure after an invitation is claimed can consume it; the committee
may need to issue another invitation. Existing authorised accounts are not
modified by invitation creation or redemption.

## Invitation completion recovery

Completion atomically changes a linked invitation from `pending` to
`processing` before calling the Auth Admin API. Only that request attempt can
record `completed`. The API never resets a `processing` invitation to
`pending`, and it never retries an Auth metadata update for a `processing`
invitation. An Auth API timeout or failure while recording completion may
leave the row in `processing`; this is deliberately fail-closed and may mean
the Auth metadata update succeeded or may have succeeded despite an error.

Do not retry completion or change a `processing` row back to `pending`.
An authorized operator must identify the invitation and linked Auth user,
confirm the Auth user's verified email matches the invitation, and inspect
the user's current trusted role and venue. If those claims exactly match the
invitation and the user is still authorized, the operator may record the
invitation as `completed` without calling Auth Admin again. If the claims do
not match, or access has since been revoked or reassigned, the operator must
not restore the invitation's stale claims; resolve access through the normal
account-provisioning process and mark the invitation `failed`. Preserve the
attempt ID and timestamps for audit. If that authorization decision cannot
be made confidently, leave the row `processing` and escalate rather than
replay it.

When upgrading an existing proposed schema, all already-redeemed rows are
conservatively marked `failed` because the old schema cannot distinguish
completed from interrupted completions. Their stored data and current Auth
claims are preserved; an operator must review any still-pending onboarding
case.

The proposed private `staff_invitations` table is in
[`backend/migrations/proposals/005_staff_invitations.sql`](../backend/migrations/proposals/005_staff_invitations.sql).
It has RLS enabled, no authenticated-user policies, and service-role-only
table grants. It has not been executed. Review it and the existing schema
before applying it; until it is applied, invitation creation and redemption
will fail explicitly.

## Bootstrapping the first committee account

Do not expose an administrator signup route. An operator with Supabase
project-admin access can create and confirm the first Auth user through the
Supabase dashboard, then use the backend-only script to attach the committee
role and an existing venue. Confirm that there is no existing committee
administrator before doing this. First run the non-mutating preflight from
`backend/`:

```powershell
python -m scripts.provision_committee <AUTH-USER-UUID> --venue-id <VENUE-ID>
```

After reviewing the target account and venue, the explicit apply command is:

```powershell
python -m scripts.provision_committee <AUTH-USER-UUID> --venue-id <VENUE-ID> --apply --confirm-user-id <AUTH-USER-UUID>
```

The script refuses to overwrite an existing trusted CrowdSentinel role,
preserves other `app_metadata`, verifies the account and venue, and reads the
service-role credential only from `backend/.env`. The script was not run
during this change. Existing volunteer provisioning remains separately
available through `scripts/provision_volunteer.py`.

## Request authorization and limitations

FastAPI validates each bearer token with Supabase Auth and reads role,
venue, zone, and other claims only from trusted `app_metadata`. Staff requests
without a recognized role or non-empty venue are denied. Route-level checks
further restrict committee-only operations and derive venue filters from the
authenticated principal. React route checks only control navigation; backend
checks remain authoritative for API data.

The application's CORS allowlist currently covers local development
origins only. Configure an exact production frontend origin before deploying.
The dashboards still contain illustrative local demo data; frontend route
guards are not a way to protect data embedded in a public static bundle.
