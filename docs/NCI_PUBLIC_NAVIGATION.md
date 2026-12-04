# NCI Public Navigation

**Implementation:** `lib/navigation.ts`, rendered by `components/app-shell.tsx`.

## 1. Primary structure

The public navigation contains exactly the sixteen requested destinations, grouped so the desktop rail and mobile drawer remain readable.

| Group | Item | Route | Public purpose |
|---|---|---|---|
| Now | Overview | `/` | What the record shows now, freshness and alerts |
| Now | Weather | `/weather` | Current model conditions, hourly and daily detail |
| Now | Forecasts | `/forecast` | Short-range outlook and model disagreement |
| Now | Interactive Map | `/map` | Boundaries, search, layers and monitoring points |
| Climate record | Rainfall | `/rainfall` | Recent, monthly, seasonal, annual and YTD rainfall |
| Climate record | Temperature | `/temperature` | Daily observations, monthly series, anomalies and outlook |
| Climate record | Climate History | `/history` | Long-term monthly, seasonal and trend evidence |
| Climate record | Drought | `/drought` | SPI monitoring, persistence and limits |
| Sectors and hazards | Agriculture | `/agriculture` | Seasonal rainfall, dry spells, crop-data gaps |
| Sectors and hazards | Environment | `/environment` | Vegetation, soil and terrain availability |
| Sectors and hazards | Flood and Heavy Rainfall Monitoring | `/flood` | Heavy-rain monitoring without a flood model |
| Sectors and hazards | Climate Risk | `/risk` | Hazard, exposure and vulnerability evidence |
| Act | Early Warnings | `/warnings` | Official-feed status, reviewed alerts, experimental separation |
| Act | Reports | `/reports` | Printable briefs and real exports |
| Reference | Data and Methodology | `/data` | Sources, coverage, quality and method |
| Reference | About NCI | `/about` | Purpose, authority and limitations |

Light mode is the default. The existing dark-mode preference is preserved.

## 2. Why this grouping

The grouping follows the user’s task rather than the data model:

- **Now** answers “what is happening and what is the forecast?”;
- **Climate record** answers “what has the record shown?”;
- **Sectors and hazards** answers “how does this affect a sector or hazard?”;
- **Act** contains warning and reporting actions;
- **Reference** contains provenance and institutional context.

This keeps the primary rail at sixteen items without a flat, overcrowded list.

## 3. Secondary workspaces

These remain functional and reachable from the footer and contextual links, but are not part of the public sixteen:

- `/insights` — rule-based findings;
- `/alerts` — complete alert states;
- `/notifications` — delivery and subscriptions;
- `/predictions` — experimental models;
- `/institutional` — cross-site comparison;
- `/analytics` — full indicator explorer;
- `/search` — verified place search;
- `/methodology` — detailed method;
- `/admin` — restricted operator workspace.

## 4. Active state and semantics

- The current route receives `aria-current="page"`.
- Parent routes are active for their child routes (for example `/reports/rainfall` keeps Reports active).
- The navigation is a `<nav aria-label="Primary">` inside a labelled `<ul>` structure.
- A skip link targets `#main`.
- The mobile drawer is a labelled modal dialog (`role="dialog"`, `aria-modal="true"`), opens from a button with `aria-expanded` and `aria-controls`, closes on Escape, locks body scrolling, moves focus into the drawer and restores it to the menu button.
- Resizing to the desktop breakpoint closes the drawer automatically.
- The header shows the current Africa/Nairobi date and time, the Nyeri context and the validated-data indicator.

## 5. Test evidence

- Mobile drawer contained **16** primary links at 390 px.
- Desktop rail showed all sixteen grouped items at 1440 px.
- `/weather`, `/history`, `/flood`, `/map`, `/rainfall`, `/temperature`, `/forecast`, `/warnings`, `/reports`, `/data` and `/about` returned HTTP 200.
- Active route, focus, Escape close, scroll lock and breakpoint close were exercised in the browser.
- No horizontal overflow was found at 390, 768 or 1440 px.

## 6. Translation readiness

Navigation labels are read through `t("en", …)` from `lib/i18n.ts`. Kiswahili labels are defined for all sixteen items and the shared shell. The visible language switch is intentionally withheld until the long-form provenance and safety copy has a reviewed translation.
