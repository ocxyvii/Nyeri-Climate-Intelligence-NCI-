# NCI Product Architecture

**Platform:** Nyeri Climate Intelligence
**Version:** Stage 15
**Date:** 2026-12-03

---

## 1. Architectural intent

NCI is a decision-support product. It separates three things that weather products often blur:

1. **What a provider measured or modelled** — stored with provider, product, issue time, retrieval time and quality.
2. **What NCI computed from it** — indicators, risk assessments, insights, each with a method version.
3. **What a human or institution asserted** — reviewed alerts and official warnings, kept in separate records with separate authority.

The architecture enforces that separation in the database, the API and the interface. A model forecast cannot be rendered as an observation; an NCI alert cannot be rendered as a KMD warning; a computed indicator cannot appear without its baseline and period.

---

## 2. System layers

```
┌─────────────────────────────────────────────────────────────────────┐
│ Presentation — Next.js 15 App Router, React 19, Tailwind 4          │
│  Public: /, /forecast, /rainfall, /temperature, /map, /risk,        │
│          /drought, /agriculture, /warnings, /alerts, /insights,     │
│          /predictions, /analytics, /environment, /reports, /data,   │
│          /institutional, /methodology, /about, /notifications       │
│  Administration: /admin/* (13 pages), /admin/login                  │
├─────────────────────────────────────────────────────────────────────┤
│ Next.js server boundary                                             │
│  • Server Components load data; no computation in components        │
│  • /api/* allowlisted proxies to the Python service                 │
│  • Admin operations require a Supabase session AND system_admin     │
│  • Service-role key never reaches the browser                       │
├─────────────────────────────────────────────────────────────────────┤
│ Computation — FastAPI (Python 3.9), 13 routers                      │
│  /geo /processing /analytics /risk /live /insights /forecast        │
│  /warnings /alerts /notifications /official-warnings /admin         │
│  /verification                                                      │
│  Packages: nci_geo, nci_process, nci_analytics, nci_risk,           │
│  nci_live, nci_insights, nci_forecast, nci_governance, nci_verify,  │
│  nci_ingest, nci_db, nci_admin                                      │
├─────────────────────────────────────────────────────────────────────┤
│ Storage — Supabase PostgreSQL + PostGIS, Supabase Auth              │
│  25 migrations · 82 tables · 120 RLS policies                       │
│  Raw observation/value store, forecast runs, analytical results,    │
│  risk runs, insights, alerts, audit, verification, improvements     │
├─────────────────────────────────────────────────────────────────────┤
│ Providers                                                           │
│  Open-Meteo (model forecast, CC BY 4.0)                             │
│  NASA POWER / MERRA-2 (reanalysis, daily, latency)                  │
│  geoBoundaries (administrative geometry, CC BY 4.0)                 │
│  OpenStreetMap (basemap only)                                       │
└─────────────────────────────────────────────────────────────────────┘
```

The browser never talks to PostgreSQL or to the Python service directly. Public pages are server-rendered against an allowlisted proxy. The Python service holds the database credential; the Next.js server holds the service-role key only inside server modules.

---

## 3. Data flow

### 3.1 Acquisition

```
Provider API → nci_live provider parser → data_observations / forecast values
             → provider health + job record
```

Every row carries `provider_slug`, `product_slug`, `location_slug`, `variable`, `unit`, `value_kind` (`forecast` / `observation` / `reanalysis`), `quality`, `source_url` and `retrieved_at`. The parser stores the unit the provider returned; it does not assume one.

Open-Meteo is requested with `wind_speed_unit=ms`, `precipitation_unit=mm`, `temperature_unit=celsius`, and the response units are stored per value. After the Stage 15 resync, wind is `m/s` end to end.

### 3.2 Processing and analytics

```
Stored daily values → nci_process (validation, products)
                    → nci_analytics (indicators, baselines, trends, SPI)
                    → analytics results with indicator version and baseline key
```

Indicators are stored, not computed in a page request. Each result carries its period label, completeness, baseline key and method version.

### 3.3 Risk, insights and alerts

```
Analytical results → nci_risk (hazard rules, drought, extremes, forecast signals)
                   → risk runs and alert drafts
Analytical results → nci_insights (deterministic rules)
                   → insights with evidence and skipped-rule reasons
Alert drafts → review → approval → publication → expiry
```

Detection, review and publication are distinct states. The rule engine can draft an alert; it cannot approve or publish one. The creator cannot approve their own alert.

### 3.4 Verification

```
Stored products + findings → nci_verify (quality, crosscheck, freshness,
                              coverage, analytical, alerts, models, forecasts)
                            → findings, reports, improvement actions
```

A missing check is stored as `missing`, never converted to `pass`.

---

