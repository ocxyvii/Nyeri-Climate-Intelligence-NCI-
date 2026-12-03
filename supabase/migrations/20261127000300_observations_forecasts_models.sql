-- ---------------------------------------------------------------------------
-- NCI 0003 — Observations, derived aggregates, forecasting, model lifecycle,
-- risk assessments, notifications and audit records.
-- ---------------------------------------------------------------------------

begin;

create type public.station_status as enum ('active', 'inactive', 'unknown');

create type public.observation_quality as enum (
  'unverified',
  'good',
  'suspect',
  'rejected'
);

create type public.aggregation_period as enum (
  'daily',
  'dekadal',
  'monthly',
  'seasonal',
  'annual',
  'custom'
);

create type public.aggregation_method as enum (
  'mean',
  'sum',
  'minimum',
  'maximum',
  'anomaly',
  'percentile',
  'count'
);

create type public.forecast_run_status as enum (
  'draft',
  'published',
  'superseded',
  'withdrawn'
);

create type public.model_lifecycle_status as enum (
  'draft',
  'training',
  'evaluating',
  'approved',
  'deployed',
  'retired',
  'rejected'
);

create type public.evaluation_kind as enum (
  'temporal_holdout',
  'spatial_holdout',
  'backtest',
  'baseline_comparison',
  'operational_monitoring'
);

create type public.hazard_type as enum (
  'drought',
  'flood',
  'heat_stress',
  'landslide',
  'soil_erosion',
  'crop_stress',
  'other'
);

create type public.risk_severity as enum (
  'unknown',
  'none',
  'minor',
  'moderate',
  'severe',
  'extreme'
);

create type public.risk_status as enum ('draft', 'published', 'withdrawn');

create type public.notification_severity as enum ('info', 'advisory', 'warning', 'critical');

-- ---------------------------------------------------------------------------
-- Ground station observations
-- ---------------------------------------------------------------------------

create table public.observation_stations (
  id uuid primary key default gen_random_uuid(),
  provider_id uuid references public.data_providers (id) on delete restrict,
  county_id uuid references public.counties (id) on delete set null,
  code text not null,
  name text not null,
  location extensions.geometry(Point, 4326),
  elevation_m numeric,
  status public.station_status not null default 'unknown',
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (provider_id, code)
);

comment on table public.observation_stations is
  'Station metadata only. Coordinates must come from the data provider, never be estimated.';

create index observation_stations_geom_idx on public.observation_stations using gist (location);

create trigger observation_stations_set_updated_at
  before update on public.observation_stations
  for each row execute function public.set_updated_at();

create table public.climate_observations (
  id bigint generated always as identity primary key,
  station_id uuid not null references public.observation_stations (id) on delete cascade,
  variable text not null check (char_length(variable) between 1 and 64),
  value double precision not null,
  unit text not null,
  observed_at timestamptz not null,
  quality public.observation_quality not null default 'unverified',
  source_dataset_version_id uuid references public.dataset_versions (id) on delete set null,
  created_at timestamptz not null default now(),
  unique (station_id, variable, observed_at)
);

comment on table public.climate_observations is
  'Quality-controlled station measurements. Every row must reference the dataset version that supplied it.';

create index climate_observations_station_time_idx
  on public.climate_observations (station_id, observed_at desc);
create index climate_observations_variable_time_idx
  on public.climate_observations (variable, observed_at desc);

-- ---------------------------------------------------------------------------
-- Derived aggregates
--
-- Gridded and raster products are reduced to documented per-area statistics.
-- The aggregate records the exact dataset version and method used.
-- ---------------------------------------------------------------------------

create table public.climate_aggregates (
  id bigint generated always as identity primary key,
  dataset_version_id uuid not null references public.dataset_versions (id) on delete cascade,
  admin_area_id uuid not null references public.admin_areas (id) on delete cascade,
  variable text not null,
  unit text not null,
  period public.aggregation_period not null,
  period_start date not null,
  period_end date not null,
  method public.aggregation_method not null,
  value double precision not null,
  sample_count integer check (sample_count is null or sample_count >= 0),
  method_notes text,
  computed_at timestamptz not null default now(),
  constraint climate_aggregates_period_order check (period_end >= period_start),
  unique (dataset_version_id, admin_area_id, variable, period, period_start, method)
);

