-- ---------------------------------------------------------------------------
-- NCI 0012 — Climate risk, exposure/vulnerability registries, predictive
-- intelligence and the early-warning lifecycle
--
-- Stage 6 adds a risk layer on top of Stage 5 indicators. It deliberately does
-- NOT introduce a composite risk score: the tables can represent hazard-only
-- screening, and a full risk classification only when exposure and
-- vulnerability evidence exist at a comparable resolution.
--
-- Design rules enforced here
--   * Registry rows describe a method; they do not assert that data exists.
--     `status` is part of the definition and defaults to non-operational.
--   * Every analytical row points at a `risk_runs` row, so no result can exist
--     without provenance.
--   * Alerts always carry an evidence payload, a source class and a review
--     requirement. NCI-generated alerts are never written as `published`
--     without an approval record.
--   * Audit rows are append-only.
-- ---------------------------------------------------------------------------

begin;

create type public.hazard_status as enum (
  'monitoring',
  'experimental',
  'planned',
  'unavailable'
);

comment on type public.hazard_status is
  'monitoring = computed from validated indicators but not institutionally validated; experimental = computed, method documented, not validated; planned = designed only; unavailable = a required dataset is missing. No hazard is marked operational because a registry entry exists.';

create type public.alert_status as enum (
  'draft',
  'under_review',
  'approved',
  'published',
  'expired',
  'cancelled',
  'rejected'
);

create type public.alert_severity as enum (
  'information',
  'advisory',
  'watch',
  'warning',
  'emergency'
);

comment on type public.alert_severity is
  'Application categories only. `emergency` is reserved for an authorised institution and can never be produced by the NCI rule engine.';

create type public.evidence_class as enum (
  'official_warning',
  'nci_analysis',
  'nci_experimental_prediction',
  'third_party_forecast',
  'climate_projection'
);

-- ---------------------------------------------------------------------------
-- Run provenance
-- ---------------------------------------------------------------------------

create table public.risk_runs (
  id uuid primary key default gen_random_uuid(),
  pipeline text not null default 'climate-risk',
  engine_version text not null,
  status public.processing_run_status not null default 'running',
  config_hash text not null,
  input_digest text,
  parameters jsonb not null default '{}'::jsonb,
  summary jsonb,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  unique (pipeline, config_hash)
);

create index risk_runs_finished_idx on public.risk_runs (finished_at desc);

comment on table public.risk_runs is
  'One row per risk-engine execution. config_hash covers engine version, input digests and methodology, so identical work is not duplicated.';

-- ---------------------------------------------------------------------------
-- Registries
-- ---------------------------------------------------------------------------

create table public.climate_hazards (
  id text primary key check (id ~ '^[a-z0-9_]+$'),
  name text not null,
  hazard_group text not null check (hazard_group in (
    'meteorological', 'agricultural', 'hydrological', 'environmental'
  )),
  description text not null,
  definition text not null,
  required_data text[] not null default '{}',
  detection_method text not null,
  temporal_scale text not null,
  spatial_resolution text not null,
  threshold_method text not null,
  thresholds jsonb not null default '[]'::jsonb,
  validation_requirements text[] not null default '{}',
  limitations text[] not null default '{}',
  indicator_ids text[] not null default '{}',
  version text not null,
  status public.hazard_status not null,
  updated_at timestamptz not null default now()
);

comment on table public.climate_hazards is
  'Hazard registry. Thresholds are published with their source; an application convention is never described as an official operational threshold.';

create table public.exposure_datasets (
  id text primary key check (id ~ '^[a-z0-9_-]+$'),
  asset_class text not null,
  name text not null,
  provider text not null,
  product text not null,
  product_version text not null,
  coverage text not null,
  reference_period text,
  spatial_resolution text,
  methodology text,
  licence text,
  permitted_use text,
  quality_note text,
  limitations text[] not null default '{}',
  status text not null check (status in (
    'acquired', 'access_requested', 'not_acquired', 'not_requested'
  )),
  source_url text,
  updated_at timestamptz not null default now()
);

