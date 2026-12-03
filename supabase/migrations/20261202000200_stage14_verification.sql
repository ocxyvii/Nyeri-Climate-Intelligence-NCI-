-- ---------------------------------------------------------------------------
-- NCI 0025 — Stage 14 scientific verification and continuous monitoring
--
-- Additive only. Existing observations, forecasts, alerts, model versions,
-- quality reports and alert verification rows are preserved.
--
--   1. Verification runs and findings, one record per executed check.
--   2. Cross-source comparison reports that state overlap and sample size.
--   3. Analytical reference-test results with a stable engine version.
--   4. Data coverage snapshots at source / variable / area level.
--   5. Model monitoring reports (no automatic retraining or promotion).
--   6. Alert verification classification (correct, false alarm, missed,
--      insufficient evidence) without overwriting the original outcome.
--   7. Administrator notifications for stale or failed critical inputs.
--   8. An improvement register driven by actual findings.
-- ---------------------------------------------------------------------------

begin;

-- ---------------------------------------------------------------------------
-- Verification runs
-- ---------------------------------------------------------------------------

create table if not exists public.verification_runs (
  id uuid primary key default gen_random_uuid(),
  run_kind text not null
    check (run_kind in (
      'full', 'quality', 'freshness', 'cross_source',
      'forecast', 'alert', 'model', 'coverage', 'analytical'
    )),
  status text not null default 'running'
    check (status in ('running', 'succeeded', 'failed')),
  engine_version text not null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  summary jsonb not null default '{}'::jsonb,
  error text
);

comment on table public.verification_runs is
  'One execution of the Stage 14 verification framework. A run reports only checks it actually performed; unavailable checks are recorded as missing, never as passes.';

create index if not exists verification_runs_started_idx
  on public.verification_runs (started_at desc);
create index if not exists verification_runs_kind_idx
  on public.verification_runs (run_kind, started_at desc);

-- ---------------------------------------------------------------------------
-- Findings
-- ---------------------------------------------------------------------------

