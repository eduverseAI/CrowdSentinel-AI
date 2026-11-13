create table if not exists public.venues (
  id text primary key,
  name text not null,
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);

insert into public.venues (id, name, is_demo)
values ('demo-riverfront-stadium', 'Riverfront Stadium', true)
on conflict (id) do nothing;

create table if not exists public.volunteer_status (
  id uuid primary key default gen_random_uuid(),
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  venue_id text not null references public.venues (id) on delete cascade,
  status text check (status in ('On Duty', 'On Break', 'Off Duty')),
  assignment text,
  zone_id text,
  event_type text not null,
  updated_at timestamptz not null default now(),
  unique (volunteer_id, venue_id)
);

create table if not exists public.activity_logs (
  id uuid primary key default gen_random_uuid(),
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  venue_id text not null references public.venues (id) on delete cascade,
  event_type text not null check (
    event_type in (
      'duty_status',
      'incident_report',
      'crowd_observation',
      'blocked_pathway',
      'assistance_request'
    )
  ),
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.incident_reports (
  id uuid primary key default gen_random_uuid(),
  activity_id uuid not null unique references public.activity_logs (id) on delete cascade,
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  venue_id text not null references public.venues (id) on delete cascade,
  incident_type text not null,
  severity text not null check (severity in ('low', 'medium', 'high', 'critical')),
  location text not null,
  description text not null,
  status text not null default 'Open' check (status in ('Open', 'Monitoring', 'Resolved')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.crowd_observations (
  id uuid primary key default gen_random_uuid(),
  activity_id uuid not null unique references public.activity_logs (id) on delete cascade,
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  venue_id text not null references public.venues (id) on delete cascade,
  zone_id text,
  observation_type text not null,
  location text not null,
  description text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  venue_id text not null references public.venues (id) on delete cascade,
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  assigned_committee_id uuid references auth.users (id) on delete set null,
  created_by uuid not null references auth.users (id) on delete cascade,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations (id) on delete cascade,
  sender_id uuid not null references auth.users (id) on delete cascade,
  recipient_id uuid not null references auth.users (id) on delete cascade,
  event_type text not null default 'message' check (event_type = 'message'),
  body text not null check (length(body) between 1 and 4000),
  created_at timestamptz not null default now(),
  delivered_at timestamptz not null default now(),
  read_at timestamptz,
  check (sender_id <> recipient_id)
);

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  recipient_id uuid not null references auth.users (id) on delete cascade,
  venue_id text not null references public.venues (id) on delete cascade,
  event_type text not null,
  title text not null,
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  read_at timestamptz
);

create table if not exists public.task_assignments (
  id uuid primary key default gen_random_uuid(),
  venue_id text not null references public.venues (id) on delete cascade,
  volunteer_id uuid not null references auth.users (id) on delete cascade,
  assigned_by uuid not null references auth.users (id) on delete cascade,
  zone_id text,
  event_type text not null default 'task_assignment' check (event_type = 'task_assignment'),
  title text not null check (length(title) between 1 and 160),
  instructions text not null check (length(instructions) between 1 and 2000),
  status text not null default 'Assigned' check (status in ('Assigned', 'Accepted', 'Completed', 'Cancelled')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);

create index if not exists activity_logs_venue_created_idx
  on public.activity_logs (venue_id, created_at desc);
create index if not exists activity_logs_volunteer_created_idx
  on public.activity_logs (volunteer_id, created_at desc);
create index if not exists activity_logs_type_created_idx
  on public.activity_logs (venue_id, event_type, created_at desc);
create index if not exists incident_reports_venue_status_created_idx
  on public.incident_reports (venue_id, status, created_at desc);
create index if not exists crowd_observations_venue_zone_created_idx
  on public.crowd_observations (venue_id, zone_id, created_at desc);
create index if not exists conversations_venue_volunteer_idx
  on public.conversations (venue_id, volunteer_id, updated_at desc);
create index if not exists conversations_committee_idx
  on public.conversations (assigned_committee_id, updated_at desc);
create index if not exists messages_conversation_created_idx
  on public.messages (conversation_id, created_at);
create index if not exists messages_recipient_unread_idx
  on public.messages (recipient_id, created_at desc) where read_at is null;
create index if not exists notifications_recipient_unread_idx
  on public.notifications (recipient_id, created_at desc) where read_at is null;
create index if not exists task_assignments_volunteer_status_idx
  on public.task_assignments (volunteer_id, status, created_at desc);
create index if not exists task_assignments_venue_zone_idx
  on public.task_assignments (venue_id, zone_id, created_at desc);

create or replace function public.current_crowdsentinel_role()
returns text
language sql
stable
as $$
  select auth.jwt() -> 'app_metadata' ->> 'role'
$$;

create or replace function public.current_crowdsentinel_venue()
returns text
language sql
stable
as $$
  select auth.jwt() -> 'app_metadata' ->> 'venue_id'
$$;

alter table public.venues enable row level security;
alter table public.volunteer_status enable row level security;
alter table public.activity_logs enable row level security;
alter table public.incident_reports enable row level security;
alter table public.crowd_observations enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.notifications enable row level security;
alter table public.task_assignments enable row level security;

grant select on public.venues,
  public.volunteer_status,
  public.activity_logs,
  public.incident_reports,
  public.crowd_observations,
  public.conversations,
  public.messages,
  public.notifications,
  public.task_assignments
to authenticated;
grant all on public.venues,
  public.volunteer_status,
  public.activity_logs,
  public.incident_reports,
  public.crowd_observations,
  public.conversations,
  public.messages,
  public.notifications,
  public.task_assignments
to service_role;

drop policy if exists venues_read_assigned_venue on public.venues;
create policy venues_read_assigned_venue on public.venues
for select to authenticated
using (
  id = public.current_crowdsentinel_venue()
  and public.current_crowdsentinel_role() in ('committee', 'volunteer')
);

drop policy if exists volunteer_status_read_authorized on public.volunteer_status;
create policy volunteer_status_read_authorized on public.volunteer_status
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

drop policy if exists activity_logs_read_authorized on public.activity_logs;
create policy activity_logs_read_authorized on public.activity_logs
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

drop policy if exists incident_reports_read_authorized on public.incident_reports;
create policy incident_reports_read_authorized on public.incident_reports
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

drop policy if exists crowd_observations_read_authorized on public.crowd_observations;
create policy crowd_observations_read_authorized on public.crowd_observations
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

drop policy if exists conversations_read_participants on public.conversations;
create policy conversations_read_participants on public.conversations
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    (public.current_crowdsentinel_role() = 'committee'
      and (assigned_committee_id is null or assigned_committee_id = auth.uid()))
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

drop policy if exists messages_read_participants on public.messages;
create policy messages_read_participants on public.messages
for select to authenticated
using (
  exists (
    select 1
    from public.conversations c
    where c.id = messages.conversation_id
      and c.venue_id = public.current_crowdsentinel_venue()
      and (
        (public.current_crowdsentinel_role() = 'committee'
          and (c.assigned_committee_id is null or c.assigned_committee_id = auth.uid()))
        or (public.current_crowdsentinel_role() = 'volunteer' and c.volunteer_id = auth.uid())
      )
  )
);

drop policy if exists notifications_read_recipient on public.notifications;
create policy notifications_read_recipient on public.notifications
for select to authenticated
using (recipient_id = auth.uid() and venue_id = public.current_crowdsentinel_venue());

drop policy if exists task_assignments_read_authorized on public.task_assignments;
create policy task_assignments_read_authorized on public.task_assignments
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (public.current_crowdsentinel_role() = 'volunteer' and volunteer_id = auth.uid())
  )
);

create or replace function public.record_volunteer_event(
  p_volunteer_id uuid,
  p_venue_id text,
  p_event_type text,
  p_details jsonb
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_activity public.activity_logs%rowtype;
  v_committee_id uuid;
begin
  if p_event_type not in (
    'duty_status',
    'incident_report',
    'crowd_observation',
    'blocked_pathway',
    'assistance_request'
  ) then
    raise exception 'Unsupported volunteer event type';
  end if;

  if not exists (
    select 1
    from auth.users u
    where u.id = p_volunteer_id
      and u.raw_app_meta_data ->> 'role' = 'volunteer'
      and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
  ) then
    raise exception 'Volunteer is not assigned to this venue';
  end if;

  insert into public.activity_logs (volunteer_id, venue_id, event_type, details)
  values (p_volunteer_id, p_venue_id, p_event_type, coalesce(p_details, '{}'::jsonb))
  returning * into v_activity;

  if p_event_type = 'duty_status' then
    insert into public.volunteer_status (
      volunteer_id, venue_id, status, assignment, zone_id, event_type, updated_at
    )
    values (
      p_volunteer_id,
      p_venue_id,
      p_details ->> 'status',
      p_details ->> 'assignment',
      p_details ->> 'zone_id',
      p_event_type,
      now()
    )
    on conflict (volunteer_id, venue_id) do update set
      status = excluded.status,
      assignment = coalesce(public.volunteer_status.assignment, excluded.assignment),
      zone_id = coalesce(public.volunteer_status.zone_id, excluded.zone_id),
      event_type = excluded.event_type,
      updated_at = now();
  elsif p_event_type in ('incident_report', 'blocked_pathway') then
    insert into public.incident_reports (
      activity_id, volunteer_id, venue_id, incident_type, severity, location, description
    )
    values (
      v_activity.id,
      p_volunteer_id,
      p_venue_id,
      coalesce(p_details ->> 'incident_type', 'Blocked Pathway'),
      coalesce(p_details ->> 'severity', 'medium'),
      p_details ->> 'location',
      p_details ->> 'description'
    );
  elsif p_event_type = 'crowd_observation' then
    insert into public.crowd_observations (
      activity_id, volunteer_id, venue_id, zone_id,
      observation_type, location, description
    )
    values (
      v_activity.id,
      p_volunteer_id,
      p_venue_id,
      p_details ->> 'zone_id',
      p_details ->> 'observation_type',
      p_details ->> 'location',
      p_details ->> 'description'
    );
  end if;

  for v_committee_id in
    select u.id
    from auth.users u
    where u.raw_app_meta_data ->> 'role' = 'committee'
      and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
  loop
    insert into public.notifications (recipient_id, venue_id, event_type, title, payload)
    values (
      v_committee_id,
      p_venue_id,
      p_event_type,
      case p_event_type
        when 'duty_status' then 'Volunteer duty status changed'
        when 'incident_report' then 'New volunteer incident report'
        when 'crowd_observation' then 'New crowd observation'
        when 'blocked_pathway' then 'Blocked pathway reported'
        else 'Volunteer assistance requested'
      end,
      jsonb_build_object('activity_id', v_activity.id, 'volunteer_id', p_volunteer_id)
    );
  end loop;

  return to_jsonb(v_activity);
end;
$$;

create or replace function public.notify_message_recipient()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_venue_id text;
begin
  update public.conversations
  set updated_at = new.created_at
  where id = new.conversation_id;

  select venue_id into v_venue_id
  from public.conversations
  where id = new.conversation_id;

  insert into public.notifications (recipient_id, venue_id, event_type, title, payload)
  values (
    new.recipient_id,
    v_venue_id,
    'message',
    'New message',
    jsonb_build_object('conversation_id', new.conversation_id, 'message_id', new.id)
  );
  return new;
end;
$$;

create or replace function public.list_crowdsentinel_users(
  p_role text,
  p_venue_id text
)
returns table (
  user_id uuid,
  full_name text,
  zone_id text,
  assignment text
)
language sql
security definer
set search_path = public, pg_temp
as $$
  select
    u.id,
    coalesce(u.raw_user_meta_data ->> 'full_name', p.full_name, 'CrowdSentinel user'),
    u.raw_app_meta_data ->> 'zone_id',
    u.raw_app_meta_data ->> 'assignment'
  from auth.users u
  left join public.profiles p on p.id = u.id
  where u.raw_app_meta_data ->> 'role' = p_role
    and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
$$;

create or replace function public.assign_volunteer_task(
  p_committee_id uuid,
  p_volunteer_id uuid,
  p_venue_id text,
  p_zone_id text,
  p_title text,
  p_instructions text
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_task public.task_assignments%rowtype;
begin
  if not exists (
    select 1 from auth.users u
    where u.id = p_committee_id
      and u.raw_app_meta_data ->> 'role' = 'committee'
      and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
  ) or not exists (
    select 1 from auth.users u
    where u.id = p_volunteer_id
      and u.raw_app_meta_data ->> 'role' = 'volunteer'
      and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
  ) then
    raise exception 'Task participants are not assigned to this venue';
  end if;

  insert into public.task_assignments (
    venue_id, volunteer_id, assigned_by, zone_id, title, instructions
  )
  values (
    p_venue_id, p_volunteer_id, p_committee_id, p_zone_id, p_title, p_instructions
  )
  returning * into v_task;

  insert into public.volunteer_status (
    volunteer_id, venue_id, assignment, zone_id, event_type, updated_at
  )
  values (
    p_volunteer_id, p_venue_id, p_title, p_zone_id, 'task_assignment', now()
  )
  on conflict (volunteer_id, venue_id) do update set
    assignment = excluded.assignment,
    zone_id = coalesce(excluded.zone_id, public.volunteer_status.zone_id),
    event_type = excluded.event_type,
    updated_at = now();

  insert into public.notifications (recipient_id, venue_id, event_type, title, payload)
  values (
    p_volunteer_id,
    p_venue_id,
    'task_assignment',
    'New task assignment',
    jsonb_build_object('task_id', v_task.id, 'title', v_task.title, 'zone_id', v_task.zone_id)
  );
  return to_jsonb(v_task);
end;
$$;

create or replace function public.update_volunteer_task_status(
  p_task_id uuid,
  p_user_id uuid,
  p_venue_id text,
  p_status text
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_task public.task_assignments%rowtype;
  v_recipient_id uuid;
begin
  if p_status not in ('Accepted', 'Completed', 'Cancelled') then
    raise exception 'Unsupported task status';
  end if;

  update public.task_assignments t
  set status = p_status,
      updated_at = now(),
      completed_at = case when p_status = 'Completed' then now() else null end
  where t.id = p_task_id
    and t.venue_id = p_venue_id
    and (
      (
        t.volunteer_id = p_user_id
        and p_status in ('Accepted', 'Completed')
        and exists (
          select 1 from auth.users u
          where u.id = p_user_id
            and u.raw_app_meta_data ->> 'role' = 'volunteer'
            and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
        )
      )
      or (
        t.assigned_by = p_user_id
        and p_status = 'Cancelled'
        and exists (
          select 1 from auth.users u
          where u.id = p_user_id
            and u.raw_app_meta_data ->> 'role' = 'committee'
            and u.raw_app_meta_data ->> 'venue_id' = p_venue_id
        )
      )
    )
  returning t.* into v_task;

  if not found then
    return null;
  end if;

  v_recipient_id := case
    when p_user_id = v_task.volunteer_id then v_task.assigned_by
    else v_task.volunteer_id
  end;
  insert into public.notifications (recipient_id, venue_id, event_type, title, payload)
  values (
    v_recipient_id,
    p_venue_id,
    'task_status',
    'Task status updated',
    jsonb_build_object('task_id', v_task.id, 'status', v_task.status, 'title', v_task.title)
  );
  return to_jsonb(v_task);
end;
$$;

drop trigger if exists messages_notify_recipient on public.messages;
create trigger messages_notify_recipient
after insert on public.messages
for each row execute function public.notify_message_recipient();

revoke all on function public.record_volunteer_event(uuid, text, text, jsonb) from public, anon, authenticated;
grant execute on function public.record_volunteer_event(uuid, text, text, jsonb) to service_role;
revoke all on function public.list_crowdsentinel_users(text, text) from public, anon, authenticated;
grant execute on function public.list_crowdsentinel_users(text, text) to service_role;
revoke all on function public.assign_volunteer_task(uuid, uuid, text, text, text, text) from public, anon, authenticated;
grant execute on function public.assign_volunteer_task(uuid, uuid, text, text, text, text) to service_role;
revoke all on function public.update_volunteer_task_status(uuid, uuid, text, text) from public, anon, authenticated;
grant execute on function public.update_volunteer_task_status(uuid, uuid, text, text) to service_role;

do $$
declare
  v_table text;
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    foreach v_table in array array[
      'volunteer_status',
      'activity_logs',
      'incident_reports',
      'crowd_observations',
      'conversations',
      'messages',
      'notifications',
      'task_assignments'
    ]
    loop
      if not exists (
        select 1
        from pg_publication_tables
        where pubname = 'supabase_realtime'
          and schemaname = 'public'
          and tablename = v_table
      ) then
        execute format('alter publication supabase_realtime add table public.%I', v_table);
      end if;
    end loop;
  end if;
end;
$$;
