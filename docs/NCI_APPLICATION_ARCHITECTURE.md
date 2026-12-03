# NCI application architecture

Stage 07 turns the Stage 05 and 06 services into the user-facing application. It
does not add a second data path: every displayed climate value is a stored
analytical result read through the FastAPI service.

## Runtime topology

```
Browser
  │  HTML + RSC payload (no database credential, no Python service URL)
  ▼
Next.js 15 app (127.0.0.1:49310)
  │  server components fetch on the server
  │  route handlers proxy bounded reads
  ├──► FastAPI climate service (127.0.0.1:8787)
  │       /analytics/*  stored indicator results
  │       /risk/*       hazards, drought, models, alerts, coverage
  │       /geo/*        validated boundaries and geography metadata
  └──► Supabase (only if configured; not configured in this deployment)
```

The Python service owns the database connection. The browser never receives
`NCI_DATABASE_URL`, an operator key or a raw query interface. `/api/geo/areas`
prefers the FastAPI geography (the project database with the boundaries loaded)
and falls back to the Supabase view for a hosted deployment.

## Routes

| Route | Type | Reads |
| --- | --- | --- |
| `/` | server page | sites, summary, monthly series, coverage, freshness, risk coverage, drought, models |
| `/map` | server shell + client map | boundary route; layer register is static metadata |
| `/rainfall` | server page | summary, monthly/annual/seasonal/anomaly series, trends |
| `/temperature` | server page | summary, mean/min/max/anomaly series, trends |
| `/drought` | server page | risk drought, SPI-3/6/12 series |
| `/agriculture` | server page | risk agriculture/drought, seasonal series |
| `/environment` | server page | indicator registry and coverage |
| `/warnings` | server page | risk alerts and coverage gate |
| `/predictions` | server page | models, model detail, predictions, forecasts, projections |
| `/risk` | server page | full Stage 06 risk read set |
| `/analytics` | server page | full Stage 05 explorer |
| `/institutional` | server page | all sites' summaries, trends, coverage, freshness |
| `/reports` | server page | static report register |
| `/reports/[report]` | server page | report-specific stored results |
| `/data` | server page | indicator registry, coverage, freshness, dataset register |
| `/about` | static page | platform facts and limitations |
| `/api/geo/areas` | route handler | FastAPI `/geo/areas` or Supabase view |
| `/api/geo/layers` | route handler | layer publication contract |
| `/api/risk/[...path]` | route handler | allowlisted risk reads only |
| `/api/export/series` | route handler | one stored indicator series as CSV |
| `/api/export/areas` | route handler | validated boundaries as GeoJSON |

Every page that reads stored results is `force-dynamic`; the data changes only
when a CLI run writes new rows, and a stale page is worse than a slower one.
The services use short revalidation windows (60–600 s) for repeated reads.

## Server and client boundary

* **Server components** fetch and format. Formatting is centralised in
  `lib/format.ts`; units are mapped once.
* **Client components** are limited to interaction: theme toggle, mobile
  navigation, site selector, map and print. None fetches a climate value itself
  except the map, which requests boundaries from the same-origin route.
* **Charts are SVG server output.** No charting dependency, no client-side data
  processing, and a `<details>` data table accompanies each chart.
* Nothing expensive runs in a request. Indicator computation, hazard detection,
  training and alert evaluation stay in the CLI.

## Data access layer

`lib/server-data.ts` wraps the two service clients and returns empty arrays or
`null` on failure. Pages render an explicit unavailable state rather than a zero
or a placeholder. There is no fallback to bundled sample data.

`lib/analytics.ts` and `lib/risk.ts` define the response shapes the UI reads. A
shape change in the service is a type error here, which is the intended coupling.

## Failure behaviour

| Failure | What the user sees |
| --- | --- |
| Analytics service down | "Analytics service unreachable"; no charts or values |
| Risk service down | Risk page, warnings and predictions state the service gap |
| Geography unavailable | Map error panel with retry; no placeholder boundary |
| Empty alert list | Explicit no-approved-alert state with the gate reason |
| Missing indicator | "Not available" with the required input named |
| Export source unavailable | 503 JSON; no empty file |

## Navigation

Navigation is a single registry in `lib/navigation.ts`, grouped Observe /
Decide / Evidence. Every entry resolves to a page that exists. Unimplemented
capabilities are described inside their workspace rather than exposed as dead
links.

## Accessibility and responsiveness

The shell uses a landmark structure (`header`, `nav`, `main`, `footer`), a skip
link, visible focus states, `aria-current` on the active nav item, labelled form
controls and text status in addition to colour. The sidebar becomes an off-canvas
dialog below 1024 px. Details are in `NCI_ACCESSIBILITY_AND_RESPONSIVENESS.md`.

## Known architectural limits

* No authentication or session exists, so no route is role-restricted. No
  restricted data is displayed.
* No map tile service, so no climate raster can be drawn.
* Reports are printable HTML; there is no server-side PDF renderer.
* No background job runner; data currency depends on an external schedule.
