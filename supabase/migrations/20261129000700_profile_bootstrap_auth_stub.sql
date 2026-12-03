-- ---------------------------------------------------------------------------
-- NCI 0019 — Bootstrap function tolerant of auth.users variants
--
-- Migration 0018 read `new.raw_user_meta_data` directly. That column exists on
-- Supabase's real auth.users, but not on the reduced `auth.users` stub used by
-- the project-local cluster and by scripts/verify-schema.sh. On those databases
-- the trigger raised "record new has no field raw_user_meta_data" and the insert
-- that creates an account failed.
--
-- Reading the record as JSON removes the dependency on the column set: the
-- provider metadata is used when present, and the email local part is used when
-- it is absent. The trigger, the default member role and the pushback against
-- role escalation are unchanged.
-- ---------------------------------------------------------------------------

begin;

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_meta jsonb;
  v_display_name text;
begin
  v_meta := coalesce(to_jsonb(new) -> 'raw_user_meta_data', '{}'::jsonb);

  -- Prefer a name the identity provider already collected. The column allows
  -- null or 1..120 characters, so empty strings are normalised to null.
  v_display_name := nullif(
    btrim(
      coalesce(
        v_meta ->> 'display_name',
        v_meta ->> 'full_name',
        v_meta ->> 'name',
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

commit;
