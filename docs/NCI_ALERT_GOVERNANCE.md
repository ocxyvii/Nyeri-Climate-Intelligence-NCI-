# NCI alert governance

Stage 12 · written 2026-12-01. The lifecycle and separation-of-duties rules are
enforced in the database and in code, not only stated here.

## 1. Four categories, never mixed

| Category | `evidence_class` | Who may create it | Public label |
| --- | --- | --- | --- |
| A · Official warning | `official_warning` | An authorised issuer, ingested and verified | "Official warning (authorised authority)" |
| B · NCI analytical alert | `nci_analysis` | NCI detection rules over stored indicators | "NCI analytical alert" |
| C · Experimental predictive signal | `nci_experimental_prediction` | NCI detection rules over numerical forecasts | "Experimental NCI predictive signal" |
| D · Third-party forecast notification | `third_party_forecast` | A named external provider | "Third-party forecast notification" |

No NCI rule can emit `official_warning`. The database reserves `emergency`
severity for that class:

```sql
constraint alerts_emergency_reserved
  check (severity <> 'emergency' or evidence_class = 'official_warning')
```

and the transition function refuses to publish an emergency NCI alert even if a
row were written another way.

## 2. Official warnings

The `official_warnings` register is empty and no KMD feed is integrated. It
exists so that an authorised warning can be preserved with:

- issuer, title, summary;
- `source_url`, `source_reference`, `document_checksum`;
- issue and validity times;
- verified flag, verifier and note.

A row is publicly readable only once `verified = true`. NCI does not paraphrase
or reproduce a warning it has not verified, and does not relabel its own alerts
as official. The alert centre shows the empty register with that reason rather
than omitting the section.

## 3. Lifecycle

```
detect → evidence → geographic assessment → draft
      → under review → approved → published
      → notified → monitored → expired / cancelled
      → post-event verification
```

| Step | Actor | Where |
| --- | --- | --- |
| Detection | `nci-forecast-detector` (system) | `nci-forecast detect`, writes `draft` + audit row `detect` |
| Review | `alert_reviewer` | `POST /risk/alerts/{id}/transition` action `submit`, `approve` |
| Approval | `alert_reviewer` (not the creator) | action `approve`, records `approved_by`/`approved_at` |
| Publication | `alert_approver` | action `publish`, records `published_at`/`issued_at` |
| Notification | system | on publish, fan-out to verified subscriptions |
| Monitoring | operator | new detection run reaffirms or escalates |
| Expiry | system or approver | `valid_to` passed, or action `expire` |
| Verification | operator | `alert_verifications` row with an outcome |

Every transition appends to `alert_audit`, which is append-only: a trigger raises
an exception on `update` or `delete`.

## 4. Separation of duties

- The actor that created an NCI alert cannot approve or publish it.
- A reviewer credential cannot publish; an approver credential can.
- An NCI alert cannot be published without a recorded approval, enforced in
  `nci_risk/alerts.py::transition` and again by the database constraint
  `alerts_publication_complete`.

## 5. Deduplication, escalation and de-escalation

`alert_key = rule_id:area:UTC-date`, and the latest active alert with that key is
the event.

| Situation | Action |
| --- | --- |
| No active alert | Create `draft`, revision 1 |
| Same severity as an active alert | `reaffirmed` signal; **no** new alert |
| Severity changed, existing is draft/under_review | Old draft marked expired, new revision drafted |
| Severity changed, existing is approved/published | New revision drafted with `supersedes_id`; the approved/published alert stands until a reviewer expires or cancels it |
| `valid_to` passed | The run expires it (`expired_at` set) |

The run never silently expires a published alert. That is an operator decision.

### Verified on 2026-12-01

1. Detection drafted 6 `strong_wind_24h` alerts (3 advisory, 3 watch) — all
   `draft`, all with audit rows.
2. A second run produced 6 `reaffirmed` signals and created nothing.
3. One alert was submitted, approved, published, then expired through the API
   with separate reviewer and approver keys. Audit rows: 5.
4. Publishing with the reviewer key alone is refused by role permissions.

## 6. Required fields

| Requirement | Column |
| --- | --- |
| Alert ID | `alerts.id` |
| Hazard | `hazard_id` (foreign key to `climate_hazards`) |
| Source | `issuing_authority`, `evidence_class`, `evidence` |
| Geographic coverage | `area_scope`, `admin_area_id` |
| Evidence | `evidence` JSONB, `triggering_indicator`, `trigger_threshold` |
| Issue time | `published_at` / `issued_at` |
| Validity | `valid_from`, `valid_to` |
| Methodology | method reference in the rule and evidence, plus these documents |
| Confidence | `confidence` on the signal, `confidence_note` on the alert |
| Severity | `severity`, constrained by the enum and the emergency rule |
| Approval status | `status`, `requires_review` |
| Reviewer | `approved_by`, `approved_at` |
| Publication history | `alert_audit`, `revision`, `supersedes_id` |
| Expiry/cancellation | `expired_at`, `cancelled_at` |

## 7. Post-event verification

`alert_verifications` records `observed`, `partially_observed`, `not_observed` or
`unknown`, with a source and lead time. A false alarm is an explicit outcome; it
is never inferred from silence. `/risk/alerts/performance` withholds false-alarm
and lead-time statistics until at least one verification exists.

At present no alert has been verified, so no performance statistic is quoted.

## 8. What NCI will not do

1. Publish an alert without a named approver.
2. Present an NCI alert as an official warning, or vice versa.
3. Issue `emergency` from its own rules.
4. Send an unreviewed experimental signal to the public.
5. Keep a signal that failed review in the public feed.
