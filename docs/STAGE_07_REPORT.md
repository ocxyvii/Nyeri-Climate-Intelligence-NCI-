# Stage 07 report — climate intelligence dashboard, decision support and public information

Date: 2026-11-29. Application v0.7.0. Served at `127.0.0.1:49310` against the
climate service at `127.0.0.1:8787`. Hosted Supabase still has no schema.

---

## A. Existing application assessment

Inspected before changing anything:

| Area | Found | Action |
| --- | --- | --- |
| Frontend | 3 pages (`/`, `/analytics`, `/risk`), a top header, a footer, one MapLibre boundary component | Replaced the marketing home with a dashboard; kept analytics and risk; added 14 routes |
| Design | Paper/ink palette, two fonts, a few component classes, no dark theme | Extended into a token system with light/dark, panels, badges, charts |
| Analytics | 33 indicators, 26 with stored results, series/summary/SPI/trends/coverage/freshness endpoints | Used as the primary data source |
| Risk | 14 hazards, drought, agriculture, models, predictions, alerts, coverage | Used directly; no duplicate computation |
| Geography | Validated 1 county / 6 constituencies / 30 wards in the project PostGIS; the Next proxy read only Supabase | Rewired `/api/geo/areas` to the working geographic service with Supabase fallback; map now draws real boundaries |
| Auth | None. Supabase env empty, no login, no roles | Did not fake a role system; documented the gap and kept restricted operations service-gated |
| Live weather | None | Overview states "no live weather feed" and shows the latest validated period |
| Raster service | None published | No climate raster layer; the map register explains each absence |

Missing and therefore not built: exposure/vulnerability views with values, flood
map, crop-specific advice, vegetation index, soil moisture, projections,
official warning feed, live forecast, administrative management, authenticated
roles.

---

## B. Design and frontend

* **Tokens** in `app/globals.css`: surface, ink, rule, brand, on-brand, rain,
  heat, positive, warning, danger, wash, grid. Dark overrides the same tokens;
  every component reads them through Tailwind.
* **Themes:** light default; `nci-theme` in localStorage applied before first
  paint; toggle has `aria-pressed` and a text label.
* **Shell:** 236 px pine sidebar with Observe/Decide/Evidence groups, active
  `aria-current`, data-through footer, top bar with location, freshness chip and
  theme toggle; off-canvas dialog below 1024 px.
* **Pages:** overview, map, rainfall, temperature, drought, agriculture,
  environment, warnings, predictions, risk, institutional, analytics, reports,
  four report slugs, data, about.
* **Components:** Panel, Stat, Badge, Unavailable, EmptyState, SourceLine,
  PageHeader, SitePicker, PrintButton, chart frame with data table.
* **Charts:** SVG line/bar rendered on the server. Missing periods break the
  line, zero lines are dashed, ranges and missing counts are printed, and every
  chart has a `<details>` table.
* **Verified in browser:** 1440 × 900 and 390 × 844; no horizontal overflow;
  sidebar hidden on mobile; 420 px map on mobile, 600 px on desktop; dark mode
  applied (`rgb(12,18,19)` body) and persisted; active nav correct after a site
  switch.

---

## C. Data integration

| Service | Used by |
| --- | --- |
| `/analytics/sites`, `summary`, `series`, `spi`, `trends`, `indicators`, `completeness`, `freshness` | all observation, report and data pages |
| `/risk/drought`, `agriculture`, `coverage`, `alerts`, `models`, `models/{key}`, `predictions`, `forecasts`, `projections` | drought, agriculture, warnings, predictions, risk, institutional |
| `/geo/areas?include_geometry=true` | map and GeoJSON export |
| `/api/export/series`, `/api/export/areas` | new exports from stored results |

Displayed real values include annual rainfall 1,534.3 mm (Kieni, 2025), latest
month 94.6 mm / +10.4% / near normal, mean temperature 17.8 °C, SPI-3 −0.20,
SPI-6 2.07, SPI-12 1.47, 9,059 detected events, 42 hazard assessments, three
evaluating models, 0 approved, 0 alerts, alert gate closed at 333 days.

Map: 1 county, 6 constituencies and 30 wards loaded as real MultiPolygons from
the project database; attribution and area/overlap metadata preserved.

Missing integrations: KMD warnings, live station feed, raster tiles, CMIP6,
crop and exposure datasets, authentication.

---

## D. User experiences

**Public dashboard** — key conditions, 36-month rainfall, insights generated
from stored details, seasonal block, warning state, freshness by point, links to
workspaces. Values are labelled reanalysis, with the grid-cell limitation beside
them.

**Rainfall** — site selector, window switch (2/5/10 years), monthly, anomaly,
annual and seasonal charts, extremes table, trend evidence with method
disagreement and p-value visible.

