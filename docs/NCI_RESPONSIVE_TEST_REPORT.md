# NCI Responsive Test Report — Stage 17

**Build tested:** local production build (`next start`) at `http://127.0.0.1:50999`, with the FastAPI service at `http://127.0.0.1:8787`.
**Browser:** the Chromium browser attached to this task.
**Date:** 3–4 December 2026.

## 1. Viewports exercised

| Width × height | Class | Pages checked | Result |
|---|---|---|---|
| 320 × 720 | very small mobile | Overview, Weather | No page-level horizontal overflow |
| 390 × 844 | mobile | Overview, map preview, mobile navigation | No page-level horizontal overflow; drawer usable |
| 768 × 1024 | tablet | Overview shell | No overflow; desktop rail hidden, menu visible |
| 1440 × 900 | desktop | Overview, map | No overflow; 252 px rail and fluid content visible |

## 2. Measured results

### 320 px

- `document.documentElement.scrollWidth` = 305, viewport = 320; **no overflow**.
- Header width 305 px, height 68 px; clock and context remain present.
- Location picker width 273 px; no clipping.
- Weather hourly table scrolls inside its panel: client width 231 px, content width 860 px; page itself remains 305 px. This is intentional table scrolling, not page overflow.

### 390 px

- Scroll width 375 px, viewport 390; **no overflow**.
- Map preview canvas 341 px wide inside the panel; height 280 px.
- Location picker 343 px wide.
- Mobile drawer contained all **16** primary links; body scroll locked while open.
- Opening the drawer set `body { overflow: hidden }`; closing restored it.
- Resizing from mobile to 1440 px automatically closed the drawer and restored desktop layout.

### 768 px

- Scroll width 753 px, viewport 768; **no overflow**.
- Desktop sidebar hidden; menu button visible; main content 753 px.
- Two-column and table layouts reflow without clipping.

### 1440 px

- Scroll width 1425 px, viewport 1440; **no overflow**.
- Sidebar 252 px; main content 1173 px.
- Map page uses the wider 1240 px content maximum.

## 3. Responsive behaviours implemented

- Mobile-first single-column layouts expand to two, three, four or five columns.
- Wide tables are wrapped in `overflow-x-auto` and keep a readable minimum width; the page does not grow.
- The map has a responsive height class and resizes via `ResizeObserver`.
- Navigation becomes a drawer below 1024 px and a persistent rail at or above it.
- Page header actions and the location picker wrap below the title on small screens.
- Charts use a viewBox and scale to the container; their data tables disclose exact values.
- The Nairobi clock is client-rendered after mount, preventing a server/client time mismatch.
- Dark and light themes use the same layout tokens.

## 4. Defects found and fixed during the test

1. **Drawer remained open after resizing to desktop**, leaving body scrolling locked even though the overlay was visually hidden. Fixed with a `matchMedia("(min-width: 1024px)")` listener that closes the drawer.
2. **Mobile drawer did not lock background scrolling.** Fixed with a body-overflow lock and restoration on close.
3. **Drawer focus handling was absent.** Added focus into the dialog on open and restoration to the menu button on close.

The first two were re-tested after rebuilding: the drawer closed automatically at 1440 px and body overflow returned to `visible`.

## 5. Not tested

- iOS Safari and Android Chrome; only the attached Chromium browser was used.
- Landscape mobile orientations beyond the widths above.
- Browser zoom at 200%/400%.
- Native screen readers and OS-level text scaling.
- Print layout beyond the existing print stylesheet.
- Very long translated Kiswahili labels in the navigation, because the locale switch is not exposed.

## 6. Conclusion

The Stage 17 pages and shell were checked at 320, 390, 768 and 1440 px with no page-level horizontal overflow. The mobile navigation, map preview, location picker and weather tables remain usable, and the two responsive defects found were fixed and re-checked. Cross-browser and zoom testing remain open.
