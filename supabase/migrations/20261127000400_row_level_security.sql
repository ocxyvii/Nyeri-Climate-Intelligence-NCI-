-- ---------------------------------------------------------------------------
-- NCI 0004 — Row Level Security
--
-- Model:
--   anon                  read published, non-sensitive products only
--   authenticated member  read published products, own profile, own notifications
--   institutional_*       institutional read plus scoped ingestion/model work
--   system_admin          full administrative access, audit records
--
-- Writes that publish, approve or deploy require the matching permission.
-- Privileged server work uses the service-role key, which bypasses RLS and is
-- never shipped to the browser.
-- ---------------------------------------------------------------------------

begin;

-- ---------------------------------------------------------------------------
-- Visibility helpers (SECURITY DEFINER to avoid policy recursion)
-- ---------------------------------------------------------------------------

create or replace function public.dataset_is_public(target_dataset uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.datasets d
    where d.id = target_dataset
      and d.status in ('published', 'deprecated')
  );
$$;

create or replace function public.dataset_version_is_public(target_version uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1
    from public.dataset_versions v
    join public.datasets d on d.id = v.dataset_id
    where v.id = target_version
      and v.status in ('approved', 'superseded')
      and d.status in ('published', 'deprecated')
  );
$$;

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
      and r.status in ('published', 'superseded')
  );
$$;

create or replace function public.model_version_is_public(target_model uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.model_versions m
    where m.id = target_model
      and m.status in ('approved', 'deployed', 'retired')
  );
$$;

grant execute on function public.dataset_is_public(uuid) to anon, authenticated, service_role;
grant execute on function public.dataset_version_is_public(uuid) to anon, authenticated, service_role;
grant execute on function public.forecast_run_is_public(uuid) to anon, authenticated, service_role;
grant execute on function public.model_version_is_public(uuid) to anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- Enable RLS everywhere
-- ---------------------------------------------------------------------------

alter table public.profiles enable row level security;
alter table public.permissions enable row level security;
alter table public.role_permissions enable row level security;
alter table public.data_providers enable row level security;
alter table public.datasets enable row level security;
alter table public.dataset_variables enable row level security;
alter table public.dataset_versions enable row level security;
alter table public.dataset_assets enable row level security;
alter table public.ingestion_jobs enable row level security;
alter table public.counties enable row level security;
alter table public.admin_areas enable row level security;
alter table public.observation_stations enable row level security;
alter table public.climate_observations enable row level security;
alter table public.climate_aggregates enable row level security;
alter table public.model_versions enable row level security;
alter table public.model_experiments enable row level security;
alter table public.model_evaluations enable row level security;
alter table public.forecast_products enable row level security;
alter table public.forecast_runs enable row level security;
alter table public.forecast_values enable row level security;
alter table public.risk_assessments enable row level security;
alter table public.notifications enable row level security;
alter table public.audit_logs enable row level security;

-- ---------------------------------------------------------------------------
-- Profiles and role metadata
-- ---------------------------------------------------------------------------

create policy profiles_select_own
  on public.profiles for select to authenticated
  using (id = auth.uid() or public.is_admin());

create policy profiles_update_own
  on public.profiles for update to authenticated
  using (id = auth.uid())
  with check (id = auth.uid() and role = public.current_app_role());

create policy profiles_admin_manage
  on public.profiles for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy permissions_read
  on public.permissions for select to authenticated
  using (true);

create policy permissions_admin_manage
  on public.permissions for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy role_permissions_read
  on public.role_permissions for select to authenticated
  using (true);

create policy role_permissions_admin_manage
  on public.role_permissions for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- ---------------------------------------------------------------------------
-- Dataset registry
-- ---------------------------------------------------------------------------

create policy data_providers_public_read
  on public.data_providers for select to anon, authenticated
  using (true);

create policy data_providers_admin_manage
  on public.data_providers for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy datasets_public_read
  on public.datasets for select to anon, authenticated
  using (status in ('published', 'deprecated') or public.is_staff());

create policy datasets_staff_insert
  on public.datasets for insert to authenticated
  with check (public.has_permission('dataset.upload'));

create policy datasets_staff_update
  on public.datasets for update to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.approve') or status <> 'published');

create policy datasets_admin_delete
  on public.datasets for delete to authenticated
  using (public.is_admin());

create policy dataset_variables_read
  on public.dataset_variables for select to anon, authenticated
  using (public.dataset_is_public(dataset_id) or public.is_staff());

create policy dataset_variables_staff_manage
  on public.dataset_variables for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

create policy dataset_versions_read
  on public.dataset_versions for select to anon, authenticated
  using (public.dataset_version_is_public(id) or public.is_staff());

create policy dataset_versions_staff_insert
  on public.dataset_versions for insert to authenticated
  with check (public.has_permission('dataset.upload'));

create policy dataset_versions_staff_update
  on public.dataset_versions for update to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.approve') or status not in ('approved', 'superseded'));

create policy dataset_assets_staff_read
  on public.dataset_assets for select to authenticated
  using (public.is_staff());

create policy dataset_assets_staff_manage
  on public.dataset_assets for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

create policy ingestion_jobs_staff_read
  on public.ingestion_jobs for select to authenticated
  using (public.is_staff());

create policy ingestion_jobs_staff_manage
  on public.ingestion_jobs for all to authenticated
  using (public.has_permission('ingestion.manage'))
  with check (public.has_permission('ingestion.manage'));

-- ---------------------------------------------------------------------------
-- Geography (reference data, public read)
-- ---------------------------------------------------------------------------

create policy counties_public_read
  on public.counties for select to anon, authenticated
  using (true);

