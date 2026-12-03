# NCI Performance Report — Stage 9

Date: 2026-11-29. All figures are wall-clock measurements on this machine
(macOS, local PostgreSQL 16.10, Node 20, Bun 1.4, Next.js 15 production build).
Conditions are stated so the numbers cannot be mistaken for cloud benchmarks.

## 1. Method

- `bun run build` completed cleanly (62 s compile, `.next` recreated from scratch).
- Production server: `bun run start --port 49311 --hostname 127.0.0.1`.
- 5 sequential requests per route, warm; averages reported.
- Concurrency test: 20 requests, 10 in parallel, to the indicator proxy.
- Dev-mode figures are excluded: they mix in on-demand compilation. For the
  record, the same routes in `next dev` measured 390–2,030 ms, which reflects
  compilation, not server cost.

## 2. Page latency (production, warm, 5-run average)

| Route | HTTP | Avg |
| --- | --- | --- |
| `/` | 200 | 141 ms |
| `/map` | 200 | 91 ms |
| `/rainfall` | 200 | 182 ms |
| `/analytics` | 200 | 127 ms |
| `/risk` | 200 | 130 ms |
| `/drought` | 200 | 123 ms |
| `/predictions` | 200 | 104 ms |
| `/warnings` | 200 | 47 ms |
| `/data` | 200 | 66 ms |
| `/reports` | 200 | 34 ms |

## 3. API latency (production, warm)

| Endpoint | HTTP | Avg |
| --- | --- | --- |
| `/api/health` | 200 | 16 ms |
| `/api/analytics/indicators?limit=5` | 200 | 28 ms |
| `/api/analytics/summary?limit=5` | 200 | 125 ms |
| `/api/risk/assessments` | 200 | 24 ms |
| `/api/geo/areas` | 200 | 111 ms |
| `/api/export/series?indicator=rainfall_annual_total&site=Nyeri` | 200 | 26 ms |

`/api/health/database` measured 1,322 ms in dev; it performs three live Supabase
round-trips (Auth health, REST select, Storage bucket list). It is a readiness
probe, not a hot path, and no production measurement was taken for it in this run.

## 4. Concurrency

20 requests to `/api/analytics/indicators?limit=50` at concurrency 10:

- all `200`
- mean 222 ms
- no errors, no timeouts (20 s client timeout)

This is a smoke-level load test, not a capacity test: no sustained load, no
ramp, no memory profiling, and the Next.js server and FastAPI service shared one
machine.

## 5. Database

| Measurement | Value |
| --- | --- |
| Tables / indexes | 61 / 166 (9 GiST) |
| Foreign keys | 95 |
| `indicator_results` rows | 48,552 |
| `climate_aggregates` rows | 19,950 |
| Spatial bbox intersect (36 areas) | 13.9 ms execution, index scan, 104 shared buffers |
| Planning time for that query | 67.5 ms (first execution, cold plan cache) |

The spatial query used `admin_areas_geom_idx`; there was no sequential scan.
Planning time dominating execution on a 36-row table is expected and not a
concern at this scale.

## 6. Frontend payload

- Shared first-load JS: **103 kB**.
- Largest route chunk: `/map` 4.43 kB route + 111 kB first load (MapLibre is
  loaded for the map route, not globally).
- All routes are dynamic (`ƒ`); no route ships a multi-megabyte raster payload.

## 7. Findings

| # | Finding | Severity |
| --- | --- | --- |
| P1 | No sustained load test, no measurement of the Python service under concurrency, no memory or CPU profile | Medium |
| P2 | Health probe cost (three external round-trips) is suitable for readiness polling at ≥30 s intervals, not for per-request use | Low |
| P3 | Analytics responses are cached 300 s, which is what keeps warm API latency at 16–28 ms; cold upstream calls were measured at 0.1–0.2 s for summary endpoints | Informational |
| P4 | Dev and production shared `.next`, so `next build` during `next dev` corrupted the dev server (observed as 500s). Fixed: `next dev` writes `.next-dev/`, build/start keep `.next/`; verified by building while dev served 200s | Resolved |

## 8. Conclusion

Warm production latency is in the tens to low hundreds of milliseconds for a
single-user local deployment, which is adequate for stakeholder demonstration.
No claim is made about performance under institutional load, on Cloudflare, or
with a hosted database, because none was measured.
