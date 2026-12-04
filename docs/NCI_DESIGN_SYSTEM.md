# NCI Design System

**Implementation:** `app/globals.css`, `components/ui/kit.tsx`, `components/charts/charts.tsx`.

The design system is deliberately small. It uses one token set, one shared page header, one panel, one data-label language and a compact SVG chart family. There is no component library dependency and no second visual system.

## 1. Principles

1. **Evidence before decoration.** A chart exists only when it carries a stored series. No ornamental chart is added to fill a layout.
2. **Provenance is part of the component.** Units, period, source, retrieval time and limitations sit beside the value, not behind a separate “about” page.
3. **A gap is a gap.** Missing values break a line or show “missing”; they are never interpolated or replaced with zero.
4. **The map states its limits.** A boundary map is not a climate surface. Point forecasts are labelled as points.
5. **Authority is explicit.** Official warnings, reviewed NCI alerts and experimental signals use different labels and are never merged.
6. **One grid cell is not a ward.** Location context follows the value wherever the value is shown.

## 2. Colour tokens

Light is the default. Dark is an explicit stored preference and is applied before first paint.

| Token | Light | Purpose |
|---|---|---|
| `--surface` | `#f5f4ef` | Page background |
| `--surface-raised` | `#fdfcf9` | Cards and panels |
| `--surface-inset` | `#eceae2` | Inset and wash |
| `--ink` | `#111a1b` | Primary text |
| `--ink-soft` | `#495759` | Secondary text |
| `--ink-faint` | `#6f7d7e` | Metadata and labels |
| `--rule` | `#dad8ce` | Default border |
| `--brand` | `#0d3a36` | NCI identity and primary action |
| `--water` | `#1d5c86` | Rainfall and water |
| `--heat` | `#9a5417` | Temperature and heat |
| `--positive` | `#2b6a4d` | Available/healthy |
| `--warning` | `#8a5a12` | Delayed, experimental or caution |
| `--danger` | `#982c2c` | Failed or stopped |
| `--signal` | `#9a5a12` | Freshness/attention marker |

Dark values are defined in `[data-theme="dark"]`. Colours are used through Tailwind token aliases (`bg-paper`, `text-ink`, `border-rule`, `text-water`, etc.), so a colour is defined once.

## 3. Typography

- **Interface:** Inter (`--font-inter`), with system sans fallback.
- **Data and labels:** IBM Plex Mono (`--font-plex-mono`).
- Page titles: 26–30 px, medium weight, tight tracking.
- Section headings: 15–18 px.
- Body: 12.5–14 px with relaxed leading.
- Data labels: 9.5–11 px uppercase mono with letter spacing.
- Numeric values use tabular mono so digits align in tables and stat rows.
- Text wrapping uses `text-wrap: balance` for headings and `text-wrap: pretty` for paragraphs.

## 4. Layout and spacing

- Desktop shell: 252 px navigation rail and a fluid content column.
- Content maximum: 1180 px (1240 px on the map), centred.
- Panels use 1 px rule borders and 20 px padding.
- Page sections use 20–32 px vertical rhythm.
- Grids collapse from one column on mobile to two/four at `sm`/`lg`.
- Wide data tables scroll horizontally inside their panel; the page itself does not overflow.
- The map has a fixed responsive height and a toolbar below the canvas.

## 5. Components

### PageHeader
Eyebrow, title, intro, badges and optional actions. The intro carries the data caveat before the first number.

### Panel
One bordered surface with an optional title, note and action. Panels are never nested decoratively.

### Stat
Label, large mono value, unit and a short note. Used in a wrapped grid. Missing values render `—` with an explanation, not `0`.

### Badge
Five tones: `ok`, `warn`, `stop`, `muted`, `info`. Badges describe data and authority states, not decoration.

### Unavailable / EmptyState
Named states distinguish no stored source, provider not connected, delayed data, validation failure, location not covered and service failure. An error is never hidden behind an empty chart.

### SourceLine
The footer of a data panel: source, unit, baseline, period, retrieval time, spatial resolution and limitation. It is a required part of a data presentation.

### KeyValue
Compact definition rows for provenance and model metadata.

### LocationPicker
A shared hierarchical picker with search, parent context, persistent default and explicit “values at parent constituency” wording.

### Charts
`LineChart`, `BarChart` and `ChartTable`:
- meaningful title in the containing panel;
- description/note;
- unit on the axis summary;
- source and retrieval time in `SourceLine`;
- missing periods counted and shown;
- zero line for anomalies;
- accessible `role="img"` label;
- native SVG `<title>` tooltips on every line-chart point, including missing points;
- data table disclosure for exact values;
- no animation dependency.

## 6. Interaction states

- Focus: 2 px outline with 2 px offset using `--focus`.
- Hover: wash background or underline, never colour alone.
- Disabled: native disabled attribute and reduced emphasis.
- Loading: a textual status (`Loading map…`, `Loading validated boundaries…`), not a blank panel.
- Error: an inline `role="alert"` with a retry action where retry can help.
- Live region: selected area, marker details and map status use `aria-live="polite"`.
- Motion: all animation is suppressed under `prefers-reduced-motion: reduce`.

## 7. Dark mode

Dark mode is a preference, not the default. The theme is applied before first paint from `localStorage["nci-theme"]`; the toggle exposes `aria-pressed` and an explicit label. Map attribution, controls and boundary colours remain legible because they use tokens or explicit high-contrast values.

## 8. Translation

`lib/i18n.ts` defines `en` and `sw` dictionaries, a typed `MessageKey`, a `t(locale, key)` function and a locale-aware date helper. Navigation labels are already routed through the English dictionary. The visible locale switch is deferred until the full safety and provenance copy is translated and reviewed; showing a partial switch would be worse than English-only.

## 9. What the system deliberately avoids

- No decorative gradients, glass cards or chartjunk.
- No colour-only meaning; every state also has text.
- No raw raster loaded into the browser.
- No fabricated values for missing fields.
- No second icon library or CSS framework.
