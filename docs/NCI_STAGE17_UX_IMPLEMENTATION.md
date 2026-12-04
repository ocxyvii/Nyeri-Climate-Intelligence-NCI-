# Stage 17 — Professional User Experience and Frontend Implementation

**Status:** implemented and locally verified against the running NCI API and database.
**Date:** 3 December 2026
**Release surface:** public web application (`app/`), shared components and the existing FastAPI read service.

## 1. What was built

Stage 17 turns the existing NCI workspaces into one public service without replacing the working stack. The application remains Next.js 15 with React 19, Tailwind CSS 4, MapLibre GL JS, the existing FastAPI analytics/geography service and the existing trusted data loaders.

The public surface now has:

- a grouped, sixteen-item primary navigation;
- a shared hierarchical location selector with a retained default;
- a dedicated Weather workspace;
- a Climate History workspace;
- a Flood and Heavy Rainfall Monitoring workspace;
- an upgraded Interactive Map with boundary search, opacity control and six live forecast markers;
- a richer Overview with a map preview, current model conditions and data health;
- expanded Rainfall and Temperature workspaces (recent daily values, year-to-date, time windows, constituency comparison and short-range outlook);
- a Kiswahili translation architecture and reviewed English message catalog.

No unavailable value was filled with a synthetic number. Where a provider does not return a variable — apparent temperature, sunrise or sunset — the page states that explicitly.

## 2. Routes

| Public route | Purpose | Data source |
|---|---|---|
| `/` | Overview, current conditions, seven-day outlook, alerts, map preview, data health | analytics, live, risk, geography |
| `/weather` | Current model conditions, 24 hourly steps, daily/seven-day detail, units and provenance | Open-Meteo live service |
| `/forecast` | Model horizons, model disagreement and provider health | Open-Meteo live service |
| `/map` | Boundaries, boundary search, opacity, forecast monitoring points | geography API, live forecast |
| `/rainfall` | Recent daily, monthly, seasonal, annual, YTD, anomaly, extremes, comparison | analytics, NASA POWER observations |
| `/temperature` | Recent daily min/mean/max, monthly series, anomalies, extremes, outlook | analytics, NASA POWER observations, live forecast |
| `/history` | Long-term monthly, anomalies, annual/seasonal tables, trends | analytics |
| `/drought` | SPI-3/6/12, persistence and explicit limits | risk and analytics |
| `/agriculture` | Seasonal rainfall, dry spells and crop-data gaps | risk and analytics |
| `/environment` | Vegetation/soil/terrain availability | analytics and acquisition register |
| `/flood` | Heavy-rain monitoring without a flood model | live forecast, analytics, risk registry |
| `/risk` | Hazard, exposure and vulnerability evidence | risk service |
| `/warnings` | Official feed status, reviewed NCI alerts, experimental-signal separation | risk service |
| `/reports` | Printable briefs and real exports | analytics and geometry |
| `/data` | Dataset, indicator and quality register | analytics and platform status |
| `/about` | Purpose, authority and limitations | static/product register |

Existing secondary workspaces remain reachable from the footer: Insights, Alert centre, Notifications, Predictive intelligence, Institutional workspace, Analytics explorer, Find a place, Methodology and Administration.

## 3. Shared components added or changed

- `components/location-picker.tsx` — hierarchical selector; constituency, sub-county, ward and county; persistent default; explicit parent context for climate values.
- `app/api/geo/places/route.ts` — lightweight, non-geometry place register for the selector.
- `components/nairobi-clock.tsx` — Africa/Nairobi date and time, displayed after mount.
- `components/map/admin-boundary-map.tsx` — boundary search, ward-fill opacity, optional monitoring markers and marker detail.
- `components/app-shell.tsx` — grouped navigation, mobile focus/scroll handling, clock and secondary footer links.
- `lib/i18n.ts` — English/Kiswahili message catalog and locale-aware date helper.
- `lib/navigation.ts` — the sixteen-item public structure.

## 4. Data honesty decisions

- The six monitoring points are constituencies. A ward or sub-county selection keeps its parent context and reports the parent constituency series; it never labels a grid-cell value as a ward measurement.
- “Current conditions” are the next hourly model step, not a station observation.
- Apparent temperature and sunrise/sunset are marked unavailable because the stored provider run does not contain them.
- The map draws no climate raster: NCI has six point forecasts and two distinct reanalysis series, not a continuous surface.
- Flood monitoring does not classify rainfall totals as flood risk. There is no river gauge, hydraulic model, depth or inundation extent.
- Experimental predictive signals are explicitly separated from public warnings.
- Reanalysis, satellite inventory and model forecast are named as different record types.

## 5. Verification performed

| Check | Result |
|---|---|
| `bun run typecheck` | exit 0 |
| `bun run build` | exit 0; all public routes compiled |
| Public routes `/weather`, `/history`, `/flood`, `/map`, `/rainfall`, `/temperature`, `/forecast`, `/warnings`, `/reports`, `/data`, `/about` | HTTP 200 from the production build |
| `/api/geo/places` | HTTP 200; 45 options, including 30 wards with parents |
| Browser console on tested pages | no console errors |
| Weather workspace | 24 hourly rows, 7 daily rows, model provenance and explicit missing variables |
| Climate History | 4 accessible charts and 6 tables rendered |
| Flood workspace | 24/72-hour rainfall, 7-day totals, historical extremes, no-flood-map explanation |
| Map | boundary search returned Mweiga (71.18 km², 99.4% parent overlap); opacity changed to 80%; 6 monitoring markers declared |
| Location selector | ward selection changed the URL and displayed “Climate values: Kieni constituency grid cell”; Mukurwe-ini resolved to the Mukurweni monitoring point |

Detailed evidence is in `NCI_ACCESSIBILITY_REPORT.md`, `NCI_RESPONSIVE_TEST_REPORT.md`, `NCI_FRONTEND_FUNCTIONALITY_REPORT.md` and `NCI_MAP_EXPERIENCE.md`.

## 6. Deliberate limitations

- The live forecast run was stale during verification. The interface labelled it **STALE**; no fresher value was invented.
- Apparent temperature, sunrise, sunset, surface station observations and a time-enabled climate raster are not available.
- Map monitoring-marker click behaviour is implemented but was not exercised with a real pointer in the final visual check; boundary search and selection were exercised.
- No automated accessibility audit (axe/Lighthouse), screen-reader session or cross-browser matrix was run. These are stated as gaps, not passes.
- Kiswahili navigation strings exist, but the locale switch is not exposed until all data-provenance and safety copy is reviewed in Kiswahili.

## 7. Stage completion statement

The application, not a mockup, implements the Stage 17 public navigation, the Overview experience, the Weather workspace, the hierarchical location selector, the map explorer, the Rainfall/Temperature/History/Flood workspaces and the shared accessibility/responsive behaviours. The production build passes and the principal public routes and interactions were checked against the live local API. Unverified items are listed above and in the dedicated reports.
