-- ---------------------------------------------------------------------------
-- NCI 0014 — Stage 08 governance and administration
--
-- Additive only. This migration does not delete or rewrite scientific data.
--
--   1. Dataset classification, licence review and retention metadata.
--   2. A controlled dataset-submission state machine. A submission never
--      becomes public because a file was uploaded.
--   3. An institutional-integration registry, deliberately empty: no agreement
--      or connection is invented by the migration.
--   4. Model promotion guards and an append-only promotion history.
--   5. Access-review records and admin-managed platform settings.
--
-- Public dataset visibility now requires an explicit public/open classification
-- in addition to a published status. Existing rows default to `restricted`
-- until a steward records their licence and classification.
-- ---------------------------------------------------------------------------

begin;

-- ---------------------------------------------------------------------------
-- Dataset governance metadata
-- ---------------------------------------------------------------------------

create type public.dataset_classification as enum (
  'public',
  'open_licensed',
  'restricted',
  'commercial',
  'institutional',
  'sensitive'
);

create type public.license_review_status as enum (
  'unreviewed',
  'confirmed',
  'requires_review',
  'restricted'
);

alter table public.datasets
  add column external_identifier text,
  add column classification public.dataset_classification not null default 'restricted',
  add column attribution text,
  add column redistribution_allowed boolean,
  add column commercial_use_allowed boolean,
  add column license_review_status public.license_review_status not null default 'unreviewed',
  add column license_review_note text,
  add column license_reviewed_by text,
  add column license_reviewed_at timestamptz,
  add column data_custodian text,
  add column retention_policy text,
  add column update_frequency text,
  add column data_format text,
  add column geographic_coverage text,
  add column processing_status text,
  add column known_limitations text;

comment on column public.datasets.classification is
  'public/open_licensed may be exposed after publication; restricted/commercial/institutional/sensitive require an explicit access decision.';
comment on column public.datasets.redistribution_allowed is
  'NULL means not reviewed. It is never inferred from public download availability.';
comment on column public.datasets.commercial_use_allowed is
  'NULL means not reviewed. It is never inferred from an open licence name alone.';
comment on column public.datasets.license_review_status is
  'unreviewed/requires_review must be treated as restricted. Only confirmed or restricted are review outcomes.';

create index datasets_classification_idx on public.datasets (classification, status);

-- A public dataset must have a completed licence review. This is a constraint,
-- not a UI convention: PostgREST cannot bypass it.
alter table public.datasets
  add constraint datasets_public_requires_licence_review
  check (
    status <> 'published'
    or (
      classification in ('public', 'open_licensed')
      and license_review_status in ('confirmed', 'restricted')
    )
  );

-- Replace the visibility helpers so a published-but-restricted dataset is not
-- exposed by the anon role.
create or replace function public.dataset_is_public(target_dataset uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.datasets d
    where d.id = target_dataset
      and d.status in ('published', 'deprecated')
      and d.classification in ('public', 'open_licensed')
      and d.license_review_status in ('confirmed', 'restricted')
  );
$$;

create or replace function public.dataset_version_is_public(target_version uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1
    from public.dataset_versions v
    join public.datasets d on d.id = v.dataset_id
    where v.id = target_version
      and v.status in ('approved', 'superseded')
      and d.status in ('published', 'deprecated')
      and d.classification in ('public', 'open_licensed')
      and d.license_review_status in ('confirmed', 'restricted')
  );
$$;

drop policy if exists datasets_public_read on public.datasets;
create policy datasets_public_read
  on public.datasets for select to anon, authenticated
  using (
    (
      status in ('published', 'deprecated')
      and classification in ('public', 'open_licensed')
      and license_review_status in ('confirmed', 'restricted')
    )
    or public.is_staff()
  );

-- ---------------------------------------------------------------------------
-- Dataset onboarding workflow
-- ---------------------------------------------------------------------------

