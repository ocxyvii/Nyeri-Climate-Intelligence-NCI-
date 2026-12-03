-- ---------------------------------------------------------------------------
-- NCI 0002 — Data platform: providers, datasets, versions, provenance,
-- ingestion jobs, counties and administrative areas.
--
-- Bulk scientific files (GeoTIFF, NetCDF, GRIB, Zarr, Parquet) live in object
-- storage. PostgreSQL holds their metadata, checksums, extents and the exact
-- provenance chain, never the raster or array payload.
-- ---------------------------------------------------------------------------

begin;

create type public.data_product_type as enum (
  'station_observation',
  'satellite_estimate',
  'reanalysis',
  'numerical_weather_prediction',
  'climatology',
  'derived_indicator',
  'administrative_boundary',
  'static_geography',
  'other'
);

create type public.dataset_status as enum (
  'draft',
  'validating',
  'approved',
  'published',
  'deprecated',
  'withdrawn'
);

create type public.dataset_version_status as enum (
  'uploaded',
  'validating',
  'validated',
  'rejected',
  'approved',
  'superseded'
);

create type public.dataset_file_format as enum (
  'csv',
  'xlsx',
  'json',
  'geojson',
  'shapefile_zip',
  'geotiff',
  'cog',
  'netcdf',
  'grib',
  'zarr',
  'parquet',
  'other'
);

create type public.ingestion_job_type as enum (
  'upload',
  'download',
  'validation',
  'transformation',
  'aggregation',
  'publication'
);

create type public.ingestion_job_status as enum (
  'queued',
  'running',
  'succeeded',
  'failed',
  'cancelled'
);

create type public.administrative_level as enum (
  'county',
  'sub_county',
  'ward',
  'division',
  'location',
  'other'
);

-- ---------------------------------------------------------------------------
-- Providers
-- ---------------------------------------------------------------------------

