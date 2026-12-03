-- ---------------------------------------------------------------------------
-- NCI 0001 — Extensions, identity and authorisation helpers
--
-- Supabase provides the auth schema, the anon/authenticated/service_role
-- roles, and the extensions schema. PostGIS is installed into `extensions`,
-- which Supabase includes on the default search_path.
-- ---------------------------------------------------------------------------

begin;

create schema if not exists extensions;

create extension if not exists pgcrypto with schema extensions;
create extension if not exists postgis with schema extensions;

grant usage on schema extensions to anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- Roles
--
-- `member` is a registered public user. Institutional roles are deliberately
-- separated: analysts can explore, managers can publish and approve, and only
-- system administrators can change users, source configuration or audit data.
-- ---------------------------------------------------------------------------

create type public.app_role as enum (
  'member',
  'institutional_analyst',
  'institutional_manager',
  'system_admin'
);

create type public.permission_category as enum (
  'data',
  'analysis',
  'models',
  'reporting',
  'administration'
);

-- ---------------------------------------------------------------------------
-- Profiles — one row per Supabase auth user, never created client-side.
-- ---------------------------------------------------------------------------

create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  display_name text,
  organisation text,
  role public.app_role not null default 'member',
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint profiles_display_name_length
    check (display_name is null or char_length(display_name) between 1 and 120),
  constraint profiles_organisation_length
    check (organisation is null or char_length(organisation) between 1 and 160)
);

comment on table public.profiles is
  'Application profile for each auth user. Role escalation is blocked by RLS policy and a trigger.';

create index profiles_role_idx on public.profiles (role);

-- ---------------------------------------------------------------------------
-- Permission catalogue
-- ---------------------------------------------------------------------------

create table public.permissions (
  code text primary key,
  description text not null,
  category public.permission_category not null,
  constraint permissions_code_format check (code ~ '^[a-z_]+(\.[a-z_]+)+$')
);

create table public.role_permissions (
  role public.app_role not null,
  permission_code text not null references public.permissions (code) on delete cascade,
  primary key (role, permission_code)
);

insert into public.permissions (code, description, category) values
  ('dataset.read',      'Read dataset metadata and approved products',            'data'),
  ('dataset.upload',    'Register datasets and upload dataset files',            'data'),
  ('dataset.approve',   'Approve or reject dataset versions for use',            'data'),
  ('ingestion.manage',  'Operate and retry ingestion jobs',                      'data'),
  ('analysis.advanced', 'Use institutional analysis and comparison tools',       'analysis'),
  ('model.read',        'Read model versions and evaluation results',            'models'),
  ('model.train',       'Run training and evaluation experiments',               'models'),
  ('model.approve',     'Approve, deploy and roll back model versions',          'models'),
  ('risk.publish',      'Publish or withdraw climate risk assessments',          'reporting'),
  ('user.manage',       'Manage users, roles and account status',               'administration'),
  ('system.audit',      'Read audit records and system configuration',          'administration')
on conflict (code) do nothing;

insert into public.role_permissions (role, permission_code) values
  ('member', 'dataset.read'),
  ('member', 'model.read'),
  ('institutional_analyst', 'dataset.read'),
  ('institutional_analyst', 'model.read'),
  ('institutional_analyst', 'analysis.advanced'),
  ('institutional_manager', 'dataset.read'),
  ('institutional_manager', 'model.read'),
  ('institutional_manager', 'analysis.advanced'),
  ('institutional_manager', 'dataset.upload'),
  ('institutional_manager', 'ingestion.manage'),
  ('institutional_manager', 'model.train'),
  ('institutional_manager', 'risk.publish')
on conflict do nothing;

-- A system administrator holds every permission. New permissions added in
-- later migrations must be granted explicitly.
insert into public.role_permissions (role, permission_code)
select 'system_admin', code from public.permissions
on conflict do nothing;

-- ---------------------------------------------------------------------------
-- Authorisation helpers
--
-- SECURITY DEFINER so that policies can consult profiles without recursing
-- through profiles' own RLS policies.
-- ---------------------------------------------------------------------------

create or replace function public.current_app_role()
returns public.app_role
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select coalesce(
    (select p.role from public.profiles p where p.id = auth.uid() and p.is_active),
    'member'::public.app_role
  );
$$;

create or replace function public.is_staff()
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1
    from public.profiles p
    where p.id = auth.uid()
      and p.is_active
      and p.role in ('institutional_analyst', 'institutional_manager', 'system_admin')
  );
$$;

create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1
    from public.profiles p
    where p.id = auth.uid()
      and p.is_active
      and p.role = 'system_admin'
  );
$$;

create or replace function public.has_permission(permission text)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1
    from public.profiles p
    join public.role_permissions rp on rp.role = p.role
    where p.id = auth.uid()
      and p.is_active
      and rp.permission_code = permission
  );
$$;

grant execute on function public.current_app_role() to anon, authenticated, service_role;
grant execute on function public.is_staff() to anon, authenticated, service_role;
grant execute on function public.is_admin() to anon, authenticated, service_role;
grant execute on function public.has_permission(text) to anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- Common trigger
-- ---------------------------------------------------------------------------

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

-- Prevent a signed-in user from changing their own role through a direct
-- UPDATE, independently of the RLS policy. Service-role and administrative
-- changes run with auth.uid() null or an admin profile and are unaffected.
create or replace function public.guard_profile_role()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  if new.role is distinct from old.role and auth.uid() is not null and not public.is_admin() then
    raise exception 'Only a system administrator may change a profile role';
  end if;
  return new;
end;
$$;

create trigger profiles_guard_role
  before update on public.profiles
  for each row execute function public.guard_profile_role();

commit;
