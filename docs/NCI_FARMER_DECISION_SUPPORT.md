# NCI Farmer Decision Support

**Stage 18 · `/agriculture` and agricultural bulletin**
**Status:** implemented deterministic guidance; not an official advisory

## 1. What the farmer sees

For the selected constituency monitoring point, `/agriculture` shows:

1. latest stored monthly rainfall and departure;
2. rain forecast for the next seven days;
3. SPI-3 as an experimental precipitation index;
4. modelled 0–10 cm surface soil moisture at the start and end of the forecast;
5. six guidance cards: recent rainfall, expected rainfall, dry spell, field work, soil moisture, unusual dry/wet conditions; and
6. a seven-day table, seasonal record and drought evidence.

Every card has an expandable “Evidence, validity and limits” block.

## 2. Guidance rules

The rules are deterministic and implemented in `lib/agriculture-guidance.ts`.

| Card | Rule | Status behaviour |
|---|---|---|
| Recent rainfall | Use the latest complete stored month; never call it “last week” | Unavailable when no monthly value exists |
| Expected rainfall | Sum the next 24 hours, 72 hours and seven daily forecast values; count wet days ≥ 1 mm | Act when seven-day total ≥ 20 mm; watch when ≤ 2 mm |
| Dry spell | Longest consecutive forecast run with daily rain < 1 mm | Watch when the run is ≥ 5 days |
| Field work | 24-hour and 72-hour forecast rain; peak hourly value | Act when 24-hour ≥ 5 mm or 72-hour ≥ 10 mm; watch at lower rain |
| Soil moisture | Modelled 0–10 cm value at the start and end of the run; flag drying when the fall is > 0.015 m³/m³ and seven-day rain < 10 mm | Watch on a falling surface value; unavailable without the variable |
| Unusual dry/wet | Stored monthly percentage departure and SPI-3 | Watch for a dry or wet signal; normal when both are near normal |

These thresholds are **communication rules**, not agronomic thresholds. They are not calibrated to a crop, soil or yield.

## 3. Required evidence and validity

Each card carries:

- **Evidence:** the actual values and periods on which the answer is based.
- **Validity:** the forecast run issue time and valid-to time, or the stored monthly/seasonal period.
- **Limitations:** grid-cell resolution, staleness, missing observations, precipitation-only SPI, and the absence of crop or soil data.
- **Source:** the provider or NCI indicator store.

The UI does not show a recommendation without these fields.

## 4. Deliberate omissions

### No crop-specific advice

NCI does not know:

- which crop is planted in the selected ward;
- which variety;
- the crop stage;
- the farm's soil or root-zone moisture;
- current pest or disease pressure.

A generic forecast cannot support “spray now”, “plant now”, “apply fertiliser” or “expect a loss” statements. Crop requirements are shown separately at `/crops` as reference material.

### No seasonal outlook

The seasonal chart is a historical record. No seasonal forecast model or official outlook is integrated.

### No official advisory

No KMD warning feed or county extension advisory feed is integrated. The page tells the user to consult an extension officer and KMD; it does not reproduce an official instruction.

## 5. Validity periods

- Forecast guidance is valid only for the stored run's issue-to-valid window and is labelled stale when the run is old.
- Monthly guidance is valid for the stored month, not the current day.
- Seasonal evidence is valid for the stored season.
- A guidance card with no current input is marked unavailable rather than carrying forward an older value silently.

## 6. Wording standard

Use:

- “rain is forecast”, not “rain will fall”;
- “the latest stored month”, not “this week's rainfall”;
- “modelled surface soil moisture”, not “soil moisture measured”;
- “a short dry run in the forecast”, not “drought”;
- “check your field by hand”, not “irrigate 20 mm”;
- “consult an extension officer”, not “NCI recommends planting”.

Avoid unexplained terms. When SPI is shown, say “precipitation-only” and “experimental”. When ET₀ is shown, say “reference evapotranspiration, not crop water use”.

## 7. Accessibility and language

- Guidance cards use headings, visible status text and native `<details>` elements, so the evidence is available without a chart tooltip.
- Colour is not the only carrier of status; each card has a text label.
- The service is designed for English now; strings live in `lib/i18n.ts` for a future Kiswahili interface.
- Scientific terms are paired with a plain-language explanation in the answer.

## 8. Failure states

| Failure | Displayed behaviour |
|---|---|
| No live forecast | Guidance cards that need a forecast are omitted; monthly context remains if stored; an explicit unavailable state is shown |
| No monthly value | Recent-rainfall card says unavailable; no substitute is computed |
| No soil-moisture variable | Soil card says unavailable; no rainfall-derived moisture is invented |
| No seasonal series | Seasonal chart says unavailable |
| No drought rule result | Drought panel says no rule fired and states what is not assessed |
| Forecast stale | Status badge and limitation text say stale; values remain visible as context |

## 9. Evaluation

A pilot should test whether users can:

- distinguish the latest stored month from the current week;
- distinguish a forecast from an observation;
- explain why NCI will not name a crop treatment;
- find the evidence and validity for a card; and
- identify the correct human authority for an official advisory.

No farmer evaluation has been conducted yet.