comment on table public.exposure_datasets is
  'Exposure data registry. A dataset marked acquired means its files are held and checksummed, not that an exposure statistic has been computed.';

create table public.vulnerability_indicators (
  id text primary key check (id ~ '^[a-z0-9_]+$'),
  name text not null,
  dimension text not null,
  description text not null,
  required_data text[] not null default '{}',
  reference_source text not null,
  reference_year integer,
  spatial_resolution text,
  minimum_coverage_pct numeric(5, 2) not null default 80
    check (minimum_coverage_pct between 0 and 100),
  required_for_composite boolean not null default true,
  limitations text[] not null default '{}',
  status text not null check (status in (
    'acquired', 'access_requested', 'not_acquired', 'not_requested'
  )),
  updated_at timestamptz not null default now()
);

comment on table public.vulnerability_indicators is
  'Vulnerability indicator registry. No individual-level or inferred personal vulnerability is stored.';

create table public.risk_methodologies (
  id text not null check (id ~ '^[a-z0-9_-]+$'),
  version text not null,
  framework text not null,
  description text not null,
  components text[] not null,
  combination_method text not null,
  weighting text not null,
  normalisation text not null,
  spatial_resolution text not null,
  missing_data_treatment text not null,
  assumptions text[] not null default '{}',
  limitations text[] not null default '{}',
  review_status text not null check (review_status in (
    'documented', 'internal_review', 'institutional_review', 'approved'
  )),
  primary key (id, version)
);

-- ---------------------------------------------------------------------------
-- Hazard and drought assessment outputs
-- ---------------------------------------------------------------------------

create table public.hazard_assessments (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.risk_runs (id) on delete cascade,
  methodology_id text not null,
  methodology_version text not null,
  site text not null,
  hazard_id text not null references public.climate_hazards (id),
  period_label text not null,
  period_start date,
  period_end date,
  level public.risk_severity not null default 'unknown',
  basis text not null,
  exposure_status text not null,
  vulnerability_status text not null,
  evidence jsonb not null default '{}'::jsonb,
  completeness_pct numeric(5, 2)
    check (completeness_pct is null or completeness_pct between 0 and 100),
  created_at timestamptz not null default now(),
  unique (run_id, site, hazard_id, period_label),
  foreign key (methodology_id, methodology_version)
    references public.risk_methodologies (id, version),
  constraint hazard_assessments_period_order
    check (period_start is null or period_end is null or period_end >= period_start)
);

create index hazard_assessments_site_idx
  on public.hazard_assessments (site, hazard_id, period_start desc);

comment on column public.hazard_assessments.level is
  'Hazard level only. `risk_severity` is reused for ordering, but exposure_status/vulnerability_status state whether a risk classification could be made at all.';

create table public.drought_monitoring (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.risk_runs (id) on delete cascade,
  site text not null,
  period_label text not null,
  period_start date,
  period_end date,
  spi_3 double precision,
  spi_6 double precision,
  spi_12 double precision,
  drought_class text not null,
  persistence_months integer not null default 0 check (persistence_months >= 0),
  severity_spi_3 double precision,
  change_3m double precision,
  meteorological_only boolean not null default true,
  agricultural_status text not null default 'not_assessed',
  hydrological_status text not null default 'not_assessed',
  review_required boolean not null default true,
  evidence jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (run_id, site, period_label)
);

create index drought_monitoring_site_idx
  on public.drought_monitoring (site, period_start desc);

create table public.agriculture_monitoring (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.risk_runs (id) on delete cascade,
  site text not null,
  season text not null check (season in ('MAM', 'OND')),
  year integer not null check (year between 1900 and 2200),
  total_mm double precision,
  baseline_mean_mm double precision,
  departure_pct double precision,
  percentile_rank double precision check (percentile_rank is null or percentile_rank between 0 and 100),
  comparison text,
  longest_dry_spell_days integer check (longest_dry_spell_days is null or longest_dry_spell_days >= 0),
  wet_days integer check (wet_days is null or wet_days >= 0),
  mean_tmax_c double precision,
  crop_specific boolean not null default false,
  evidence jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (run_id, site, season, year)
);

