-- ---------------------------------------------------------------------------
-- NCI 0020 — Stage 10 live data synchronisation
--
-- Additive only. Nothing here deletes or rewrites existing scientific data.
--
--   1. `automated` forecast runs: model forecasts ingested by a scheduled
--      provider job, as distinct from `published` runs that carry a named
--      human publisher. An automated run is never presented as an official
--      forecast and never requires a fabricated approver.
--   2. A central sync schedule, job ledger, job log, observation store and
--      provider-health row per (provider, product).
--   3. RLS: the browser may read public observation, health and schedule data;
--      only the service connection (used by the Python worker) may write.
--
-- No scheduled times, provider statuses or observations are inserted. Those
-- rows are written by the synchronisation worker after a real request, never by
-- the migration.
--
-- NOTE: this file is intentionally not wrapped in a single transaction, because
-- PostgreSQL cannot use a new enum value in the transaction that adds it.
-- ---------------------------------------------------------------------------

alter type public.forecast_run_status add value if not exists 'automated';

-- An automated run carries no publisher. A `published` run still requires both
-- publisher fields (enforced by forecast_runs_publication_complete).
create or replace function public.forecast_run_is_public(target_run uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.forecast_runs r
    where r.id = target_run
      and r.status in ('published', 'superseded', 'automated')
  );
$$;

-- ---------------------------------------------------------------------------
-- Schedule
-- ---------------------------------------------------------------------------

create table public.live_sync_schedule (
  provider_slug text not null,
  product_slug text not null,
  interval_minutes integer not null check (interval_minutes between 5 and 10080),
  enabled boolean not null default true,
  description text,
  updated_by text,
  updated_at timestamptz not null default now(),
  primary key (provider_slug, product_slug)
);

comment on table public.live_sync_schedule is
  'Per-provider synchronisation interval. The worker is due when the last attempt is older than this interval.';

-- ---------------------------------------------------------------------------
-- Jobs and logs
-- ---------------------------------------------------------------------------

create table public.data_sync_jobs (
  id uuid primary key default gen_random_uuid(),
  provider_slug text not null,
  product_slug text not null,
  idempotency_key text not null,
  status text not null default 'running'
    check (status in ('queued', 'running', 'succeeded', 'failed', 'skipped')),
  attempts integer not null default 0,
  scheduled_for timestamptz,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  request_url text,
  payload_checksum text,
  records_received integer,
  records_written integer,
  observations_written integer,
  forecast_values_written integer,
  stats jsonb not null default '{}'::jsonb,
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (provider_slug, product_slug, idempotency_key)
);

comment on table public.data_sync_jobs is
  'One row per synchronisation attempt. The unique key makes a replay of the same run window idempotent.';

create index data_sync_jobs_provider_idx
  on public.data_sync_jobs (provider_slug, product_slug, started_at desc);
create index data_sync_jobs_status_idx on public.data_sync_jobs (status, started_at desc);

