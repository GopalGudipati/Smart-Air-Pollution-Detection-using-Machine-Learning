# Level 3.69 — Mobile header structure + form basis guard (trace-audited)

## Audit findings
- **Performance trace (home reload)**: 0 long tasks, max task 14.5ms,
  RunTask total ~59ms — client rendering needs no work.
- **Mobile layout** could not be iframe-tested (our own CSP
  `frame-ancestors 'none'` blocks framing — verified in console), and the
  browser has no viewport emulation; the defects below were found by CSS
  inspection against the ≤980px/≤720px breakpoints:
  - The theme toggle lived *inside* `<nav>`, so at ≤980px the header wrapped
    into tall stacked rows with the toggle trapped among the links.
  - `.field { flex: 1 1 220px }` (3.68) becomes a *height* flex-basis inside
    the ≤720px column-direction `.form-row` — fields could size unevenly.

## Changes
- **Toggle moved out of `<nav>`** in `base.html` (now a direct `.nav-inner`
  flex child after the nav). Desktop is unchanged (one row, toggle at the
  far right — verified computed positions + toggle persistence still work).
  At ≤980px the header becomes: row 1 = brand + toggle (`margin-left: auto`),
  row 2 = full-width links row, horizontally scrollable without wrapping.
- **≤720px guard**: `.field { flex-basis: auto; }` inside the column-form
  media block, so fields size to content.
- `LEVEL_VERSION` → **3.69**.

## Verification
- **Tests**: new `test_mobile_header_structure` (toggle after `</nav>` in
  markup, `order: 3; width: 100%` links row, flex-basis guard); level assert
  → 3.69. **102 tests pass**, ruff clean.
- **Browser QA (desktop, local)**: toggle parent is `nav-inner`, not inside
  `nav`; brand/toggle same row; clicking flips light→dark and persists
  (`localStorage=dark`); screenshot shows the clean one-row header; zero
  console errors. Mobile rendering itself is CSS-inspected only (harness
  blocked by our CSP, no viewport tool) — stated honestly, not claimed.
- **Trace**: home reload archived above (0 long tasks); no client perf fix
  was needed or faked.
- Docs regenerated to 3.69 (102-test dynamic count).

## Files
- `templates/base.html` (toggle placement), `static/css/app.css` (980/720 rules)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL369.md`, `README.md` row
