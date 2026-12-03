-- ---------------------------------------------------------------------------
-- NCI 0015 — Tighten the model lifecycle guard
--
-- A deployed model may only be retired. A retired model is terminal. This
-- prevents an evaluation or maintenance job from silently moving an operational
-- version backwards, while preserving the approval/evidence checks from 0014.
-- ---------------------------------------------------------------------------

begin;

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

  if new.status = 'deployed' and old.status <> 'approved' then
    raise exception 'Model % must be approved before deployment (current status %)', new.id, old.status
      using errcode = '23514';
  end if;

  if old.status = 'deployed' and new.status <> 'retired' then
    raise exception 'A deployed model can only be retired, not moved to %', new.status
      using errcode = '23514';
  end if;

  if old.status = 'retired' and new.status <> 'retired' then
    raise exception 'A retired model cannot be reactivated; register a new version'
      using errcode = '23514';
  end if;

  return new;
end;
$$;

commit;
