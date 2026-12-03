# NCI agricultural climate intelligence

Stage 11 · written 2026-12-01.

NCI's agricultural workspace reports the climate evidence it holds and refuses
the claims its data cannot support. It holds **no crop calendar, no crop
distribution, no planted-area record and no measured soil moisture**. It
therefore issues no planting recommendation, no crop-stage assessment and no
yield forecast.

## 1. What is available

| Question | Answer | Source |
| --- | --- | --- |
| How much rain fell this season? | MAM and OND seasonal totals per point | `rainfall_seasonal_total`, `climate_aggregates` (seasonal) |
| How does this season compare with normal? | Annual/seasonal totals with long-record comparison on the dashboard | `rainfall_*` indicators |
| Was last month dry relative to normal? | Percent departure and category | `rainfall_anomaly` |
| How long were past dry spells? | Longest annual run of days < 1.0 mm | `rainfall_consecutive_dry_days` |
| Is the soil dry? | **Unknown** | No measured soil-moisture series |
| Is the crop stressed? | **Unknown** | No crop or vegetation data |
| Should planting be delayed? | **Not advised** | No crop calendar or onset/cessation definition validated |
| Will the harvest be low? | **Not forecast** | No validated yield model or crop-specific data |

## 2. Rainfall onset and cessation

The brief asks for onset and cessation analysis. NCI does not publish one, and
this is a deliberate refusal rather than an oversight.

Onset definitions (e.g. 20 mm in 3 consecutive days after a dry spell, followed
by no 10-day dry spell within 30 days) require **daily** rainfall, a defined
season window and a crop's planting window. NCI has the daily series in the
Stage 04 payload, but:

- the season windows used for stored aggregates are fixed calendar windows
  (MAM, OND), not crop-dependent windows;
- no verified crop calendar exists to define a planting window per ward;
- the stored daily series is a reanalysis cell sampled at six centroids, not a
  farmer's field, and onset dates at that resolution would vary by several days
  with the interpolation method chosen.

Publishing an onset date from this input would present a methodological choice as
an observation. The agricultural dashboard says so explicitly, and the insight
engine has no onset rule.

## 3. Seasonal monitoring

Stored seasonal totals cover 840 rows (six points, MAM and OND, multiple years).
Completeness follows the monthly rule: a season is complete only when every
month is complete, and an incomplete season is stored NULL rather than scaled.
The current record ends with the 2025 seasons; no 2026 season is assessed.

The dashboard shows season totals with the number of complete years behind each
comparison, so a resident can see whether "wetter than usual" rests on 30 years
or three.

## 4. Dry-spell information

- Annual longest dry run (CDD) per point, historical.
- Annual dry-day count (< 1.0 mm), historical.
- No "current dry spell length", because no daily aggregate is materialised for
  the current period.

A 1.0 mm day threshold is an ETCCDI convention. It is not a soil-water or
germination threshold, and NCI does not translate it into one.

## 5. Temperature stress

`temperature_warm_days`, `temperature_cold_nights` and `temperature_heat_events`
are annual counts at a reanalysis cell. They describe the climate of that cell.
They are **not** crop heat stress: crop stress depends on species, stage, humidity,
wind and water supply, none of which NCI holds. The agriculture page shows the
counts as context and labels them as such.

## 6. The agricultural deficit signal

The only agricultural-category insight Stage 11 can produce is
`agricultural_rainfall_deficit`:

```
fires when  monthly rainfall departure ≤ −25 %
       and  SPI-3 ≤ −1.0
       at the same point and month
```

Its own text states:

- both indicators derive from the same rainfall series, so this is not
  independent corroboration;
- no soil-moisture, vegetation or crop evidence is held;
- it is a rainfall-deficit signal for attention, not an agricultural drought
  classification;
- confidence is **low**, severity **moderate**.

On the current data the rule does not fire: December 2025 departures were +10.4 %
and +19.0 %, and SPI-3 was −0.20 / −0.25.

## 7. Seasonal outlook

No seasonal forecast is held. The live forecast covers 72 hours. A seasonal
outlook needs a multi-model ensemble at monthly lead times; NCI has none, so the
agricultural page states that no seasonal outlook is available rather than
reproducing a public seasonal forecast without its uncertainty.

## 8. What would have to be added

1. A verified crop calendar per agro-ecological zone (planting windows, length of
   growing period).
2. Measured or modelled root-zone soil moisture with a documented method.
3. A validated onset/cessation definition agreed with county extension staff.
4. Crop-specific water-demand parameters, if any stress metric is to be issued.
5. A yield model validated against county records, before any yield statement.

Until then, the agricultural workspace reports rainfall, dry spells and
temperature context, names the missing inputs, and issues no recommendation.

## 9. Limitations

1. Reanalysis cells at constituency centroids; five points share one cell.
2. No crop, soil, livestock or management data.
3. No onset/cessation, no seasonal outlook, no yield forecast.
4. Dry-spell statistics are historical annual extremes.
5. Record ends 2025; the workspace makes no current-season claim.
