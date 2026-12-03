# NCI Continuous Improvement Plan

**Status:** Active workflow with a stored register and decision log  
**Basis:** Verification run `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (2 December 2026)  
**Principle:** Priorities come from observed findings, not from a wish list. A missing check is a gap, not a pass.

## 1. Operating cycle

| Cadence | Activity | Output |
|---|---|---|
| Each scheduled sync | Provider attempt, freshness and failure checks | `source_health`, sync job state, verification findings |
| Daily | Quality, freshness, coverage and alert checks | Verification run and findings |
| Weekly | Review warnings, notify owners, confirm stale-data banners | Register updates, notifications acknowledged |
| Monthly | Cross-source and forecast verification when data allow; model monitoring | Reports, sample sizes, decisions |
| Each release | Full verification, acceptance tests, document update | Versioned run, evidence, changed limitations |

A run is identified by `verification_runs.id`. Findings are immutable per run; a new run
creates a new set rather than editing history.

## 2. Triage rules

| Finding | Response | Timing |
|---|---|---|
| `fail`, critical or high | Open an improvement action, notify administrator, block any public accuracy claim | Immediate |
| `warning`, medium | Record in the register; assign an owner; confirm whether it is a data gap or a code defect | Within 5 working days |
| `warning`, low | Review at the weekly check; batch with related work | Within 30 days |
| `missing` | State the missing evidence publicly; do not convert to zero or pass | With the next product update |
| `pass` | No action unless the check itself is found to be weak | Review at release |

Automatic proposals are limited to high and critical findings so the register stays
usable. Medium findings remain in the run and are triaged by a person. No model is
retrained or promoted automatically, and no alert is published by the verification run.

## 3. Current register

Three actions were created from the actual findings. All are `proposed`; none is marked
done.

| Id | Priority | Action | Evidence |
|---|---|---|---|
| `a5032002-b634-4ebd-a451-8a2a2abfbc68` | High | Acquire independent observations for forecast verification | No `PRECTOTCORR`, `T2M_MAX` or `T2M_MIN` rows; no forecast verification row |
| `2116ca4b-13c8-4c5a-835f-7d9bc34a3233` | Medium | Complete canonical wind units and confirm the next synchronisation | `wind_speed_10m` and `wind_gusts_10m` stored in km/h, canonical m/s |
| `578faa9e-2584-4655-b217-079eccd257b1` | High | Establish independent evidence for alert verification | No gust observation; no event catalogue; one alert `insufficient_evidence` |

These records are visible in `/admin/verification` and can be moved to `accepted`,
`in_progress`, `done` or `rejected` with a decision note. Closure requires a note.

## 4. Decision log

| Ref | Date | Decision | Reason | Status |
|---|---|---|---|---|
| D14-01 | 2026-12-02 | Add `wind_speed_unit=ms`, `precipitation_unit=mm` and `temperature_unit=celsius` to the Open-Meteo request | Stored wind was km/h while NCI thresholds and canonical units are m/s; a 36.4 km/h gust read as m/s would falsely exceed a 15 m/s threshold | Implemented in code; next successful sync required |
| D14-02 | 2026-12-02 | Do not rewrite existing km/h rows to m/s | Rewriting without provenance would erase the defect and could change historical values silently; flagging preserves evidence | Adopted |
| D14-03 | 2026-12-02 | Record all three cross-source comparisons as `not_comparable`, not as zero error | No independent observation exists; a zero would falsely imply agreement | Adopted |
| D14-04 | 2026-12-02 | Withhold alert accuracy metrics | One alert has insufficient evidence and the minimum verified sample is 10 | Adopted |
| D14-05 | 2026-12-02 | Do not describe NCI as scientifically validated | Reference tests prove arithmetic only; no ground-truth validation exists | Adopted |
| D14-06 | 2026-12-02 | Keep high/critical as the automatic proposal threshold | Avoids a noisy register while preserving every finding in the run record | Adopted |

## 5. Prioritised work

### P1 — Independent observations and verification
- Acquire and validate NASA POWER daily data, then pair it with forecasts.
- Ensure canonical units before pairing.
- Store `run_issue_at` where available and `retrieval_at` on every forecast run.
- Reach at least 10 pairs per variable before publishing any metric.

### P1 — Alert evidence
- Add a gust-capable independent observation product.
- Add an event catalogue so missed events can be counted.
- Define a fixed evaluation population and period before computing contingency metrics.

### P2 — Coverage
- Extend live coverage beyond 72 hours.
- Add station or ward-level observations where licensed.
- Report coverage by variable, area and period; never one headline percentage.

### P2 — Quality evidence
- Generate dataset-version quality reports for the historical archive.
- Verify the next synchronisation stores m/s and that warning thresholds use the same unit.
- Add drift checks for input distributions once a model version exists.

### P3 — Scientific and user value
- Acquire vegetation and independent soil-moisture series.
- Validate indicators against documented worked examples and, where possible, local studies.
- Add user feedback into the register with the same evidence standard.
- Add institutional integrations only when their data and authority are explicit.

## 6. Acceptance test evidence

| Acceptance test | Evidence | Status |
|---|---|---|
| New data is acquired automatically where configured | Scheduled worker and sync jobs exist; data age 79 minutes at run time | **Partial** — one enabled product was 19 minutes overdue and NASA POWER had never attempted |
| Data quality checks execute | 12 quality checks stored in the run | Pass |
| Stale data is identified | Freshness checks compute age against thresholds; overdue schedule warning recorded | Pass |
| Missing data is explained | 9 missing findings with reasons; none converted to pass | Pass |
| Forecasts can be evaluated | Verification code and minimum-sample rule exist; no independent observations | **Partial** — machinery present, no evaluation possible |
| Insights are traceable | Stage 11 insight records and evidence fields exist; not re-exercised in this run | **Not re-verified in Stage 14** |
| Alerts are auditable | Alert audit trail and linked verification row exist | Pass |
| Models are version-controlled | `model_versions` mechanism exists; registry is empty | **Partial** — no model to monitor |
| Geographic coverage is disclosed | Coverage report and public note state 6 centroids, not county-wide uniformity | Pass |
| Administrative monitoring works | Admin API, run execution, notifications, register and `/admin/verification` implemented; API tested | Pass (API); page not visually inspected |

“Pass” means the check or control was exercised. It does not mean the underlying science
is validated.

## 7. Measures of improvement

Track, per run:

- number of fail/high findings, and time to closure;
- number of missing checks, and whether the missing evidence was acquired;
- independent source count and paired sample size;
- forecast verification pairs and period;
- verified alert count and classification distribution;
- dataset-version quality reports present;
- areas and variables covered, with the caveat attached;
- open notifications and open improvement actions.

A falling finding count is not improvement if checks stopped running. Missing checks are
reported separately from passes for this reason.

## 8. Roles

| Role | Responsibility |
|---|---|
| Duty operator | Run daily checks, acknowledge critical notifications, record immediate actions |
| Data steward | Own source acquisition, units, licences and dataset quality reports |
| Science reviewer | Approve indicator definitions, reference tests and any verification metric |
| System administrator | Approve model promotion and alert publication; cannot self-approve a scientific claim |
| Communications owner | Ensure public products carry source, dates, resolution, method, uncertainty and limits |

## 9. Change control

- A change to a threshold, definition or verification rule increments the engine or
  methodology version and requires a new run.
- A public accuracy claim requires a stored verification report with sample size, period,
  source and limitations, reviewed by the science reviewer.
- A model is not retrained or replaced because a monitoring report exists; it requires
  validation and explicit approval.
- Documents are updated with the new run id and evidence, not with projected results.

## 10. Definition of done for this stage

NCI now has a recurring, stored process for measuring quality, freshness, coverage,
source comparability, forecast evidence, alert evidence, model monitoring and analytical
correctness, and a register for acting on the findings. The evidence also shows what is
still absent. NCI is therefore **measurably improving**, not scientifically validated.
