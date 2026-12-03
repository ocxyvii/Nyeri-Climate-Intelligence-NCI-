# Project overview

## 1. Identity

| Field | Value |
| --- | --- |
| Product | Nyeri Climate Intelligence |
| Abbreviation | NCI |
| Owner and developer | OmniTrust Africa |
| Initial coverage | Nyeri County, Kenya (county code 019) |
| Deployment model | Cloud-hosted web application |
| Primary data platform | Supabase (PostgreSQL, Auth, Storage, RLS) |
| Repository state | Stage 01 foundation, not deployed |

Nyeri County lies in central Kenya between Mount Kenya and the Aberdare ranges,
with Nyeri town as its headquarters. The county government's own planning
documents describe eight sub-counties and 30 wards, covering approximately
3,325 km². These figures are recorded here as context from the county's
published plans; they are **not** loaded into the database. Authoritative
boundary geometry is still outstanding (see `GEOSPATIAL_ARCHITECTURE.md`).

## 2. Problem

Climate information relevant to a county exists, but it is fragmented across
station networks, satellite archives, reanalysis products and numerical weather
prediction, each with its own resolution, latency, licence and failure modes.
Decision-makers are left with either raw files or polished dashboards that hide
their own uncertainty.

NCI's purpose is to make the provenance and the limitations of each number as
accessible as the number itself, so that a farmer, an agricultural officer and a
county planner can each act on information they can trace.

## 3. Audiences

**Public users** — farmers, residents, community organisations, agricultural
stakeholders, researchers, students. They need plain-language conditions,
rainfall and temperature history, vegetation and hazard context, and honest
statements about what is not known.

**Institutional users** — county government officers, environment and climate
departments, agricultural officers, disaster-risk personnel, researchers. They
need administrative breakdowns, longer comparisons, dataset exploration,
exports, and the evaluation record behind any forecast.

**Administrators** — OmniTrust Africa technical staff and authorised county
system administrators. They manage users, datasets, ingestion, models, audit
records and configuration. Administrative capability is not implied for every
institutional user.

## 4. Intended capabilities

Meteorological monitoring, historical climate analysis, rainfall and temperature
trends, satellite Earth observation indicators, GIS analysis, anomaly detection,
drought and flood-risk intelligence, agricultural climate insight,
environmental monitoring, forecasting, machine learning, early-warning support,
reporting and climate data management.

These are **intentions, sequenced in the roadmap**. In this release none is
operational. The public page renders the capability register directly from
`lib/platform-status.ts`, so the published state cannot drift from the code
without an explicit edit.

## 5. Scientific position

NCI distinguishes, in the schema and in the interface, between:

1. Ground-station observations.
2. Satellite-derived estimates.
3. Climate reanalysis.
4. Numerical weather prediction products.
5. Historical climatological averages.
6. NCI experimental predictions.

These are different epistemic objects with different error structures. NCI does
not silently interpolate one from another, does not label reanalysis as
measurement, and does not present an experimental prediction as an official
Kenya Meteorological Department forecast.

## 6. What exists today

Verified by inspection of this repository and by the checks recorded in the
Stage 01 report:

- Next.js/TypeScript/Tailwind application shell with a documented design system.
- MapLibre GL basemap with **no** NCI data layers.
- Supabase migration set: 23 tables, 20 enums, 48 RLS policies, PostGIS geometry
  columns and GiST indexes, append-only audit log.
- FastAPI service boundary with a health endpoint and one passing test.
- This documentation set.

Not present: authentication screens, middleware, any dashboard, any dataset,
any ingestion worker, any model, any deployment, any Supabase project.

## 7. Constraints

- No Supabase project, credentials or KMD institutional access exists yet.
- County boundary geometry must be obtained from an authoritative source and
  validated; it will not be drawn from memory or approximated.
- Public scientific datasets carry licences and attribution requirements that
  must be honoured and recorded per dataset.
- Experimental forecasts must be visually and textually distinguishable from
  official products at every surface where they appear.