create table public.data_sync_logs (
  id bigint generated always as identity primary key,
  job_id uuid not null references public.data_sync_jobs (id) on delete cascade,
  level text not null default 'info' check (level in ('debug', 'info', 'warning', 'error')),
  message text not null,
  detail jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index data_sync_logs_job_idx on public.data_sync_logs (job_id, created_at);

create trigger data_sync_jobs_set_updated_at
  before update on public.data_sync_jobs
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Observation store
--
-- Point values from a named provider product. `value_kind` distinguishes a
-- measured/reanalysed value from a model forecast, and `quality` records
-- whether the provider flags the value as preliminary.
-- ---------------------------------------------------------------------------

create table public.data_observations (
  id bigint generated always as identity primary key,
  provider_slug text not null,
  product_slug text not null,
  location_slug text not null,
  admin_area_id uuid references public.admin_areas (id) on delete set null,
  latitude double precision not null check (latitude between -90 and 90),
  longitude double precision not null check (longitude between -180 and 180),
  variable text not null,
  unit text not null,
  observed_at timestamptz not null,
  value double precision not null,
  value_kind text not null default 'observation'
    check (value_kind in ('observation', 'forecast', 'reanalysis')),
  quality text not null default 'reported'
    check (quality in ('reported', 'preliminary', 'final', 'flagged', 'suspect')),
  source_url text,
  retrieved_at timestamptz not null,
  job_id uuid references public.data_sync_jobs (id) on delete set null,
  created_at timestamptz not null default now(),
  unique (provider_slug, product_slug, location_slug, variable, observed_at)
);

comment on table public.data_observations is
  'Point values ingested from an external provider. One row per location, variable and timestamp; re-ingestion is a no-op thanks to the unique key.';

create index data_observations_lookup_idx
  on public.data_observations (provider_slug, product_slug, variable, observed_at desc);
create index data_observations_location_idx
  on public.data_observations (location_slug, observed_at desc);
create index data_observations_recent_idx on public.data_observations (observed_at desc);

-- ---------------------------------------------------------------------------
-- Provider health
-- ---------------------------------------------------------------------------

create table public.source_health (
  provider_slug text not null,
  product_slug text not null,
  display_name text not null,
  enabled boolean not null default true,
  health text not null default 'unknown'
    check (health in ('unknown', 'healthy', 'degraded', 'failing', 'disabled', 'not_configured')),
  last_attempt_at timestamptz,
  last_success_at timestamptz,
  latest_data_at timestamptz,
  next_sync_at timestamptz,
  failure_count integer not null default 0 check (failure_count >= 0),
  last_error text,
  licence text,
  attribution text,
  access_class text not null default 'public_api'
    check (access_class in ('public_api', 'registration', 'restricted', 'manual')),
  notes text,
  updated_at timestamptz not null default now(),
  primary key (provider_slug, product_slug)
);

comment on table public.source_health is
  'Latest health of each provider product. Times are written by the worker after the request it describes; nothing is seeded.';

create trigger source_health_set_updated_at
  before update on public.source_health
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

alter table public.live_sync_schedule enable row level security;
alter table public.data_sync_jobs enable row level security;
alter table public.data_sync_logs enable row level security;
alter table public.data_observations enable row level security;
alter table public.source_health enable row level security;

create policy live_sync_schedule_public_read
  on public.live_sync_schedule for select to anon, authenticated using (true);

create policy data_sync_jobs_staff_read
  on public.data_sync_jobs for select to authenticated using (public.is_staff());

create policy data_sync_logs_staff_read
  on public.data_sync_logs for select to authenticated using (public.is_staff());

create policy data_observations_public_read
  on public.data_observations for select to anon, authenticated using (true);

create policy source_health_public_read
  on public.source_health for select to anon, authenticated using (true);

revoke all on public.live_sync_schedule from anon;
revoke all on public.data_sync_jobs from anon;
revoke all on public.data_sync_logs from anon;
revoke all on public.data_observations from anon;
revoke all on public.source_health from anon;

grant select on public.live_sync_schedule to anon, authenticated;
grant select on public.data_observations to anon, authenticated;
grant select on public.source_health to anon, authenticated;
grant select on public.data_sync_jobs to authenticated;
grant select on public.data_sync_logs to authenticated;

grant all on public.live_sync_schedule to service_role;
grant all on public.data_sync_jobs to service_role;
grant all on public.data_sync_logs to service_role;
grant all on public.data_observations to service_role;
grant all on public.source_health to service_role;

grant usage, select on sequence public.data_observations_id_seq to service_role;
grant usage, select on sequence public.data_sync_logs_id_seq to service_role;

-- ---------------------------------------------------------------------------
-- Default schedules
--
-- Intervals reflect the published cadence of each product, not a wish for
-- freshness. No next-run time is stored: the worker derives it from the last
-- attempt.
-- ---------------------------------------------------------------------------

insert into public.live_sync_schedule (provider_slug, product_slug, interval_minutes, description)
values
  ('open-meteo', 'open-meteo-forecast', 60,
   'Open-Meteo numerical forecast; runs are issued hourly, so poll hourly.'),
  ('nasa-power', 'nasa-power-daily', 720,
   'NASA POWER daily point data; published with a multi-day latency, so poll twice daily.')
on conflict (provider_slug, product_slug) do nothing;
