# CrowdSentinel AI

CrowdSentinel AI is a research and demonstration prototype for exploring
crowd-safety video insights, venue context and illustrative pathway
simulations. It is not a live emergency-management system.

## Requirements

- Windows 11
- Node.js 20.19+ or 22.12+
- Python 3.11+

The authentication-enabled frontend requires a Supabase project. No GPU,
CUDA, or AI model is required for this foundation.

## Frontend

Open PowerShell in the repository root and run:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`).
To verify a production build:

```powershell
npm run build
```

To run the frontend authentication and dashboard-route tests:

```powershell
npm test
```

For Supabase authentication, copy `frontend/.env.example` to
`frontend/.env.local` and set `VITE_SUPABASE_URL` and
`VITE_SUPABASE_PUBLISHABLE_KEY` from the Supabase project. Only a publishable
key belongs in frontend environment variables; never use a Supabase secret or
service-role key in the browser. Public visitors do not need accounts. Staff
accounts are created through expiring, single-use invitations and receive
trusted role and venue claims from the backend. See
[docs/STAFF_AUTHENTICATION.md](docs/STAFF_AUTHENTICATION.md) for Supabase
configuration, invitations, and first-committee bootstrap steps.

### Dashboards

After signing in with an account that has an assigned CrowdSentinel role, use
the **Open dashboard** link in the landing-page header or navigate to:

- `/dashboard/committee` — committee operations dashboard
- `/dashboard/volunteer` — volunteer duty dashboard

Dashboard counts, venue conditions, maps, and volunteer assignment examples
are illustrative demo data. Authenticated volunteer duty changes, incident
reports, crowd observations, blocked-pathway reports, and assistance requests
can be stored through the backend after the database migration is applied and
the account has a trusted venue assignment. They are not connected to
emergency responders. Role-based frontend routing is for navigation only; it
is not a security boundary.

The committee dashboard's West Bengal venue map and pathway simulator also
use isolated local sample data. Map locations, boundaries, roads, capacities,
pathways and volunteer markers are illustrative and are not verified venue
records, live positions, or emergency routes. The geospatial module exposes a
typed venue-data-source interface for future API integration; it does not
currently read venue records from FastAPI or Supabase.

## Backend

Open a second PowerShell window in the repository root and run:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

If PowerShell prevents virtual-environment activation, allow it for the
current window with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy
RemoteSigned`, then activate again. Alternatively, skip activation and run
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, followed by
`.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`.

```powershell
Copy-Item .env.example .env
# Set the backend-only Supabase URL and service-role key in .env.
python -m uvicorn app.main:app --reload
```

Never put a service-role key in frontend configuration. The backend loads
`backend/.env` at startup; `.env` files are ignored by Git.

To assign a previously unassigned Auth account as a volunteer, run the
backend-only administrator script from `backend/` with the account UUID. It
refuses to reassign accounts that already have a trusted staff role. The first invocation performs
preflight checks only: it reads credentials exclusively from `backend/.env`,
confirms the exact account exists, and confirms the demo venue row is marked
as a demo venue. It does not update the account:

```powershell
python scripts/provision_volunteer.py <ACCOUNT-UUID>
```

After reviewing the preflight result and confirming the UUID, apply the
one-time update by repeating the UUID for explicit confirmation:

```powershell
python scripts/provision_volunteer.py <ACCOUNT-UUID> --apply --confirm-user-id <ACCOUNT-UUID>
```

The script calls Supabase Auth Admin to update only the target account's
trusted `app_metadata.role` and `app_metadata.venue_id`, preserving its other
`app_metadata` fields. It does not read authorization from `user_metadata`,
modify a profile row, or change RLS policies. The service-role key must remain
in ignored `backend/.env`; never place it in frontend or `VITE_` configuration.
The successful update response confirms the stored claims and venue preflight
only; it does not prove interactive volunteer/committee sign-in or live
dashboard synchronization. Those checks require live account sessions and a
running configured backend.

### Volunteer synchronization and Communication Centre

