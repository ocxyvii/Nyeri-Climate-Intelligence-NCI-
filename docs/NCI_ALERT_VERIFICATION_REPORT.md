# NCI Alert Verification Report

**Status:** One alert reviewed; insufficient evidence to classify it  
**Verification run:** `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (2 December 2026)  
**Result:** 1 alert · 0 verified · 1 `insufficient_evidence` · warning metrics withheld  
**Scientific claim:** None. NCI does not claim its alerting system is accurate.

## 1. Alert inventory

| Field | Value |
|---|---|
| Alert id | `04f9209b-1075-4633-bdb6-62f48b772388` |
| Alert key | `stage13-verification-alert` |
| Hazard | `strong_wind` |
| Area | Nyeri County |
| Status at review | `expired` |
| Published | 2026-12-02 00:52:42Z |
| Validity | 2026-12-02 00:50:17Z to 02:50:17Z |
| Trigger threshold | `> 15 m/s` |

This alert was created during Stage 13 lifecycle verification. It is retained as an
auditable record and is not presented as an operational warning.

## 2. Required evidence and what was found

| Question | Evidence held | Assessment |
|---|---|---|
| When was the hazard detected? | Alert audit records the detect/approve/publish sequence | Auditable |
| When was it published? | `published_at` = 2026-12-02 00:52:42Z | Recorded |
| What area did it cover? | Nyeri County | Broad; no ward resolution |
| Did the event occur? | No gust observation and no event catalogue | Unknown |
| Was the warning period appropriate? | No matching observation in the window | Unknown |
| Was it too broad or too narrow? | County scope only; no impact evidence | Unknown |
| Was it correct, false or missed? | No independent evidence | `insufficient_evidence` |

The framework wrote one `alert_verifications` row with:

- `classification = insufficient_evidence`
- `outcome = unknown`
- `timing_assessment = unknown`
- `geographic_assessment = unknown`
- reason: “No independent observation of this hazard is stored. NASA POWER WS2M is a
  daily mean wind, not a gust, so it cannot verify a gust threshold.”

The record is linked to the verification run and is not counted as a correct detection.

## 3. Why the alert cannot be scored

The alert threshold is a **gust** threshold in m/s. The only configured independent wind
variable is NASA POWER `WS2M`, a daily **mean** wind speed. A daily mean cannot establish
that a gust exceeded 15 m/s. Using it would produce a false classification in either
direction.

There is also no independent event catalogue, so a missed event cannot be identified from
silence. A silence-based false-alarm rate would be invalid: an absent record is not
evidence that nothing happened.

## 4. Metrics and withholding rule

| Metric | Value | Reason |
|---|---:|---|
| Alerts reviewed | 1 | Stored alerts |
| Verified alerts | 0 | No independent evidence |
| Correct detections | 0 | Not classifiable |
| False alarms | 0 | Not classifiable |
| Missed events | Not assessed | No event catalogue |
| False-alarm ratio | `null` | Denominator would be zero/invalid |
| Probability of detection | `null` | No verified events |
| Minimum sample for publication | 10 verified alerts | Prevents an accuracy claim from one case |

Zero false alarms here does **not** mean the system produced no false alarms. It means no
alert could be verified. The distinction is central to the report.

## 5. Timing and geographic assessment

- **Detection time:** stored in the alert audit trail.
- **Publication time:** stored; the gap between detection and publication is auditable.
- **Coverage:** county-wide. The alert does not claim ward-level certainty.
- **Breadth:** cannot be judged without observed event extent.
- **Lead time:** cannot be computed against an event that was not observed.

The alert lifecycle, approvals and audit entries are intact. Auditability is not the same
as correctness.

## 6. Reproduce

```bash
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/python -m nci_verify.cli run --kind alerts
```

```sql
select a.id, a.hazard_id, a.area_scope, a.valid_from, a.valid_to,
       a.trigger_threshold, a.published_at,
       v.classification, v.timing_assessment, v.geographic_assessment, v.notes
from public.alerts a
left join public.alert_verifications v on v.alert_id = a.id
order by a.created_at desc;
```

## 7. What would support a future claim

1. Store a gust-capable independent observation source for the same area and period.
2. Store an independent event catalogue so missed events can be counted.
3. Define a fixed evaluation period and alert population before computing metrics.
4. Reach at least 10 independently verified alerts.
5. Report detection time, publication time, lead time, area and evidence with every case.
6. Publish sensitivity/specificity or a contingency table with its sample and limitations,
   rather than a single “accuracy” number.

## 8. Limitations

- One alert is not a sample.
- The alert is a Stage 13 verification artefact, not a real warning event.
- County scope is coarse; a correct county-level alert could still be wrong for a ward.
- The current forecast source is also the observation source for many variables; such a
  comparison would not be independent and is not used.

**Conclusion:** Alerts are traceable and auditable. Their correctness is not established.
NCI must not describe its alerting system as accurate until adequate independent
verification exists.
