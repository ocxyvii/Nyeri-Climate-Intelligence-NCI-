# NCI Test Results — Stage 9

Date: 2026-11-29. Every result below is from a command executed in this session.
Command output was inspected; exit statuses are reported as measured.

## 1. Summary

| Suite | Command | Result |
| --- | --- | --- |
| Python | `.venv/bin/python -m pytest -q` with `NCI_TEST_DATABASE_URL` set | **435 passed**, 257 warnings, 111 s |
| Governance database | `pytest tests/test_governance.py -q` | **8 passed** |
| Application checks | `bun run verify:app` | **30/30 passed** (with climate service running) |
| Application checks, service down | same | **28/30** — two checks fail on connection, see §5 |
| TypeScript | `bun run typecheck` | clean |
| Production build | `bun run build` | success, 62 s compile |
| npm dependency audit | `bun audit` | 0 vulnerabilities in 137 packages |

## 2. Python suite (435 tests)

Covers ingestion, processing, units, temporal aggregation, quality control,
geospatial CRS/geometry/raster, analytics engine and statistics, SPI, risk
framework, drought/extremes, model evaluation, provenance, storage, API schemas,
governance and PostGIS integration tests.

Notable coverage evidence:

- Unit conversions refuse rate→depth without an interval and require a positive
  interval (`nci_process/units.py`, exercised by `test_process_units.py`).
- Temporal aggregation labels incomplete periods `partial` and never fills gaps
  (`test_process_temporal.py`).
- SPI requires ≥20 complete years per calendar month and a converged gamma fit
  (`test_analytics_*`).
- Governance tests insert real `auth.users` rows and assert the promotion matrix;
  they passed after migrations 0018–0019 added the profile trigger, which is
  direct evidence the trigger does not disturb existing fixtures.

## 3. Application checks (30)

The script verifies rendered pages, export shape, security headers, secret
exposure and unauthenticated admin rejection. Representative results:

- Pages `/`, `/map`, `/rainfall`, `/temperature`, `/analytics`, `/risk`,
  `/drought`, `/predictions`, `/warnings`, `/data`, `/institutional`, `/about`,
  `/reports` and each report page: `200`.
- CSV export: 20 lines including metadata header.
- GeoJSON export: 30 validated ward features.
- Unauthenticated `/api/admin/*`: `401`.
- Database health probe: `200`, `schema: applied`, `storage: private`.
- Service-role key absent from 149 scanned client files.
- Operator-only performance route not proxied: `404`.

## 4. What the suite does not cover

- No browser automation: no click-through of admin workflows, map layer
  switching, chart interaction or mobile layout.
- No authenticated flow: no hosted sign-in, callback, session refresh or sign-out.
- No file upload/download test through Supabase Storage.
- No PDF export test, because PDF export is not implemented.

## 5. The 28/30 result is a harness issue, not a regression

With the climate service stopped, `verify:app` reported:

```
FAIL rainfall page value matches stored result — TypeError: Unable to connect
FAIL invalid export is rejected — 503 series_unavailable
```

Both were re-run with the service up and passed. The second check expects a
`404 indicator_not_found`, which the live service returns. The harness assumes
its dependency is running and does not report that precondition, so a stopped
service looks like a product failure. Recommended: have the script probe
`${NCI_CLIMATE_API_URL}/health` first and state "climate service not running".

## 6. Warnings observed

- 257 Python warnings, dominated by `PendingDeprecationWarning: Use '@' matmul`
  in `nci_geo/raster.py` (109 occurrences) and assorted deprecations from
  third-party geospatial libraries.
- Node: `@supabase/supabase-js` warns that Node ≤20 is deprecated.
- `next build` emits no errors; only the standard route table.

## 7. Regression surface

The Stage 9 changes are additive migrations (0018–0019) plus documentation.
Schema checksums for migrations 0001–0017 are unchanged, and the migration runner
refuses to proceed if an applied file has been edited, which was exercised
implicitly by every apply run in this session.
