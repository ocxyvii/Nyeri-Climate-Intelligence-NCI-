-- ---------------------------------------------------------------------------
-- NCI 0010 — Climate analytics, monitoring and indicator engine
--
-- Stage 5 turns Stage 4 analysis-ready products into indicators. It needs:
--   * a registry of indicator definitions with an explicit lifecycle status,
--   * named, versioned baselines so no reference period is implicit,
--   * an analytics run register (mirroring processing_runs) for provenance,
--   * one row per indicator result, long format, null when the value could not
--     be computed.
--
-- Deliberate choices
--   * Indicator definitions live in the database as well as in code. The code
--     registry is the source of truth for computation; the table makes status
--     and metadata queryable and joinable, and is synchronised on every run.
--   * A result with no defensible value stores NULL and a reason in `detail`.
--     It is never written as zero, and a planned indicator never gets a row.
--   * Only three enums/table shapes are new; everything else extends Stage 4.
-- ---------------------------------------------------------------------------

begin;

create type public.indicator_status as enum (
  'implemented',
  'implemented_with_limitations',
  'experimental',
  'planned',
  'unavailable'
);

comment on type public.indicator_status is
  'implemented = computed and tested; implemented_with_limitations = computed with a documented limitation on every result; experimental = computed, method documented, not validated; planned = designed only; unavailable = a required dataset is missing.';

create table public.climate_indicators (
  id text primary key check (id ~ '^[a-z0-9_]+$'),
  name text not null,
  category text not null check (category in (
    'rainfall', 'temperature', 'variability', 'drought',
    'vegetation', 'agricultural', 'environmental', 'risk'
  )),
  description text not null,
  definition text not null,
  formula text not null,
  unit text not null,
  spatial_resolution text not null,
  temporal_resolution text not null,
  baseline_required boolean not null,
  minimum_completeness_pct numeric(5, 2) not null
    check (minimum_completeness_pct >= 0 and minimum_completeness_pct <= 100),
  reference text not null,
  limitations text[] not null default '{}',
  version text not null,
  status public.indicator_status not null,
  updated_at timestamptz not null default now()
);

comment on table public.climate_indicators is
  'Indicator registry. Status is part of the definition: a planned or unavailable indicator must not be presented as an operational product.';

create table public.climate_baselines (
  id uuid primary key default gen_random_uuid(),
  baseline_key text not null check (baseline_key ~ '^[a-z0-9-]+$'),
  version text not null,
  label text not null,
  start_year integer not null check (start_year between 1900 and 2200),
  end_year integer not null check (end_year between 1900 and 2200),
  method text not null,
  minimum_completeness_pct numeric(5, 2) not null
    check (minimum_completeness_pct >= 0 and minimum_completeness_pct <= 100),
  note text not null,
  created_at timestamptz not null default now(),
  unique (baseline_key, version),
  constraint climate_baselines_period_order check (end_year >= start_year)
);

comment on table public.climate_baselines is
  'Named reference periods. Every anomaly and climatology records the baseline it used by key and version; no period is implicit.';

create table public.analytics_runs (
  id uuid primary key default gen_random_uuid(),
  pipeline text not null default 'climate-analytics',
  engine_version text not null,
  status public.processing_run_status not null default 'running',
  site text not null,
  baseline_key text not null,
  baseline_version text not null,
  input_product_sha256 text not null,
  config_hash text not null,
  parameters jsonb not null default '{}'::jsonb,
  summary jsonb,
  confidence jsonb,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  unique (pipeline, config_hash),
  foreign key (baseline_key, baseline_version)
    references public.climate_baselines (baseline_key, version)
);

create index analytics_runs_site_idx on public.analytics_runs (site, started_at desc);
create index analytics_runs_status_idx on public.analytics_runs (status);
create index analytics_runs_finished_idx on public.analytics_runs (finished_at desc);