create index climate_aggregates_area_idx
  on public.climate_aggregates (admin_area_id, variable, period_start desc);

-- ---------------------------------------------------------------------------
-- Model lifecycle
-- ---------------------------------------------------------------------------

create table public.model_versions (
  id uuid primary key default gen_random_uuid(),
  model_key text not null check (model_key ~ '^[a-z0-9_]+$'),
  version text not null,
  name text not null,
  objective text,
  framework text,
  status public.model_lifecycle_status not null default 'draft',
  training_data_note text,
  artefact_bucket text,
  artefact_path text,
  code_reference text,
  hyperparameters jsonb not null default '{}'::jsonb,
  created_by uuid references auth.users (id) on delete set null,
  approved_by uuid references auth.users (id) on delete set null,
  approved_at timestamptz,
  deployed_at timestamptz,
  retired_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (model_key, version),
  constraint model_versions_approval_complete
    check (
      status not in ('approved', 'deployed')
      or (approved_by is not null and approved_at is not null)
    )
);

create index model_versions_key_idx on public.model_versions (model_key, created_at desc);

create trigger model_versions_set_updated_at
  before update on public.model_versions
  for each row execute function public.set_updated_at();

create table public.model_experiments (
  id uuid primary key default gen_random_uuid(),
  model_version_id uuid not null references public.model_versions (id) on delete cascade,
  name text not null,
  config jsonb not null default '{}'::jsonb,
  status text not null default 'queued'
    check (status in ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
  metrics jsonb,
  log_uri text,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now()
);

create table public.model_evaluations (
  id uuid primary key default gen_random_uuid(),
  model_version_id uuid not null references public.model_versions (id) on delete cascade,
  experiment_id uuid references public.model_experiments (id) on delete set null,
  kind public.evaluation_kind not null,
  metric text not null,
  value double precision not null,
  baseline_value double precision,
  sample_size integer check (sample_size is null or sample_size >= 0),
  evaluation_period_start date,
  evaluation_period_end date,
  spatial_scope text,
  notes text,
  computed_at timestamptz not null default now()
);

comment on table public.model_evaluations is
  'Measured evaluation results against a specific model version. Values are recorded from execution, never entered as targets.';

create index model_evaluations_version_idx on public.model_evaluations (model_version_id, kind);

-- ---------------------------------------------------------------------------
-- Forecast products, runs and values
-- ---------------------------------------------------------------------------

create table public.forecast_products (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  name text not null,
  provider_id uuid references public.data_providers (id) on delete restrict,
  model_name text not null,
  description text,
  temporal_resolution text,
  spatial_resolution text,
  is_experimental boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on column public.forecast_products.is_experimental is
  'True for NCI-generated output. Such output must be presented as experimental and never as an official KMD forecast.';

create trigger forecast_products_set_updated_at
  before update on public.forecast_products
  for each row execute function public.set_updated_at();

create table public.forecast_runs (
  id uuid primary key default gen_random_uuid(),
  product_id uuid not null references public.forecast_products (id) on delete cascade,
  run_label text not null,
  generated_at timestamptz not null,
  valid_from timestamptz not null,
  valid_to timestamptz not null,
  horizon_hours integer check (horizon_hours is null or horizon_hours > 0),
  status public.forecast_run_status not null default 'draft',
  data_source_dataset_version_id uuid
    references public.dataset_versions (id) on delete set null,
  model_version_id uuid references public.model_versions (id) on delete set null,
  storage_asset_id uuid references public.dataset_assets (id) on delete set null,
  metadata jsonb not null default '{}'::jsonb,
  published_by uuid references auth.users (id) on delete set null,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (product_id, run_label),
  constraint forecast_runs_validity_order check (valid_to > valid_from),
  constraint forecast_runs_publication_complete
    check (status <> 'published' or (published_by is not null and published_at is not null))
);

create index forecast_runs_product_idx on public.forecast_runs (product_id, generated_at desc);
create index forecast_runs_status_idx on public.forecast_runs (status);

create trigger forecast_runs_set_updated_at
  before update on public.forecast_runs
  for each row execute function public.set_updated_at();

create table public.forecast_values (
  id bigint generated always as identity primary key,
  run_id uuid not null references public.forecast_runs (id) on delete cascade,
  admin_area_id uuid references public.admin_areas (id) on delete cascade,
  station_id uuid references public.observation_stations (id) on delete cascade,
  variable text not null,
  unit text not null,
  valid_at timestamptz not null,
  value double precision not null,
  lower_bound double precision,
  upper_bound double precision,
  probability double precision
    check (probability is null or (probability >= 0 and probability <= 1)),
  constraint forecast_values_single_locus
    check (admin_area_id is not null or station_id is not null),
  constraint forecast_values_bounds_order
    check (lower_bound is null or upper_bound is null or lower_bound <= upper_bound)
);

comment on column public.forecast_values.lower_bound is
  'Only populated when the producing source supplies an interval. Never synthesised for presentation.';

create index forecast_values_run_idx on public.forecast_values (run_id, valid_at);

-- ---------------------------------------------------------------------------
-- Risk assessments
-- ---------------------------------------------------------------------------

create table public.risk_assessments (
  id uuid primary key default gen_random_uuid(),
  hazard public.hazard_type not null,
  admin_area_id uuid not null references public.admin_areas (id) on delete cascade,
  severity public.risk_severity not null default 'unknown',
  status public.risk_status not null default 'draft',
  headline text not null,
  summary text,
  method text not null,
  evidence jsonb not null default '{}'::jsonb,
  valid_from timestamptz not null,
  valid_to timestamptz not null,
  dataset_version_id uuid references public.dataset_versions (id) on delete set null,
  model_version_id uuid references public.model_versions (id) on delete set null,
  issued_at timestamptz not null default now(),
  published_by uuid references auth.users (id) on delete set null,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint risk_assessments_validity_order check (valid_to > valid_from),
  constraint risk_assessments_publication_complete
    check (status <> 'published' or (published_by is not null and published_at is not null))
);

create index risk_assessments_area_idx on public.risk_assessments (admin_area_id, issued_at desc);
create index risk_assessments_hazard_idx on public.risk_assessments (hazard, status);

create trigger risk_assessments_set_updated_at
  before update on public.risk_assessments
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Notifications
-- ---------------------------------------------------------------------------

create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  kind text not null default 'system',
  severity public.notification_severity not null default 'info',
  title text not null,
  body text,
  action_url text,
  read_at timestamptz,
  created_at timestamptz not null default now()
);

create index notifications_user_idx on public.notifications (user_id, created_at desc);

-- ---------------------------------------------------------------------------
-- Audit log — append only
-- ---------------------------------------------------------------------------

create table public.audit_logs (
  id bigint generated always as identity primary key,
  occurred_at timestamptz not null default now(),
  actor_id uuid,
  actor_role public.app_role,
  action text not null,
  entity_type text not null,
  entity_id uuid,
  before jsonb,
  after jsonb,
  ip inet,
  user_agent text,
  request_id text
);

comment on table public.audit_logs is
  'Append-only record of privileged and data-changing operations. Written server-side only.';

create index audit_logs_occurred_idx on public.audit_logs (occurred_at desc);
create index audit_logs_entity_idx on public.audit_logs (entity_type, entity_id);
create index audit_logs_actor_idx on public.audit_logs (actor_id, occurred_at desc);

create or replace function public.prevent_audit_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'audit_logs is append-only';
end;
$$;

create trigger audit_logs_no_update
  before update or delete on public.audit_logs
  for each row execute function public.prevent_audit_mutation();

commit;