create type public.dataset_submission_status as enum (
  'draft',
  'submitted',
  'under_review',
  'approved',
  'rejected',
  'quarantined',
  'ingestion_pending',
  'processing',
  'published',
  'restricted',
  'archived'
);

create table public.dataset_submissions (
  id uuid primary key default gen_random_uuid(),
  dataset_id uuid references public.datasets (id) on delete set null,
  submitted_by uuid references auth.users (id) on delete set null,
  submitter_organisation text,
  name text not null check (char_length(name) between 3 and 200),
  slug text not null check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  description text,
  provider_name text not null,
  source_url text,
  external_identifier text,
  version_label text,
  classification public.dataset_classification not null default 'restricted',
  licence text,
  attribution text,
  redistribution_allowed boolean,
  commercial_use_allowed boolean,
  geographic_coverage text,
  temporal_coverage text,
  data_format text,
  file_name text,
  file_size bigint check (file_size is null or file_size >= 0),
  checksum_sha256 text check (checksum_sha256 is null or checksum_sha256 ~ '^[a-f0-9]{64}$'),
  metadata jsonb not null default '{}'::jsonb,
  status public.dataset_submission_status not null default 'draft',
  reviewed_by text,
  reviewed_at timestamptz,
  decision_note text,
  state_changed_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint dataset_submissions_approval_complete
    check (status not in ('approved', 'ingestion_pending', 'processing', 'published', 'restricted')
           or (reviewed_by is not null and reviewed_at is not null)),
  constraint dataset_submissions_published_link
    check (status <> 'published' or dataset_id is not null)
);

comment on table public.dataset_submissions is
  'Controlled intake queue. A submitted file is quarantined until validation and licence review; upload never implies publication.';

create index dataset_submissions_status_idx
  on public.dataset_submissions (status, created_at desc);
create index dataset_submissions_submitter_idx
  on public.dataset_submissions (submitted_by, created_at desc);

create trigger dataset_submissions_set_updated_at
  before update on public.dataset_submissions
  for each row execute function public.set_updated_at();

create or replace function public.guard_dataset_submission_transition()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  allowed boolean := false;
begin
  if tg_op = 'INSERT' then
    if new.status not in ('draft', 'submitted') then
      raise exception 'A dataset submission must start as draft or submitted';
    end if;
    return new;
  end if;

  if new.status = old.status then
    return new;
  end if;

  allowed := case old.status
    when 'draft' then new.status in ('submitted', 'archived')
    when 'submitted' then new.status in ('under_review', 'quarantined', 'rejected', 'archived')
    when 'under_review' then new.status in ('approved', 'rejected', 'quarantined', 'archived')
    when 'quarantined' then new.status in ('under_review', 'rejected', 'archived')
    when 'approved' then new.status in ('ingestion_pending', 'restricted', 'archived')
    when 'ingestion_pending' then new.status in ('processing', 'quarantined', 'rejected', 'archived')
    when 'processing' then new.status in ('published', 'restricted', 'quarantined', 'rejected', 'archived')
    when 'restricted' then new.status in ('published', 'archived')
    when 'published' then new.status in ('archived')
    when 'rejected' then new.status in ('archived', 'draft')
    when 'archived' then false
    else false
  end;

  if not allowed then
    raise exception 'Invalid dataset submission transition: % -> %', old.status, new.status
      using errcode = '23514';
  end if;

  if new.status in ('approved', 'ingestion_pending', 'processing', 'published', 'restricted')
     and (new.reviewed_by is null or new.reviewed_at is null) then
    raise exception 'A reviewed submission requires reviewed_by and reviewed_at'
      using errcode = '23514';
  end if;

  if new.status = 'published' and new.dataset_id is null then
    raise exception 'A published submission must reference an approved dataset'
      using errcode = '23514';
  end if;

  new.state_changed_at := now();
  return new;
end;
$$;

create trigger dataset_submissions_guard_transition
  before insert or update on public.dataset_submissions
  for each row execute function public.guard_dataset_submission_transition();

