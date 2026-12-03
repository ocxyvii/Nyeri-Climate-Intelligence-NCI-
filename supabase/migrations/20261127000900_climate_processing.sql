-- ---------------------------------------------------------------------------
-- NCI 0009 — Climate data processing
--
-- Stage 4 turns acquired files into analysis-ready products. It needs:
--   * the canonical variable dictionary (one row per measurable quantity),
--   * a processing run register with a reproducibility hash,
--   * per-step execution records,
--   * lineage edges between dataset versions,
--   * a place for period products that are either area-based (admin_areas) or
--     point-based (a gridded product sampled at one location).
--
-- `climate_aggregates` already existed for area aggregates; it is extended
-- rather than duplicated. Its NOT NULL links to a dataset version and an admin
-- area become conditional, because a point product from an acquired file may
-- be computed before the registry row is approved and has no area at all.
-- The constraint that replaces them keeps the table honest: a product is either
-- placed in an administrative area or at a coordinate, and it is traceable to a
-- dataset version or to a processing run.
-- ---------------------------------------------------------------------------

begin;

create type public.processing_run_status as enum (
  'running',
  'succeeded',
  'completed_with_warnings',
  'failed',
  'cancelled'
);

create type public.product_quality_status as enum (
  'complete',
  'incomplete',
  'missing'
);

comment on type public.product_quality_status is
  'complete = every expected observation contributed; incomplete = a value exists but coverage is short; missing = no usable observation, and the value is null.';

-- ---------------------------------------------------------------------------
-- Canonical variable dictionary
-- ---------------------------------------------------------------------------

create table public.climate_variables (
  name text primary key check (name ~ '^[a-z0-9_]+$'),
  label text not null,
  definition text not null,
  canonical_unit text not null,
  variable_kind text not null,
  aggregation text not null check (aggregation in ('sum', 'mean', 'min', 'max', 'count')),
  valid_min double precision,
  valid_max double precision,
  suspect_min double precision,
  suspect_max double precision,
  documentation text not null,
  notes text,
  updated_at timestamptz not null default now(),
  constraint climate_variables_range_order
    check (valid_min is null or valid_max is null or valid_max >= valid_min),
  constraint climate_variables_suspect_order
    check (suspect_min is null or suspect_max is null or suspect_max >= suspect_min)
);

comment on table public.climate_variables is
  'One canonical definition per measurable quantity. Rows are written by nci-process from nci_process/variables.py; source mappings stay in code so a mapping cannot drift from its documentation.';

comment on column public.climate_variables.aggregation is
  'Permitted period aggregation for this variable. Temperature is never summed; rainfall depth is never averaged into a period total.';

-- ---------------------------------------------------------------------------
-- Processing runs and steps
-- ---------------------------------------------------------------------------

create table public.processing_runs (
  id uuid primary key default gen_random_uuid(),
  pipeline text not null check (pipeline ~ '^[a-z0-9][a-z0-9-]{1,79}$'),
  status public.processing_run_status not null default 'running',
  code_version text not null,
  config_hash text not null check (char_length(config_hash) = 64),
  parameters jsonb not null default '{}'::jsonb,
  quality_summary jsonb not null default '{}'::jsonb,
  dataset_version_id uuid references public.dataset_versions (id) on delete set null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  created_by uuid references auth.users (id) on delete set null,
  unique (pipeline, config_hash),
  constraint processing_runs_finish_order check (finished_at is null or finished_at >= started_at),
  constraint processing_runs_finished_status
    check ((status = 'running') or finished_at is not null)
);

comment on table public.processing_runs is
  'One execution of one pipeline. (pipeline, config_hash) is unique so an identical re-run is idempotent rather than a duplicate.';

create index processing_runs_started_idx on public.processing_runs (started_at desc);
create index processing_runs_status_idx on public.processing_runs (status);

create table public.processing_steps (
  id bigint generated always as identity primary key,
  run_id uuid not null references public.processing_runs (id) on delete cascade,
  sequence integer not null check (sequence >= 0),
  name text not null,
  status text not null check (status in ('ok', 'warning', 'error', 'skipped')),
  detail jsonb not null default '{}'::jsonb,
  logged_at timestamptz not null default now(),
  unique (run_id, sequence)
);

comment on table public.processing_steps is
  'Structured execution log. Free-text application logs stay out of the database; this records what a reviewer needs.';

-- ---------------------------------------------------------------------------
-- Lineage
-- ---------------------------------------------------------------------------

create table public.dataset_dependencies (
  id uuid primary key default gen_random_uuid(),
  upstream_dataset_version_id uuid not null
    references public.dataset_versions (id) on delete cascade,
  downstream_dataset_version_id uuid not null
    references public.dataset_versions (id) on delete cascade,
  relationship text not null default 'derived_from'
    check (relationship in ('derived_from', 'reprocessed_from', 'supersedes', 'combined_with')),
  processing_run_id uuid references public.processing_runs (id) on delete set null,
  notes text,
  created_at timestamptz not null default now(),
  unique (upstream_dataset_version_id, downstream_dataset_version_id, relationship),
  constraint dataset_dependencies_acyclic check (upstream_dataset_version_id <> downstream_dataset_version_id)
);

