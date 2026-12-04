# NCI Accessibility Report — Stage 17

**Scope:** the public application shell, new Stage 17 pages, shared location selector, charts and map.
**Method:** source inspection plus browser checks against the production build at `http://127.0.0.1:50999`. No automated audit engine or screen-reader session was run. This report distinguishes implemented behaviour from verified behaviour.

## 1. Implemented accessibility features

### Document and navigation

- `<html lang="en-KE">` and a skip link to `#main`.
- One labelled primary `<nav>` with `aria-current="page"` on the active route.
- Clear heading hierarchy (`h1` per page, `h2` per panel, `h3` only inside a panel).
- Current Africa/Nairobi time is a `<time>` element with a machine-readable `dateTime`.
- Mobile navigation is a labelled `role="dialog"` with `aria-modal`, `aria-expanded` and `aria-controls`; Escape closes it; body scrolling is locked while open; focus moves into the dialog and returns to the menu button on close; resizing to desktop closes it.

### Forms and controls

- Location search has a visible label and an accessible listbox.
- Location options are buttons with `role="option"` and `aria-selected`; parent context is part of the option text.
- Map boundary search has a visible label and submits with Enter or the Find button.
- Ward-fill opacity is an `input[type="range"]` with an explicit `aria-label`, keyboard operation and a visible numeric value.
- Layer visibility uses native checkboxes with a labelled group.
- Map status, search errors, selected boundaries and marker details use polite live regions or `role="alert"`.

### Charts and tables

- Charts expose `role="img"` and a descriptive `aria-label` naming the variable and location.
- Every chart is paired with a `<details>` data table (`ChartTable`) containing exact values and “missing” for null periods.
- Tables use `<th scope="col">` and `<th scope="row">`.
- Missing periods are counted and stated; nulls are not converted to zero.
- Anomaly charts include a zero line and text description.

### Map

- The canvas is labelled as an application with a description of the loaded geography.
- A text search field selects boundaries without pointer use.
- Legend, sources and limits are in a native `<details>` disclosure.
- Selected area and marker details are text, not canvas-only.
- No climate raster is used, so there is no inaccessible colour-only surface.

### Motion and focus

- Global `:focus-visible` outline: 2 px with 2 px offset.
- `prefers-reduced-motion` suppresses animation and smooth scrolling.
- Hover states are not the only affordance; labels and underlines are present.
- Dark mode preserves the same semantic tokens with adjusted values.

## 2. Checks actually performed

| Check | Result |
|---|---|
| Mobile drawer link count and roles at 390 px | 16 links inside `role="dialog"`; body overflow locked |
| Escape close | Handler present and exercised on the drawer |
| Resize from mobile to 1440 px | Drawer closed automatically; body scroll restored; desktop rail visible |
| Location picker | Listbox + options exposed; 45 options; ward and constituency selectable |
| Map search | Keyboard submission selected Mweiga and exposed its detail |
| Map opacity | Range control focused and changed from 6% to 80% with keyboard |
| Page-level horizontal overflow at 390/768/1440 | None measured |
| Focus indicator | Token present; visible focus on controls during keyboard checks |
| Console errors on tested pages | None |

## 3. Not verified

- **Screen reader:** no VoiceOver, NVDA or TalkBack session was run. Reading order, announcement of dynamic chart updates and dialog focus trapping therefore remain unverified.
- **Automated audit:** no axe, Lighthouse or Pa11y run.
- **Contrast measurement:** colour tokens were selected for legibility, but no ratio calculation or automated contrast audit was performed. The small mono metadata at `--ink-faint` is the most likely risk and should be measured before a public launch.
- **Focus trap:** the mobile drawer moves focus on open and restores it on close, but there is no full inert/focus-trap implementation; Tab can potentially reach content behind the overlay.
- **Map canvas:** pointer selection and pan/zoom are not keyboard equivalents; boundary search is the tested keyboard path.
- **Charts:** screen-reader traversal of the SVG and the disclosure table was not exercised.
- **Translation:** the Kiswahili catalog is not exposed, so `lang="sw"` switching and translated announcement behaviour were not tested.

## 4. Known issues to address before an external accessibility certification

1. Add a focus trap or `inert` to the background while the mobile drawer is open.
2. Measure contrast for `--ink-faint` on `--surface` and `--surface-raised` in both themes; raise the token if below 4.5:1 for body-size text.
3. Run axe on `/`, `/weather`, `/map`, `/rainfall`, `/history` and `/flood`, then fix all serious issues.
4. Run a screen-reader pass on the location picker, map search and chart tables.
5. Add a visible “Skip map” or equivalent if the canvas becomes a heavier interactive surface.
6. Review Kiswahili safety/provenance copy before exposing the locale switch.

## 5. Honest conclusion

The implementation includes the structural accessibility work required by Stage 17: labels, semantics, focus styling, live regions, keyboard alternatives, responsive navigation and reduced-motion support. The browser checks confirm the keyboard-opened drawer, location selector, map search and opacity control behave correctly. The application has **not** been certified by an automated audit or a screen-reader user, and this report does not claim WCAG conformance.