## 4. Request paths

| User action | Path |
|---|---|
| Open home page | Next server component → `/analytics/*`, `/risk/*`, `/live/*`, `/insights/*` via proxies |
| Change monitoring point | URL `?site=`; server re-renders with the matching live location slug |
| Open forecast for an area | `/forecast?location=<slug>` → `/live/forecast` |
| Open map | `/map` → `/api/geo/areas`, `/api/geo/layers` |
| Read warnings | `/warnings` → `/risk/alerts`, `/risk/coverage` |
| Administration read | `/admin/*` → `getAdminIdentity()` (Supabase session + `profiles.role = system_admin`) → service-role reads |
| Administration write | Route handler → `adminApiGuard()` → Python `/admin/*` with server-held key → audit row |

---

## 5. Trust and labelling model

Every public value is rendered through one of five labels:

| Label | Meaning | Where used |
|---|---|---|
| `forecast` | Numerical model output valid for a future time | Home hourly/daily, `/forecast` |
| `observation` | A provider measurement (none currently integrated) | Reserved; NASA POWER is reanalysis, not observation |
| `reanalysis` | A modelled historical reconstruction, published with latency | NASA POWER panels |
| `nci_analysis` | NCI computation from stored data, with method version | Indicators, insights, alerts |
| `official` | Issued by an authority; requires an official feed | Not integrated |

Interface rules:

- A grid-cell value is never labelled with a ward or farm.
- A seven-day outlook is never labelled a seasonal forecast.
- An NCI alert is never labelled a warning.
- Absence of an alert is explicitly stated not to mean safety.
- Empty data renders a named unavailable state, never a zero or a placeholder.

---

## 6. Administration and security

- **Authentication:** Supabase Auth (magic link). No password is stored or validated by the application.
- **Authorisation:** `getAdminIdentity()` reads `profiles.role` and `is_active` server-side. Every admin page and API route calls it; UI hiding is not used as a control.
- **Database:** RLS on 82 tables; the service-role client is constructed only in server modules after the role check.
- **Operations API:** the Python service requires `x-nci-admin-key`; the Next.js server holds it and never exposes it.
- **Audit:** administrative writes append to an audit ledger with actor, role, action, entity and before/after state.
- **Alert separation of duties:** reviewer and approver keys are distinct; the creator cannot approve.

---

## 7. Product surfaces

| Surface | Route | Primary data |
|---|---|---|
| Public overview | `/` | Live forecast, stored indicators, insights, alerts, freshness |
| Weather | `/forecast` | Open-Meteo hourly/daily, NASA POWER daily |
| Rainfall | `/rainfall` | Stored rainfall indicators and trends |
| Temperature | `/temperature` | Stored temperature indicators and trends |
| Map | `/map` | Validated boundaries; layer register |
| Risk | `/risk` | Hazard registry, assessments, extremes |
| Drought | `/drought` | SPI, persistence, drought classification |
| Agriculture | `/agriculture` | Seasonal rainfall, dry spells |
| Warnings / alerts | `/warnings`, `/alerts/[id]` | Reviewed alerts, lifecycle |
| Insights | `/insights` | Rule-generated insights and evidence |
| Predictions | `/predictions` | Versioned statistical models |
| Analytics | `/analytics` | Indicator catalogue, series, completeness |
| Environment | `/environment` | Environmental monitoring status |
| Reports | `/reports`, `/reports/[report]` | Printable county briefs |
| Data | `/data` | Provenance, coverage, gaps, exports |
| Institutional | `/institutional` | Handover and governance |
| Methodology | `/methodology` | How products are produced |
| Administration | `/admin/*` | Providers, sync, datasets, models, alerts, users, audit, verification, settings, health |

---

## 8. Design decisions that constrain the product

1. **No interpolation to fill a county surface.** Six point extractions are not a raster. The map draws boundaries and says so.
2. **No silent unit conversion.** Stored units are displayed; the display reads the payload unit.
3. **No fabricated empty states.** A missing value is a named absence with the reason recorded by the engine.
4. **No model averaging.** Forecast models are displayed separately; agreement is not accuracy.
5. **No automatic retraining or promotion.** Model monitoring is advisory; humans approve.
6. **No claim of validation without matched evidence.** Forecast verification and alert verification report withholding thresholds rather than estimates.

---

## 9. Extension points

- Add a station-observation provider implementing the `ProviderSpec` `observation` kind; it will appear in the same freshness and provenance framework.
- Add a KMD warning feed under `official-warnings`; the interface already separates official and NCI records.
- Publish raster layers through `/geo/layers` once a real gridded product exists; the map and layer register already carry the status vocabulary.
- Run risk and forecast-signal engines on a schedule to populate drought, agriculture and coverage read models.
