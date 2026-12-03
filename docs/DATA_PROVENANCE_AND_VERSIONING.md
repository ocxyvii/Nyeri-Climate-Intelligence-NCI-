# Data provenance and versioning

A reviewer must be able to answer: which bytes went in, which code ran, with
which parameters, and which bytes came out.

## 1. Run manifest

`nci_process.provenance.ProcessingRun` writes a manifest beside every product
(`<product>.manifest.json`):

```json
{
  "pipeline": "nasa-power-daily-validated",
  "status": "succeeded",
  "code_version": "uncommitted",
  "config_hash": "10f3b25f…68d7",
  "started_at": "…",
  "finished_at": "…",
  "parameters": {"minimum_completeness": 90.0, "dataset_slug": "nasa-power-daily"},
  "inputs": [{"role": "raw", "path": "…kieni.json", "bytes": 2024627, "sha256": "…"}],
  "outputs": [{"kind": "analysis_ready", "path": "…json", "sha256": "…"}],
  "conversions": [{"source_parameter": "PRECTOTCORR", "canonical_unit": "mm", "…": "…"}],
  "steps": [{"name": "read", "status": "ok", "at": "…"}],
  "tools": {"python": "3.9.6", "rasterio": "…"},
  "warnings": []
}
```

`code_version` is the git short hash, `-dirty` when the tree has changes, or
`uncommitted` when no commit exists. It never invents a version number.

## 2. Reproducibility

`config_hash = sha256(pipeline, parameters, code_version, sorted input hashes)`.

- Same inputs, parameters and code → same hash.
- `processing_runs` is unique on `(pipeline, config_hash)`, so an identical rerun
  updates that run and replaces its products instead of duplicating them.
- A changed input file changes the hash and therefore creates a new run; the
  earlier run and its products remain until explicitly removed.
- Determinism caveat: identical output is expected for these pure-Python and
  rasterio operations on the same platform. It is not claimed for libraries with
  non-deterministic threading, which is why the tool versions are recorded.

Verified by test: two runs built from the same file and parameters produce equal
config hashes (64 hex characters); a changed parameter produces a different one.

## 3. Lineage

`dataset_dependencies` records directed edges between dataset versions:
`derived_from`, `reprocessed_from`, `supersedes`, `combined_with`, with the
processing run that created the edge. Self-edges are rejected by a check
constraint.

The registry population that would connect a Stage 4 product to an approved
`dataset_versions` row is **not** automated yet: the acquired POWER files do not
have a registry version row, so products carry `processing_run_id` and a null
`dataset_version_id`. The schema requires one or the other
(`climate_aggregates_source`), so a product can never be sourceless. Creating
those registry rows and the lineage edges is Stage 5 work, listed in the Stage 4
report.

## 4. Change management

| Event | Action |
| --- | --- |
| Provider republishes a file | new acquisition, new SHA-256, new run hash, new products |
| Processing parameters change | new hash, new run; old products untouched |
| Code changes | `code_version` changes, so the hash changes |
| A source edition is retired | mark the run and its products `withdrawn` (status support exists; no UI yet) |

Never overwritten: raw files, previous manifests, previous product files, earlier
runs in `processing_runs`. Deleting a run cascades its period products, which is
the documented meaning of removing a run — the files and manifest remain.

## 5. Backfill

Backfilling a longer period is a new run with an added input, not an edit to an
existing row. Because the aggregation is period-based, a longer series produces
additional period rows without altering earlier ones.