-- Record every state change in the append-only audit log. The actor is the
-- authenticated user when present; service-role jobs are recorded as system.
create or replace function public.audit_dataset_submission()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  insert into public.audit_logs
    (actor_id, actor_role, action, entity_type, entity_id, before, after)
  values (
    auth.uid(),
    public.current_app_role(),
    'dataset_submission.' || new.status::text,
    'dataset_submission',
    new.id,
    case when tg_op = 'UPDATE' then jsonb_build_object('status', old.status) else null end,
    jsonb_build_object('status', new.status, 'name', new.name)
  );
  return new;
end;
$$;

create trigger dataset_submissions_audit
  after insert or update of status on public.dataset_submissions
  for each row execute function public.audit_dataset_submission();

alter table public.dataset_submissions enable row level security;

create policy dataset_submissions_read
  on public.dataset_submissions for select to authenticated
  using (public.is_staff() or submitted_by = auth.uid());

create policy dataset_submissions_submit
  on public.dataset_submissions for insert to authenticated
  with check (
    submitted_by = auth.uid()
    and status in ('draft', 'submitted')
  );

create policy dataset_submissions_review
  on public.dataset_submissions for update to authenticated
  using (public.is_admin() or public.has_permission('dataset.approve'))
  with check (public.is_admin() or public.has_permission('dataset.approve'));

revoke all on public.dataset_submissions from anon;
grant select, insert, update on public.dataset_submissions to authenticated;
grant select, insert, update, delete on public.dataset_submissions to service_role;

-- ---------------------------------------------------------------------------
-- Institutional integration registry
--
-- No rows are inserted. A proposed integration is not an agreement, and an
-- approved integration is not an active connection. Health stays `unknown`
-- until an actual endpoint is checked.
-- ---------------------------------------------------------------------------

create type public.integration_type as enum (
  'rest_api',
  'webhook',
  'csv',
  'geojson',
  'netcdf',
  'geotiff',
  'parquet',
  'manual_exchange',
  'other'
);

create type public.integration_status as enum (
  'proposed',
  'awaiting_approval',
  'approved',
  'active',
  'suspended',
  'retired'
);

create type public.integration_agreement_status as enum (
  'none',
  'under_discussion',
  'signed',
  'not_required',
  'unknown'
);

create type public.integration_health as enum (
  'unknown',
  'healthy',
  'degraded',
  'down'
);

create table public.institutional_integrations (
  id uuid primary key default gen_random_uuid(),
  institution_name text not null,
  purpose text not null,
  integration_type public.integration_type not null default 'rest_api',
  data_involved text,
  access_requirements text,
  technical_contact text,
  agreement_status public.integration_agreement_status not null default 'unknown',
  status public.integration_status not null default 'proposed',
  health public.integration_health not null default 'unknown',
  endpoint_url text,
  last_checked_at timestamptz,
  approval_note text,
  notes text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint institutional_integrations_active_requires_approval
    check (status <> 'active' or agreement_status in ('signed', 'not_required'))
);

comment on table public.institutional_integrations is
  'Registry of proposed or real institutional exchanges. Empty by default; no partnership, agreement or connection is implied.';
comment on column public.institutional_integrations.technical_contact is
  'Only populate when legitimately provided. Treated as institutional personal data and visible to administrators only.';

create trigger institutional_integrations_set_updated_at
  before update on public.institutional_integrations
  for each row execute function public.set_updated_at();

alter table public.institutional_integrations enable row level security;

create policy institutional_integrations_admin_read
  on public.institutional_integrations for select to authenticated
  using (public.is_admin());

create policy institutional_integrations_admin_manage
  on public.institutional_integrations for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

revoke all on public.institutional_integrations from anon;
grant select, insert, update, delete on public.institutional_integrations to authenticated;
grant select, insert, update, delete on public.institutional_integrations to service_role;

-- ---------------------------------------------------------------------------
-- Model governance
-- ---------------------------------------------------------------------------