**Temperature** — mean/min/max, anomaly, warm/cold days, experimental 3-day heat
events, trend conclusion, and a panel on what the record cannot answer.

**Drought** — SPI-3/6/12 charts, current class, persistence, change, McKee bands,
and explicit agricultural/hydrological "not assessed".

**Agriculture** — MAM/OND totals with departure and percentile, dry spells,
plain-language season paragraphs, and the exact inputs missing before crop advice
could be given.

**Environment** — indicator register with statuses and row counts; three
unavailable panels naming the missing pixels/ERA5-Land/tile service; ordered
requirements to make it operational.

**Risk** — the Stage 06 evidence workspace, now inside the shell: hazard registry,
hazard-only explanation, exposure/vulnerability refusal, drought, alerts,
agriculture, predictions, forecast cycle, projections.

**Warnings** — official feed status, reviewed NCI alerts (none), gate reason,
authority, lifecycle, operator-only approval explanation.

**Predictions** — stored predictions with intervals and baselines, model cards
with evaluation tables, forecast classes, projection register.

**Institutional** — cross-site bars and table, trend readings, indicator
coverage, freshness, access state ("authentication not configured; public data
only"), briefing inputs.

**Researcher/data** — dataset register with licence/access, indicator counts,
coverage by indicator, provenance fields, exports, consolidated limitations.

**Administrative** — not built. There is no management backend to call; a
control panel would be non-functional, so operational state is read-only.

---

## E. Reporting

Four reports: county overview, rainfall, drought, data availability/quality.
Each contains area, period, generation time (Africa/Nairobi), four key figures,
report-specific chart/table, method and provenance, limitations, attribution and
a deterministic reference. Print CSS produces a clean PDF via the browser.

Exports: CSV with a 14-line metadata header and one row per stored period;
GeoJSON of validated boundaries with attribution, area and overlap share.
GeoTIFF/NetCDF/Parquet are explicitly not offered.

---

## F. Security

* No browser credential; the Python service URL and database DSN stay server-side.
* Risk proxy allowlists read paths and parameters; no transition route exists.
* Alert transitions require reviewer/approver keys; creator cannot approve;
  emergency reserved; audit append-only.
* Operator-only performance/audit routes are not proxied (verified 404).
* RLS enabled on Stage 06 tables; public select only on reviewed alerts/views.
* Exports are public analytical data only; invalid indicator returns 404, no file.
* No authentication exists, so **no role-based institutional access is claimed**
  and no restricted data is shown. This is the principal security gap.

---

## G. Test results

| Check | Result |
| --- | --- |
| `bun run typecheck` | pass |
| `bun run build` | pass; 24 routes, `/about` static, all data routes dynamic; first-load JS 103–111 kB |
| `bun run verify:app` | **25/25 pass** |
| Browser functional checks | map boundaries 30 wards / 6 constituencies; site switch to Mathira; active nav; dark mode; mobile 390 px no overflow |

`verify:app` asserts: 18 page routes return 200 with their expected heading; no
forbidden placeholder text; the rainfall page's latest monthly value equals the
upstream stored value (94.6 mm); the gate is stated as closed; no live-weather
claim; CSV has metadata and rows; GeoJSON has 30 features and attribution;
invalid export is rejected; operator-only route is not proxied.

Not performed: screen-reader testing, automated axe/contrast audit, physical
tablet test, Lighthouse performance score, load test, cross-browser matrix. No
frontend unit tests were added beyond the integration script; the scientific
suites (416 Python tests from Stage 05/06) were unchanged.

---

## H. Operational limitations

* No live weather; record ends 2025-12-31.
* No population/exposure/vulnerability data; no risk class.
* No flood, crop, vegetation, soil-moisture or projection data.
* No official warning or forecast integration.
* No authentication, sessions or role enforcement.
* No climate raster tiles; map is boundaries only.
* No server-side PDF or scheduled report delivery.
* Reports and pages are generated on request from a local database, not a hosted
  deployment.
* Six points share two rainfall series.

---

## I. Next steps (Stage 08)

1. **Authentication and roles:** Supabase Auth, role claims, middleware plus API
   enforcement, restricted-data RLS, alert review UI through a server action.
2. **Data currency:** scheduled acquisition and validation so the record moves
   inside the 35-day gate; freshness monitoring and failure alerts.
3. **Exposure and vulnerability:** ward population/settlement layers and four
   socioeconomic indicators with an approved weighting, enabling a documented
   risk class.
4. **Raster publication:** tile service for DEM/elevation and, once processed,
   vegetation and soil-moisture layers with zonal statistics and legends.
5. **Flood and crop prerequisites:** flood inventory and hydrology; KALRO crop
   calendar and area.
6. **Report delivery:** server-side PDF, saved report register. Official KMD
   integration only with a formal agreement and unchanged warning authority.
