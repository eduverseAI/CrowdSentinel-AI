-- CrowdSentinel Supabase schema inspection.
-- Every executable statement in this file is a SELECT. It reads schema
-- metadata and aggregate planner statistics only; it does not read user rows.
-- Run in the Supabase SQL editor or another PostgreSQL client connected to
-- the intended project. The connected role must be allowed to inspect the
-- catalogs; restricted visibility is reported as missing metadata, not proof
-- that an object is absent.

-- 1. Expected relations and whether PostgreSQL can resolve them.
with expected(schema_name, table_name, migration) as (
  values
    ('public', 'venues', '001'),
    ('public', 'volunteer_status', '001'),
    ('public', 'activity_logs', '001'),
    ('public', 'incident_reports', '001'),
    ('public', 'crowd_observations', '001, 003, 004'),
    ('public', 'conversations', '001'),
    ('public', 'messages', '001'),
    ('public', 'notifications', '001'),
    ('public', 'task_assignments', '001'),
    ('public', 'profiles', '002 prerequisite'),
    ('public', 'venue_areas', '003'),
    ('auth', 'users', 'Supabase Auth prerequisite')
)
select
  e.migration,
  e.schema_name,
  e.table_name,
  to_regclass(format('%I.%I', e.schema_name, e.table_name)) is not null
    as relation_resolves,
  t.table_type
from expected e
left join information_schema.tables t
  on t.table_schema = e.schema_name
  and t.table_name = e.table_name
order by e.schema_name, e.table_name;

-- 2. Existing column names and data types. Defaults and row contents are
-- intentionally omitted.
select
  c.table_schema,
  c.table_name,
  c.ordinal_position,
  c.column_name,
  c.data_type,
  c.udt_name,
  c.is_nullable
from information_schema.columns c
where (c.table_schema = 'public' and c.table_name in (
    'venues',
    'volunteer_status',
    'activity_logs',
    'incident_reports',
    'crowd_observations',
    'conversations',
    'messages',
    'notifications',
    'task_assignments',
    'profiles',
    'venue_areas'
  ))
  or (c.table_schema = 'auth' and c.table_name = 'users')
order by c.table_schema, c.table_name, c.ordinal_position;

-- 3. Compatibility check for columns required by migrations and the
-- authenticated volunteer assignment path. Missing tables/columns are shown
-- explicitly. This reports structure only, never metadata or user values.
with expected(schema_name, table_name, column_name, expected_type) as (
  values
    ('public', 'venues', 'id', 'text'),
    ('public', 'venues', 'name', 'text'),
    ('public', 'volunteer_status', 'volunteer_id', 'uuid'),
    ('public', 'volunteer_status', 'venue_id', 'text'),
    ('public', 'volunteer_status', 'assignment', 'text'),
    ('public', 'volunteer_status', 'zone_id', 'text'),
    ('public', 'crowd_observations', 'volunteer_id', 'uuid'),
    ('public', 'crowd_observations', 'venue_id', 'text'),
    ('public', 'crowd_observations', 'zone_id', 'text'),
    ('public', 'crowd_observations', 'area_id', 'text'),
    ('public', 'crowd_observations', 'observed_count', 'integer'),
    ('public', 'crowd_observations', 'source', 'text'),
    ('public', 'crowd_observations', 'verification_status', 'text'),
    ('public', 'venue_areas', 'venue_id', 'text'),
    ('public', 'venue_areas', 'id', 'text'),
    ('public', 'venue_areas', 'name', 'text'),
    ('public', 'venue_areas', 'area_m2', 'numeric'),
    ('public', 'profiles', 'id', 'uuid'),
    ('auth', 'users', 'id', 'uuid'),
    ('auth', 'users', 'raw_app_meta_data', 'jsonb')
)
select
  e.schema_name,
  e.table_name,
  e.column_name,
  e.expected_type,
  c.data_type as actual_type,
  c.udt_name as actual_udt_name,
  case
    when c.column_name is null then 'MISSING'
    when e.expected_type = 'text'
      and c.data_type in ('text', 'character varying') then 'PRESENT'
    when e.expected_type = 'numeric'
      and c.data_type = 'numeric' then 'PRESENT'
    when e.expected_type = c.data_type then 'PRESENT'
    else 'TYPE MISMATCH'
  end as compatibility
from expected e
left join information_schema.columns c
  on c.table_schema = e.schema_name
  and c.table_name = e.table_name
  and c.column_name = e.column_name
order by e.schema_name, e.table_name, e.column_name;

