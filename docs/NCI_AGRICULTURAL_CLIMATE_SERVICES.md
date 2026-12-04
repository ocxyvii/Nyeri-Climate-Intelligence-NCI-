# NCI Agricultural Climate Services

**Stage 18 · Localised climate services, agricultural intelligence and community decision support**
**Status:** implemented workspace; evidence-limited service
**Last updated:** 3 December 2026

## 1. Purpose

NCI's agricultural service answers practical field questions without turning a coarse rainfall series into a crop forecast. It is designed for farmers, extension officers, cooperatives and county agriculture staff who need to know:

- what the latest stored month and season show;
- what rain is forecast in the next 24 hours and seven days;
- whether a short rain-free run is developing;
- whether forecast rain may interrupt field work;
- whether the modelled surface soil moisture is falling;
- whether the stored precipitation indicators show an unusually dry or wet period; and
- what NCI cannot assess.

It does **not** replace a county agricultural extension officer, the Kenya Meteorological Department (KMD), a crop guide, a soil test or a farm record.

## 2. Implemented surfaces

| Surface | Route | What it is for |
|---|---|---|
| Farmer climate service | `/agriculture` | Plain-language field guidance for the selected monitoring point |
| Crop climate reference | `/crops` | Sourced crop requirements and distribution limits |
| Agricultural climate bulletin | `/reports/agricultural-bulletin` | Printable summary of the same evidence |
| Weekly climate summary | `/reports/weekly-climate` | Seven-day forecast with the observation gap stated |
| Drought monitoring report | `/reports/drought` | SPI evidence and limits |
| County decision support | `/institutional` | Cross-site comparison and briefing inputs |
| Heavy-rainfall monitoring | `/flood` | Rainfall accumulation and intensity, not a flood forecast |

## 3. User questions and evidence

| Question | Evidence used | Not used |
|---|---|---|
| How much rain has been recorded recently? | Latest complete monthly rainfall and anomaly at the point | A fabricated “last seven days” value; no daily observation series is stored |
| What rain is expected? | Open-Meteo hourly and daily forecast at the constituency centroid | A seasonal forecast; none is integrated |
| Is a dry spell developing? | Consecutive forecast days below 1 mm | An agricultural drought declaration or soil-water measurement |
| Will rain affect field work? | 24-hour and 72-hour forecast totals, peak hourly rain | A site-specific field-trafficability model |
| Should I check soil moisture? | Modelled 0–10 cm surface soil moisture in the forecast, direction of change, seven-day rain | A measured root-zone value or an irrigation prescription |
| Are conditions unusually dry or wet? | Latest monthly rainfall departure, SPI-3 | A crop-loss, food-security or hydrological statement |
| Is there an official advisory? | No KMD or extension feed is integrated | Any reproduction or paraphrase of an official warning |
| Is my crop stressed? | Crop requirements are published separately | A crop-specific stress assessment without crop stage, variety and local observations |

## 4. Data inventory

### Available

- Monthly and seasonal rainfall totals for six constituency monitoring points, 1991–2025 record.
- Rainfall anomaly against the point's 1991–2020 baseline.
- SPI-3, SPI-6 and SPI-12, labelled experimental and precipitation-only.
- Maximum consecutive dry days, wet days and rainfall extremes as stored indicators.
- Short-range Open-Meteo forecast at each constituency centroid: hourly rainfall, temperature, humidity, wind, ET₀ and modelled 0–10 cm soil moisture.
- Verified county, constituency and ward boundaries for location selection and map display.
- Sourced crop requirement profiles for coffee, tea, maize, beans, Irish potato, horticultural vegetables and Napier grass fodder.

### Not available

- Near-real-time daily rainfall observations or a KMD station feed.
- A measured soil-moisture profile or irrigation record.
- NDVI/EVI vegetation condition.
- Ward crop area, variety, planting date or crop stage.
- A validated local pest and disease observation feed.
- A seasonal forecast.
- An official agricultural advisory feed.
- A calibrated crop yield or stress model for Nyeri.

## 5. Design rules

1. **No daily-observation claim.** The service says “latest complete month” and “forecast”, never “last week's observed rainfall”.
2. **No crop-specific advice from generic weather.** Crop profiles are reference material. NCI does not know what is planted in the selected ward.
3. **Model values stay labelled.** Soil moisture is described as a modelled 0–10 cm surface layer, not a measurement.
4. **Every guidance item carries evidence, validity and limits.** These are visible in an expandable block and in the bulletin.
5. **Unavailable is a result.** Missing soil, vegetation, crop and advisory data are displayed as unavailable rather than filled.
6. **The reanalysis grid is not a ward.** A point value describes a MERRA-2 grid cell, not every farm in the constituency.
7. **Stale forecasts are marked.** The current run can be labelled stale; the page does not present it as a current nowcast.

## 6. Architecture

```
NASA POWER monthly/seasonal products ─┐
NCI anomaly and SPI indicators ───────┼─> server data loaders
Open-Meteo forecast run ───────────────┘        │
                                                ├─> lib/agriculture-guidance.ts
                                                │      deterministic field guidance
                                                │      evidence + validity + limits
                                                └─> /agriculture, /crops, reports
```

The guidance module is deterministic TypeScript. It does not call an external model at request time, does not invent thresholds, and does not write a recommendation when the required input is absent.

## 7. Source register

- NASA POWER / MERRA-2 reanalysis via the NCI analytics service.
- Open-Meteo forecast, model output (ECMWF IFS / ICON selection by the provider).
- NCI risk and analytics indicator registry.
- Nyeri County Annual Progress Report FY 2023/24: <https://www.nyeri.go.ke/wp-content/uploads/2024/11/CAPR-FY-2023-24.pdf>
- Nyeri County Participatory Climate Risk Assessment: <https://kcckp.go.ke/api/media/file/NYERI%20PCRA.pdf>
- Crop-specific sources are listed in `NCI_CROP_CLIMATE_REQUIREMENTS.md` and in each `/crops` profile.

## 8. Operational status and limitations

- The service is **evidence-limited**, not an operational agricultural advisory.
- The latest stored climate record ends in 2025; the live forecast is a separate short-range product.
- No forecast verification against Nyeri stations is available.
- The six points resolve to two reanalysis grid cells.
- The service has not been validated with farmers or extension officers in a controlled study.
- No alert or advisory is issued from this workspace.

## 9. Evaluation questions for a pilot

1. Can a farmer correctly restate what the latest month refers to, and what it does not?
2. Does the interface prevent “last week” misreading when no daily observations exist?
3. Can an extension officer trace a guidance statement to its evidence and validity period?
4. Does the crop reference reduce, rather than encourage, unguarded crop-specific advice?
5. Are the unavailable states understood as data gaps rather than “normal” conditions?

These are proposed evaluation questions, not results.
