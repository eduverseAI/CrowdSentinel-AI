alter table public.profiles enable row level security;

grant select on public.profiles to authenticated;
grant all on public.profiles to service_role;

drop policy if exists profiles_read_crowdsentinel_self on public.profiles;
create policy profiles_read_crowdsentinel_self on public.profiles
for select to authenticated
using (id = auth.uid());
