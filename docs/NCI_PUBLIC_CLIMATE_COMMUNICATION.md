# NCI Public Climate Communication

**Stage 18 · resident information and plain-language standard**
**Status:** implemented public surfaces; Kiswahili architecture prepared, not exposed

## 1. Public journeys

A resident can:

1. choose a county, constituency, sub-county or ward in the shared location selector;
2. view the current short-range forecast and seven-day outlook;
3. read recent rainfall, seasonal rainfall and drought evidence;
4. understand the difference between an official warning and an NCI analytical alert;
5. read general preparation guidance;
6. find a crop reference without receiving a crop-specific instruction; and
7. open a printable climate report.

Key routes:

| Need | Route |
|---|---|
| Overview and current signals | `/` |
| Weather now and hourly | `/weather` |
| Short-range forecast | `/forecast` |
| Rainfall record | `/rainfall` |
| Temperature record | `/temperature` |
| Long-term history | `/history` |
| Drought | `/drought` |
| Farmer service | `/agriculture` |
| Crop reference | `/crops` |
| Heavy-rain monitoring | `/flood` |
| Warnings and preparation | `/warnings` |
| Reports | `/reports` |
| Area search | `/search` |
| Data and methods | `/data` |

## 2. Plain-language rules

- Say “rain is forecast”, not “rain will fall”.
- Say “the latest stored month”, not “this week's rainfall”, when no daily observations exist.
- Say “modelled surface soil moisture”, not “soil moisture measured”.
- Say “a short dry run in the forecast”, not “drought”.
- Say “check your field by hand”, not a prescribed irrigation amount.
- Say “official warning” only for an authorised institution.
- Say “NCI analytical alert” for NCI's reviewed analysis.
- Say “experimental” whenever SPI or a model signal is shown.
- Explain ET₀ as “reference evapotranspiration, not crop water use”.
- Never use an empty warning list to imply that conditions are safe.

## 3. Authority separation

| Information | Who issues it | How NCI displays it |
|---|---|---|
| Official weather warning | KMD and mandated authorities | “Not integrated”; never reproduced or paraphrased |
| Official agricultural advisory | County extension / Ministry | “Not integrated”; contact the extension officer |
| NCI analytical alert | NCI review process | Separate list, capped below emergency, evidence attached |
| Experimental model signal | NCI research | Kept out of the warning list; labelled experimental |
| Forecast | Open-Meteo model | “Model forecast · not official” |

## 4. Preparation guidance

`/warnings` now includes general “before / during / after” precautions:

- check the forecast and its valid period;
- clear drains and secure loose items only where safe;
- move livestock and inputs away from low ground;
- charge a phone and prepare water and medicines;
- move to higher ground if water rises;
- do not walk or drive through moving water;
- avoid rivers, culverts and valley floors;
- follow county, police, Red Cross or other responding authorities;
- treat flood water as contaminated and report damage.

These are **general precautions**, not a warning and not a local evacuation route. The page says NCI does not know the user's safe route or nearest facility.

## 5. Uncertainty communication

- Forecast freshness is shown as a badge and in text; stale runs are not presented as current.
- A model grid cell is distinguished from a farm, ward and station.
- Six monitoring points resolving to two reanalysis grid cells are disclosed.
- Missing data are shown as “not available”, not zero.
- A forecast rain total is not converted into a flood or crop-loss statement.
- Report metadata includes data-through date, completeness and limitations.

## 6. Accessibility and layout

- Light theme is the default; dark theme is preserved as a user choice.
- Location selection has a native select for county, constituency, sub-county and ward, with a search box and explicit parent context.
- Status is carried by text as well as colour.
- Guidance evidence uses native `<details>` elements, not hover-only tooltips.
- Charts have accessible labels and table disclosures.
- Tables scroll inside their panels on narrow screens; the page itself does not require horizontal scrolling.
- Mobile navigation moves focus into the drawer, traps body scroll, closes on Escape and restores focus.

## 7. Kiswahili architecture

- `lib/i18n.ts` holds English and Kiswahili dictionaries for shell and navigation strings.
- The current public interface is English.
- A visible language switch is deliberately not exposed until the safety, warning-authority and agricultural wording has been reviewed in Kiswahili.
- New public strings should be added to the dictionary rather than hard-coded where practical.
- Scientific terms and warning labels require a reviewed translation; machine translation is not acceptable for an official-sounding instruction.

## 8. Content governance

Before publishing a new public statement:

1. name the data source and period;
2. state whether it is an observation, reanalysis, forecast or analysis;
3. attach the geographic limit;
4. attach the validity period;
5. state what is not assessed; and
6. route official-warning language to the mandated authority.

## 9. What not to say

- “NCI warns …” unless a reviewed NCI alert exists and the authority is stated.
- “Flood will occur …” from rainfall alone.
- “Plant now …” from a generic forecast.
- “Soil moisture is …” from a model layer without saying it is modelled.
- “No alert means safe.”
- “Official KMD forecast” when displaying Open-Meteo output.
