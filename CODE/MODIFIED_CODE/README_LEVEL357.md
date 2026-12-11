# Level 3.57 — Lighthouse accessibility fixes on the rewritten UI

## Baseline audit (pre-fix, rewritten UI, dark mode)
In-app Lighthouse (accessibility / best-practices / SEO categories; no performance
emulation):
- Home: **92 / 100 / 100** — failures: `color-contrast` (primary button),
  `label-content-name-mismatch` (theme toggle), `link-in-text-block` (prose links).
- Live dashboard: **90 / 100 / 100** — same three plus `target-size` (Leaflet markers).

## Fixes
- **Button contrast**: dedicated `--btn-bg`/`--btn-hover` variables (white text):
  light `#155e75`/`#0c4a6e` (7.27:1 / 9.46:1), dark `#0369a1`/`#075985` (5.93:1 / 7.56:1).
  This also fixes two latent bugs: dark `--accent` #0284c7 with white text was 4.10:1
  (fail), and the dark hover `--accent-dark` #38bdf8 with white text was 2.14:1.
  The skip-link now uses `--btn-bg` for the same reason. Ratios computed from WCAG
  relative-luminance formula.
- **Focus outline**: solid `3px var(--accent)` (was translucent rgba).
- **In-prose links**: `p a:not(.btn)` underlined with offset (WCAG 1.4.1 — links must
  not rely on colour alone); Leaflet attribution link underlined too.
- **Theme toggle accessible name**: static `aria-label="Toggle dark mode"` removed;
  JS `sync()` now sets `aria-label` to "<visible label> — toggle dark mode" so the
  accessible name always contains the visible text.
- **Leaflet marker hit areas**: transparent 10px padding (box 45×61px) with anchor
  margins compensated (-22/-51px vs Leaflet's -12/-41px) so pin tips do not move.
  `!important` is required on padding/underline because leaflet.css is cross-origin
  and loaded after app.css (diagnosed via computed styles: rule present but overridden).

## Verification
- **Lighthouse re-audit** (local server, Chromium): Home dark **100/100/100**,
  Home light **100/100/100** (button computed `rgb(21,94,117)`), and
  **100/100/100 on /lookup, /forecast, /prediction, /model, /load, /view, /preprocess**.
  /live: **97/100/100** — residual `target-size` is *spacing*: one dense-cluster marker
  pair (Delhi/Noida/Ghaziabad at India zoom) has overlapping hit boxes; markers are
  now 45×61px and map zoom + the city table below remain the accessible path.
  Zero console errors.
- **Tests**: new `test_a11y_fixes_present` static checks; level assert → 3.57.
  **96 tests pass**, ruff clean.
- Docs regenerated (dynamic test count 96; level strings → 3.57).

## Files
- `static/css/app.css` (--btn vars, prose-link underline, focus outline, Leaflet rules)
- `templates/base.html` (toggle accessible name)
- `app.py` (level bump + docstring), `tests/test_api.py` (a11y test, level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL357.md`, `README.md` row
