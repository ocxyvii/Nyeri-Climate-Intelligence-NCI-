# NCI Failure and Recovery Report — Stage 9

Date: 2026-11-29. Failures were induced in a controlled way on this machine. No
production resource was touched and no data was deleted.

## 1. Scenarios executed

| # | Scenario | Method | Observed behaviour | Verdict |
| --- | --- | --- | --- | --- |
| 1 | External climate service unavailable | Stopped uvicorn on `:8787`; production server pointed at dead `:8799` | `/api/analytics/*`, `/api/risk/*`, `/api/export/series`, `/api/export/areas` all `503` with structured JSON; pages still `200` with an explicit unavailable message | Pass |
| 2 | Stale cache masking an outage | Requested an analytics endpoint before and after stopping the service | Cached payload served for up to 300 s (`s-maxage=300`), then `503` | Documented, acceptable |
| 3 | Corrupted build artefact | Ran `next build` while `next dev` was running (shared `.next`) | Dev server returned `500` HTML on every route with `Cannot find module './887.js'`; a clean rebuild + restart fixed it | Operational hazard, documented |
| 4 | Empty-but-valid geography | Dead climate service + empty hosted store | `/api/geo/areas` returned `200` with `count: 0` and `boundaryVersion: null` | Pass with caveat (no false geometry) |
| 5 | Invalid request validation | `/api/export/series` without `site`; unknown indicator | `422 invalid_site`; `404 indicator_not_found` | Pass |
| 6 | Unauthenticated privileged access | `/api/admin/*` without a session | `401` | Pass |
| 7 | Transaction rollback | Inserted auth users and profiles inside `BEGIN … ROLLBACK` on both databases | Profiles created by the trigger, then fully rolled back; no residue | Pass |

## 2. Scenarios not executed

| Scenario | Why | Residual risk |
| --- | --- | --- |
| Database unreachable during a request | Stopping the local cluster would have endangered real data and interrupted the running services | Unknown error text on the public site; the admin guard returns a structured error and the health probe degrades |
| Corrupted input file through ingestion | Requires running a new acquisition; validation is covered by `test_validation.py` / `test_process_quality.py` | Medium |
| Worker interruption mid-job | Background processing is CLI-driven; no queue worker exists to interrupt | Low |
| Expired authentication session | Requires a signed-in user; separate stream needed | High (untested auth path) |
| Storage access failure | Requires a hosted upload path | Medium |

## 3. Recovery mechanics confirmed

- **Idempotent ingestion**: `nci_ingest/registry.py` upserts every entity on its
  natural key (`on conflict … do update`), so a re-run updates rather than
  duplicates. 14 jobs are `completed` with no duplicates.
- **Migration safety**: the runner records a SHA-256 per file and refuses to
  continue if an applied file changed. Every apply in this session skipped all
  previously recorded migrations and applied only new ones.
- **State restoration**: killing the FastAPI process and restarting it returned
  the service to `200 /health` within 3 s; no data loss.
- **No false warnings**: `alerts` is empty, `notifications` is empty, and the
  alert gate is closed because the record ends 2025-12-31. There is no code path
  that can emit a warning without a human approval record.

## 4. Findings

| # | Finding | Severity |
| --- | --- | --- |
| F1 | Auth/session failure paths unexercised | High |
| F2 | Database-outage behaviour on public pages unknown | Medium |
| F3 | Shared `.next` between build and dev was a self-inflicted outage mode; now separated into `.next-dev` (dev) and `.next` (build/start) | Resolved |
| F4 | Geo endpoint signals an empty fallback with `200` + `count: 0`; a distinct status would be clearer | Low |

## 5. Conclusion

The read paths degrade honestly: no fabricated data, no empty chart presented as
a zero-value series, and structured errors reach the client. The ingestion and
migration paths are idempotent and checksum-guarded. The untested failures are
concentrated in authentication and in infrastructure outages, not in the
scientific pipeline.