comment on table public.analytics_runs is
  'One row per analytics execution over one Stage 4 product. config_hash covers the input product digest, baseline and engine version, so an unchanged input is not recomputed into a duplicate run.';

create table public.indicator_results (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.analytics_runs (id) on delete cascade,
  indicator_id text not null references public.climate_indicators (id),
  site text not null,
  period_label text not null,
  period_start date,
  period_end date,
  value double precision,
  unit text not null,
  quality_status public.product_quality_status not null default 'complete',
  completeness_pct numeric(5, 2)
    check (completeness_pct is null or (completeness_pct >= 0 and completeness_pct <= 100)),
  detail jsonb not null default '{}'::jsonb,
  computed_at timestamptz not null default now(),
  unique (run_id, indicator_id, period_label),
  constraint indicator_results_missing_has_no_value
    check (quality_status <> 'missing' or value is null),
  constraint indicator_results_period_order
    check (period_start is null or period_end is null or period_end >= period_start)
);

create index indicator_results_series_idx
  on public.indicator_results (site, indicator_id, period_start desc);
create index indicator_results_indicator_idx
  on public.indicator_results (indicator_id, period_start desc);
create index indicator_results_run_idx on public.indicator_results (run_id);

comment on column public.indicator_results.value is
  'Null when the indicator could not be computed for the period. The reason is in detail.reason or the run summary; null is never a zero.';

-- ---------------------------------------------------------------------------
-- Read models
-- ---------------------------------------------------------------------------

create or replace view public.indicator_coverage
with (security_invoker = true) as
select
  i.id as indicator_id,
  i.name,
  i.category,
  i.status,
  i.unit,
  count(r.id) as result_count,
  count(distinct r.site) as sites,
  min(r.period_start) as first_period_start,
  max(r.period_end) as last_period_end,
  max(r.computed_at) as last_computed_at,
  round(avg(r.completeness_pct), 2) as mean_completeness_pct
from public.climate_indicators i
left join public.indicator_results r on r.indicator_id = i.id
group by i.id, i.name, i.category, i.status, i.unit;

comment on view public.indicator_coverage is
  'Per-indicator coverage. Every registered indicator appears, including those with zero results, so an unimplemented capability is visible rather than absent.';

create or replace view public.analytics_freshness
with (security_invoker = true) as
select
  site,
  count(*) as runs,
  max(finished_at) filter (where status in ('succeeded', 'completed_with_warnings')) as last_successful_run,
  min(started_at) as first_run,
  count(*) filter (where status = 'failed') as failed_runs,
  count(*) filter (where status = 'running') as running_runs,
  max(finished_at) filter (where status = 'failed') as last_failure,
  max(summary ->> 'latest_period_end') as latest_period_end
from public.analytics_runs
group by site;

comment on view public.analytics_freshness is
  'Data freshness (latest period present in the products) is distinct from calculation time (last_successful_run). A fresh calculation over an old input is not fresh data.';

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

alter table public.climate_indicators enable row level security;
alter table public.climate_baselines enable row level security;
alter table public.analytics_runs enable row level security;
alter table public.indicator_results enable row level security;

create policy climate_indicators_public_read
  on public.climate_indicators for select to anon, authenticated
  using (true);

create policy climate_baselines_public_read
  on public.climate_baselines for select to anon, authenticated
  using (true);

-- Published analytical results are public information: they carry no personal
-- data and the public dashboard is a stated requirement. Only the service role
-- may write them: no insert/update/delete policy exists for API roles, so a
-- client cannot fabricate an indicator value or a run.
create policy analytics_runs_public_read
  on public.analytics_runs for select to anon, authenticated
  using (true);

create policy indicator_results_public_read
  on public.indicator_results for select to anon, authenticated
  using (true);

grant select on public.climate_indicators, public.climate_baselines,
  public.analytics_runs, public.indicator_results to anon, authenticated;
grant select on public.indicator_coverage, public.analytics_freshness to anon, authenticated;

commit;
