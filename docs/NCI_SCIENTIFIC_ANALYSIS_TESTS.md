# NCI scientific analysis tests

Stage 11 · written 2026-12-01.

Reference tests for the insight rules live in
`services/climate-api/tests/test_insights_rules.py`: **36 tests**, all passing.

Each case is a hand-calculated example. The input row is constructed so the
expected classification can be worked out on paper from the documented
thresholds, and the assertion is on that result — not on whatever the code
happens to produce.

## 1. Reference cases

### Rainfall departure bands

| Input | Arithmetic | Expected |
| --- | --- | --- |
| −61 % | 39.0 mm against a 100 mm normal | severe |
| −60 % | 40.0 mm against 100 mm, on the limit | severe |
| −40 % | 60.0 mm against 100 mm | high |
| −25 % | 75.0 mm against 100 mm | moderate |
| −15 % | 85.0 mm against 100 mm | low |
| +15 % | 115.0 mm against 100 mm | low |
| +40 % | 140.0 mm | moderate |
| +60 % | 160.0 mm | high |
| +10 % | 110.0 mm, inside ±15 % | *no insight; skip recorded* |

The −40 % case also asserts that the summary text restates the arithmetic:
100 mm normal with a 40 % deficit must read "60.0 mm", and `evidence.value_mm`
must be 60.0. That is the check that a template cannot drift from its evidence.

### SPI-3 bands

| Input | Expected |
| --- | --- |
| −2.00 | severe |
| −1.50 | high |
| −1.00 | moderate |
| −0.50 | low |
| −0.40 | *no insight; skip recorded* |

### Temperature bands

| Input | Expected |
| --- | --- |
| +2.0 °C | severe |
| +1.5 °C | high |
| +1.0 °C | moderate |
| +0.5 °C | low |
| +0.3 °C | *no insight; skip recorded* |
| −1.4 °C | low, "cooler" wording |

The +0.3 °C case is the regression test for a defect found during this stage:
the severity helper compared in the wrong direction, so +0.3 °C was classified
**severe** and +19 % rainfall **high**. The fix separated at-or-below thresholds
(deficits) from at-or-above thresholds (surplus, heat); the six wrong stored
insights were then expired by the lifecycle rule rather than left in the feed.

### Forecast totals

| 72-hour totals | Expected |
| --- | --- |
| 55.0 / 12.5 mm | moderate, "55 mm" in the title |
| 25.0 / 10.0 mm | low |
| 12.0 / 8.0 mm | *no insight; skip recorded* |
| 0.4 / 0.0 mm | low, "no rain" wording |

### Agricultural composite

| Inputs | Expected |
| --- | --- |
| Departure −30 %, SPI-3 −1.20 | fires; confidence low; `indicators_are_independent = false` |
| Departure −30 %, SPI-3 −0.80 | does not fire |

## 2. Structural guarantees

These tests assert properties that must hold for every draft, regardless of
values:

| Guarantee | Test |
| --- | --- |
| Every draft has title, summary, explanation, evidence, sources, methodology, method reference, scope, and a reassessment time in the future | `test_every_draft_carries_the_required_traceability_fields` |
| Historical insights expire 30 days after generation | `test_historical_insights_expire_after_thirty_days` |
| No rule emits an environmental, vegetation or hydrological finding, and no draft text mentions hydrological drought, NDVI or crop yield | `test_no_rule_claims_hydrological_or_vegetation_findings` |
| Unavailable rules are exactly the four declared, each naming its required input and reason | `test_unavailable_rules_name_the_missing_input` |
| Five rules, unique ids | `test_rule_ids_are_unique_and_registered` |
| Insight keys are stable per rule, site and period | `test_draft_keys_are_stable_per_rule_site_and_period` |
| Completeness below 99 % downgrades confidence to medium | `test_completeness_downgrades_confidence` |
| A draft with empty evidence is rejected at construction | `test_insight_rejects_missing_evidence` |

## 3. What was verified end to end

| Check | Result |
| --- | --- |
| `pytest tests/test_insights_rules.py` | 36 passed |
| `pytest tests/` (whole service) | 455 passed, 23 skipped |
| Migration `20261201000100_climate_insights.sql` applied | 21 migrations recorded, 68 tables |
| `nci-insights generate` | run succeeded; 25 conditions evaluated, 7 written, 18 skipped |
| `climate_insights` rows | 7 active, 6 expired (the superseded defect rows) |
| `GET /insights`, `/insights/summary`, `/insights/coverage` | 200, filters applied in SQL, coverage lists 5 rules and 4 unavailable rules |
| Frontend typecheck and production build | pass |
| `/insights` page render | page and category strips fetched from the dev server and their rendered text inspected; not clicked through |

The service-wide suite includes the Stage 04/05 analytics tests, Stage 06 risk
tests and Stage 10 live tests; Stage 11 changed one expectation in
`tests/test_health.py` because two capabilities were genuinely added.

## 4. What is not tested

1. **No database integration test for the engine.** `persist()` and
   `load_evidence()` were exercised by running the CLI against the development
   database and inspecting rows; they do not have an automated test with a
   throwaway schema. The rules — where the science lives — are covered.
2. **No test for the frontend.** The live page was loaded and inspected; filters
   were not clicked through one by one.
3. **No independent SPI reimplementation check.** The SPI implementation has its
   own Stage 05 tests with reference gamma values; Stage 11 does not re-fit SPI,
   it reads stored values. It does test the classification of stored values
   against the McKee thresholds.
4. **No forecast verification against observations.** The 72-hour totals are
   model output; NCI holds no matching station observations to score them
   against, and the insight says so.
5. **No spatial cross-validation.** With two grid cells, there is nothing to
   validate spatially.

## 5. Reproducing

```bash
cd services/climate-api
.venv/bin/python -m pytest tests/test_insights_rules.py -q
NCI_DATABASE_URL=postgresql://…/nci .venv/bin/python -m nci_insights.cli generate
NCI_DATABASE_URL=postgresql://…/nci .venv/bin/python -m nci_insights.cli list --category rainfall
```

The values in the reference cases are synthetic by construction (a 100 mm
normal), which is the point: they test the threshold arithmetic, not the
database. The database values they are applied to in production are real stored
results, and every published insight carries those values in its `evidence`.
