# NCI Institutional Integration Architecture

**Status:** registry and protected administration API implemented. No
institutional integration, agreement, endorsement or live connection exists.

## 1. Non-claims

NCI has **no** recorded partnership, data-sharing agreement, endorsement,
approval or active connection with Nyeri County Government, KMD, NDMA, a
university, an NGO or any data provider. The registry is deliberately empty.
An `approved` status means an internal NCI decision only; `active` requires a
recorded signed/not-required agreement and a real endpoint check.

## 2. Registry

`public.institutional_integrations` records:

- institution name and purpose;
- integration type: REST API, webhook, CSV, GeoJSON, NetCDF, GeoTIFF, Parquet,
  manual exchange, other;
- data/service involved and access requirements;
- status: proposed, awaiting approval, approved, active, suspended, retired;
- agreement status: none, under discussion, signed, not required, unknown;
- health: unknown, healthy, degraded, down; last checked;
- technical contact (only when legitimately provided; admin-only personal data);
- approval note and internal notes.

Constraint: `active` requires `agreement_status in ('signed','not_required')`.
Health defaults to `unknown`; it is never inferred from status.

## 3. API

All routes require `system_admin`; responses are no-store and mutations audited.

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/admin/integrations` | List registry entries |
| `POST` | `/api/admin/integrations` | Create a proposal (`status=proposed`, agreement `unknown`) |
| `PATCH` | `/api/admin/integrations` | Update status/agreement/health/notes |

Creation cannot assert an agreement or active connection. A caller cannot set
`active` until the database sees a signed/not-required agreement.

## 4. Exchange formats

Implemented now:

- CSV time-series export from stored analytics results;
- GeoJSON administrative-boundary export;
- JSON APIs for published climate, risk and geospatial reads;
- private file references for source formats (CSV, GeoJSON, GeoTIFF, NetCDF,
  GRIB, Zarr, Parquet) in object storage.

NetCDF/GeoTIFF/Parquet **export endpoints** are not implemented. Files may be
stored, but there is no public exchange API for those formats. No webhook sender
exists.

## 5. API contract principles (for future integrations)

- Version every external contract (`/api/v1/...`) before exposing it.
- Authenticate with OAuth client credentials or scoped API keys; never the
  service-role key.
- Authorise each dataset/route; do not rely on an API key alone for restricted
  data.
- Validate and size-limit request bodies and file uploads.
- Rate limit per client and return `429` with `Retry-After`.
- Return structured errors: `{error, message, request_id}` without internals.
- Audit authentication, access to restricted data and every mutation.
- Use signed, expiring download URLs for private objects.
- Document schema, units, CRS, temporal semantics and null meanings.
- Provide idempotency keys for pushed records.

None of these external-client mechanisms is implemented yet.

## 6. Proposed integration sequence

1. Record a proposal in the registry with purpose and data involved.
2. Establish the institutional contact and written data-sharing terms outside
   NCI; attach the agreement status.
3. Conduct legal, privacy and security review, including data residency and
   redistribution rights.
4. Define a versioned schema and test dataset.
5. Implement authentication, scopes, rate limits and audit.
6. Validate with a non-production exchange, then record health checks.
7. Do not mark `active` until the agreement and endpoint check are evidenced.

## 7. Candidate institutions

Nyeri County Government, KMD, national/county disaster-management bodies,
agricultural extension services, universities, environmental organisations and
climate-data providers are **candidates for discussion**, not partners. No
contact, approval or data access is asserted.

## 8. Gaps

- OAuth/API-key issuance and rotation: not implemented.
- Webhook delivery/retry: not implemented.
- Versioned public external API: not implemented.
- Integration health checks: not implemented; registry health remains unknown.
- Data-sharing templates and legal review: not prepared/executed.
- Hosted schema and Auth: blocked; see `NCI_DATABASE_SETUP.md`.
