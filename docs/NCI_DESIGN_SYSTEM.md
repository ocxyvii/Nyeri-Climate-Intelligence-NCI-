# NCI design system

The visual language is a scientific intelligence workspace: dense but calm,
neutral surfaces, one brand colour, and colour used to encode meaning rather
than decoration. Light is the default; dark is an explicit preference.

## Principles

1. **Data first.** No hero image, gradient or animation competes with a value.
2. **One accent.** Deep pine marks navigation and primary actions. Rainfall is
   blue, heat is amber, positive is green, danger is red — never interchangeable.
3. **Borders, not shadows.** Structure comes from 1 px rules and surface
   changes, matching the cartographic language of the map.
4. **Numbers are monospaced.** Units sit beside the value in a smaller sans face.
5. **Colour is never the only signal.** Status badges carry text; charts carry
   axes, units and a data table; missing data is a visible gap.

## Tokens

Defined once in `app/globals.css` as CSS custom properties, exposed to Tailwind
through `@theme`. Components use the Tailwind names, never raw hex values.

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--surface` / `paper` | `#f5f4ef` | `#0c1213` | Page background |
| `--surface-raised` | `#fdfcf9` | `#121b1c` | Panels, cards, tables |
| `--surface-inset` | `#eceae2` | `#080e0f` | Wells, inactive areas |
| `--ink` | `#111a1b` | `#e8ece6` | Primary text |
| `--ink-soft` | `#495759` | `#a9b6b2` | Body secondary |
| `--ink-faint` | `#6f7d7e` | `#7f8e8a` | Metadata, captions |
| `--rule` | `#dad8ce` | `#24312e` | Borders and dividers |
| `--rule-strong` | `#b7b9ae` | `#3a4b46` | Emphasis borders, inputs |
| `--brand` / `deep` | `#0d3a36` | `#10211f` | Sidebar, primary action |
| `--on-brand` | `#f3f4ee` | `#eef2ec` | Text on brand surfaces |
| `--rain` / `water` | `#1d5c86` | `#6fa9cf` | Rainfall, water, information |
| `--heat` | `#9a5417` | `#d99a5c` | Temperature |
| `--positive` | `#2b6a4d` | `#7db79a` | Available, healthy, good |
| `--warning` | `#8a5a12` | `#d3a35a` | Watch, experimental, caution |
| `--danger` | `#982c2c` | `#e08a86` | Rejected, unavailable, stop |
| `--wash` | `#e9ece3` | `#141e1d` | Subtle section fill |
| `--grid` | `#dedcd2` | `#22302d` | Chart grid lines |

Map ramps live separately in `lib/map-style.ts`: sequential rainfall,
temperature and elevation; diverging anomaly; categorical land cover; a declared
no-data colour.

## Typography

* Sans: Inter, with tabular figures where numbers align.
* Mono: IBM Plex Mono for labels, units, identifiers, timestamps and all
  eyebrow/status text.
* Scale: page title 26–30 px; panel title 15–16 px; body 12.5–14 px; metadata
  10–11.5 px. Headings are not oversized: the dashboard title is the only
  30 px element on a page.

## Spacing and layout

* Content max width 1180 px (report 900 px, data 1240 px map page).
* Panel padding 20 px; section gap 20 px; grid gap 16–32 px.
* The sidebar is 236 px at ≥1024 px; content is full width below that.
* Tables scroll horizontally inside their panel; the page itself does not.

## Components

`components/ui/kit.tsx`

* `Badge` — text status with tone: ok, warn, stop, info, muted.
* `PageHeader` — eyebrow, title, intro, badges, actions.
* `Panel` — titled bordered section with optional note and action.
* `Stat` — label, large mono value, unit, note, optional semantic tone.
* `Unavailable` — dashed panel that names the missing capability and its cause.
* `EmptyState` — explicit empty result with an optional next step.
* `KeyValue` — compact definition list.
* `SourceLine` — separated provenance and limitation line.

`components/charts/charts.tsx`

* `LineChart` — gaps for missing periods, zero line when relevant, min/max and
  missing-count footer.
* `BarChart` — zero baseline, diverging negatives in the heat colour.
* `ChartTable` — collapsed accessible table of the same points.

`AppShell` — navigation, data-through footer, theme toggle, mobile dialog.
`SitePicker` — labelled select that preserves other query parameters.

## Charts

* Units in the caption and in the footer range.
* Baseline stated whenever an anomaly is drawn.
* No smoothing, interpolation or truncated y-axis presented as a full range.
* Missing months are gaps and counted under the chart.
* Charts are `role="img"` with a sentence describing area, variable and period.
* The table alternative means the chart is never the only access to the values.

## Themes

* `app/layout.tsx` applies a stored `nci-theme` value before first paint.
* `ThemeToggle` writes the attribute and localStorage. If storage is blocked,
  the theme still applies for the view.
* MapLibre attribution and basemap remain legible in both themes; the raster
  basemap is not recoloured, so it is presented as orientation only.
* Status colours have separate dark values with tested contrast against
  `--surface`.

## Print

Reports remove navigation, header controls and action buttons (`.no-print`), set
white background and black text, and avoid breaking a panel across pages.
Charts remain SVG and print sharply.
