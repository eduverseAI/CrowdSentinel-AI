-- ============================================================
-- Migration 009: Volunteer-to-Committee Urgent Alert System
-- CrowdSentinel AI
--
-- Purpose:
--   1. Create venue-scoped urgent_alerts table for human-reported
--      volunteer urgent alerts.
--   2. Enforce server-side and database-level duplicate protection
--      (at most one PENDING alert per volunteer per venue).
--   3. Enable strict Row Level Security policies for volunteers
--      and committee officials.
--   4. Add urgent_alerts to supabase_realtime for instant delivery.
--
-- IMPORTANT:
--   Review this migration before executing it in Supabase.
--   This script does not execute itself.
-- ============================================================

create table if not exists public.urgent_alerts (
  id uuid primary key default gen_random_uuid(),
  venue_id text not null references public.venues (id) on delete cascade,
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  volunteer_name text,
  zone_id text,
  assignment text,
  note text check (note is null or length(note) <= 500),
  status text not null default 'PENDING'
    check (status in ('PENDING', 'ACKNOWLEDGED', 'RESOLVED')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  acknowledged_by uuid references auth.users (id) on delete set null,
  acknowledged_by_name text,
  acknowledged_at timestamptz,
  resolved_by uuid references auth.users (id) on delete set null,
  resolved_by_name text,
  resolved_at timestamptz
);

-- At most one active PENDING urgent alert per volunteer per venue.
create unique index if not exists idx_urgent_alerts_one_pending_per_volunteer
  on public.urgent_alerts (volunteer_id, venue_id)
  where status = 'PENDING';

create index if not exists idx_urgent_alerts_venue_status_created
  on public.urgent_alerts (venue_id, status, created_at desc);

create index if not exists idx_urgent_alerts_volunteer_created
  on public.urgent_alerts (volunteer_id, venue_id, created_at desc);

create or replace function public.set_urgent_alerts_updated_at()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists trg_urgent_alerts_updated_at on public.urgent_alerts;
create trigger trg_urgent_alerts_updated_at
before update on public.urgent_alerts
for each row execute function public.set_urgent_alerts_updated_at();

alter table public.urgent_alerts enable row level security;
alter table public.urgent_alerts replica identity full;

revoke all on table public.urgent_alerts from public, anon, authenticated;
grant select on table public.urgent_alerts to authenticated;
grant all on table public.urgent_alerts to service_role;

drop policy if exists urgent_alerts_select_authorized on public.urgent_alerts;
create policy urgent_alerts_select_authorized
on public.urgent_alerts
for select
to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (
      public.current_crowdsentinel_role() = 'volunteer'
      and volunteer_id = auth.uid()
    )
  )
);

drop policy if exists urgent_alerts_insert_volunteer on public.urgent_alerts;
create policy urgent_alerts_insert_volunteer
on public.urgent_alerts
for insert
to authenticated
with check (
  public.current_crowdsentinel_role() = 'volunteer'
  and venue_id = public.current_crowdsentinel_venue()
  and volunteer_id = auth.uid()
  and status = 'PENDING'
);

drop policy if exists urgent_alerts_update_committee on public.urgent_alerts;
create policy urgent_alerts_update_committee
on public.urgent_alerts
for update
to authenticated
using (
  public.current_crowdsentinel_role() = 'committee'
  and venue_id = public.current_crowdsentinel_venue()
)
with check (
  public.current_crowdsentinel_role() = 'committee'
  and venue_id = public.current_crowdsentinel_venue()
);

do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    if not exists (
      select 1
      from pg_publication_tables
      where pubname = 'supabase_realtime'
        and schemaname = 'public'
        and tablename = 'urgent_alerts'
    ) then
      alter publication supabase_realtime add table public.urgent_alerts;
    end if;
  end if;
end;
$$;
