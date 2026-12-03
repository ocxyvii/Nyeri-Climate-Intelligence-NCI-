# Early-warning governance

NCI has a working alert workflow. It is **not an official warning service**, no
alert has been issued, and the workflow is deliberately hard to publish from.

## What an alert contains

| Field | Meaning |
| --- | --- |
| `id` | Alert identifier (UUID) |
| `alert_key` | Stable event key; the same continuing event reuses it |
| `revision` | Increments on escalation, de-escalation or reopening |
| `hazard_id` | Registry hazard |
| `area_scope` | Geographic scope (currently a monitoring point name) |
| `severity` | information, advisory, watch, warning, emergency |
| `status` | draft, under_review, approved, published, expired, cancelled, rejected |
| `title`, `summary` | Human-readable description |
| `evidence_class` | nci_analysis, nci_experimental_prediction, official_warning, third_party_forecast, climate_projection |
| `evidence` | Indicator values, thresholds, persistence and reasons |
| `triggering_indicator` | The indicator that crossed a threshold |
| `trigger_threshold` | The documented threshold text |
| `confidence_note` | Data quality and confidence description |
| `recommended_action` | Only where an authority has approved wording; otherwise null |
| `issuing_authority` | NCI for NCI-generated alerts; the institution for official warnings |
| `requires_review` | True for every NCI-generated alert |
| `approved_by`, `approved_at` | Human approval record |
| `valid_from`, `valid_to` | Validity period |
| `published_at`, `expired_at`, `cancelled_at` | Lifecycle timestamps |
| `supersedes_id` | Previous revision, when one exists |

## Severity levels

| Level | Intended use | Can the NCI engine create it? |
| --- | --- | --- |
| information | Context, no threat implied | yes |
| advisory | Heightened awareness | yes |
| watch | Conditions favourable for a hazard | yes (drought, from SPI) |
| warning | Hazard expected or occurring | yes (drought only, capped here) |
| emergency | Immediate danger, official action | **no** — reserved for an authorised institution |

`emergency` is blocked twice: the rule engine has no path to it, and the database
constraint `alerts_emergency_reserved` rejects an emergency row unless its
evidence class is `official_warning`.

These categories are application conventions. Before any operational use they must
be mapped to national and county emergency-management protocols and approved by the
responsible institutions.

## Lifecycle

```
draft ──submit──► under_review ──approve──► approved ──publish──► published
  │                    │                       │                     │
  └──cancel──► cancelled└──reject──► rejected  └──revise──► under_review
                                                                    │
                                                         expire ────┴──► expired
                                                         cancel ─────────► cancelled
```

Terminal states are `expired`, `cancelled` and `rejected`. No transition out of a
terminal state is permitted; a new event creates a new revision.

### Enforced rules

* `publish` is not permitted from `draft` or `under_review`.
* Publishing an NCI alert requires a recorded `approved_by`.
* The actor that created an NCI alert cannot approve or publish it (separation of
  duties).
* A reviewer role may submit, approve, reject or revise; an approver role may
  approve, publish, expire or cancel. Neither may do the other's job where the
  permission map forbids it.
* `emergency` cannot be published by this system.
* Every transition writes an append-only `alert_audit` row with actor, role,
  action, previous status, new status and note.

## De-duplication and persistence

* `alert_key` identifies the event, not the moment. A continuing drought keeps
  `prolonged_rainfall_deficit:<area>` and increments `revision` only when severity
  changes.
* `decide()` returns create, reopen, escalate, de-escalate, reaffirm or no change.
* `reaffirm` updates validity and summary; it does **not** create another alert.
* Extreme rainfall events use `hazard:area:start_date`, so separate storms are
  separate alerts.
* The database enforces uniqueness on `(alert_key, revision)`.

## Alert gate

An alert about current conditions requires current data. The gate compares the
latest observed date with the run date:

* more than 35 days old: no candidate is created;
* the gate state and reason are stored in the run summary and shown publicly.

The current dataset ends on 2025-12-31. The 2026-11 risk run is therefore 333 days
after the latest observation, the gate is **closed**, and no alert was created.
This is the correct behaviour. A historical drought or storm is reported as
analysis, not as a live warning.

## Human review

1. The engine writes a `draft` alert with full evidence.
2. A reviewer inspects the evidence, the threshold and the data age, then submits
   and approves or rejects.
3. An approver publishes within the validity window.
4. Publishing requires an operator credential held in the service environment
   (`NCI_RISK_APPROVER_KEY`). The key is never in the browser bundle, and the
   public web app has no route that can publish.
5. If no operator credential is configured, the write route returns 503 rather
   than allowing an unauthenticated write.

## Official warnings

* No KMD feed is integrated. The warning centre states this rather than filling
  the gap with an NCI substitute.
* If official warnings are integrated later, they must retain the issuing
  authority, original wording or a faithful representation, issue time and
  validity period. NCI must not edit their meaning.
* Official warnings use `evidence_class = official_warning` and are excluded from
  the NCI review requirement, because their authority is external.

## Verification and false alarms

`alert_verifications` records, per alert:

* outcome: observed, partially observed, not observed, unknown;
* verification source;
* lead time in hours;
* verifier and notes.

A false alarm is an explicit `not_observed` outcome with a source. It is never
inferred from the absence of data. Missed events require a separate observed-event
record; NCI does not yet hold an impact or event inventory, so a miss rate cannot
be computed.

`GET /risk/alerts/performance` reports reviewed alerts, verified alerts and outcome
counts. It is operator-gated. With zero issued alerts it returns zero counts and
an explicit explanation, not a zero false-alarm rate presented as good
performance.

## What is not implemented

* No notification delivery (email, SMS, push). The schema has a `notifications`
  table from Stage 01; no dispatcher exists.
* No institutional threshold approval. SPI bands are published science; the
  watch/warning mapping is an NCI proposal awaiting review.
* No map-based geographic targeting beyond a named monitoring point.
* No alert performance history, because no alert has been issued.
* No integration with county emergency-management systems.

## Accountability

NCI does not replace KMD, the National Disaster Management Authority, the county
disaster-management office, qualified hydrologists or agricultural extension
officers. For high-impact decisions, NCI information is one input alongside
authoritative institutional guidance. Users who find inaccurate information should
report it to OmniTrust Africa with the alert ID and the evidence they observed; the
report is recorded against the alert and reviewed before the next issuance.
