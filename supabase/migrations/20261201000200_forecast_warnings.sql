-- ---------------------------------------------------------------------------
-- NCI 0021 — Stage 12 forecasting, warning detection and notification records
--
-- Additive only. Existing forecast runs, alerts, alert audit and verification
-- rows are untouched. Nothing here inserts a forecast, a warning or a
-- notification: those rows are written by the worker after a real request.
--
--   1. Model identity on forecast runs (model key/version, issue time) and
--      lead hours on forecast values, so a run can be compared and verified.
--   2. Forecast verification ledger with explicit sample size. Metrics are
--      stored only when the sample is large enough; the row records why not.
--   3. Warning evaluation ledger and per-hazard signals, including signals
--      that were suppressed, so a missing alert is explainable.
--   4. Official warning register. Empty until an authorised source is
--      ingested and verified; no row is ever synthesised.
--   5. Notification preferences and a delivery ledger with a dedupe key.
-- ---------------------------------------------------------------------------

alter table public.forecast_runs
  add column if not exists model_key text,
  add column if not exists model_version text,
  add column if not exists run_issue_at timestamptz,
  add column if not exists retrieval_at timestamptz;

comment on column public.forecast_runs.run_issue_at is
  'Issue time published by the provider. NULL when the provider does not expose it; never inferred from retrieval time.';

alter table public.forecast_values
  add column if not exists lead_hours integer
    check (lead_hours is null or lead_hours >= 0);

create index if not exists forecast_values_compare_idx
  on public.forecast_values (variable, valid_at, admin_area_id);
create index if not exists forecast_values_lead_idx
  on public.forecast_values (run_id, variable, lead_hours);

-- ---------------------------------------------------------------------------
-- Forecast verification
-- ---------------------------------------------------------------------------

create table public.forecast_verifications (
  id uuid primary key default gen_random_uuid(),
  run_id uuid references public.forecast_runs (id) on delete set null,
  product_slug text not null,
  model_key text,
  location_slug text not null,
  variable text not null,
  verification_source text not null,
  lead_hours integer,
  pairs integer not null default 0 check (pairs >= 0),
  status text not null default 'insufficient_sample'
    check (status in ('insufficient_sample', 'computed')),
  mae double precision,
  rmse double precision,
  bias double precision,
  event_threshold double precision,
  hits integer,
  misses integer,
  false_alarms integer,
  correct_negatives integer,
  probability_pairs integer,
  brier double precision,
  notes text,
  computed_at timestamptz not null default now()
);

comment on table public.forecast_verifications is
  'Forecast skill against a later observation set. A row with status insufficient_sample carries the pair count and withholds every metric.';

create index forecast_verifications_run_idx
  on public.forecast_verifications (run_id, variable);

-- ---------------------------------------------------------------------------
-- Warning evaluation
-- ---------------------------------------------------------------------------

create table public.warning_evaluations (
  id uuid primary key default gen_random_uuid(),
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status text not null default 'running'
    check (status in ('running', 'succeeded', 'failed')),
  rules_evaluated integer not null default 0,
  candidates integer not null default 0,
  alerts_created integer not null default 0,
  alerts_reaffirmed integer not null default 0,
  signals_suppressed integer not null default 0,
  details jsonb not null default '{}'::jsonb,
  error text
);

create table public.hazard_signals (
  id uuid primary key default gen_random_uuid(),
  evaluation_id uuid not null references public.warning_evaluations (id) on delete cascade,
  rule_id text not null,
  hazard_id text not null,
  location_slug text,
  area_scope text not null,
  severity public.alert_severity not null,
  confidence text not null check (confidence in ('low', 'medium', 'high')),
  evidence jsonb not null default '{}'::jsonb,
  valid_from timestamptz not null,
  valid_to timestamptz not null,
  alert_id uuid references public.alerts (id) on delete set null,
  outcome text not null check (outcome in ('alert_created', 'reaffirmed', 'suppressed')),
  reason text,
  detected_at timestamptz not null default now()
);

create index hazard_signals_evaluation_idx on public.hazard_signals (evaluation_id, rule_id);
create index hazard_signals_alert_idx on public.hazard_signals (alert_id);

-- ---------------------------------------------------------------------------
-- Official warnings (empty until a verified source is ingested)
-- ---------------------------------------------------------------------------

create table public.official_warnings (
  id uuid primary key default gen_random_uuid(),
  issuer text not null,
  title text not null,
  summary text not null,
  source_url text not null,
  source_reference text,
  document_checksum text,
  issued_at timestamptz not null,
  valid_from timestamptz,
  valid_to timestamptz,
  severity public.alert_severity not null default 'information',
  areas text[] not null default '{}'::text[],
  verified boolean not null default false,
  verified_by text,
  verified_at timestamptz,
  verification_note text,
  created_at timestamptz not null default now()
);

comment on table public.official_warnings is
  'A preserved official warning from an authorised issuer. Publicly readable only once verified; a row is never generated by NCI rules.';

-- ---------------------------------------------------------------------------
-- Notifications
-- ---------------------------------------------------------------------------

create table public.notification_preferences (
  id uuid primary key default gen_random_uuid(),
  subscriber_ref text not null check (char_length(subscriber_ref) between 3 and 120),
  channel text not null check (channel in ('in_app', 'email', 'sms', 'whatsapp')),
  destination_hint text,
  area_slugs text[] not null default '{}'::text[],
  hazards text[] not null default '{}'::text[],
  min_severity public.alert_severity not null default 'advisory',
  active boolean not null default true,
  verified boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (subscriber_ref, channel)
);

comment on table public.notification_preferences is
  'Per-subscriber channel preference. A destination is stored only as a masked hint; the address itself is not kept in this table.';

create table public.notification_deliveries (
  id uuid primary key default gen_random_uuid(),
  alert_id uuid not null references public.alerts (id) on delete cascade,
  subscriber_ref text not null,
  channel text not null check (channel in ('in_app', 'email', 'sms', 'whatsapp')),
  dedupe_key text not null unique,
  status text not null
    check (status in ('queued', 'sent', 'blocked', 'failed', 'suppressed')),
  reason text,
  provider text,
  attempted_at timestamptz not null default now(),
  delivered_at timestamptz
);

create index notification_deliveries_alert_idx
  on public.notification_deliveries (alert_id, channel);

create trigger notification_preferences_set_updated_at
  before update on public.notification_preferences
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

alter table public.forecast_verifications enable row level security;
alter table public.warning_evaluations enable row level security;
alter table public.hazard_signals enable row level security;
alter table public.official_warnings enable row level security;
alter table public.notification_preferences enable row level security;
alter table public.notification_deliveries enable row level security;

create policy forecast_verifications_public_read
  on public.forecast_verifications for select to anon, authenticated using (true);

create policy warning_evaluations_public_read
  on public.warning_evaluations for select to anon, authenticated using (true);

create policy hazard_signals_staff_read
  on public.hazard_signals for select to authenticated using (public.is_staff());

create policy official_warnings_verified_read
  on public.official_warnings for select to anon, authenticated using (verified);

create policy official_warnings_staff_read
  on public.official_warnings for select to authenticated using (public.is_staff());

create policy notification_preferences_staff_read
  on public.notification_preferences for select to authenticated using (public.is_staff());

create policy notification_deliveries_staff_read
  on public.notification_deliveries for select to authenticated using (public.is_staff());

grant all on public.forecast_verifications to service_role;
grant all on public.warning_evaluations to service_role;
grant all on public.hazard_signals to service_role;
grant all on public.official_warnings to service_role;
grant all on public.notification_preferences to service_role;
grant all on public.notification_deliveries to service_role;
