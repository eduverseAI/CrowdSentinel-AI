# CrowdSentinel database migration safety review

## Scope and limitations

This started as a read-only review. The remediation below updates migration
003 and adds migration 004, but neither was executed. No database was queried
or changed. The configured Supabase schema and its pre-existing policies were
not available for comparison, so compatibility with a specific live database
cannot be certified from these files alone.

The requested path `backend/migrations/003_area_crowd_observations.sql` does
not exist in this checkout. The migration reviewed is
[`backend/migrations/003_area_crowd_monitoring.sql`](./backend/migrations/003_area_crowd_monitoring.sql).

## Findings

| # | Severity | File | Lines | Finding / status | Confidence |
|---|----------|------|-------|------------------|------------|
| 1 | 🟡 MEDIUM | backend/migrations/004_area_observation_integrity.sql | 150-195 | **Remediated.** An additional restrictive RLS guard limits volunteer reads to their own rows in the assigned area. It intersects with existing permissive policies rather than weakening them. | 9/10 |
| 2 | ⚪ LOW | backend/migrations/003_area_crowd_monitoring.sql | 10-11 | **Intentional backend-only access.** `venue_areas` has no authenticated read policy or grant; the FastAPI backend accesses it using the server-side service role. No broad client policy was added. | 9/10 |
| 3 | 🟡 MEDIUM | backend/migrations/004_area_observation_integrity.sql | 7-147 | **New writes protected; legacy rows reported, not rewritten.** A composite same-venue FK and checks are added as `NOT VALID`; existing inconsistent rows are surfaced with a warning and sample IDs. Clean constraints validate automatically; remaining legacy violations stay `NOT VALID` until reviewed and corrected. | 9/10 |
| 4 | ⚪ LOW | backend/migrations/003_area_crowd_monitoring.sql | 12-187 | **Improved rerun/schema-drift handling.** Required types are checked and named constraints are added or checked even when columns already exist. Incompatible types fail explicitly; existing invalid rows are reported. Live schema compatibility remains unverified. | 8/10 |

No ordinary authenticated volunteer write or verification path for numeric
observations was identified. `service_role` remains trusted and bypasses RLS;
its key must remain server-side. The database does not record a separate
verifier identity, so operational verification still depends on trusted
backend code and service-role key handling.

## Migration-by-migration review

### Prerequisite: existing Supabase schema

The migrations assume Supabase Auth tables and a pre-existing
`public.profiles` table. Migration `002` alters `profiles`; apply it only after
that table exists. Existing policies on `profiles` should be inspected first:
permissive PostgreSQL policies can combine with OR semantics, so adding a
self-only policy does not by itself neutralize a broader pre-existing policy.

### `001_volunteer_communication.sql`

- Creates the venue and crowd-observation tables, indexes, policies, and
  volunteer synchronization functions.
- Observation reads are constrained to the trusted venue. Committees can read
  venue observations; volunteers are additionally limited to rows whose
  `volunteer_id` is their own user ID.
- Migration `004` adds a restrictive policy to scope area-tagged rows to
  the volunteer's effective assigned area. Committee venue access is
  preserved. Legacy qualitative rows are visible to their author only when
  their legacy `zone_id` matches the effective assignment.
- The migration uses rerunnable patterns such as `CREATE TABLE IF NOT EXISTS`,
  `CREATE OR REPLACE FUNCTION`, and dropping named policies before recreating
  them. These do not reconcile an already existing table with a different
  schema. Confirm compatibility of any existing tables, indexes, functions,
  and policies before applying.
- Its event-recording function handles qualitative reports; it does not
  populate the new numeric count or verification fields.

### `002_profiles_rls.sql`

- Enables RLS on `public.profiles`, grants authenticated users `SELECT`, and
  creates a self-read policy (`id = auth.uid()`).
- It is additive to the existing profile table and does not delete profile
  rows. Its effective result depends on the table's existing grants and other
  policies; inspect those before applying to an established project.
- It is repeatable for the named policy because it drops that policy before
  recreating it.

### `003_area_crowd_monitoring.sql`

- Adds `venue_areas` with `(venue_id, id)` as its primary key, a nonblank name,
  and a nullable positive `numeric` `area_m2`.
- Adds a nullable, nonnegative integer observation count; a nullable,
  nonblank source; and a status constrained to `unverified`, `verified`, or
  `rejected`. Newly added status columns default to `unverified`; old rows are
  not rewritten. If a status column already exists with null values, the
  checks report those rows and reject new invalid values.
- Required column types and named checks are verified/added even if columns
  already existed. Type mismatches fail instead of silently skipping the
  constraints. New constraints are added `NOT VALID` so legacy data is not
  rewritten or discarded; clean constraints are validated after the migration
  audits, while invalid existing records produce warnings and stay
  unvalidated.
- `venue_areas` remains inaccessible to authenticated frontend clients. The
  trusted FastAPI backend uses its server-side service-role integration.
- RLS is enabled for `venue_areas`, but authenticated users are not granted
  access and no authenticated read policy is defined. The backend's privileged
  service role can access the table. `crowd_observations` retains the
  venue-scoped policy from `001`; migration `004` adds area-specific
  volunteer RLS.
- `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, named constraint
  checks, and `CREATE INDEX IF NOT EXISTS` are rerunnable. Existing columns
  must have compatible types; otherwise the migration fails clearly.
- No statement drops or rewrites existing observation rows. Existing records
  are not promoted to verified; they remain unavailable to the dashboard
  unless subsequently verified and supplied a numeric count and source.

### `004_area_observation_integrity.sql`

- Adds nullable `area_id`; legacy qualitative rows are left unchanged.
- Requires numeric counts to identify an area and verified counts to identify
  an area. A composite `(venue_id, area_id)` foreign key ensures new area
  references belong to the same venue.
- The foreign key and checks are added `NOT VALID`, so PostgreSQL enforces them
  for new writes while retaining legacy rows. The migration reports existing
  orphaned area references and numeric rows without an area. If none are
  found, it validates them in the same migration; otherwise they remain
  unvalidated until records are reviewed and corrected.
- Adds a restrictive SELECT policy without replacing existing permissive
  policies. Committees retain venue access. Volunteers retain access to their
  own qualitative reports only when the legacy row's `zone_id` matches their
  effective assigned area. Unassigned legacy rows remain inaccessible via
  direct table reads.
  Service-role operations continue to bypass RLS as before.
- The policy resolves area assignment from the volunteer's saved status, then
  trusted `app_metadata.zone_id`, matching backend sync precedence. Whether
  all deployed accounts have correct synchronized assignments cannot be
  verified without reviewing the live database.

## Application order

Apply serially to the same Supabase project:

1. Confirm the pre-existing Supabase Auth schema and `public.profiles` table;
   review existing profile policies and any existing venue/observation schema.
2. `backend/migrations/001_volunteer_communication.sql`
3. `backend/migrations/002_profiles_rls.sql`
4. `backend/migrations/003_area_crowd_monitoring.sql`
5. `backend/migrations/004_area_observation_integrity.sql`

Do not treat rerunnability as proof of compatibility with an existing
production schema. Before production use, inspect the effective RLS policies,
grants, and constraints in Supabase, review warnings for legacy invalid rows,
and rerun the migrations (or use an approved validation procedure) after those
records are resolved. Ensure only trusted backend code can create or verify
numeric observations.
