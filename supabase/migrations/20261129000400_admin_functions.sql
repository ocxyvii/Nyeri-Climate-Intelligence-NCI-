-- ---------------------------------------------------------------------------
-- NCI 0016 — Transactional model promotion
--
-- The web administration route calls this function through the service-role
-- client after its own server-side administrator check. EXECUTE is not granted
-- to anon or authenticated, so a browser cannot promote a model through
-- PostgREST even if it guesses the RPC name.
-- ---------------------------------------------------------------------------

begin;

create or replace function public.promote_model_version(
  p_model_version_id uuid,
  p_to_status public.model_lifecycle_status,
  p_actor_id uuid,
  p_actor_label text,
  p_rationale text,
  p_retire_current boolean default false
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  current_row public.model_versions%rowtype;
  evaluation_count integer;
  snapshot jsonb;
  promoted jsonb;
  retired_id uuid;
begin
  if p_actor_id is null or not exists (select 1 from auth.users where id = p_actor_id) then
    raise exception 'A valid accountable auth user is required for model promotion'
      using errcode = '23514';
  end if;
  if p_rationale is null or length(trim(p_rationale)) < 10 then
    raise exception 'A written rationale of at least 10 characters is required'
      using errcode = '23514';
  end if;

  select * into current_row
  from public.model_versions
  where id = p_model_version_id
  for update;

  if not found then
    raise exception 'Model version not found' using errcode = 'P0002';
  end if;

  if p_to_status not in ('approved', 'deployed', 'retired', 'rejected') then
    raise exception 'Unsupported promotion target %', p_to_status using errcode = '23514';
  end if;

  if not (
    (current_row.status = 'evaluating' and p_to_status in ('approved', 'rejected'))
    or (current_row.status = 'approved' and p_to_status in ('deployed', 'rejected', 'retired'))
    or (current_row.status = 'deployed' and p_to_status = 'retired')
  ) then
    raise exception 'Invalid model transition % -> %', current_row.status, p_to_status
      using errcode = '23514';
  end if;

  select count(*) into evaluation_count
  from public.model_evaluations
  where model_version_id = p_model_version_id;

  if p_to_status in ('approved', 'deployed') and evaluation_count = 0 then
    raise exception 'Model has no stored evaluation rows' using errcode = '23514';
  end if;

  select coalesce(jsonb_agg(to_jsonb(e)), '[]'::jsonb) into snapshot
  from public.model_evaluations e
  where e.model_version_id = p_model_version_id;

  if p_retire_current and p_to_status = 'deployed' then
    update public.model_versions
       set status = 'retired', retired_at = now()
     where model_key = current_row.model_key
       and status = 'deployed'
       and id <> p_model_version_id
     returning id into retired_id;

    if retired_id is not null then
      insert into public.model_promotions
        (model_version_id, from_status, to_status, actor, rationale, evaluation_snapshot)
      values (retired_id, 'deployed', 'retired', p_actor_label,
              'Retired by rollback to ' || current_row.version, snapshot);
    end if;
  end if;

  update public.model_versions
     set status = p_to_status,
         approved_by = case when p_to_status in ('approved', 'deployed') then p_actor_id else approved_by end,
         approved_at = case when p_to_status in ('approved', 'deployed')
                            then coalesce(approved_at, now()) else approved_at end,
         deployed_at = case when p_to_status = 'deployed' then now() else deployed_at end,
         retired_at = case when p_to_status = 'retired' then now() else retired_at end
   where id = p_model_version_id;

  insert into public.model_promotions
    (model_version_id, from_status, to_status, actor, rationale, evaluation_snapshot)
  values (p_model_version_id, current_row.status, p_to_status, p_actor_label,
          p_rationale, snapshot)
  returning to_jsonb(model_promotions.*) into promoted;

  insert into public.audit_logs
    (actor_id, actor_role, action, entity_type, entity_id, before, after, request_id)
  values (
    p_actor_id,
    'system_admin',
    'model.promote',
    'model_version',
    p_model_version_id,
    jsonb_build_object('status', current_row.status),
    jsonb_build_object('status', p_to_status, 'rationale', p_rationale),
    'rpc:promote_model_version'
  );

  return jsonb_build_object(
    'model_version_id', p_model_version_id,
    'from_status', current_row.status,
    'to_status', p_to_status,
    'evaluations', evaluation_count,
    'promotion', promoted
  );
end;
$$;

revoke all on function public.promote_model_version(
  uuid, public.model_lifecycle_status, uuid, text, text, boolean
) from public, anon, authenticated;
grant execute on function public.promote_model_version(
  uuid, public.model_lifecycle_status, uuid, text, text, boolean
) to service_role;

commit;