comment on table public.agriculture_monitoring is
  'Seasonal rainfall and dry-spell monitoring. crop_specific is false because no verified crop calendar or crop distribution is held.';

create table public.extreme_events (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.risk_runs (id) on delete cascade,
  site text not null,
  hazard_id text not null references public.climate_hazards (id),
  event_type text not null,
  start_date date not null,
  end_date date not null,
  duration_days integer not null check (duration_days >= 1),
  peak_value double precision,
  threshold_value double precision,
  unit text not null,
  method text not null,
  evidence_class public.evidence_class not null default 'nci_analysis',
  quality_note text,
  evidence jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (run_id, site, hazard_id, start_date),
  constraint extreme_events_order check (end_date >= start_date)
);

create index extreme_events_site_idx
  on public.extreme_events (site, start_date desc);

-- ---------------------------------------------------------------------------
-- Forecast and projection source registries
-- ---------------------------------------------------------------------------

create table public.forecast_sources (
  id text primary key check (id ~ '^[a-z0-9_-]+$'),
  provider text not null,
  product text not null,
  model_name text not null,
  access_method text not null,
  licence text,
  spatial_resolution text,
  temporal_resolution text,
  max_horizon_hours integer,
  status text not null check (status in (
    'acquired', 'access_requested', 'not_acquired', 'not_requested'
  )),
  limitations text[] not null default '{}',
  last_verified_at timestamptz,
  notes text,
  updated_at timestamptz not null default now()
);

create table public.forecast_cycles (
  id uuid primary key default gen_random_uuid(),
  source_id text not null references public.forecast_sources (id),
  run_time timestamptz not null,
  forecast_hour integer not null check (forecast_hour >= 0),
  valid_time timestamptz not null,
  variables text[] not null default '{}',
  grid_shape text,
  bounds jsonb,
  storage_path text not null,
  sha256 text not null,
  extracted jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  unique (source_id, run_time, forecast_hour)
);

comment on table public.forecast_cycles is
  'One row per held NWP cycle. A cycle with forecast_hour = 0 is an analysis, not a forecast, and the API must say so.';