comment on table public.dataset_dependencies is
  'Directed lineage between dataset versions. Used to find which products a revised source invalidates.';

create index dataset_dependencies_downstream_idx
  on public.dataset_dependencies (downstream_dataset_version_id);
create index dataset_dependencies_upstream_idx
  on public.dataset_dependencies (upstream_dataset_version_id);

-- ---------------------------------------------------------------------------
-- Extend the area aggregate table into a general period-product table
-- ---------------------------------------------------------------------------

alter table public.climate_aggregates
  alter column dataset_version_id drop not null,
  alter column admin_area_id drop not null,
  -- A period with no usable observation must store NULL. With a NOT NULL value
  -- the only alternatives would be to omit the period or to write a zero, and
  -- writing zero is a false claim that it did not rain.
  alter column value drop not null,
  -- Products belong to their run: removing the run removes them. SET NULL would
  -- leave an orphan that violates climate_aggregates_source.
  add column processing_run_id uuid references public.processing_runs (id) on delete cascade,
  add column period_label text,
  add column latitude double precision,
  add column longitude double precision,
  add column contributing_count integer check (contributing_count is null or contributing_count >= 0),
  add column expected_count integer check (expected_count is null or expected_count >= 0),
  add column completeness_pct numeric(5, 2)
    check (completeness_pct is null or (completeness_pct >= 0 and completeness_pct <= 100)),
  add column quality_status public.product_quality_status not null default 'complete',
  add constraint climate_aggregates_source
    check (dataset_version_id is not null or processing_run_id is not null),
  add constraint climate_aggregates_placement
    check (
      admin_area_id is not null
      or (latitude is not null and longitude is not null and latitude between -90 and 90)
    ),
  add constraint climate_aggregates_longitude_range
    check (longitude is null or (longitude >= -180 and longitude <= 180)),
  add constraint climate_aggregates_counts
    check (
      contributing_count is null
      or expected_count is null
      or contributing_count <= expected_count
    ),
  add constraint climate_aggregates_missing_has_no_value
    check (
      (quality_status = 'missing' and value is null)
      or (quality_status <> 'missing' and value is not null)
    );

comment on column public.climate_aggregates.latitude is
  'Set for a point product (a gridded source sampled at one location). Null when the product is placed in an administrative area.';

comment on column public.climate_aggregates.completeness_pct is
  'Share of expected observations that contributed to the value. A complete-looking number with low completeness is a reporting error.';

comment on column public.climate_aggregates.quality_status is
  'complete | incomplete | missing. A missing period stores a null value; it is never written as zero.';

create unique index climate_aggregates_run_period_key
  on public.climate_aggregates (processing_run_id, variable, period, period_start)
  where processing_run_id is not null;

create index climate_aggregates_run_idx
  on public.climate_aggregates (processing_run_id);
create index climate_aggregates_variable_period_idx
  on public.climate_aggregates (variable, period, period_start desc);

-- ---------------------------------------------------------------------------
-- Availability read model
-- ---------------------------------------------------------------------------

create or replace view public.data_availability
with (security_invoker = true) as
select
  v.name as variable,
  v.label,
  v.canonical_unit,
  count(a.id) as product_count,
  count(*) filter (where a.quality_status = 'complete') as complete_products,
  count(*) filter (where a.quality_status = 'incomplete') as incomplete_products,
  count(*) filter (where a.quality_status = 'missing') as missing_products,
  min(a.period_start) as first_period_start,
  max(a.period_end) as last_period_end,
  round(avg(a.completeness_pct), 2) as mean_completeness_pct,
  count(distinct a.processing_run_id) as processing_runs
from public.climate_variables v
left join public.climate_aggregates a on a.variable = v.name
group by v.name, v.label, v.canonical_unit;

comment on view public.data_availability is
  'Per-variable availability: periods covered, completeness and the number of processing runs. A variable with zero products is listed so absence is visible rather than invisible.';

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

alter table public.climate_variables enable row level security;
alter table public.processing_runs enable row level security;
alter table public.processing_steps enable row level security;
alter table public.dataset_dependencies enable row level security;

create policy climate_variables_public_read
  on public.climate_variables for select to anon, authenticated
  using (true);

create policy processing_runs_staff_read
  on public.processing_runs for select to authenticated
  using (public.is_staff());

create policy processing_steps_staff_read
  on public.processing_steps for select to authenticated
  using (public.is_staff());

create policy dataset_dependencies_staff_read
  on public.dataset_dependencies for select to authenticated
  using (public.is_staff());

-- No INSERT/UPDATE/DELETE policies: the processing worker writes with the
-- service role. API roles cannot fabricate a run, a step, a lineage edge or a
-- climate value.
grant select on public.climate_variables to anon, authenticated;
grant select on public.processing_runs, public.processing_steps,
  public.dataset_dependencies to authenticated;
grant select on public.data_availability to anon, authenticated;

commit;