alter table public.model_versions
  add column maintainer text,
  add column validation_summary jsonb not null default '{}'::jsonb,
  add column limitations text,
  add column uncertainty_note text,
  add column training_period text,
  add column validation_period text,
  add column last_evaluated_at timestamptz,
  add column rollback_of uuid references public.model_versions (id) on delete set null;

comment on column public.model_versions.status is
  'draft/training/evaluating/approved/deployed/retired/rejected. Deployment requires an approved version with stored evaluation rows.';

create table public.model_promotions (
  id bigint generated always as identity primary key,
  model_version_id uuid not null references public.model_versions (id) on delete restrict,
  from_status public.model_lifecycle_status not null,
  to_status public.model_lifecycle_status not null,
  actor text not null,
  rationale text not null,
  evaluation_snapshot jsonb not null default '{}'::jsonb,
  occurred_at timestamptz not null default now()
);

comment on table public.model_promotions is
  'Append-only promotion/rollback history. A promotion is never silent.';

create index model_promotions_model_idx on public.model_promotions (model_version_id, occurred_at desc);

alter table public.model_promotions enable row level security;
create policy model_promotions_staff_read
  on public.model_promotions for select to authenticated
  using (public.is_staff());
revoke all on public.model_promotions from anon;
grant select on public.model_promotions to authenticated;
grant select, insert on public.model_promotions to service_role;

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

  return new;
end;
$$;

create trigger model_versions_guard_promotion
  before update of status on public.model_versions
  for each row execute function public.guard_model_promotion();

-- ---------------------------------------------------------------------------
-- Access reviews and platform settings
-- ---------------------------------------------------------------------------

create type public.access_review_status as enum ('scheduled', 'in_progress', 'completed', 'cancelled');

create table public.access_reviews (
  id uuid primary key default gen_random_uuid(),
  period_start date not null,
  period_end date not null,
  status public.access_review_status not null default 'scheduled',
  reviewer text,
  findings jsonb not null default '{}'::jsonb,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  constraint access_reviews_period_order check (period_end >= period_start),
  constraint access_reviews_completion check (
    status <> 'completed' or (reviewer is not null and completed_at is not null)
  )
);

alter table public.access_reviews enable row level security;
create policy access_reviews_admin_read
  on public.access_reviews for select to authenticated
  using (public.is_admin());
create policy access_reviews_admin_manage
  on public.access_reviews for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());
revoke all on public.access_reviews from anon;
grant select, insert, update on public.access_reviews to authenticated;
grant select, insert, update, delete on public.access_reviews to service_role;

create table public.platform_settings (
  key text primary key check (key ~ '^[a-z0-9_.-]{3,120}$'),
  value jsonb not null,
  description text not null,
  is_public boolean not null default false,
  updated_by text,
  updated_at timestamptz not null default now()
);

alter table public.platform_settings enable row level security;
create policy platform_settings_public_read
  on public.platform_settings for select to anon, authenticated
  using (is_public);
create policy platform_settings_admin_read
  on public.platform_settings for select to authenticated
  using (public.is_admin());
create policy platform_settings_admin_manage
  on public.platform_settings for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());
revoke all on public.platform_settings from anon;
grant select on public.platform_settings to anon, authenticated;
grant select, insert, update, delete on public.platform_settings to authenticated;
grant select, insert, update, delete on public.platform_settings to service_role;

insert into public.platform_settings (key, value, description, is_public)
values
  ('alerts.require_human_approval', 'true'::jsonb,
   'NCI alerts require a named reviewer and approver before publication.', true),
  ('models.allow_automatic_promotion', 'false'::jsonb,
   'Training or evaluation never promotes a model automatically.', true),
  ('datasets.allow_public_by_default', 'false'::jsonb,
   'Dataset publication requires a confirmed licence review and explicit classification.', true),
  ('retention.policy', '"stakeholder_decision"'::jsonb,
   'Retention periods are not set by the platform until data owners approve them.', true)
on conflict (key) do nothing;

commit;
