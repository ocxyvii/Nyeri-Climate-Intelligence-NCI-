# NCI Frontend Functionality Report — Stage 17

**Build:** production build served at `http://127.0.0.1:50999`.
**API:** FastAPI at `http://127.0.0.1:8787` with the configured NCI database.
**Method:** route-level HTTP checks plus browser interaction on the principal public routes. This is a scoped audit, not a claim that every element in the application was clicked; unexercised controls are listed.

## 1. Route and navigation audit

All routes below returned **HTTP 200** from the production build.

| Route | Result | Notes |
|---|---|---|
| `/` | 200 | Overview rendered live forecast, reanalysis, alerts, map preview and data health |
| `/weather` | 200 | 24 hourly rows + 7 daily rows rendered |
| `/forecast` | 200 | Location picker, model horizons and provider health render |
| `/map` | 200 | Basemap, 37 boundaries and 6 markers configured |
| `/rainfall` | 200 | Charts, YTD, recent daily, comparison and report link |
| `/temperature` | 200 | Daily/monthly/anomaly/outlook tables and charts |
| `/history` | 200 | 4 charts and 6 tables |
| `/drought` | 200 | SPI workspaces |
| `/agriculture` | 200 | Seasonal workspaces |
| `/environment` | 200 | Availability register |
| `/flood` | 200 | 24/72-hour rain, 7-day total, historical extremes, no-flood-map notice |
| `/risk` | 200 | Hazard registry and limitations |
| `/warnings` | 200 | Official/NCI/experimental separation |
| `/reports` | 200 | Report index |
| `/reports/rainfall?site=Kieni` | 200 | Printable brief |
| `/reports/drought?site=Kieni` | 200 | Printable brief |
| `/reports/climate-overview?site=Kieni` | 200 | Printable brief |
| `/reports/data-quality` | 200 | Printable brief |
| `/data` | 200 | Data register |
| `/methodology` | 200 | Method page |
| `/about` | 200 | About page |
| `/search?q=Gakawa` | 200 | Verified place search |
| `/insights`, `/alerts`, `/predictions` | 200 | Secondary workspaces reachable from footer |

## 2. Controls exercised

| Control / action | Where | Result |
|---|---|---|
| Primary navigation links (16) | desktop rail and mobile drawer | Present; mobile drawer showed all 16; active route semantics present |
| Mobile menu open | 320/390 px | Drawer opened, body scroll locked |
| Mobile menu close button | 390 px | Drawer closed, body overflow restored, focus returned to menu button |
| Resize while drawer open | 390 → 1440 px | Drawer closed automatically; desktop rail appeared |
| Location picker open | Overview | Listbox opened; 45 options returned from `/api/geo/places` |
| Location option: ward Mweiga | Overview | URL became `/?site=Kieni&place=Mweiga`; panel showed “Climate values: Kieni constituency grid cell” |
| Location option: constituency Mukurwe-ini | Overview | URL became `/?site=Mukurweni`; title and picker showed Mukurwe-ini |
| Retained default | Cross-page | Stored location was applied to subsequent public pages through the URL |
| Nairobi clock | Header | Rendered current EAT date/time after mount |
| Map boundary search “Mweiga” | `/map` | Selected Mweiga ward; area 71.18 km²; parent overlap 99.4% |
| Map ward-fill opacity | `/map` | Keyboard range changed 6% → 80%; label updated |
| Map layer checkboxes | `/map` | Native toggles present for county/constituency/ward |
| Weather section links | `/weather` | Current/Hourly/Daily/Details anchor links present |
| Rainfall window links | `/rainfall?span=24` | “last 24 months” title, recent daily, comparison and YTD rendered |
| Temperature window links | `/temperature?span=240` | “last 240 months” title and outlook rendered |
| Theme toggle | `/weather` | Dark applied and persisted; switched back to light |
| Export ward GeoJSON | `/api/export/areas?level=ward` | 200; 175,245-byte FeatureCollection |
| Export monthly rainfall CSV | `/api/export/series?indicator=rainfall_monthly_total…` | 200; 2,498-byte CSV with provenance header |
| Page-level overflow | 320/390/768/1440 | None measured |

## 3. Empty, loading and error states

The application distinguishes:

- **No source stored:** named unavailable panel, for example no live forecast or no recent daily temperature.
- **Provider not connected:** provider-health panel and “not integrated” badge for the KMD feed.
- **Delayed / stale:** freshness badge; the tested live run displayed **STALE**.
- **Loading:** map status text while the basemap and boundaries load.
- **Failed request:** map retry action and error message; analytics pages state the service is unavailable.
- **Location not covered:** search and location panels explain the six-point coverage instead of implying county-wide observation.
- **Period unavailable:** missing months break charts and are counted; tables show “missing”.
- **Limited history:** history and trend panels state minimum-record and completeness limits.
- **Experimental:** predictive signals, SPI and heat events are labelled experimental and separated from warnings.

The browser console showed no errors on the pages exercised. API failures were not simulated for every page; the existing `Unavailable` components were reviewed in source but not forced on every route.

## 4. Broken or dead controls found

No dead control was added in Stage 17. The map’s new search, opacity, layer checkboxes and export link all perform real actions. Existing report and export links resolve. Two issues were found and fixed during verification:

1. Mukurwe-ini sub-county/ward options initially fell back to Kieni because the register spells the constituency “Mukurweni” and the place “Mukurwe-ini”. Added an explicit alias in `/api/geo/places`; re-checked: both now resolve to the Mukurweni series.
2. The Flood alert-gate statistic displayed “Closed” when the risk service did not return a gate. Changed to `—` with “Gate state not returned by the risk service”.

The Overview previously stated “No current NCI alert exists” even though the alert feed is time-dependent. The panel now renders the actual active-alert count and states that an empty list is not evidence of safety.

## 5. Not exercised

- Every link in the footer and every secondary workspace was not clicked one by one; their routes returned 200.
- Map monitoring-marker click, pan and zoom gestures were not exercised with a real pointer.
- Report print/PDF dialogs were not opened.
- Notification subscription controls and admin workflows were not exercised (out of scope for the public experience).
- Form validation on admin/authentication routes was not exercised.
- Network failure injection was not performed on every page.
- The live forecast was stale; freshness handling was observed, but a fresh-run transition was not.

## 6. Conclusion

The Stage 17 public routes build and render, the new location selector and map controls perform real actions, exports return real files, and the principal responsive and theme behaviours work. The audit found two real wiring defects and both were fixed. The application is functionally usable, with the specific unexercised interactions above remaining as verification gaps rather than claimed passes.
