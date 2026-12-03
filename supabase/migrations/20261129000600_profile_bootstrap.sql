-- ---------------------------------------------------------------------------
-- NCI 0018 — Profile bootstrap for new auth users
--
-- `profiles` is documented as one row per Supabase auth user, but no earlier
-- migration created that row. A user who signed in or was invited therefore had
-- no profile: `getAdminIdentity()` reported "inactive or has no NCI profile" and
-- every role/permission helper treated them as a default member by fallback.
--
-- This migration closes that gap. The trigger inserts the default `member`
-- profile after GoTrue creates the auth user. It never grants a role above the
-- column default, and it is SECURITY DEFINER so RLS on `profiles` (which has no
-- insert policy for an anonymous session) cannot block bootstrap.
--
-- Role elevation stays where it was: `profiles_guard_role` plus the admin-only
-- update path. No default administrator is created here or anywhere else.
-- ---------------------------------------------------------------------------

begin;

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_display_name text;
begin
  -- Prefer a name the identity provider already collected. The column allows
  -- null or 1..120 characters, so empty strings are normalised to null.
  v_display_name := nullif(
    btrim(
      coalesce(
        new.raw_user_meta_data ->> 'display_name',
        new.raw_user_meta_data ->> 'full_name',
        new.raw_user_meta_data ->> 'name',
        ''
      )
    ),
    ''
  );

  if v_display_name is null then
    v_display_name := nullif(split_part(coalesce(new.email, ''), '@', 1), '');
  end if;

  if v_display_name is not null then
    v_display_name := left(v_display_name, 120);
  end if;

  insert into public.profiles (id, display_name)
  values (new.id, v_display_name)
  on conflict (id) do nothing;

  return new;
end;
$$;

comment on function public.handle_new_auth_user() is
  'Creates the default member profile for a new auth user. Never grants a role above member.';

drop trigger if exists on_auth_user_created on auth.users;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_auth_user();

-- Existing auth users without a profile get one too, so the invariant holds for
-- accounts created before this migration. No role or name is invented beyond a
-- null display name.
insert into public.profiles (id)
select u.id
from auth.users u
where not exists (select 1 from public.profiles p where p.id = u.id)
on conflict (id) do nothing;

commit;
