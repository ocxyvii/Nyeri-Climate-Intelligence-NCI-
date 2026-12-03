# Product requirements

Status vocabulary used throughout: **Implemented** (exists and verified in this
repository), **Specified** (design fixed, not built), **Planned** (sequenced in
the roadmap), **External** (depends on a third party).

## 1. Public experience

| ID | Requirement | Status |
| --- | --- | --- |
| PUB-01 | Public overview stating what NCI is, who operates it, and what is currently available | Implemented (foundation overview) |
| PUB-02 | Interactive map of Nyeri County with published layers only | Specified — basemap only today |
| PUB-03 | Current conditions from ground stations, with observation time and station identity | Planned (Stage 04) |
| PUB-04 | Rainfall monitoring with explicit product identity (CHIRPS / IMERG) and latency | Planned (Stage 05) |
| PUB-05 | Temperature trends with reanalysis clearly labelled as reanalysis | Planned (Stage 05) |
| PUB-06 | Historical climate context: seasonal and annual comparisons against a stated baseline period | Planned (Stage 05) |
| PUB-07 | Vegetation condition indicators with acquisition dates and cloud-gap disclosure | Planned (Stage 06) |
| PUB-08 | Public-appropriate hazard information, never presented as an official warning | Planned (Stage 07) |
| PUB-09 | Agricultural insight reviewed by an agronomist before publication | Planned (Stage 08) |
| PUB-10 | Plain-language explanations and method notes linked from every product | Planned, partially implemented as static integrity copy |
| PUB-11 | Accessible, responsive, keyboard-navigable interface | Implemented for the shell; audited per stage |

Public users must be able to tell, for every figure: what it measures, which
product produced it, when it was generated, what area it covers and how it is
limited.

## 2. Institutional workspace

| ID | Requirement | Status |
| --- | --- | --- |
| INS-01 | Authenticated workspace with institutional role assignment | Planned (Stage 02) |
| INS-02 | Sub-county and ward breakdowns | Planned (Stage 07, needs boundaries) |
| INS-03 | Historical comparison tool with selectable periods and baseline | Planned (Stage 09) |
| INS-04 | Dataset explorer over approved catalogue entries | Planned (Stage 10) |
| INS-05 | Report generation and export (CSV/PDF) with provenance footer | Planned (Stage 11) |
| INS-06 | Notifications for published products relevant to assigned areas | Planned (Stage 11) |
| INS-07 | Model evaluation view: metrics, baseline, validation design | Planned (Stage 09) |
| INS-08 | Explicit differentiation of analyst and manager capabilities | Specified (permissions seeded) |

## 3. Administration

| ID | Requirement | Status |
| --- | --- | --- |
| ADM-01 | User, role and account-status management | Planned (Stage 02) |
| ADM-02 | Dataset registration, versioning and approval workflow | Specified (schema) / Stage 10 |
| ADM-03 | Data provider and source configuration | Specified (schema) |
| ADM-04 | Ingestion job monitoring and retry | Specified (schema) / Stage 10 |
| ADM-05 | Model approval, deployment and rollback | Specified (lifecycle constraints) / Stage 09 |
| ADM-06 | Audit record review | Specified (append-only table) / Stage 11 |
| ADM-07 | System health and configuration view | Planned (Stage 12) |

## 4. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Scientific integrity | No fabricated values, sources, boundaries or performance results at any layer, including seeds, demos and screenshots. |
| Traceability | Every published value resolves to a dataset version and, where derived, to a method and model version. |
| Security | Least privilege, server-side authorisation, RLS on all application tables, private storage by default, no privileged key in client code. |
| Performance | Public pages should render meaningful content without a database round trip; heavy computation is asynchronous and never blocks a request. |
| Availability | Public read paths degrade to a clear "product unavailable" state rather than stale or partial data. |
| Accessibility | WCAG 2.2 AA target for text contrast, focus visibility, keyboard operation and non-colour status cues. |
| Responsiveness | Layouts usable from 360 px to 1920 px; maps remain interactive on touch. |
| Maintainability | Strict TypeScript, typed environment access, documented schema, numbered migrations, no unused dependencies. |
| Observability | Structured logs with request identifiers; job status and failure reasons persisted, not only logged. |
| Legal | Dataset licences, attribution and redistribution constraints recorded per dataset and surfaced publicly. |

## 5. Out of scope for Stage 01

Authentication screens, middleware, dashboards, data ingestion, map layers,
forecasts, models, notifications, exports, deployment and CI. These are
sequenced in `IMPLEMENTATION_ROADMAP.md` rather than simulated here.
