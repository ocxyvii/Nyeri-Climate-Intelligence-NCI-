-- ---------------------------------------------------------------------------
-- NCI 0006 — Ingestion operations
--
-- Extends the Stage 01 registry with the operational fields an acquisition
-- worker actually needs: richer job states, job parameters and progress,
-- storage layers (raw / validated / processed / derived / temporary),
-- source retrieval metadata, coverage summaries and quality reports.
--
-- Note: ALTER TYPE ... ADD VALUE is supported inside a transaction on
-- PostgreSQL 12+, provided the new values are not used in the same migration.
-- ---------------------------------------------------------------------------

begin;

alter type public.ingestion_job_status add value if not exists 'downloading';
alter type public.ingestion_job_status add value if not exists 'validating';
alter type public.ingestion_job_status add value if not exists 'processing';
alter type public.ingestion_job_status add value if not exists 'completed';
alter type public.ingestion_job_status add value if not exists 'completed_with_warnings';

create type public.dataset_asset_layer as enum (
  'raw',
  'validated',
  'processed',
  'derived',
  'temporary'
);

create type public.quality_check_status as enum (
  'pass',
  'warning',
  'fail',
  'missing'
);

comment on type public.quality_check_status is
  'missing = the check could not be performed (for example a dependency was unavailable); it is not a pass.';

-- ---------------------------------------------------------------------------
-- Asset provenance
-- ---------------------------------------------------------------------------

alter table public.dataset_assets
  add column layer public.dataset_asset_layer not null default 'raw',
  add column source_url text,
  add column retrieved_at timestamptz,
  add column content_type text,
  add column source_etag text,
  add column source_last_modified text;

comment on column public.dataset_assets.layer is
  'Where the file sits in the data lifecycle. Raw files are never overwritten by processed versions.';

create index dataset_assets_layer_idx
  on public.dataset_assets (dataset_version_id, layer);

-- ---------------------------------------------------------------------------
-- Job parameters and progress
-- ---------------------------------------------------------------------------

alter table public.ingestion_jobs
  add column parameters jsonb not null default '{}'::jsonb,
  add column bytes_transferred bigint
    check (bytes_transferred is null or bytes_transferred >= 0),
  add column warnings jsonb not null default '[]'::jsonb;

comment on column public.ingestion_jobs.parameters is
  'Exact request parameters (bbox, date range, variables, source URL). Required to reproduce the run.';

comment on column public.ingestion_jobs.status is
  'queued | downloading | validating | processing | completed | completed_with_warnings | failed | cancelled. succeeded is retained for compatibility and is not written by the worker.';

-- ---------------------------------------------------------------------------
-- Coverage and processing summaries on the version
-- ---------------------------------------------------------------------------

alter table public.dataset_versions
  add column coverage jsonb not null default '{}'::jsonb,
  add column processing jsonb not null default '{}'::jsonb;

comment on column public.dataset_versions.coverage is
  'Observed temporal and spatial coverage from inspection of the acquired files, not the provider nominal coverage.';

-- ---------------------------------------------------------------------------
-- Quality reports
-- ---------------------------------------------------------------------------

create table public.quality_reports (
  id uuid primary key default gen_random_uuid(),
  dataset_version_id uuid not null
    references public.dataset_versions (id) on delete cascade,
  asset_id uuid references public.dataset_assets (id) on delete cascade,
  ingestion_job_id uuid references public.ingestion_jobs (id) on delete set null,
  check_name text not null,
  status public.quality_check_status not null,
  message text,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

comment on table public.quality_reports is
  'Result of each validation check for a dataset version. Rewritten per ingestion run; job history preserves earlier runs.';

create index quality_reports_version_idx
  on public.quality_reports (dataset_version_id, created_at desc);
create index quality_reports_status_idx
  on public.quality_reports (status);

alter table public.quality_reports enable row level security;

create policy quality_reports_staff_read
  on public.quality_reports for select to authenticated
  using (public.is_staff());

-- No INSERT policy: reports are written by the ingestion worker using the
-- service role, which bypasses RLS. API roles cannot fabricate a pass.
grant select on public.quality_reports to authenticated;

commit;
