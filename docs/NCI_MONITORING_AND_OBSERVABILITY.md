# NCI Monitoring and Observability

**Status:** structured request logs, correlation ids, per-process metrics,
database health and admin operational counts are implemented. No monitoring
provider, alert routing or uptime SLA is deployed.

## 1. Application

Next.js:

- `x-request-id` is added to page responses by middleware.
- `/admin` page requests emit a JSON `page_request` log with path and request id.
- `/api/health` reports configuration only.
- `/api/health/database` probes Auth reachability, PostgREST schema exposure and
  Storage bucket privacy; returns 503 when not ready.
- Admin overview aggregates dataset/job/model/alert/storage/audit state.

Python API:

- `ObservabilityMiddleware` assigns/propagates `x-request-id`.
- One JSON line per request: event, request id, method, route template, status,
  duration, service. Route templates avoid high-cardinality/user paths.
- `/metrics` exposes Prometheus text counters and DB pool gauges.
- `/health/database` reports connection, PostGIS, pool and latency.
- No secret, DSN, password or request body is logged.

Verified:

- `/metrics` returns `200` with request counters and `x-request-id`.
- `/health/database` returns `200`, PostgreSQL 16.10, PostGIS 3.5.0, pool 1/5.

## 2. Database

- Pool utilisation: `nci_db_pool_size`, `nci_db_pool_idle`.
- Health latency: `/health/database.latency_ms`.
- Query statement timeout: `NCI_DB_STATEMENT_TIMEOUT_MS` (default 15 s).
- Ingestion failures, quality failures and freshness: admin overview.
- Storage growth: sum of `dataset_assets.byte_size` (referenced bytes, not actual
  bucket usage).

## 3. Pipelines and science

Available from stored state:

- ingestion job status/attempts/error summary;
- failed quality checks;
- latest dataset temporal end;
- model version/status/evaluation count;
- alert review/published counts;
- freshness by analytics run.

Not implemented:

- queue-depth metric;
- automatic retry/backoff dashboard;
- forecast-provider availability probe;
- model inference failure metric;
- drift/degradation monitoring;
- tracing spans across Next → Python → PostgreSQL.

## 4. Storage

Admin overview lists buckets and whether each is public. There is no failed
upload/download counter, capacity metric or object-integrity monitor.

## 5. Logging rules

- Log identifiers/status/duration, not credentials, tokens, full request bodies
  or personal data.
- Admin audit logs store actor id, role, action, entity and before/after state.
- `audit_logs` is append-only.
- Python exception messages returned by health are redacted; DSNs are never
  returned.

## 6. Alerting (proposed, not deployed)

Thresholds are proposals pending stakeholder agreement:

| Signal | Proposed trigger | Response |
| --- | --- | --- |
| API availability | 3 consecutive 5xx or failed health checks | Page operator |
| DB connection | `/health/database` 503 for 2 checks | Run DB runbook |
| Ingestion failures | 3 consecutive failures for one source | Pause source, investigate |
| Stale data | Latest period older than expected cadence | Check provider/job |
| Storage failure | Upload/HEAD failure repeated | Check bucket/credentials |
| Auth anomaly | Repeated failed admin sign-ins | Security runbook |

No pager, email, SMS or external uptime monitor is configured. Do not present
these as live alerts.

## 7. Deployment requirements

- Collect stdout JSON logs in the hosting log drain.
- Scrape `/metrics` from the Python service on a private network.
- Add a shared rate limiter/CDN in front of admin routes.
- Configure external uptime checks against public health endpoints.
- Define retention for logs and metrics separately from scientific data.

## 8. Current limitation

Metrics are per process; serverless/multi-instance counters reset and are not
aggregated. They are diagnostic, not billing or SLA evidence. No production
monitoring has been purchased or provisioned.
