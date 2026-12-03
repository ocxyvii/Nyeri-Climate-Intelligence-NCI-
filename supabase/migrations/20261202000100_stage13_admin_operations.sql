-- ---------------------------------------------------------------------------
-- NCI 0024 — Stage 13 administration and data operations
--
-- Additive only. Nothing here deletes source data or rewrites a scientific
-- result.
--
--   1. Insight review state. Stage 11 publishes deterministic insights; Stage
--      13 separates raw analytical output from an approved public statement.
--      Existing active rows are recorded as already approved, which preserves
--      the public feed it was serving.
--   2. Account suspension metadata on profiles.
--   3. Manual synchronisation provenance: trigger source, requester and a
--      `cancelled` terminal state for jobs that have not started.
--   4. Editable operational settings, inserted with conservative defaults.
--   5. A security-definer reader for Supabase Auth audit events so an
--      administrator can review sign-in history without a service key in the
--      browser.
-- ---------------------------------------------------------------------------

begin;

-- ---------------------------------------------------------------------------
-- Insight review
-- ---------------------------------------------------------------------------

alter table public.climate_insights
  add column review_status text not null default 'approved'
    check (review_status in ('draft', 'approved', 'rejected', 'obsolete')),
  add column reviewed_by text,
  add column reviewed_at timestamptz,
  add column review_note text;

comment on column public.climate_insights.review_status is
  'approved = cleared for the public feed; rejected/obsolete = retracted from public view but retained for history. Analytical output is not public communication by default.';

create index climate_insights_review_idx
  on public.climate_insights (review_status, generated_at desc);

drop policy if exists climate_insights_public_read on public.climate_insights;
create policy climate_insights_public_read
  on public.climate_insights for select to anon, authenticated
  using (status = 'active' and review_status = 'approved');

-- The public feed is read-only for API roles. Review changes are written by
-- the server-side administration route with the service role.
revoke update on public.climate_insights from anon, authenticated;

-- ---------------------------------------------------------------------------
-- Account suspension metadata
-- ---------------------------------------------------------------------------

alter table public.profiles
  add column suspended_at timestamptz,
  add column suspended_by uuid references auth.users (id) on delete set null,
  add column suspension_reason text
    check (suspension_reason is null or char_length(suspension_reason) <= 500);

comment on column public.profiles.suspended_at is
  'Set when an administrator deactivates the account. is_active remains the authoritative flag read by RLS.';

-- ---------------------------------------------------------------------------
-- Manual synchronisation provenance
-- ---------------------------------------------------------------------------

alter table public.data_sync_jobs
  add column trigger_source text not null default 'scheduled'
    check (trigger_source in ('scheduled', 'manual', 'retry')),
  add column requested_by text;

alter table public.data_sync_jobs
  drop constraint if exists data_sync_jobs_status_check;
alter table public.data_sync_jobs
  add constraint data_sync_jobs_status_check
  check (status in ('queued', 'running', 'succeeded', 'failed', 'skipped', 'cancelled'));

comment on column public.data_sync_jobs.trigger_source is
  'scheduled = the worker loop; manual = an administrator pressed synchronise; retry = a failed job was retried.';

-- ---------------------------------------------------------------------------
-- Operational settings
--
-- Values are defaults, not claims about the platform. Each is editable through
-- the guarded administration route and every change is audited.
-- ---------------------------------------------------------------------------

insert into public.platform_settings (key, value, description, is_public)
values
  ('data.freshness_thresholds',
   '{"forecast_recent_minutes":90,"forecast_delayed_minutes":180,"forecast_stale_minutes":720,"observation_recent_minutes":2160,"observation_stale_minutes":14400}'::jsonb,
   'Age bands used to label a provider product fresh, delayed or stale. A threshold never changes the age it describes.', true),
  ('data.enabled_products',
   '["open-meteo-forecast","nasa-power-daily"]'::jsonb,
   'Provider products the platform is allowed to acquire. Disabling a product stops new acquisitions; stored data is retained.', true),
  ('data.geographic_coverage',
   '{"county_code":"019","county":"Nyeri","level":"constituency","units":6}'::jsonb,
   'Geographic scope of live acquisition. Values are provider grid cells at verified constituency centroids, not ward measurements.', true),
  ('notifications.default_preferences',
   '{"channels":["in_app"],"email_enabled":false,"sms_enabled":false,"whatsapp_enabled":false,"minimum_severity":"advisory","quiet_hours":"22:00-06:00"}'::jsonb,
   'Defaults applied to a new subscriber. A channel without a configured provider is recorded as blocked, never as sent.', false),
  ('alerts.review_requirements',
   '{"require_reviewer":true,"require_approver":true,"reviewer_may_publish":false,"experimental_publication":"reviewed_only","official_warning_verification":true}'::jsonb,
   'Review gates for NCI alerts. These restate database invariants; the administration API refuses a value that would weaken them.', true),
  ('analytics.approved_settings',
   '{"baseline_key":"nci-1991-2020","minimum_completeness_pct":80,"spi_scales":[3,6,12],"engine_version":"1.0.0"}'::jsonb,
   'Analytical settings a reviewer has approved for published indicators. Changing a value does not recompute stored results.', true)
on conflict (key) do nothing;

-- ---------------------------------------------------------------------------
-- Auth audit reader
--
-- Supabase Auth keeps sign-in history in auth.audit_log_entries. PostgREST does
-- not expose that schema. This function returns a bounded, non-secret summary
-- and is executable only by the service role, which the guarded Next.js route
-- uses after it has verified a system_admin session.
-- ---------------------------------------------------------------------------

create or replace function public.admin_auth_events(p_limit integer default 100)
returns table (
  event_id uuid,
  occurred_at timestamptz,
  action text,
  actor text,
  ip_address text
)
language sql
stable
security definer
set search_path = public, auth, pg_temp
as $$
  select e.id,
         e.created_at,
         coalesce(e.payload ->> 'action', 'unknown') as action,
         coalesce(e.payload ->> 'actor_username', e.payload ->> 'actor_name', 'unknown') as actor,
         e.ip_address::text
  from auth.audit_log_entries e
  order by e.created_at desc
  limit greatest(1, least(coalesce(p_limit, 100), 500));
$$;

comment on function public.admin_auth_events(integer) is
  'Bounded sign-in and token event summary for administrator access review. No token, password or session value is returned.';

revoke all on function public.admin_auth_events(integer) from public, anon, authenticated;
grant execute on function public.admin_auth_events(integer) to service_role;

commit;