create policy counties_admin_manage
  on public.counties for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy admin_areas_public_read
  on public.admin_areas for select to anon, authenticated
  using (true);

create policy admin_areas_admin_manage
  on public.admin_areas for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- ---------------------------------------------------------------------------
-- Observations and derived aggregates
-- ---------------------------------------------------------------------------

create policy observation_stations_public_read
  on public.observation_stations for select to anon, authenticated
  using (true);

create policy observation_stations_staff_manage
  on public.observation_stations for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

create policy climate_observations_public_read
  on public.climate_observations for select to anon, authenticated
  using (
    (quality = 'good' and public.dataset_version_is_public(source_dataset_version_id))
    or public.is_staff()
  );

create policy climate_observations_staff_manage
  on public.climate_observations for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

create policy climate_aggregates_read
  on public.climate_aggregates for select to anon, authenticated
  using (public.dataset_version_is_public(dataset_version_id) or public.is_staff());

-- ---------------------------------------------------------------------------
-- Models and evaluation
-- ---------------------------------------------------------------------------

create policy model_versions_read
  on public.model_versions for select to anon, authenticated
  using (status in ('approved', 'deployed', 'retired') or public.is_staff());

create policy model_versions_staff_manage
  on public.model_versions for all to authenticated
  using (public.has_permission('model.train'))
  with check (public.has_permission('model.approve') or status not in ('approved', 'deployed'));

create policy model_experiments_staff_manage
  on public.model_experiments for all to authenticated
  using (public.has_permission('model.train'))
  with check (public.has_permission('model.train'));

create policy model_evaluations_read
  on public.model_evaluations for select to anon, authenticated
  using (public.model_version_is_public(model_version_id) or public.is_staff());

create policy model_evaluations_staff_manage
  on public.model_evaluations for all to authenticated
  using (public.has_permission('model.train'))
  with check (public.has_permission('model.train'));

-- ---------------------------------------------------------------------------
-- Forecasts
-- ---------------------------------------------------------------------------

create policy forecast_products_public_read
  on public.forecast_products for select to anon, authenticated
  using (true);

create policy forecast_products_staff_manage
  on public.forecast_products for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

create policy forecast_runs_public_read
  on public.forecast_runs for select to anon, authenticated
  using (status in ('published', 'superseded') or public.is_staff());

create policy forecast_runs_staff_manage
  on public.forecast_runs for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.approve') or status <> 'published');

create policy forecast_values_read
  on public.forecast_values for select to anon, authenticated
  using (public.forecast_run_is_public(run_id) or public.is_staff());

create policy forecast_values_staff_manage
  on public.forecast_values for all to authenticated
  using (public.has_permission('dataset.upload'))
  with check (public.has_permission('dataset.upload'));

-- ---------------------------------------------------------------------------
-- Risk assessments
-- ---------------------------------------------------------------------------

create policy risk_assessments_public_read
  on public.risk_assessments for select to anon, authenticated
  using (status = 'published' or public.is_staff());

create policy risk_assessments_staff_manage
  on public.risk_assessments for all to authenticated
  using (public.has_permission('risk.publish'))
  with check (public.has_permission('risk.publish'));

-- ---------------------------------------------------------------------------
-- Notifications and audit
-- ---------------------------------------------------------------------------

create policy notifications_own_read
  on public.notifications for select to authenticated
  using (user_id = auth.uid() or public.is_admin());

create policy notifications_own_update
  on public.notifications for update to authenticated
  using (user_id = auth.uid())
  with check (user_id = auth.uid());

create policy notifications_admin_manage
  on public.notifications for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- Audit records are readable by administrators only. There is deliberately no
-- INSERT policy: entries are written by server-side code using the service
-- role, which bypasses RLS.
create policy audit_logs_admin_read
  on public.audit_logs for select to authenticated
  using (public.is_admin());

-- ---------------------------------------------------------------------------
-- Explicit table privileges (RLS narrows these further)
-- ---------------------------------------------------------------------------

grant select on
  public.data_providers,
  public.datasets,
  public.dataset_variables,
  public.dataset_versions,
  public.counties,
  public.admin_areas,
  public.observation_stations,
  public.climate_observations,
  public.climate_aggregates,
  public.model_versions,
  public.model_evaluations,
  public.forecast_products,
  public.forecast_runs,
  public.forecast_values,
  public.risk_assessments
to anon, authenticated;

grant select on
  public.profiles,
  public.permissions,
  public.role_permissions,
  public.dataset_assets,
  public.ingestion_jobs,
  public.model_experiments,
  public.notifications,
  public.audit_logs
to authenticated;

grant insert, update on
  public.profiles,
  public.datasets,
  public.dataset_variables,
  public.dataset_versions,
  public.dataset_assets,
  public.ingestion_jobs,
  public.counties,
  public.admin_areas,
  public.observation_stations,
  public.climate_observations,
  public.model_versions,
  public.model_experiments,
  public.model_evaluations,
  public.forecast_products,
  public.forecast_runs,
  public.forecast_values,
  public.risk_assessments,
  public.notifications,
  public.data_providers,
  public.permissions,
  public.role_permissions
to authenticated;

grant delete on
  public.datasets,
  public.dataset_versions,
  public.dataset_assets,
  public.climate_observations,
  public.forecast_products,
  public.forecast_runs,
  public.risk_assessments
to authenticated;

grant usage, select on all sequences in schema public to authenticated;

-- Audit log: no write privileges for API roles.
revoke all on public.audit_logs from anon, authenticated;
grant select on public.audit_logs to authenticated;

commit;
