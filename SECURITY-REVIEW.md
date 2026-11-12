# CrowdSentinel database migration safety review

## Scope and limitations

This is a read-only review of the migration SQL in the repository. No migration
was executed, no database was queried or changed, and no migration file was
modified. The configured Supabase schema and its pre-existing policies were
not available for comparison, so compatibility with a specific live database
cannot be certified from these files alone.

The requested path `backend/migrations/003_area_crowd_observations.sql` does
not exist in this checkout. The migration reviewed is
[`backend/migrations/003_area_crowd_monitoring.sql`](./backend/migrations/003_area_crowd_monitoring.sql).

## Findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | backend/migrations/001_volunteer_communication.sql | 229-238 | Observation RLS restricts volunteers to their own rows in their trusted venue, but does not restrict reads to their assigned area. A volunteer can read their own observations for other areas in that venue through direct Supabase access. | 9/10 |
| 2 | 🟡 MEDIUM | backend/migrations/003_area_crowd_monitoring.sql | 1-11 | `venue_areas` has no authenticated read policy/grant, and writes are available to `service_role`. Area data therefore depends on the trusted backend service; the database does not separately identify or authorize a verifier beyond that privileged role. | 8/10 |
| 3 | 🟡 MEDIUM | backend/migrations/003_area_crowd_monitoring.sql | 1-8, 13-38 | Area IDs and observation `zone_id` values are not linked by a same-venue foreign key. The API filters by both venue and area, but the schema itself permits orphaned or cross-venue area references. | 9/10 |
| 4 | ⚪ LOW | backend/migrations/003_area_crowd_monitoring.sql | 13-21 | `IF NOT EXISTS` makes column addition repeatable, but does not add or reconcile the associated constraints when a column already exists. An older or drifted schema can silently miss the new validation rules. | 9/10 |

These are authorization and data-integrity limitations; the review did not
identify a path for ordinary authenticated volunteers to write or verify
numeric observations. `service_role` is privileged and bypasses RLS, so its
key and all code using it must remain server-side and trusted.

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
- This protects other venues and other volunteers' observation rows, but it
  does **not** make the volunteer's assigned area an RLS boundary. Area
  isolation in the new sync endpoint is an application/backend filter, not an
  observation-table RLS guarantee.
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
  nonblank source; and a non-null status constrained to `unverified`,
  `verified`, or `rejected`. Existing observation rows are preserved by these
  additive changes and receive the default `unverified` status.
- A table check requires a count and source for `verified` records. It does
  not ensure that an observation's `(venue_id, zone_id)` matches a row in
  `venue_areas`; nor does it encode who performed verification.
- RLS is enabled for `venue_areas`, but authenticated users are not granted
  access and no authenticated read policy is defined. The backend's privileged
  service role can access the table. `crowd_observations` retains the policies
  from `001`; no new area-specific volunteer RLS policy is added.
- `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, the guarded
  constraint block, and `CREATE INDEX IF NOT EXISTS` are generally rerunnable.
  However, `ADD COLUMN IF NOT EXISTS` skips the whole column definition when
  the column already exists, including its inline check. Inspect existing
  columns and constraints before applying to a pre-existing or drifted schema.
- No statement drops or rewrites existing observation rows. Existing records
  are not promoted to verified; they remain unavailable to the dashboard
  unless subsequently verified and supplied a numeric count and source.

## Application order

Apply serially to the same Supabase project:

1. Confirm the pre-existing Supabase Auth schema and `public.profiles` table;
   review existing profile policies and any existing venue/observation schema.
2. `backend/migrations/001_volunteer_communication.sql`
3. `backend/migrations/002_profiles_rls.sql`
4. `backend/migrations/003_area_crowd_monitoring.sql`

Do not treat rerunnability as proof of compatibility with an existing
production schema. Before production use, inspect the effective RLS policies,
grants, and constraints in Supabase, and ensure only the trusted backend
service can create or verify numeric observations.
