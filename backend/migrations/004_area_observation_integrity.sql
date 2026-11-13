alter table public.crowd_observations
  add column if not exists area_id text;

do $$
declare
  v_actual_type text;
  v_constraint_definition text;
  v_normalized_definition text;
  v_invalid_count bigint;
  v_invalid_ids text[];
  v_venue_area_key_exists boolean;
begin
  select format_type(a.atttypid, a.atttypmod)
  into v_actual_type
  from pg_attribute a
  where a.attrelid = 'public.crowd_observations'::regclass
    and a.attname = 'area_id'
    and a.attnum > 0
    and not a.attisdropped;
  if v_actual_type is null
    or (
      v_actual_type <> 'text'
      and v_actual_type not like 'character varying%'
    )
  then
    raise exception 'crowd_observations.area_id must be text; found %',
      coalesce(v_actual_type, 'missing column');
  end if;

  select exists (
    select 1
    from pg_constraint c
    where c.conrelid = 'public.venue_areas'::regclass
      and c.contype in ('p', 'u')
      and c.conkey = array[
        (
          select a.attnum
          from pg_attribute a
          where a.attrelid = 'public.venue_areas'::regclass
            and a.attname = 'venue_id'
            and not a.attisdropped
        ),
        (
          select a.attnum
          from pg_attribute a
          where a.attrelid = 'public.venue_areas'::regclass
            and a.attname = 'id'
            and not a.attisdropped
        )
      ]::smallint[]
  )
  into v_venue_area_key_exists;
  if not v_venue_area_key_exists then
    raise exception 'public.venue_areas must have a unique key on (venue_id, id) before applying area observation integrity';
  end if;

  select pg_get_constraintdef(c.oid)
  into v_constraint_definition
  from pg_constraint c
  where c.conrelid = 'public.crowd_observations'::regclass
    and c.conname = 'crowd_observations_count_requires_area_check';
  if v_constraint_definition is null then
    alter table public.crowd_observations
      add constraint crowd_observations_count_requires_area_check
      check (observed_count is null or area_id is not null)
      not valid;
  elsif position('observed_count' in lower(v_constraint_definition)) = 0
    or position('area_id' in lower(v_constraint_definition)) = 0
    or position('or' in lower(v_constraint_definition)) = 0
  then
    raise exception 'Existing crowd_observations_count_requires_area_check has an unexpected definition: %',
      v_constraint_definition;
  end if;

  select pg_get_constraintdef(c.oid)
  into v_constraint_definition
  from pg_constraint c
  where c.conrelid = 'public.crowd_observations'::regclass
    and c.conname = 'crowd_observations_verified_area_check';
  if v_constraint_definition is null then
    alter table public.crowd_observations
      add constraint crowd_observations_verified_area_check
      check (verification_status <> 'verified' or area_id is not null)
      not valid;
  elsif position('verification_status' in lower(v_constraint_definition)) = 0
    or position('verified' in lower(v_constraint_definition)) = 0
    or position('area_id' in lower(v_constraint_definition)) = 0
    or position('or' in lower(v_constraint_definition)) = 0
  then
    raise exception 'Existing crowd_observations_verified_area_check has an unexpected definition: %',
      v_constraint_definition;
  end if;

  select pg_get_constraintdef(c.oid)
  into v_constraint_definition
  from pg_constraint c
  where c.conrelid = 'public.crowd_observations'::regclass
    and c.conname = 'crowd_observations_venue_area_fkey';
  if v_constraint_definition is null then
    alter table public.crowd_observations
      add constraint crowd_observations_venue_area_fkey
      foreign key (venue_id, area_id)
      references public.venue_areas (venue_id, id)
      not valid;
  else
    v_normalized_definition := regexp_replace(
      lower(v_constraint_definition),
      '[[:space:]]',
      '',
      'g'
    );
    if position('foreignkey(venue_id,area_id)' in v_normalized_definition) = 0
      or (
        position('referencespublic.venue_areas(venue_id,id)' in v_normalized_definition) = 0
        and position('referencesvenue_areas(venue_id,id)' in v_normalized_definition) = 0
      )
    then
      raise exception 'Existing crowd_observations_venue_area_fkey has an unexpected definition: %',
        v_constraint_definition;
    end if;
  end if;

  select count(*), (array_agg(o.id::text order by o.created_at desc))[1:20]
  into v_invalid_count, v_invalid_ids
  from public.crowd_observations o
  where (o.observed_count is not null and o.area_id is null)
    or (
      o.area_id is not null
      and not exists (
        select 1
        from public.venue_areas a
        where a.venue_id = o.venue_id
          and a.id = o.area_id
      )
    );
  if v_invalid_count > 0 then
    raise warning 'crowd_observations has % area-integrity issue(s); first observation IDs: %',
      v_invalid_count, v_invalid_ids;
  else
    alter table public.crowd_observations
      validate constraint crowd_observations_count_requires_area_check;
    alter table public.crowd_observations
      validate constraint crowd_observations_verified_area_check;
    alter table public.crowd_observations
      validate constraint crowd_observations_venue_area_fkey;
  end if;
end
$$;

drop policy if exists crowd_observations_assigned_area_guard
  on public.crowd_observations;
create policy crowd_observations_assigned_area_guard
on public.crowd_observations
as restrictive
for select to authenticated
using (
  venue_id = public.current_crowdsentinel_venue()
  and (
    public.current_crowdsentinel_role() = 'committee'
    or (
      public.current_crowdsentinel_role() = 'volunteer'
      and volunteer_id = auth.uid()
      and (
        area_id = coalesce(
          (
            select nullif(btrim(vs.zone_id), '')
            from public.volunteer_status vs
            where vs.volunteer_id = auth.uid()
              and vs.venue_id = public.current_crowdsentinel_venue()
            limit 1
          ),
          nullif(btrim(auth.jwt() -> 'app_metadata' ->> 'zone_id'), '')
        )
        or (
          area_id is null
          and observed_count is null
          and zone_id = coalesce(
            (
              select nullif(btrim(vs.zone_id), '')
              from public.volunteer_status vs
              where vs.volunteer_id = auth.uid()
                and vs.venue_id = public.current_crowdsentinel_venue()
              limit 1
            ),
            nullif(btrim(auth.jwt() -> 'app_metadata' ->> 'zone_id'), '')
          )
        )
      )
    )
  )
);

create index if not exists crowd_observations_verified_venue_area_created_idx
  on public.crowd_observations (venue_id, area_id, created_at desc)
  where verification_status = 'verified';
