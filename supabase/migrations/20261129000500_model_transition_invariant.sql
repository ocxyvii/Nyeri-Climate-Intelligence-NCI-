-- ---------------------------------------------------------------------------
-- NCI 0017 — One model transition matrix, one deployed version per model
--
-- 0015 only stopped a deployed or retired version moving backwards. An
-- approved version could still be moved directly back to `evaluating`, while
-- the RPC and Python operator path rejected that transition. This migration
-- makes the database trigger use the same matrix as promotion and enforces the
-- singular "current deployed version" that rollback already assumes.
-- ---------------------------------------------------------------------------

begin;

create unique index model_versions_one_deployed_per_key
  on public.model_versions (model_key)
  where status = 'deployed';

create or replace function public.model_transition_is_allowed(
  from_status public.model_lifecycle_status,
  to_status public.model_lifecycle_status
)
returns boolean
language sql
immutable
set search_path = public, pg_temp
as $$
  select case from_status
    when 'draft' then to_status in ('training', 'rejected')
    when 'training' then to_status in ('evaluating', 'rejected')
    when 'evaluating' then to_status in ('approved', 'rejected')
    when 'approved' then to_status in ('deployed', 'retired', 'rejected')
    when 'deployed' then to_status = 'retired'
    else false
  end;
$$;

create or replace function public.guard_model_promotion()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  evaluation_count integer;
begin
  if new.status = old.status then
    return new;
  end if;

  if not public.model_transition_is_allowed(old.status, new.status) then
    raise exception 'Invalid model transition % -> %', old.status, new.status
      using errcode = '23514';
  end if;

  if new.status in ('approved', 'deployed') then
    select count(*) into evaluation_count
    from public.model_evaluations e
    where e.model_version_id = new.id;

    if evaluation_count = 0 then
      raise exception 'Model % cannot be % without stored evaluation rows', new.id, new.status
        using errcode = '23514';
    end if;

    if new.approved_by is null or new.approved_at is null then
      raise exception 'Model % requires approved_by and approved_at before promotion', new.id
        using errcode = '23514';
    end if;
  end if;

  return new;
end;
$$;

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
  retired_snapshot jsonb;
  promoted jsonb;
  retired_id uuid;
begin
  if p_actor_id is null or not exists (select 1 from auth.users where id = p_actor_id) then
    raise exception 'A valid accountable auth user is required for model promotion'
      using errcode = '23514';
  end if;
  if p_actor_label is null or length(trim(p_actor_label)) = 0 then
    raise exception 'An actor label is required for model promotion'
      using errcode = '23514';
  end if;
  if p_rationale is null or length(trim(p_rationale)) < 10 then
    raise exception 'A written rationale of at least 10 characters is required'
      using errcode = '23514';
  end if;
  if p_to_status not in ('approved', 'deployed', 'retired', 'rejected') then
    raise exception 'Unsupported promotion target %', p_to_status using errcode = '23514';
  end if;
  if p_retire_current and p_to_status <> 'deployed' then
    raise exception 'retire_current is only valid when deploying a version'
      using errcode = '23514';
  end if;

  select * into current_row
  from public.model_versions
  where id = p_model_version_id
  for update;

  if not found then
    raise exception 'Model version not found' using errcode = 'P0002';
  end if;

  if not public.model_transition_is_allowed(current_row.status, p_to_status) then
    raise exception 'Invalid model transition % -> %', current_row.status, p_to_status
      using errcode = '23514';
  end if;

  select coalesce(jsonb_agg(to_jsonb(e)), '[]'::jsonb) into snapshot
  from public.model_evaluations e
  where e.model_version_id = p_model_version_id;

  evaluation_count := jsonb_array_length(snapshot);
  if p_to_status in ('approved', 'deployed') and evaluation_count = 0 then
    raise exception 'Model has no stored evaluation rows' using errcode = '23514';
  end if;

  if p_to_status = 'deployed' then
    if exists (
      select 1
      from public.model_versions
      where model_key = current_row.model_key
        and status = 'deployed'
        and id <> p_model_version_id
    ) and not p_retire_current then
      raise exception 'An existing deployed version must be retired before deploying %',
        current_row.version using errcode = '23514';
    end if;

    if p_retire_current then
      update public.model_versions
         set status = 'retired', retired_at = now()
       where model_key = current_row.model_key
         and status = 'deployed'
         and id <> p_model_version_id
      returning id into retired_id;

      if retired_id is not null then
        select coalesce(jsonb_agg(to_jsonb(e)), '[]'::jsonb) into retired_snapshot
        from public.model_evaluations e
        where e.model_version_id = retired_id;

        insert into public.model_promotions
          (model_version_id, from_status, to_status, actor, rationale, evaluation_snapshot)
        values (retired_id, 'deployed', 'retired', p_actor_label,
                'Retired by rollback to ' || current_row.version, retired_snapshot);
      end if;
    end if;
  end if;

  update public.model_versions
     set status = p_to_status,
         approved_by = case when p_to_status = 'approved' then p_actor_id else approved_by end,
         approved_at = case when p_to_status = 'approved'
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
