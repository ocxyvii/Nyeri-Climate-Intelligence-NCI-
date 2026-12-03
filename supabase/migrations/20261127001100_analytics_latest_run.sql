-- ---------------------------------------------------------------------------
-- NCI 0011 — Indicator coverage over the current analytical run
--
-- Stage 5 keeps every analytics run: re-running over a changed input or a
-- changed registry creates a new run and leaves the previous results intact.
-- That is deliberate versioning, but it means a naive count over
-- indicator_results reports several runs' worth of rows as if it were one.
--
-- `indicator_coverage` is redefined to describe the **current** state: results
-- from the most recent successful run per site. `analytics_freshness` already
-- separates calculation time from data period and needs no change.
--
-- No table is dropped and no result is deleted.
-- ---------------------------------------------------------------------------

begin;

create or replace view public.indicator_coverage
with (security_invoker = true) as
with latest as (
  select distinct on (site) site, id
  from public.analytics_runs
  where status in ('succeeded', 'completed_with_warnings')
  order by site, finished_at desc nulls last
)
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
left join public.indicator_results r
  on r.indicator_id = i.id
  and r.run_id in (select id from latest)
group by i.id, i.name, i.category, i.status, i.unit;

comment on view public.indicator_coverage is
  'Per-indicator coverage from the most recent successful run per site. Every registered indicator appears, including those with zero results, so an unimplemented capability is visible rather than absent. Previous runs are retained in indicator_results but are not counted here.';

commit;