The volunteer activity feed and communication workspaces require the FastAPI
backend and migrations `001` through `004` in `backend/migrations/`, applied in
numeric order to the same Supabase project. Migration `001` creates the venue, volunteer
status, activity, incident, observation, conversation, message, notification,
and task tables, access policies, helper functions, and Realtime publication
entries. Migration `002` enables row-level security on the existing
`profiles` table and permits authenticated users to read only their own
profile. Migration `003` adds venue-area metadata and validated numeric
observation fields. Migration `004` adds explicit observation-area references,
area-scoped volunteer RLS, and checks for existing inconsistent rows. The API
reports a clear schema setup error if the required tables have not been
created. Do not run these operations against production until the migrations
have been reviewed for that environment.

To inspect the live RLS state after applying all migrations, run this
read-only query in the Supabase SQL editor. It reports every expected table,
whether RLS is enabled, and its policies:

```sql
select
  expected.table_name,
  coalesce(c.relrowsecurity, false) as rls_enabled,
  p.policyname,
  p.cmd,
  p.roles,
  p.qual,
  p.with_check
from (values
  ('activity_logs'),
  ('conversations'),
  ('crowd_observations'),
  ('incident_reports'),
  ('messages'),
  ('notifications'),
  ('profiles'),
  ('task_assignments'),
  ('venue_areas'),
  ('venues'),
  ('volunteer_status')
) as expected(table_name)
left join pg_namespace n
  on n.nspname = 'public'
left join pg_class c
  on c.relnamespace = n.oid and c.relname = expected.table_name
left join pg_policies p
  on p.schemaname = 'public' and p.tablename = expected.table_name
order by expected.table_name, p.policyname;
```

The backend needs `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in its own
environment. `VITE_API_URL` in the frontend environment must point to the
running FastAPI server. The service-role key must never be exposed to the
frontend. Realtime subscriptions use the signed-in Supabase client and the
migration's RLS policies; dashboard polling continues every 12 seconds if
Realtime is unavailable.

API authorization uses trusted Supabase `app_metadata`, not a role or venue
chosen by the browser. Protected endpoints require both an authorised role
and a trusted venue claim. See
[docs/STAFF_AUTHENTICATION.md](docs/STAFF_AUTHENTICATION.md) for controlled
provisioning and invitation setup. Configure real venues and account
assignments in Supabase before using this system for non-demo work.

Area crowd monitoring uses only verified numeric observations matching the
volunteer's trusted venue and assigned area. Configure `venue_areas` with the
area name and (when measured) a positive `area_m2`. Existing volunteer
movement reports remain qualitative and do not become numeric observations.
Verified counts must be written by an authorized operational process with a
source; records lacking a verified observation or usable area measurement
remain unavailable rather than using demo values. Video-analysis jobs are
not linked to a volunteer area and their results are not used as area
observations. After applying migration `004`, inspect any emitted legacy
integrity warnings. Correct inconsistent records through an approved,
reviewed maintenance process, then rerun the idempotent migration (or validate
the named constraints through an approved procedure) to validate constraints
over historical rows.

The Committee Dashboard and Communication Centre show records returned by
these APIs; they do not simulate successful writes. Demo alerts, instructions,
map data, crowd levels, sample reports, and pathway simulations remain
explicitly illustrative.

The API is available at `http://127.0.0.1:8000`:

- `GET /` — API name, version and purpose
- `GET /health` — service health status
- `POST /auth/invitations/volunteer` — committee-authorised volunteer invitation
- `POST /auth/invitations/committee` — committee-authorised committee invitation
- `POST /auth/invitations/redeem` — one-time invitation redemption
- `GET /docs` — interactive API documentation

Backend endpoint tests can be run with
`.\.venv\Scripts\python.exe -m unittest discover -s tests` from `backend`.

Test the endpoints from PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/
Invoke-RestMethod http://127.0.0.1:8000/health
```

## Foundation structure

```text
frontend/
  src/
    components/   Landing-page and shared dashboard components
      dashboard/  Authenticated dashboard layouts and views
    data/         Typed feature content and isolated demo data
    types/        Shared dashboard domain types
    App.tsx       Landing page, existing auth session, and dashboard routing
    main.tsx      React entry point
    styles.css    Landing-page styles
backend/
  app/
    api/routes/   Modular API route handlers
    main.py       FastAPI application and root endpoint
  requirements.txt
```