# Processing operations guide

## 1. Prerequisites

```bash
cd services/climate-api
.venv/bin/python -m pip install -e '.[geo,ingestion]'   # numpy, rasterio, shapely, psycopg
```

A PostgreSQL 16 + PostGIS database with the migrations applied:

```bash
scripts/local-pgis-cluster.sh install   # project-local PostGIS (developer machine)
scripts/local-pgis-cluster.sh start
scripts/local-pgis-cluster.sh apply     # compat shim + all nine migrations
export NCI_DATABASE_URL='postgresql://postgres@127.0.0.1:55435/nci'
```

The hosted Supabase project uses the same `NCI_DATABASE_URL` variable with the
session-pooler URI.

## 2. Run commands

```bash
cd services/climate-api

# what can be processed, and with which units
python -m nci_process.cli variables

# metadata of an acquired file before processing it
python -m nci_process.cli inspect --path ../../data/objects/.../nasa-power-daily-kieni.json

# one NASA POWER file -> products + manifest
python -m nci_process.cli power \
  --path ../../data/objects/nci-datasets/datasets/nasa-power-daily/1991-01-01-2025-12-31/raw/nasa-power-daily-kieni.json \
  --output ../../data/derived/nci-process/nasa-power/nasa-power-daily-kieni.json

# DEM -> ward elevation statistics (30 m, 30 wards, ~6 s)
python -m nci_process.cli elevation \
  --dem ../../data/objects/nci-datasets/datasets/copernicus-dem-glo30/glo30-2021/derived/nyeri-dem-30m-window.tif \
  --adm3 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm3.geojson \
  --output ../../data/derived/nci-process/elevation/nyeri-wards.json

# persist products and manifest
NCI_DATABASE_URL=... python -m nci_process.cli load \
  --products ../../data/derived/nci-process/nasa-power/nasa-power-daily-kieni.json \
  --manifest ../../data/derived/nci-process/nasa-power/nasa-power-daily-kieni.manifest.json

# summarise a products file without the database
python -m nci_process.cli report --products ../../data/derived/nci-process/nasa-power/nasa-power-daily-kieni.json
```

Exit codes: `0` success, `1` quality failed (a product may still have been
written for inspection, and the run is marked failed), `2` configuration or input
error.

## 3. Inspect a run

```sql
select pipeline, status, code_version, config_hash, started_at, finished_at
from public.processing_runs order by started_at desc limit 10;

select variable, count(*) as periods,
       count(*) filter (where quality_status = 'complete') as complete,
       round(avg(completeness_pct), 2) as mean_completeness
from public.climate_aggregates where processing_run_id = '<run-id>'
group by variable order by variable;

select * from public.data_availability order by variable;
```

HTTP (service running with `NCI_DATABASE_URL`):

```bash
curl -s localhost:8787/processing/variables
curl -s localhost:8787/processing/availability
curl -s localhost:8787/processing/runs?limit=5
curl -s "localhost:8787/processing/products?variable=rainfall_depth&period=monthly&limit=12"
curl -s localhost:8787/processing/quality/<run-id>
```

## 4. Diagnose a failure

| Symptom | Cause | Action |
| --- | --- | --- |
| `KeyError: no canonical mapping for …` | new parameter with no mapping | add a `SourceMapping` with the provider's documented unit |
| `ValueError: unknown unit` | unit spelling not in `UNIT_ALIASES` | confirm the unit from the source metadata, then add it |
| `no declared unit` | provider omitted units | obtain the documentation; do not infer from values |
| `status: failed` in the run output | no usable values, or > 25 % unusable | inspect the product's `quality.reports` warnings |
| `ProcessingStoreError: unmapped aggregation` | new frequency/method without a store mapping | extend `METHOD_MAP`/`PERIOD_MAP` |
| `check constraint "climate_aggregates_missing_has_no_value"` | a missing period tried to store a value | the aggregator must emit `None` with status `missing` |
| `check constraint "climate_aggregates_source"` | product written without a run | always pass `--manifest` produced by the same run |

## 5. Recover safely

- **Rerun** the same command with the same inputs: `(pipeline, config_hash)`
  identifies the run, products are replaced, no duplicate appears.
- **Reprocess after a source change**: a new file hash creates a new run; the old
  run and its products are untouched.
- **Remove a run**: `delete from public.processing_runs where id = …` removes its
  period products (cascade) and steps; product files and the manifest stay on
  disk as evidence.
- Never edit `climate_aggregates` by hand. A changed value has no provenance.

## 6. Adding a dataset

1. Acquire the file through `nci-ingest` so it lands in `raw/` with a checksum.
2. Add canonical variables and `SourceMapping` rows (`nci_process/variables.py`).
3. Add a builder in `nci_process/products.py` returning the same payload shape
   (source, canonical variables, conversions, quality, availability, aggregates,
   limitations).
4. Add a CLI subcommand and a real-data test.
5. Extend `METHOD_MAP`/`PERIOD_MAP` only if the new variable needs a new method.
6. Document the product in `CLIMATE_VARIABLE_DICTIONARY.md` and run the tests.

## 7. Scheduling (not implemented)

The CLI is safe to run from cron: idempotent, no interactive input, and it exits
non-zero on failure. No scheduler, queue or worker image exists yet; adding one
requires a real workload that does not fit in a request — a CHIRPS/ERA5
acquisition window is the first candidate.
