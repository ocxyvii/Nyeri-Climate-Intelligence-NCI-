# Technical decisions

Format: decision, context, alternatives considered, consequences. Decisions are
revisitable, but a change requires a new entry rather than a silent edit.

---

## ADR-001 — Supabase as the primary data platform

**Decision:** Supabase PostgreSQL, Auth, Storage and RLS are the system of
record and the only primary application database.

**Context:** Mandated by the project brief; the platform needs relational
integrity, spatial queries, authentication and file storage with a small team.

**Alternatives:** Self-managed PostgreSQL + Keycloak + S3; Firebase; MongoDB
Atlas; PlanetScale + Clerk + S3.

**Consequences:** One platform to operate; PostGIS and RLS come for free; tight
coupling to Supabase conventions (PostgREST, storage policies). The
`dataset_assets.storage_bucket` indirection keeps a future move of bulk files to
S3-compatible storage open.

---

## ADR-002 — Next.js App Router with strict TypeScript

**Decision:** Next.js 15 App Router, React 19, TypeScript with `strict` and
`noUncheckedIndexedAccess`, Tailwind CSS 4.

**Context:** Server rendering for public read paths, route handlers for
privileged operations, one language across UI and server.

**Alternatives:** Remix, SvelteKit, plain React SPA + separate API.

**Consequences:** Server components keep secrets server-side; the App Router's
caching semantics require discipline (public pages are static today, health is
dynamic). Tailwind 4 uses CSS-first configuration in `app/globals.css`.

---

## ADR-003 — MapLibre GL JS as the map engine

**Decision:** MapLibre GL JS for interactive mapping.

**Context:** Open-source, no per-map-load vendor lock-in, vector and raster
support, good performance with GeoJSON and vector tiles.

**Alternatives:** Leaflet (simpler, weaker vector performance), OpenLayers
(powerful, heavier API), Google Maps (licensing and cost).

**Consequences:** Basemap provider remains a separate decision; the engine change
is confined to `components/nyeri-map.tsx`.

---

## ADR-004 — OpenStreetMap raster tiles for development only

**Decision:** Use OSM raster tiles now; do not treat them as the production
basemap.

**Context:** Immediate visual verification of the geospatial stack without a
commercial account.

**Alternatives:** MapTiler, Protomaps, Stadia, self-hosted OpenMapTiles.

**Consequences:** The OSM tile usage policy does not permit production-scale
traffic. A production basemap decision is required before launch (Stage 12 at
the latest, earlier if traffic grows). Attribution is already rendered.

---

## ADR-005 — Geometry in EPSG:4326, metrics in a projected CRS

**Decision:** Store all geometry as WGS 84; compute areas and distances in a
metric CRS at query time, recording the CRS with any published statistic.

**Alternatives:** Store in a national projected CRS (EPSG:21037/21038) or an
equal-area projection.

**Consequences:** Interoperability with web maps and most providers.
Slight reprojection cost per query. No stored area column, because a stored
degree-based area is a silent error waiting to happen.

---

## ADR-006 — Files in object storage, metadata in PostgreSQL

**Decision:** Never store raster, NetCDF, GRIB, Zarr or Parquet payloads in
PostgreSQL. Keep checksums, extents, formats and provenance in
`dataset_assets`.

**Alternatives:** PostGIS raster in-database; bytea columns; filesystem paths.

**Consequences:** Bounded database size, predictable backup cost, signed-URL
access control. Requires a worker with GDAL to read files, and a storage
lifecycle policy.

---

## ADR-007 — Aggregates, not rasters, serve the interface

**Decision:** Precompute per-area statistics into `climate_aggregates` with the
source version, method, period and sample count.

**Alternatives:** On-the-fly zonal statistics per request; serving tiles only.

**Consequences:** Fast, cheap reads and explainable numbers. Requires a job that
must be re-run when a version changes; a stale aggregate is detectable because
its version is recorded.

---

## ADR-008 — Python/FastAPI for scientific work

**Decision:** Python 3.11+ with FastAPI for acquisition, geospatial processing
and ML; the API shell is Python 3.9-compatible.

**Alternatives:** Node-based processing (weak geospatial ecosystem), serverless
functions (dependency size, runtime limits), a batch-only CLI (harder to expose
job status).

**Consequences:** GDAL/rasterio/xarray available; separate deployment unit.
Scientific dependencies stay optional extras so the API shell remains light.

---

## ADR-009 — PostgreSQL-backed job queue first

**Decision:** Use PostgreSQL (`SELECT … FOR SKIP LOCKED`, optionally pgmq) for
ingestion and training jobs before adding a broker.

**Alternatives:** Redis + Celery/RQ, SQS, Temporal, Kubernetes Jobs.

**Consequences:** No extra infrastructure; transactional consistency between job
state and data state. Adequate at the expected volume (daily to weekly
acquisitions). Revisit if queue latency or contention becomes measurable.

---

## ADR-010 — RLS as the authorisation backbone, with server checks

**Decision:** RLS on every application table; server-side permission checks for
privileged actions; client visibility is cosmetic only.

**Alternatives:** Application-layer authorisation only; a separate authorisation
service.

**Consequences:** Defence in depth, consistent enforcement through PostgREST.
Requires careful policy design and `SECURITY DEFINER` helpers with pinned
`search_path`. RLS policies must be tested per role, not assumed.

---

## ADR-011 — Roles and permission codes, not per-user grants

**Decision:** Four roles plus a seeded permission catalogue
(`permissions`, `role_permissions`), checked via `has_permission()`.

**Alternatives:** Boolean flags per user; external policy engine.

**Consequences:** Understandable and auditable; coarse-grained. Approvals are
separated from uploads and training to enforce separation of duties. If
per-department scoping is needed later, it becomes a new table (area
assignments), not ad-hoc flags.

---

## ADR-012 — Approval and publication require an accountable actor

**Decision:** CHECK constraints require `approved_by`/`approved_at` (or
`published_by`/`published_at`) for approved/published states.

**Alternatives:** Application-only enforcement; a status column alone.

**Consequences:** No client, script or migration can create an approved dataset,
model or forecast without naming an approver. Slightly more complex inserts,
intentionally.

---

## ADR-013 — Append-only audit log

**Decision:** `audit_logs` has no API write privileges and a trigger that raises
on UPDATE/DELETE; server code writes entries with the service role.

**Alternatives:** Mutable log table; external log service only.

**Consequences:** Tamper resistance inside the database with no extra
infrastructure. Requires discipline to write entries in server actions. External
log shipping is still advisable in Stage 12.

---

## ADR-014 — Documentation and status derived from code

**Decision:** Public status and capability claims come from
`lib/platform-status.ts`; documentation distinguishes implemented, specified and
planned.

**Alternatives:** Hand-maintained marketing copy; a CMS.

**Consequences:** The site cannot claim a capability that has not been shipped
without an explicit code change reviewed in the same pull request.

---

## Open decisions

| Decision | Needed by | Why it is open |
| --- | --- | --- |
| Production basemap provider | Stage 12, earlier if traffic grows | Depends on volume, offline needs and budget |
| Supabase region | Stage 02 | Latency to Kenya vs data-residency requirements |
| Authoritative boundary source and licence | Stage 03 | Must be verified, not assumed |
| Hosting for the Python service | Stage 04 | Compare cost, cold starts and GDAL image support |
| Whether vector tiles are needed | Stage 03/06 | Depends on layer size and update cadence |
| Monitoring/alerting vendor | Stage 12 | Evaluate against budget and existing tooling |
| KMD data-sharing route | Stage 02 (request), Stage 05 (use) | External institutional process |
