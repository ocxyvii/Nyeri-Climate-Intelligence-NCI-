# Accessibility and responsiveness

## Structure

* Landmarks: `header`, `nav aria-label="Primary"`, `main#main`, `footer`.
* A skip link precedes the shell and becomes visible on focus.
* One `h1` per page; panels use `h2`; sub-blocks use `h3`.
* Data tables use `thead`, `th scope="col"` and row headers
  (`th scope="row"`).
* The map container has `role="application"` and a sentence-long `aria-label`;
  MapLibre supplies its own zoom controls, scale and attribution.
* The active navigation item carries `aria-current="page"`.

## Keyboard

* All controls are native `button`, `select`, `a` or `input`; no click-only
  `div`.
* The mobile navigation is a modal dialog with a close button, an overlay
  button and Escape-to-close.
* Focus is visible with a 2 px outline offset from the element.
* Chart data is available in a native `<details>`/`<summary>` table, so no
  pointer interaction is required to read values.
* Map keyboard interaction is provided by MapLibre's own control set; ward
  selection is pointer-based. The same attribute values are listed in the
  geographic data register and the GeoJSON export, so the map is not the only
  route to the information.

## Colour and contrast

* Text pairs are chosen for contrast: `ink` on `surface` and `surface-raised`,
  `on-brand` on `brand`, status text on a 10% tint of its own hue with a 35%
  border.
* Status is always accompanied by a word: "Available", "Not served",
  "Experimental", "Not integrated".
* Charts use one hue per variable with grid lines at `--grid`; the zero line is
  dashed and labelled by the footer range.
* Missing values are gaps and are labelled, never encoded only by a pale colour.
* No automated axe or Lighthouse audit was run. Contrast was checked by token
  choice and visual inspection in both themes; a formal audit remains open.

## Responsiveness

| Width | Behaviour |
| --- | --- |
| ≥1280 px | Sidebar + two/three-column workspaces; map 600 px tall |
| 1024–1279 px | Sidebar visible; panels stack to two columns |
| 768–1023 px | Sidebar becomes an off-canvas dialog; content single/two column |
| <768 px | Single column; tables scroll inside panels; map 420 px; header shows menu and theme only |

Verified in the local browser at 1440 × 900 and 390 × 844:

* no horizontal page overflow at 390 px on the map or rainfall workspace;
* the sidebar is hidden and the menu control visible below 1024 px;
* the map canvas resizes to its container (420 px on mobile, 600 px on desktop);
* charts remain within the panel at both widths;
* dark mode applied to the page and persisted in `localStorage`.

Not verified in a real screen reader, on a physical tablet, or with a formal
contrast analyser; those remain explicit gaps.

## Motion and preferences

* `prefers-reduced-motion` reduces all animation and transition durations to
  near zero and disables smooth scrolling.
* No entrance animation, parallax or autoplay exists.
* The theme is applied before paint, so no light flash precedes dark mode.

## Content accessibility

* Units are written beside values rather than implied.
* Dates use an explicit month name and time zone.
* Jargon is expanded on first use in each workspace ("SPI", "reanalysis",
  "grid cell").
* Limitations are in the same panel as the value, not behind a disclosure.
* A reader who cannot use the map can read the boundary register, the layer
  register and download the same geometry as GeoJSON.