create table public.data_providers (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique
    check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  name text not null,
  organisation_type text,
  website_url text,
  licence_url text,
  access_notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.data_providers is
  'Originating organisation for a dataset. Access terms are recorded here and repeated per dataset where they differ.';

-- ---------------------------------------------------------------------------
-- Datasets and their variables
-- ---------------------------------------------------------------------------

create table public.datasets (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique
    check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  name text not null,
  summary text,
  provider_id uuid not null references public.data_providers (id) on delete restrict,
  product_type public.data_product_type not null,
  status public.dataset_status not null default 'draft',
  temporal_resolution text,
  spatial_resolution text,
  crs text,
  coverage_temporal_start date,
  coverage_temporal_end date,
  coverage_bbox extensions.geometry(Polygon, 4326),
  licence text,
  access_url text,
  provenance_notes text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint datasets_temporal_range
    check (
      coverage_temporal_start is null
      or coverage_temporal_end is null
      or coverage_temporal_end >= coverage_temporal_start
    )
);

comment on column public.datasets.product_type is
  'Scientific category. Station observation, satellite estimate, reanalysis and NWP are never interchangeable.';

create index datasets_provider_idx on public.datasets (provider_id);
create index datasets_status_idx on public.datasets (status);
create index datasets_bbox_idx on public.datasets using gist (coverage_bbox);

create table public.dataset_variables (
  dataset_id uuid not null references public.datasets (id) on delete cascade,
  name text not null,
  unit text,
  description text,
  primary key (dataset_id, name),
  constraint dataset_variables_name_format check (name ~ '^[a-z0-9_]+$')
);

-- ---------------------------------------------------------------------------
-- Dataset versions: the unit of provenance and approval
-- ---------------------------------------------------------------------------

create table public.dataset_versions (
  id uuid primary key default gen_random_uuid(),
  dataset_id uuid not null references public.datasets (id) on delete cascade,
  version_label text not null,
  status public.dataset_version_status not null default 'uploaded',
  temporal_start date,
  temporal_end date,
  spatial_extent extensions.geometry(Polygon, 4326),
  record_count bigint check (record_count is null or record_count >= 0),
  validation_summary jsonb,
  provenance jsonb not null default '{}'::jsonb,
  created_by uuid references auth.users (id) on delete set null,
  approved_by uuid references auth.users (id) on delete set null,
  approved_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (dataset_id, version_label),
  constraint dataset_versions_temporal_range
    check (temporal_start is null or temporal_end is null or temporal_end >= temporal_start),
  constraint dataset_versions_approval_complete
    check (status <> 'approved' or (approved_by is not null and approved_at is not null))
);

comment on table public.dataset_versions is
  'Immutable-once-approved version of a dataset. derived values reference the exact version used.';

create index dataset_versions_dataset_idx on public.dataset_versions (dataset_id, created_at desc);
create index dataset_versions_status_idx on public.dataset_versions (status);
create index dataset_versions_extent_idx on public.dataset_versions using gist (spatial_extent);

create trigger dataset_versions_set_updated_at
  before update on public.dataset_versions
  for each row execute function public.set_updated_at();

create table public.dataset_assets (
  id uuid primary key default gen_random_uuid(),
  dataset_version_id uuid not null references public.dataset_versions (id) on delete cascade,
  storage_bucket text not null default 'nci-datasets',
  storage_path text not null,
  file_format public.dataset_file_format not null,
  byte_size bigint check (byte_size is null or byte_size >= 0),
  checksum_sha256 text
    check (checksum_sha256 is null or checksum_sha256 ~ '^[a-f0-9]{64}$'),
  original_filename text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (storage_bucket, storage_path)
);

comment on table public.dataset_assets is
  'Object-storage reference for a source file. The file itself is never stored in PostgreSQL.';

-- ---------------------------------------------------------------------------
-- Ingestion jobs
-- ---------------------------------------------------------------------------

create table public.ingestion_jobs (
  id uuid primary key default gen_random_uuid(),
  dataset_version_id uuid references public.dataset_versions (id) on delete cascade,
  job_type public.ingestion_job_type not null,
  status public.ingestion_job_status not null default 'queued',
  attempts smallint not null default 0 check (attempts >= 0),
  requested_by uuid references auth.users (id) on delete set null,
  started_at timestamptz,
  finished_at timestamptz,
  error_summary text,
  log jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index ingestion_jobs_status_idx on public.ingestion_jobs (status, created_at);
create index ingestion_jobs_version_idx on public.ingestion_jobs (dataset_version_id);

create trigger ingestion_jobs_set_updated_at
  before update on public.ingestion_jobs
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Authoritative geography
--
-- Boundary geometry is always traceable to the dataset version it came from.
-- No boundary row may be inserted without a source reference in practice;
-- that rule is enforced at ingestion, and NULL is reserved for the
-- pre-ingestion state.
-- ---------------------------------------------------------------------------

create table public.counties (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[0-9]{3}$'),
  name text not null,
  country_code char(2) not null default 'KE',
  geom extensions.geometry(MultiPolygon, 4326),
  boundary_dataset_version_id uuid
    references public.dataset_versions (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on column public.counties.code is
  'Official county code, three digits (Nyeri = 019). Reference rows are loaded from an authoritative source, never typed by hand.';

create index counties_geom_idx on public.counties using gist (geom);

create table public.admin_areas (
  id uuid primary key default gen_random_uuid(),
  county_id uuid not null references public.counties (id) on delete cascade,
  parent_id uuid references public.admin_areas (id) on delete restrict,
  level public.administrative_level not null,
  code text,
  name text not null,
  geom extensions.geometry(MultiPolygon, 4326),
  boundary_dataset_version_id uuid
    references public.dataset_versions (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (county_id, level, name),
  constraint admin_areas_not_county check (level <> 'county')
);

create unique index admin_areas_code_key
  on public.admin_areas (county_id, code)
  where code is not null;

create index admin_areas_parent_idx on public.admin_areas (parent_id);
create index admin_areas_geom_idx on public.admin_areas using gist (geom);

create trigger counties_set_updated_at
  before update on public.counties
  for each row execute function public.set_updated_at();

create trigger admin_areas_set_updated_at
  before update on public.admin_areas
  for each row execute function public.set_updated_at();

commit;
