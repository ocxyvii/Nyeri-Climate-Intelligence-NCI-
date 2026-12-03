-- ---------------------------------------------------------------------------
-- NCI 0021 — Stage 11 climate insight store
--
-- Additive only. An insight is a deterministic statement derived from stored
-- analytical results; it is never a new measurement. Every row names the rule
-- that produced it, the evidence it was evaluated against, the method, its
-- confidence and when it expires.
--
-- No insight rows are inserted here. They are written by `nci-insights` after
-- it has read real results from indicator_results / data_observations.
-- ---------------------------------------------------------------------------

create table public.insight_runs (
  id uuid primary key default gen_random_uuid(),
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status text not null default 'running'
    check (status in ('running', 'succeeded', 'failed')),
  rules_evaluated integer not null default 0,
  insights_written integer not null default 0,
  rules_skipped integer not null default 0,
  notes jsonb not null default '{}'::jsonb,
  error text
);

create index insight_runs_started_idx on public.insight_runs (started_at desc);

create table public.climate_insights (
  id uuid primary key default gen_random_uuid(),
  insight_key text not null unique,
  run_id uuid references public.insight_runs (id) on delete set null,
  rule_id text not null,
  category text not null
    check (category in ('rainfall', 'temperature', 'drought', 'agricultural', 'environmental', 'forecast')),
  hazard text
    check (hazard is null or hazard in ('drought', 'heavy_rain', 'heat', 'dry_spell', 'none')),
  title text not null,
  summary text not null,
  explanation text not null,
  geographic_scope text not null
    check (geographic_scope in ('county', 'constituency', 'site')),
  area_names text[] not null default '{}',
  site text,
  period_start date,
  period_end date,
  severity text not null default 'info'
    check (severity in ('none', 'info', 'low', 'moderate', 'high', 'severe')),
  confidence text not null default 'medium'
    check (confidence in ('low', 'medium', 'high')),
  confidence_note text,
  evidence jsonb not null default '{}'::jsonb,
  sources text[] not null default '{}',
  methodology text not null,
  method_ref text,
  status text not null default 'active'
    check (status in ('active', 'expired', 'retracted')),
  generated_at timestamptz not null default now(),
  valid_until timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.climate_insights is
  'Deterministic insights derived from stored analytical results. Evidence holds the exact indicator ids, periods and values used; an insight without evidence must not be published.';

create index climate_insights_feed_idx
  on public.climate_insights (status, generated_at desc);
create index climate_insights_category_idx
  on public.climate_insights (category, severity, period_end desc);
create index climate_insights_site_idx on public.climate_insights (site, period_end desc);

create trigger climate_insights_set_updated_at
  before update on public.climate_insights
  for each row execute function public.set_updated_at();

alter table public.insight_runs enable row level security;
alter table public.climate_insights enable row level security;

create policy insight_runs_staff_read
  on public.insight_runs for select to authenticated using (public.is_staff());

create policy climate_insights_public_read
  on public.climate_insights for select to anon, authenticated using (status = 'active');

revoke all on public.insight_runs from anon;
revoke all on public.climate_insights from anon;

grant select on public.climate_insights to anon, authenticated;
grant select on public.insight_runs to authenticated;
grant all on public.insight_runs to service_role;
grant all on public.climate_insights to service_role;
