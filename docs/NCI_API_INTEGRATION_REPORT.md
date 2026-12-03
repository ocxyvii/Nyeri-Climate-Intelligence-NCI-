# NCI API Integration Report — Stage 9

Date: 2026-11-29. Contracts verified by reading the handlers and probing them
against the running application (dev `:49310`, production build `:49311`).

## 1. Route inventory

| Method | Path | Auth | Upstream / source | Notes |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | public | process + config | 16 ms warm |
| GET | `/api/health/database` | public | Supabase Auth + REST + Storage | `200 ok` / `503` degraded |
| GET | `/api/analytics/[...path]` | public | FastAPI `/analytics/*` | 10 allowlisted read paths |
| GET | `/api/risk/[...path]` | public | FastAPI `/risk/*` | 15 allowlisted read paths; alert writes deliberately not proxied |
| GET | `/api/geo/areas` | public | FastAPI `/geo/areas`, then Supabase `map_admin_areas` | level + county validated |
| GET | `/api/geo/layers` | public | layer metadata | |
| GET | `/api/export/series` | public | FastAPI `/analytics/series` | CSV with metadata header |
| GET | `/api/export/areas` | public | boundary source | GeoJSON; `503` if none |
| GET | `/api/admin/overview` | `system_admin` | service role | `401` unauthenticated |
| GET/POST | `/api/admin/users` | `system_admin` | service role | |
| GET/POST | `/api/admin/models` | `system_admin` | RPC `promote_model_version` | lifecycle guard |
| GET/POST | `/api/admin/submissions` | `system_admin` | service role | |
| GET/POST | `/api/admin/integrations` | `system_admin` | service role | registry empty |
| GET/POST | `/api/admin/settings` | `system_admin` | service role | |
| GET | `/auth/callback` | public | Supabase OAuth/PKCE | redirect restricted |
| POST | `/auth/signout` | session | Supabase | |

## 2. Contract verification

- **Parameter allowlists** are enforced on both proxies; unknown paths return
  `404` with `unsupported_analytics_path` / `unsupported_risk_path`, and
  unlisted query parameters are dropped rather than forwarded.
- **Validation errors** are structured: `/api/export/series` returns `422
  invalid_indicator` for a malformed identifier and `422 invalid_site` for a
  missing/invalid site. Probing without `site` returned `422` as designed.
- **Not-found** is distinguished from unavailable: unknown indicator → `404
  indicator_not_found`; unreadable series → `503 series_unavailable`.
- **Upstream outage** (climate service stopped, freshly built production server):
  `503 {"error":"analytics_service_unreachable"}`,
  `503 {"error":"risk_service_unreachable"}`,
  `503 {"error":"series_unavailable"}`,
  `503 {"error":"geography_unavailable"}` for the GeoJSON export. No fake 200s.
- **Pages** with the service down still render `200` and show an explicit
  unavailable state ("Monitoring point — Not available / No rainfall series
  returned"), not an empty chart.
- **Caching**: analytics/risk proxies set `s-maxage=300` with
  `stale-while-revalidate=600`; geometry sets `s-maxage=600`. Consequence: after
  an outage a cached payload can be served for up to five minutes. This was
  observed on the production server and is acceptable but must be documented for
  operators.

## 3. Pagination and limits

- Analytics series accept `limit` and are capped server-side by the FastAPI
  router; the export route clamps `limit` to 1–600.
- Geo areas are capped at 500 features per level.
- Admin list endpoints apply their own bounds in the route handlers; the
  authorised behaviour was not exercised because no `system_admin` account
  exists, so pagination was verified by inspection only.

## 4. Rate limiting

No application-level rate limiting exists. The proxies are read-only and cached,
but a public deployment still needs edge rate limiting/WAF (see
`NCI_SECURITY_VERIFICATION_REPORT.md`).

## 5. Error and loading states in the frontend

The UI implements empty and unavailable states for series, SPI, risk and map
layers. This was verified by inspection and by the dead-upstream page render
(`/rainfall` states that no series was returned). Loading states and interactive
behaviour were **not** verified by clicking through pages in a browser.

## 6. Provider integration status

| Provider family | Implementation | Credentials | Verified in Stage 9 |
| --- | --- | --- | --- |
| NASA POWER daily | Connector + acquired files (1991–2025 point series) | none needed | Files present with SHA-256; no new download |
| Copernicus DEM GLO-30 | Connector + acquired tiles | none for the mirror used | Files present |
| SoilGrids v2 | Connector + acquired files | none | Files present |
| Sentinel-1 GRD / Sentinel-2 L2A | Connector + acquired scenes | Copernicus OAuth for new downloads | Files present; OAuth not configured |
| CHIRPS / GPM IMERG / ERA5-Land / MODIS | Connector classes and catalogue entries | varies | **Not exercised**; not claimed working |
| KMD | Catalogue entry only | institutional agreement | **Blocked** |

14 ingestion jobs are `completed` and 1 dataset version is registered. The
`dataset_assets` table is empty, so file-level records live only in the on-disk
manifests (see the integration report, finding 5).

## 7. Findings

| # | Finding | Severity |
| --- | --- | --- |
| A1 | No rate limiting on public proxy routes | Medium |
| A2 | Cached responses can outlive an upstream outage by up to 5 minutes | Low |
| A3 | `scripts/verify-app.ts` does not check that its Python dependency is running | Low |
| A4 | Provider connectors are catalogued more broadly than they are exercised; only the five file-backed families have evidence of use | Medium |
| A5 | No OpenAPI/contract test ties the FastAPI schemas to the Next.js TypeScript types; drift would be caught only by tests or at runtime | Medium |