-- 4. Primary keys, foreign keys, unique constraints and checks for the
-- CrowdSentinel tables. Definitions are SQL expressions, not stored values.
select
  ns.nspname as schema_name,
  tbl.relname as table_name,
  con.conname as constraint_name,
  case con.contype
    when 'p' then 'PRIMARY KEY'
    when 'f' then 'FOREIGN KEY'
    when 'u' then 'UNIQUE'
    when 'c' then 'CHECK'
    when 'x' then 'EXCLUSION'
    else con.contype::text
  end as constraint_type,
  case
    when con.contype in ('p', 'f', 'u') then (
      select string_agg(att.attname, ', ' order by key_col.ordinality)
      from unnest(con.conkey) with ordinality as key_col(attnum, ordinality)
      join pg_attribute att
        on att.attrelid = tbl.oid
        and att.attnum = key_col.attnum
    )
  end as constrained_columns,
  case when con.contype = 'f' then ref_ns.nspname end
    as referenced_schema,
  case when con.contype = 'f' then ref_tbl.relname end
    as referenced_table,
  case when con.contype = 'f' then (
    select string_agg(att.attname, ', ' order by ref_col.ordinality)
    from unnest(con.confkey) with ordinality as ref_col(attnum, ordinality)
    join pg_attribute att
      on att.attrelid = ref_tbl.oid
      and att.attnum = ref_col.attnum
  ) end as referenced_columns,
  con.convalidated as constraint_validated,
  pg_get_constraintdef(con.oid, true) as definition
from pg_constraint con
join pg_class tbl on tbl.oid = con.conrelid
join pg_namespace ns on ns.oid = tbl.relnamespace
left join pg_class ref_tbl on ref_tbl.oid = con.confrelid
left join pg_namespace ref_ns on ref_ns.oid = ref_tbl.relnamespace
where ns.nspname = 'public'
  and tbl.relname in (
    'venues',
    'volunteer_status',
    'activity_logs',
    'incident_reports',
    'crowd_observations',
    'conversations',
    'messages',
    'notifications',
    'task_assignments',
    'profiles',
    'venue_areas'
  )
order by ns.nspname, tbl.relname, constraint_type, con.conname;

-- 5. RLS enablement, FORCE RLS, and authenticated/service-role SELECT grants.
with expected(schema_name, table_name) as (
  values
    ('public', 'venues'),
    ('public', 'volunteer_status'),
    ('public', 'activity_logs'),
    ('public', 'incident_reports'),
    ('public', 'crowd_observations'),
    ('public', 'conversations'),
    ('public', 'messages'),
    ('public', 'notifications'),
    ('public', 'task_assignments'),
    ('public', 'profiles'),
    ('public', 'venue_areas')
)
select
  e.schema_name,
  e.table_name,
  coalesce(cls.relrowsecurity, false) as rls_enabled,
  coalesce(cls.relforcerowsecurity, false) as force_rls,
  case
    when cls.oid is null then null
    else has_table_privilege('authenticated', cls.oid, 'SELECT')
  end as authenticated_has_select,
  case
    when cls.oid is null then null
    else has_table_privilege('service_role', cls.oid, 'SELECT')
  end as service_role_has_select,
  coalesce(policy_counts.policy_count, 0) as policy_count
from expected e
left join pg_namespace ns on ns.nspname = e.schema_name
left join pg_class cls
  on cls.relnamespace = ns.oid
  and cls.relname = e.table_name
  and cls.relkind in ('r', 'p', 'v', 'm', 'f')
left join (
  select schemaname, tablename, count(*) as policy_count
  from pg_policies
  where schemaname = 'public'
  group by schemaname, tablename
) policy_counts
  on policy_counts.schemaname = e.schema_name
  and policy_counts.tablename = e.table_name
order by e.schema_name, e.table_name;

-- 6. Policy expressions and target roles. Review crowd_observations and
-- profiles policies for venue, assigned-area, role and self-access conditions.
select
  p.schemaname as schema_name,
  p.tablename as table_name,
  p.policyname,
  p.permissive,
  p.roles,
  p.cmd as command,
  p.qual as using_expression,
  p.with_check as check_expression
from pg_policies p
where p.schemaname = 'public'
  and p.tablename in (
    'venues',
    'volunteer_status',
    'activity_logs',
    'incident_reports',
    'crowd_observations',
    'conversations',
    'messages',
    'notifications',
    'task_assignments',
    'profiles',
    'venue_areas'
  )
order by p.tablename, p.policyname;

-- 7. Approximate row statistics only; no table rows are read. n_live_tup and
-- reltuples may be stale or zero before ANALYZE, so this is not an exact count.
select
  cls.relname as table_name,
  greatest(coalesce(stats.n_live_tup, 0), 0) as approximate_live_rows,
  stats.last_analyze,
  stats.last_autoanalyze,
  case
    when stats.n_live_tup is null or stats.last_analyze is null
      then 'Estimate may be stale; inspect only after confirming relation exists.'
    else 'Approximate planner statistics; not an exact row count.'
  end as interpretation
from pg_class cls
join pg_namespace ns on ns.oid = cls.relnamespace
left join pg_stat_user_tables stats
  on stats.relid = cls.oid
where ns.nspname = 'public'
  and cls.relname in ('crowd_observations', 'venue_areas', 'volunteer_status')
  and cls.relkind in ('r', 'p')
order by cls.relname;

-- 8. Realtime publication membership for tables migration 001 registers.
select
  pt.schemaname as schema_name,
  pt.tablename as table_name,
  pt.pubname as publication_name
from pg_publication_tables pt
where pt.schemaname = 'public'
  and pt.tablename in (
    'volunteer_status',
    'activity_logs',
    'incident_reports',
    'crowd_observations',
    'conversations',
    'messages',
    'notifications',
    'task_assignments'
  )
order by pt.pubname, pt.tablename;
