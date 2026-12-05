create table if not exists public.staff_invitations (
  id uuid primary key default gen_random_uuid(),
  token_hash text not null unique
    check (token_hash ~ '^[0-9a-f]{64}$'),
  email text not null
    check (email = lower(btrim(email))),
  role text not null
    check (role in ('committee', 'volunteer')),
  venue_id text not null
    references public.venues (id) on delete cascade,
  invited_by uuid not null
    references auth.users (id) on delete cascade,
  redeemed_user_id uuid
    references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  redeemed_at timestamptz,
  check (expires_at > created_at),
  check (redeemed_user_id is null or redeemed_at is not null)
);

do $$
declare
  completion_state_exists boolean;
begin
  select exists (
    select 1
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'staff_invitations'
      and column_name = 'completion_state'
  ) into completion_state_exists;

  if not completion_state_exists then
    alter table public.staff_invitations
      add column completion_state text not null default 'pending';

    update public.staff_invitations
    set completion_state = 'failed'
    where redeemed_at is not null;
  end if;

  alter table public.staff_invitations
    add column if not exists completion_attempt_id uuid,
    add column if not exists completion_started_at timestamptz,
    add column if not exists completed_at timestamptz;

  if not exists (
    select 1
    from pg_constraint
    where conrelid = 'public.staff_invitations'::regclass
      and conname = 'staff_invitations_completion_state_check'
  ) then
    alter table public.staff_invitations
      add constraint staff_invitations_completion_state_check
      check (completion_state in ('pending', 'processing', 'completed', 'failed'));
  end if;

  if not exists (
    select 1
    from pg_constraint
    where conrelid = 'public.staff_invitations'::regclass
      and conname = 'staff_invitations_completion_shape_check'
  ) then
    alter table public.staff_invitations
      add constraint staff_invitations_completion_shape_check
      check (
        completion_state = 'failed'
        or (
          completion_state = 'pending'
          and completion_attempt_id is null
          and completion_started_at is null
          and completed_at is null
        )
        or (
          completion_state = 'processing'
          and redeemed_at is not null
          and redeemed_user_id is not null
          and completion_attempt_id is not null
          and completion_started_at is not null
          and completed_at is null
        )
        or (
          completion_state = 'completed'
          and redeemed_at is not null
          and redeemed_user_id is not null
          and completion_attempt_id is not null
          and completion_started_at is not null
          and completed_at is not null
        )
      );
  end if;

  if not exists (
    select 1
    from pg_constraint
    where conrelid = 'public.staff_invitations'::regclass
      and conname = 'staff_invitations_completion_times_check'
  ) then
    alter table public.staff_invitations
      add constraint staff_invitations_completion_times_check
      check (
        (
          completion_started_at is null
          or (
            redeemed_at is not null
            and completion_started_at >= redeemed_at
            and completion_started_at <= expires_at
          )
        )
        and (
          completed_at is null
          or (
            completion_started_at is not null
            and completed_at >= completion_started_at
          )
        )
      );
  end if;
end
$$;

create index if not exists staff_invitations_active_email_idx
  on public.staff_invitations (email, expires_at)
  where redeemed_at is null;

create unique index if not exists staff_invitations_redeemed_user_idx
  on public.staff_invitations (redeemed_user_id)
  where redeemed_user_id is not null;

create unique index if not exists staff_invitations_completion_attempt_idx
  on public.staff_invitations (completion_attempt_id)
  where completion_attempt_id is not null;

create or replace function public.guard_staff_invitation_completion_state()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
  if tg_op = 'INSERT' then
    if new.completion_state <> 'pending'
      or new.completion_attempt_id is not null
      or new.completion_started_at is not null
      or new.completed_at is not null
    then
      raise exception 'staff invitations must start in pending completion state';
    end if;
    return new;
  end if;

  if old.completion_state <> new.completion_state then
    if not (
      (old.completion_state = 'pending'
        and new.completion_state in ('processing', 'failed'))
      or (old.completion_state = 'processing'
        and new.completion_state in ('completed', 'failed'))
    ) then
      raise exception 'invalid staff invitation completion transition';
    end if;
  end if;

  if old.completion_state in ('processing', 'completed', 'failed')
    and (
      old.email is distinct from new.email
      or old.role is distinct from new.role
      or old.venue_id is distinct from new.venue_id
      or old.redeemed_user_id is distinct from new.redeemed_user_id
      or old.completion_attempt_id is distinct from new.completion_attempt_id
      or old.completion_started_at is distinct from new.completion_started_at
    )
  then
    raise exception 'staff invitation claims are immutable after completion starts';
  end if;

  if old.completion_state in ('completed', 'failed')
    and old.completed_at is distinct from new.completed_at
  then
    raise exception 'terminal staff invitation completion records are immutable';
  end if;

  return new;
end;
$$;

drop trigger if exists staff_invitations_completion_state_guard
  on public.staff_invitations;

create trigger staff_invitations_completion_state_guard
before insert or update on public.staff_invitations
for each row
execute function public.guard_staff_invitation_completion_state();

alter table public.staff_invitations enable row level security;
revoke all on public.staff_invitations from public, anon, authenticated;
grant select, insert, update on public.staff_invitations to service_role;
