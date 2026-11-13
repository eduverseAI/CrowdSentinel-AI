create table if not exists public.venue_areas (
  venue_id text not null references public.venues (id) on delete cascade,
  id text not null,
  name text not null,
  area_m2 numeric,
  updated_at timestamptz not null default now(),
  primary key (venue_id, id)
);

alter table public.venue_areas enable row level security;
revoke all on public.venue_areas from public, anon, authenticated;
grant all on public.venue_areas to service_role;

alter table public.crowd_observations
  add column if not exists observed_count integer;
alter table public.crowd_observations
  add column if not exists source text;
alter table public.crowd_observations
  add column if not exists verification_status text default 'unverified';
alter table public.crowd_observations
  alter column verification_status set default 'unverified';

do $$
declare
  v_actual_type text;
  v_constraint record;
  v_constraint_definition text;
  v_invalid_count bigint;
  v_invalid_ids text[];
begin
  for v_constraint in
    select *
    from (values
      ('venue_areas', 'venue_id', 'text'),
      ('venue_areas', 'id', 'text'),
      ('venue_areas', 'area_m2', 'numeric'),
      ('venue_areas', 'name', 'text'),
      ('crowd_observations', 'observed_count', 'integer'),
      ('crowd_observations', 'source', 'text'),
      ('crowd_observations', 'verification_status', 'text')
    ) as expected(table_name, column_name, expected_type)
  loop
    select format_type(a.atttypid, a.atttypmod)
    into v_actual_type
    from pg_attribute a
    where a.attrelid = format('public.%I', v_constraint.table_name)::regclass
      and a.attname = v_constraint.column_name
      and a.attnum > 0
      and not a.attisdropped;

    if v_actual_type is null
      or (
        v_actual_type <> v_constraint.expected_type
        and not (
          v_constraint.expected_type = 'text'
          and v_actual_type like 'character varying%'
        )
        and not (
          v_constraint.expected_type = 'numeric'
          and v_actual_type like 'numeric%'
        )
      )
    then
      raise exception 'public.%.% must be %; found %',
        v_constraint.table_name,
        v_constraint.column_name,
        v_constraint.expected_type,
        coalesce(v_actual_type, 'missing column');
    end if;
  end loop;

  for v_constraint in
    select *
    from (values
      (
        'venue_areas',
        'venue_areas_name_not_blank_check',
        'check (name is not null and length(trim(name)) > 0)',
        array['name', 'is not null', 'length', '>']::text[]
      ),
      (
        'venue_areas',
        'venue_areas_area_m2_positive_check',
        'check (area_m2 is null or (area_m2::text not in (''NaN'', ''Infinity'', ''-Infinity'') and area_m2 > 0))',
        array['area_m2', 'nan', 'infinity', '>']::text[]
      ),
      (
        'crowd_observations',
        'crowd_observations_count_nonnegative_check',
        'check (observed_count is null or observed_count >= 0)',
        array['observed_count', '>=', '0']::text[]
      ),
      (
        'crowd_observations',
        'crowd_observations_source_not_blank_check',
        'check (source is null or length(trim(source)) > 0)',
        array['source', 'length', '>']::text[]
      ),
      (
        'crowd_observations',
        'crowd_observations_verification_status_check',
        'check (verification_status is not null and verification_status in (''unverified'', ''verified'', ''rejected''))',
        array['verification_status', 'unverified', 'verified', 'rejected']::text[]
      ),
      (
        'crowd_observations',
        'crowd_observations_verified_data_complete_check',
        'check (verification_status <> ''verified'' or (observed_count is not null and source is not null and length(trim(source)) > 0))',
        array['verification_status', 'verified', 'observed_count', 'source', 'trim']::text[]
      )
    ) as expected(table_name, constraint_name, definition, required_tokens)
  loop
    select pg_get_constraintdef(c.oid)
    into v_constraint_definition
    from pg_constraint c
    where c.conrelid = format('public.%I', v_constraint.table_name)::regclass
      and c.conname = v_constraint.constraint_name;

    if v_constraint_definition is null then
      execute format(
        'alter table public.%I add constraint %I %s not valid',
        v_constraint.table_name,
        v_constraint.constraint_name,
        v_constraint.definition
      );
    elsif exists (
      select 1
      from unnest(v_constraint.required_tokens) token
      where position(lower(token) in lower(v_constraint_definition)) = 0
    ) then
      raise exception 'Existing constraint public.%.% does not match the required validation: %',
        v_constraint.table_name,
        v_constraint.constraint_name,
        v_constraint_definition;
    end if;
  end loop;

  select count(*), (array_agg(id::text order by id))[1:20]
  into v_invalid_count, v_invalid_ids
  from public.venue_areas
  where length(trim(name)) = 0
    or name is null
    or (
      area_m2 is not null
      and (
        area_m2::text in ('NaN', 'Infinity', '-Infinity')
        or area_m2 <= 0
      )
    );
  if v_invalid_count > 0 then
    raise warning 'venue_areas has % invalid row(s); first IDs: %',
      v_invalid_count, v_invalid_ids;
  else
    alter table public.venue_areas
      validate constraint venue_areas_name_not_blank_check;
    alter table public.venue_areas
      validate constraint venue_areas_area_m2_positive_check;
  end if;

  select count(*), (array_agg(id::text order by id))[1:20]
  into v_invalid_count, v_invalid_ids
  from public.crowd_observations
  where (observed_count is not null and observed_count < 0)
    or (source is not null and length(trim(source)) = 0)
    or verification_status is null
    or verification_status not in ('unverified', 'verified', 'rejected')
    or (
      verification_status = 'verified'
      and (
        observed_count is null
        or source is null
        or length(trim(source)) = 0
      )
    );
  if v_invalid_count > 0 then
    raise warning 'crowd_observations has % invalid row(s); first IDs: %',
      v_invalid_count, v_invalid_ids;
  else
    alter table public.crowd_observations
      validate constraint crowd_observations_count_nonnegative_check;
    alter table public.crowd_observations
      validate constraint crowd_observations_source_not_blank_check;
    alter table public.crowd_observations
      validate constraint crowd_observations_verification_status_check;
    alter table public.crowd_observations
      validate constraint crowd_observations_verified_data_complete_check;
  end if;
end
$$;

create index if not exists crowd_observations_verified_area_created_idx
  on public.crowd_observations (venue_id, zone_id, created_at desc)
  where verification_status = 'verified';
