# NCI Geographic API Tests

**Stage:** 16
**Date:** 2026-12-03
**Service:** `http://127.0.0.1:8787` (FastAPI, PID 5504 at time of test)
**Web:** `http://127.0.0.1:50888` (Next.js development server, PID 4023)
**Principle:** a check is reported as passing only when its request was executed and the response inspected.

---

## 1. Automated tests

| Suite | Command | Result |
|---|---|---|
| Geography API, schema and boundaries | `.venv/bin/python -m pytest tests/test_geo_api.py tests/test_geo_schema.py tests/test_geo_boundaries.py -q` | 44 passed in 11.7 s, exit 0 |
| TypeScript | `bun run typecheck` | exit 0 |
| Production build | `bun run build` | exit 0, 37.7 s compile |

The pytest suites include the point-lookup contract with a stubbed service, validation of the administrative schema, and boundary ingestion rules. The Python fix described in §5 did not change those interfaces and the suites were re-run after it: 44 passed.

The suite includes `test_point_lookup_serialises_uuid_identifiers`, which feeds `UUID` objects from the service into `/geo/point` and asserts a 200 with string identifiers. It was confirmed to fail against the pre-fix code and pass with the fix, so the 503 regression is covered.

`bun run typecheck` and `bun run build` were run after the last TypeScript change. The only files changed afterwards are Python (`nci_geo/api.py`, `nci_geo/service.py`) and documentation, which the Next.js build does not compile.

---

## 2. Endpoint results

| Request | HTTP | Observed |
|---|---|---|
| `GET /health` | 200 | `status: ok`, version 0.6.0, capabilities include `geospatial:point_lookup` |
| `GET /geo/areas?level=sub_county` | 200 | 8 items, each `geometry_status: withheld` |
| `GET /geo/subcounties` | 200 | 8 items, ward counts 4/4/4/2/3/4/5/4, constituency names present |
| `GET /geo/search?q=Kieni` | 200 | 3 items: Kieni (constituency), Kieni East, Kieni West (sub-counties) |
| `GET /geo/search?q=Gakawa` | 200 | 1 ward: `Gakawa`, parent `Kieni`, sub-county `Kieni East`, geometry `published` |
| `GET /geo/search?q=Iria` | 200 | 2 wards, distinct identifiers and parents |
| `GET /geo/search?q=Mukurweini` | 200 | alias resolves to constituency, sub-county and both wards |
| `GET /geo/point?lon=36.9667&lat=-0.4188` | 200 | ward `Ruring'u`, parent id present, `boundary_distance_m` 126.1 |
| `GET /geo/point?lon=37.05&lat=-0.35&level=sub_county` | 404 | explicit withheld message, not a generic failure |
| `GET /geo/areas?level=ward` | 200 | 30 items with constituency and sub-county context |

### 2.1 Search: repeated name

`GET /geo/search?q=Iria` returned exactly two items:

| Display name | Constituency parent | Sub-county |
|---|---|---|
| `Iria-ini (Mathira)` | Mathira | Mathira East |
| `Iria-ini (Othaya)` | Othaya | Othaya |

Distinct `id` and `external_id` values were present in the response; the ward name alone is not treated as an identifier.

### 2.2 Sub-county listing

`GET /geo/subcounties` returned:

| Sub-county | Constituency | Wards | Geometry |
|---|---|---|---|
| Kieni East | Kieni | 4 | withheld |
| Kieni West | Kieni | 4 | withheld |
| Mathira East | Mathira | 4 | withheld |
| Mathira West | Mathira | 2 | withheld |
| Mukurwe-ini | Mukurwe-ini | 4 | withheld |
| Nyeri Town | Nyeri Town | 5 | withheld |
| Othaya | Othaya | 4 | withheld |
| Tetu | Tetu | 3 | withheld |

### 2.3 Point lookup

Ward-level lookup inside Nyeri Town returned `Ruring'u` with the correct county, parent and measured distance to the boundary. A sub-county-level lookup returns **404** with:

```json
{"detail": "no sub-county boundary is published; sub-county geometry is withheld pending an authoritative boundary source"}
```

That is the intended behaviour while sub-county polygons are withheld. A misleading "not found" or an empty polygon would both be worse.

---

## 3. Page-level checks (server-rendered HTML)

| Page | HTTP | Verified content |
|---|---|---|
| `/` | 200 | badge reads `Constituency · Kieni` |
| `/forecast?location=mukurweni` | 200 | location chip `Mukurwe-ini` with label `Constituency`; centroid note `-0.576, 37.083` |
| `/search?q=Kieni` | 200 | 3 results with level labels; sub-county rows state boundary withheld |
| `/map` | 200 | sub-county register table with 8 rows, ward counts and "withheld" status |

The home page resolves the default monitoring point to Kieni and labels its level. The forecast page uses the corrected display name rather than the stored technical slug.

---

## 4. Checks that failed during the stage and how they were resolved

### 4.1 Supabase pooler latency

The API's default database pool timeout is 5 seconds. During this stage the remote pooler intermittently took longer than that to hand out a cold connection, producing `PoolTimeout`, HTTP 500 on analytics endpoints and HTTP 503 on geography endpoints.

Verification was re-run with `NCI_DB_TIMEOUT=30` and `NCI_DB_POOL_MIN=0` in the process environment. No project configuration or code was changed for this. With a warm pool, all endpoints listed above returned their documented status. This is an infrastructure latency condition, not a geography defect; if it recurs, raise the local pool timeout or warm the pool before testing.

### 4.2 `/geo/point` response validation defect

The endpoint returned **503 for every valid point** even though the underlying SQL and service returned correct rows.

Cause: `PointLookupResponse` declares `admin_area_id`, `county_id` and `parent_id` as `str`, while psycopg returns `UUID` objects. Pydantic v2 does not coerce `UUID` to `str`, so constructing the response raised `ValidationError`, which the route's broad handler converted into "geospatial datastore unavailable".

Fix, in `services/climate-api/nci_geo/api.py`:

```python
payload = dict(result)
for key in ("admin_area_id", "county_id", "parent_id"):
    if payload.get(key) is not None:
        payload[key] = str(payload[key])
return PointLookupResponse(**payload)
```

Retested after the fix: `Ruring'u` returned HTTP 200 with string identifiers. The pytest suite still passes (44 tests, including the new UUID regression test).

---

## 5. Not tested

- No browser click-through, keyboard navigation or responsive layout review. Pages were checked by fetching server HTML and matching real values.
- No signed-in administrator session. `/admin/*` was not exercised.
- No load, concurrency or performance test. The pooler latency above is the only performance observation and is reported as an environment limitation.
- Sub-county map rendering was not tested because no sub-county geometry is published.

---

## 6. Reproduction

```bash
# service (longer pool timeout for the current pooler latency)
cd services/climate-api
set -a; . ../../.env.local; set +a
NCI_DB_TIMEOUT=30 NCI_DB_POOL_MIN=0 \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787

# checks
.venv/bin/python -m pytest tests/test_geo_api.py tests/test_geo_schema.py tests/test_geo_boundaries.py -q
curl -s "http://127.0.0.1:8787/geo/subcounties"
curl -s "http://127.0.0.1:8787/geo/search?q=Iria"
curl -s "http://127.0.0.1:8787/geo/point?lon=36.9667&lat=-0.4188"

# web
bun run typecheck
bun run build
bun run dev
```
