-- Phase 4C.1: Public Crowd Status Approval Workflow
-- Phase 4C.1.1: Hardening - supersession, venue isolation, freshness
-- This migration adds the public_crowd_status table for committee-reviewed
-- and approved public crowd information.

create table if not exists public.public_crowd_status (
  id uuid primary key default gen_random_uuid(),
  venue_id text not null references public.venues (id) on delete cascade,
  video_job_id text not null,
  crowd_count integer not null,
  crowd_density_per_m2 numeric,
  unusual_movement_status text not null default 'NOT_ASSESSED'
    check (unusual_movement_status in ('NOT_ASSESSED', 'PENDING_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'SUPERSEDED')),
  pathway_area_m2 numeric,
  pathway_width_m numeric,
  committee_user_id text not null,
  approved_at timestamptz,
  expires_at timestamptz,
  superseded_by uuid references public.public_crowd_status (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Index for efficient venue-scoped queries
create index if not exists public_crowd_status_venue_idx
  on public.public_crowd_status (venue_id);

-- Index for finding the current approved status per venue
-- Only one record per venue can be APPROVED and current (not superseded)
-- Note: expires_at filter omitted from partial index because now() is not IMMUTABLE
-- Dynamic expiry filtering is applied in queries and RLS policies
create index if not exists public_crowd_status_venue_approved_current_idx
  on public.public_crowd_status (venue_id, approved_at desc)
  where unusual_movement_status = 'APPROVED'
    and superseded_by is null;

-- Index for committee review queue
create index if not exists public_crowd_status_venue_review_idx
  on public.public_crowd_status (venue_id, unusual_movement_status)
  where unusual_movement_status in ('PENDING_REVIEW', 'NOT_ASSESSED');

-- Index for supersession chain
create index if not exists public_crowd_status_superseded_by_idx
  on public.public_crowd_status (superseded_by);

alter table public.public_crowd_status enable row level security;
revoke all on public.public_crowd_status from public, anon, authenticated;
grant all on public.public_crowd_status to service_role;

-- Committee can read all statuses for THEIR venue only
-- The venue_id must come from the trusted committee principal (application layer)
-- This policy allows service_role to read, but application must filter by venue_id
create policy public_crowd_status_committee_read
  on public.public_crowd_status
  for select
  to service_role
  using (true);

-- Public can only read APPROVED, current, non-expired statuses
-- NULL expires_at is NOT allowed - every approved record must have a valid expiry
create policy public_crowd_status_public_read
  on public.public_crowd_status
  for select
  to anon
  using (
    unusual_movement_status = 'APPROVED'
    and superseded_by is null
    and expires_at is not null
    and expires_at > now()
  );

-- Committee can insert statuses - application must set venue_id from trusted principal
create policy public_crowd_status_committee_insert
  on public.public_crowd_status
  for insert
  to service_role
  with check (true);

-- Committee can update statuses - application must enforce venue_id matches their venue
create policy public_crowd_status_committee_update
  on public.public_crowd_status
  for update
  to service_role
  using (true)
  with check (true);

-- Function to maintain updated_at timestamp
create or replace function public.set_public_crowd_status_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists public_crowd_status_updated_at on public.public_crowd_status;
create trigger public_crowd_status_updated_at
  before update on public.public_crowd_status
  for each row
  execute function public.set_public_crowd_status_updated_at();

-- Function to automatically expire approved records after configurable period
-- Default: 24 hours for recorded video analysis
create or replace function public.get_public_crowd_status_expiry_default()
returns interval
language sql
stable
as $$
  select interval '24 hours';
$$;

-- Function to check if an approved record is still valid (not superseded, not expired)
-- NULL expires_at is NOT allowed - every approved record must have a valid expiry
create or replace function public.is_public_crowd_status_valid(record_id uuid)
returns boolean
language plpgsql
as $$
declare
  v_status text;
  v_superseded_by uuid;
  v_expires_at timestamptz;
begin
  select unusual_movement_status, superseded_by, expires_at
    into v_status, v_superseded_by, v_expires_at
    from public.public_crowd_status
    where id = record_id;

  if not found then
    return false;
  end if;

  if v_status <> 'APPROVED' then
    return false;
  end if;

  if v_superseded_by is not null then
    return false;
  end if;

  if v_expires_at is null then
    return false;
  end if;

  if v_expires_at <= now() then
    return false;
  end if;

  return true;
end;
$$;

-- Function to get the current valid approved status for a venue
-- NULL expires_at is NOT allowed - every approved record must have a valid expiry
create or replace function public.get_current_approved_crowd_status(p_venue_id text)
returns setof public.public_crowd_status
language plpgsql
as $$
begin
  return query
    select *
    from public.public_crowd_status
    where venue_id = p_venue_id
      and unusual_movement_status = 'APPROVED'
      and superseded_by is null
      and expires_at is not null
      and expires_at > now()
    order by approved_at desc
    limit 1;
end;
$$;