create table if not exists public.verification_findings (
  id bigint generated always as identity primary key,
  run_id uuid not null references public.verification_runs (id) on delete cascade,
  domain text not null
    check (domain in (
      'quality', 'freshness', 'cross_source', 'forecast',
      'alert', 'model', 'coverage', 'analytical', 'improvement'
    )),
  check_name text not null,
  status text not null
    check (status in ('pass', 'warning', 'fail', 'missing', 'not_applicable')),
  severity text not null default 'info'
    check (severity in ('info', 'low', 'medium', 'high', 'critical')),
  entity_type text,
  entity_id text,
  message text not null,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

comment on table public.verification_findings is
  'A single check result. `missing` means the evidence or input was unavailable; it is never displayed as a pass.';

create index if not exists verification_findings_run_idx
  on public.verification_findings (run_id, domain, status);
create index if not exists verification_findings_severity_idx
  on public.verification_findings (severity, created_at desc);

-- ---------------------------------------------------------------------------
-- Cross-source comparison
-- ---------------------------------------------------------------------------

create table if not exists public.cross_validation_reports (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.verification_runs (id) on delete cascade,
  variable text not null,
  source_a text not null,
  source_b text not null,
  overlap_start date,
  overlap_end date,
  pairs integer not null default 0 check (pairs >= 0),
  status text not null
    check (status in ('computed', 'insufficient_sample', 'no_overlap', 'not_comparable')),
  statistics jsonb not null default '{}'::jsonb,
  explanation text not null,
  created_at timestamptz not null default now()
);

comment on table public.cross_validation_reports is
  'Comparison of independent sources only where their definitions, units and periods are comparable. No assumption that two sources should be identical.';

create index if not exists cross_validation_run_idx
  on public.cross_validation_reports (run_id, variable);

-- ---------------------------------------------------------------------------
-- Analytical reference tests
-- ---------------------------------------------------------------------------

create table if not exists public.analytical_validation_results (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.verification_runs (id) on delete cascade,
  test_key text not null,
  description text not null,
  reference text not null,
  status text not null
    check (status in ('pass', 'fail', 'missing')),
  expected jsonb not null default '{}'::jsonb,
  observed jsonb not null default '{}'::jsonb,
  details jsonb not null default '{}'::jsonb,
  engine_version text not null,
  created_at timestamptz not null default now()
);

create index if not exists analytical_validation_run_idx
  on public.analytical_validation_results (run_id, test_key);

-- ---------------------------------------------------------------------------
-- Coverage snapshots
-- ---------------------------------------------------------------------------

create table if not exists public.coverage_reports (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.verification_runs (id) on delete cascade,
  scope text not null,
  generated_at timestamptz not null default now(),
  summary jsonb not null default '{}'::jsonb,
  cells jsonb not null default '[]'::jsonb
);

comment on table public.coverage_reports is
  'Observed coverage, not nominal provider coverage. A cell describes records actually stored for a product, variable and area.';

create index if not exists coverage_reports_generated_idx
  on public.coverage_reports (generated_at desc);

-- ---------------------------------------------------------------------------
-- Model monitoring
-- ---------------------------------------------------------------------------

create table if not exists public.model_monitoring_reports (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.verification_runs (id) on delete cascade,
  model_version_id uuid references public.model_versions (id) on delete cascade,
  model_key text,
  version text,
  status text not null
    check (status in ('healthy', 'review_required', 'failed', 'not_monitored')),
  review_required boolean not null default false,
  checks jsonb not null default '[]'::jsonb,
  metrics jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

comment on table public.model_monitoring_reports is
  'Monitoring evidence only. No report trains, promotes, replaces or retires a model automatically.';

create index if not exists model_monitoring_run_idx
  on public.model_monitoring_reports (run_id, status);

-- ---------------------------------------------------------------------------
-- Alert verification classification
-- ---------------------------------------------------------------------------

alter table public.alert_verifications
  add column if not exists verification_run_id uuid
    references public.verification_runs (id) on delete set null,
  add column if not exists classification text
    check (classification in (
      'correct_detection', 'false_alarm', 'missed_event',
      'insufficient_evidence', 'not_applicable'
    )),
  add column if not exists geographic_assessment text
    check (geographic_assessment in ('appropriate', 'too_broad', 'too_narrow', 'unknown')),
  add column if not exists timing_assessment text
    check (timing_assessment in ('appropriate', 'too_early', 'too_late', 'unknown'));

comment on column public.alert_verifications.classification is
  'Verification outcome. insufficient_evidence is a first-class result and is never counted as a correct or incorrect warning.';

-- ---------------------------------------------------------------------------
-- Administrator notifications
-- ---------------------------------------------------------------------------

create table if not exists public.monitoring_notifications (
  id uuid primary key default gen_random_uuid(),
  severity text not null check (severity in ('info', 'low', 'medium', 'high', 'critical')),
  domain text not null,
  title text not null,
  body text not null,
  entity_type text,
  entity_id text,
  dedupe_key text not null,
  created_at timestamptz not null default now(),
  acknowledged_at timestamptz,
  acknowledged_by text
);

create unique index if not exists monitoring_notifications_dedupe_idx
  on public.monitoring_notifications (dedupe_key, created_at);
create index if not exists monitoring_notifications_open_idx
  on public.monitoring_notifications (acknowledged_at, severity, created_at desc);

comment on table public.monitoring_notifications is
  'Actionable administrator notice created by a verification finding. Delivery is in-console; no external pager is configured.';

-- ---------------------------------------------------------------------------
-- Continuous improvement register
-- ---------------------------------------------------------------------------

create table if not exists public.improvement_actions (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  description text not null,
  source text not null
    check (source in ('verification', 'operations', 'user_feedback', 'institutional', 'scientific')),
  priority text not null default 'medium'
    check (priority in ('low', 'medium', 'high', 'critical')),
  status text not null default 'proposed'
    check (status in ('proposed', 'accepted', 'in_progress', 'done', 'rejected')),
  evidence jsonb not null default '{}'::jsonb,
  owner text,
  target_date date,
  decision_note text,
  created_by text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);

create index if not exists improvement_actions_status_idx
  on public.improvement_actions (status, priority, created_at desc);

create trigger improvement_actions_set_updated_at
  before update on public.improvement_actions
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- RLS and grants
-- ---------------------------------------------------------------------------

alter table public.verification_runs enable row level security;
alter table public.verification_findings enable row level security;
alter table public.cross_validation_reports enable row level security;
alter table public.analytical_validation_results enable row level security;
alter table public.coverage_reports enable row level security;
alter table public.model_monitoring_reports enable row level security;
alter table public.monitoring_notifications enable row level security;
alter table public.improvement_actions enable row level security;

do $$
declare
  table_name text;
begin
  foreach table_name in array array[
    'verification_runs', 'verification_findings', 'cross_validation_reports',
    'analytical_validation_results', 'coverage_reports',
    'model_monitoring_reports', 'monitoring_notifications', 'improvement_actions'
  ]
  loop
    execute format(
      'drop policy if exists %I on public.%I',
      table_name || '_staff_read', table_name
    );
    execute format(
      'create policy %I on public.%I for select to authenticated using (public.is_staff())',
      table_name || '_staff_read', table_name
    );
    execute format('grant select on public.%I to authenticated', table_name);
    execute format('grant all on public.%I to service_role', table_name);
  end loop;
end $$;

revoke all on public.verification_runs from anon;
revoke all on public.verification_findings from anon;
revoke all on public.cross_validation_reports from anon;
revoke all on public.analytical_validation_results from anon;
revoke all on public.coverage_reports from anon;
revoke all on public.model_monitoring_reports from anon;
revoke all on public.monitoring_notifications from anon;
revoke all on public.improvement_actions from anon;

commit;