create table public.climate_projection_sources (
  id text primary key check (id ~ '^[a-z0-9_-]+$'),
  provider text not null,
  product text not null,
  model text not null,
  scenario text,
  reference_period text,
  projection_period text,
  variable text,
  spatial_resolution text,
  downscaling_method text,
  bias_correction_method text,
  ensemble_members integer check (ensemble_members is null or ensemble_members > 0),
  status text not null check (status in (
    'acquired', 'access_requested', 'not_acquired', 'not_requested'
  )),
  limitations text[] not null default '{}',
  updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Predictions
-- ---------------------------------------------------------------------------

create table public.model_predictions (
  id uuid primary key default gen_random_uuid(),
  model_version_id uuid not null references public.model_versions (id) on delete cascade,
  run_id uuid references public.risk_runs (id) on delete set null,
  site text not null,
  target text not null,
  valid_at date not null,
  horizon_months integer not null default 1 check (horizon_months >= 1),
  value double precision not null,
  lower_bound double precision,
  upper_bound double precision,
  baseline_value double precision,
  baseline_name text not null,
  features_asof date not null,
  evidence_class public.evidence_class not null default 'nci_experimental_prediction',
  detail jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (model_version_id, site, target, valid_at),
  constraint model_predictions_bounds
    check (lower_bound is null or upper_bound is null or lower_bound <= upper_bound),
  constraint model_predictions_no_lookahead
    check (features_asof < valid_at)
);

comment on table public.model_predictions is
  'Stored model output. An experimental prediction is not an observation, a forecast from an official authority, or a warning.';

-- ---------------------------------------------------------------------------
-- Alerts and append-only audit
-- ---------------------------------------------------------------------------

create table public.alerts (
  id uuid primary key default gen_random_uuid(),
  alert_key text not null check (char_length(alert_key) between 3 and 200),
  revision integer not null default 1 check (revision >= 1),
  hazard_id text not null references public.climate_hazards (id),
  area_scope text not null,
  admin_area_id uuid references public.admin_areas (id) on delete set null,
  severity public.alert_severity not null,
  status public.alert_status not null default 'draft',
  title text not null,
  summary text not null,
  evidence_class public.evidence_class not null,
  evidence jsonb not null default '{}'::jsonb,
  triggering_indicator text not null,
  trigger_threshold text not null,
  confidence_note text not null,
  recommended_action text,
  issuing_authority text not null,
  requires_review boolean not null default true,
  created_by text not null,
  run_id uuid references public.risk_runs (id) on delete set null,
  valid_from timestamptz not null,
  valid_to timestamptz not null,
  issued_at timestamptz,
  approved_by text,
  approved_at timestamptz,
  published_at timestamptz,
  expired_at timestamptz,
  cancelled_at timestamptz,
  supersedes_id uuid references public.alerts (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (alert_key, revision),
  constraint alerts_validity_order check (valid_to > valid_from),
  constraint alerts_publication_complete
    check (
      status not in ('approved', 'published')
      or (approved_by is not null and approved_at is not null)
    ),
  constraint alerts_emergency_reserved
    check (severity <> 'emergency' or evidence_class = 'official_warning')
);

create index alerts_status_idx on public.alerts (status, valid_to desc);
create index alerts_area_idx on public.alerts (area_scope, created_at desc);

create trigger alerts_set_updated_at
  before update on public.alerts
  for each row execute function public.set_updated_at();

create table public.alert_audit (
  id bigint generated always as identity primary key,
  -- Audit history outlives the alert row: deletion is restricted, and an alert
  -- is closed by expiry or cancellation rather than removed.
  alert_id uuid not null references public.alerts (id) on delete restrict,
  occurred_at timestamptz not null default now(),
  actor text not null,
  actor_role text not null,
  action text not null,
  from_status public.alert_status,
  to_status public.alert_status,
  note text,
  evidence jsonb not null default '{}'::jsonb
);

create index alert_audit_alert_idx on public.alert_audit (alert_id, occurred_at desc);

create table public.alert_verifications (
  id uuid primary key default gen_random_uuid(),
  alert_id uuid not null references public.alerts (id) on delete restrict,
  verified_at timestamptz not null default now(),
  outcome text not null check (outcome in (
    'observed', 'partially_observed', 'not_observed', 'unknown'
  )),
  verification_source text not null,
  lead_time_hours numeric,
  verified_by text not null,
  notes text,
  evidence jsonb not null default '{}'::jsonb
);

comment on table public.alert_verifications is
  'Outcome of an issued alert. Empty until an alert is issued and an event outcome is independently observed. A false alarm is recorded here, never inferred.';

create index alert_verifications_alert_idx on public.alert_verifications (alert_id);

create or replace function public.prevent_alert_audit_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'alert_audit is append-only';
end;
$$;

create trigger alert_audit_no_change
  before update or delete on public.alert_audit
  for each row execute function public.prevent_alert_audit_mutation();

-- ---------------------------------------------------------------------------
-- Read models
-- ---------------------------------------------------------------------------

create or replace view public.public_alert_feed
with (security_invoker = true) as
select a.*
from public.alerts a
join (
  select alert_key, max(revision) as revision
  from public.alerts
  where status in ('approved', 'published', 'expired', 'cancelled')
  group by alert_key
) latest on latest.alert_key = a.alert_key and latest.revision = a.revision
where a.status in ('approved', 'published', 'expired', 'cancelled');

comment on view public.public_alert_feed is
  'Latest reviewed revision of each alert. Draft and under-review rows are never exposed.';

create or replace view public.risk_freshness
with (security_invoker = true) as
select
  a.site,
  max(r.finished_at) as last_run,
  count(distinct r.id) as runs,
  max(a.period_label) as latest_period,
  count(distinct a.id) as hazard_assessments,
  count(distinct e.id) as extreme_events
from public.hazard_assessments a
join public.risk_runs r on r.id = a.run_id
left join public.extreme_events e on e.run_id = a.run_id and e.site = a.site
where r.status in ('succeeded', 'completed_with_warnings')
group by a.site;

comment on view public.risk_freshness is
  'Whether the risk layer has been recomputed for a site. Not the same fact as how recent the underlying climate data is.';

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

alter table public.risk_runs enable row level security;
alter table public.climate_hazards enable row level security;
alter table public.exposure_datasets enable row level security;
alter table public.vulnerability_indicators enable row level security;
alter table public.risk_methodologies enable row level security;
alter table public.hazard_assessments enable row level security;
alter table public.drought_monitoring enable row level security;
alter table public.agriculture_monitoring enable row level security;
alter table public.extreme_events enable row level security;
alter table public.forecast_sources enable row level security;
alter table public.forecast_cycles enable row level security;
alter table public.climate_projection_sources enable row level security;
alter table public.model_predictions enable row level security;
alter table public.alerts enable row level security;
alter table public.alert_audit enable row level security;
alter table public.alert_verifications enable row level security;

create policy climate_hazards_public_read
  on public.climate_hazards for select to anon, authenticated using (true);
create policy exposure_datasets_public_read
  on public.exposure_datasets for select to anon, authenticated using (true);
create policy vulnerability_indicators_public_read
  on public.vulnerability_indicators for select to anon, authenticated using (true);
create policy risk_methodologies_public_read
  on public.risk_methodologies for select to anon, authenticated using (true);
create policy risk_runs_public_read
  on public.risk_runs for select to anon, authenticated using (true);
create policy hazard_assessments_public_read
  on public.hazard_assessments for select to anon, authenticated using (true);
create policy drought_monitoring_public_read
  on public.drought_monitoring for select to anon, authenticated using (true);
create policy agriculture_monitoring_public_read
  on public.agriculture_monitoring for select to anon, authenticated using (true);
create policy extreme_events_public_read
  on public.extreme_events for select to anon, authenticated using (true);
create policy forecast_sources_public_read
  on public.forecast_sources for select to anon, authenticated using (true);
create policy forecast_cycles_public_read
  on public.forecast_cycles for select to anon, authenticated using (true);
create policy climate_projection_sources_public_read
  on public.climate_projection_sources for select to anon, authenticated using (true);

-- Experimental predictions are labelled as such by evidence_class. They are
-- readable because the dashboard must be able to show uncertainty and model
-- identity; they are never presented as official forecasts.
create policy model_predictions_public_read
  on public.model_predictions for select to anon, authenticated
  using (
    evidence_class <> 'official_warning'
    and exists (
      select 1 from public.model_versions m
      where m.id = model_version_id
        and m.status in ('evaluating', 'approved', 'deployed', 'retired')
    )
  );

-- Only reviewed alerts are visible to public roles.
create policy alerts_reviewed_read
  on public.alerts for select to anon, authenticated
  using (status in ('approved', 'published', 'expired', 'cancelled'));

create policy alert_audit_read
  on public.alert_audit for select to authenticated
  using (true);

create policy alert_verifications_read
  on public.alert_verifications for select to authenticated
  using (true);

-- No insert/update/delete policy for API roles on any Stage 6 table: the
-- service role writes, and the API's approval route is gated by an operator
-- credential. RLS therefore cannot be bypassed to publish an alert.

grant select on
  public.risk_runs,
  public.climate_hazards,
  public.exposure_datasets,
  public.vulnerability_indicators,
  public.risk_methodologies,
  public.hazard_assessments,
  public.drought_monitoring,
  public.agriculture_monitoring,
  public.extreme_events,
  public.forecast_sources,
  public.forecast_cycles,
  public.climate_projection_sources,
  public.model_predictions,
  public.alerts
to anon, authenticated;

grant select on public.alert_audit, public.alert_verifications, public.public_alert_feed, public.risk_freshness
to authenticated;
grant select on public.public_alert_feed, public.risk_freshness to anon;

commit;
