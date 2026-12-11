# Level 3.79 — Three-way theme (Light / Dark / Auto) following OS

The binary light/dark toggle (3.55) froze the OS preference at first visit;
3.79 upgrades it to the standard three-way model:

## Behaviour
- **Preference** (`localStorage['theme']`): `light` | `dark` | `system`
  (absent/invalid ⇒ system, so existing stored light/dark users migrate
  unchanged). The pre-paint head script resolves it to `data-theme`
  (light/dark) and records `data-theme-mode` (the preference).
- **Toggle cycles** Light → Dark → Auto → Light…; from Auto the first click
  goes to the explicit opposite of what is currently shown. The label is
  CSS-driven by `data-theme-mode` spans — correct from first paint, no
  flash of the wrong label — and `aria-label` is set dynamically to
  "<visible label> — toggle dark mode" (contains the visible text, per the
  3.57 Lighthouse rule). `aria-pressed` is gone (meaningless for 3-state).
- **Live OS following**: a `matchMedia('(prefers-color-scheme: dark)')`
  change listener re-applies the theme whenever the OS flips while in Auto.
- **theme-color metas** now follow the *resolved* theme: the toggle script
  enables exactly one meta (`media` set to matching query or `not all`), so
  mobile browser chrome matches an explicit choice even against the OS.
- **Map**: `applyTileTheme()` is shared by the toggle click and the OS-change
  listener (registration order guarantees `data-theme` is updated first),
  so basemaps swap live in all three modes — including pure OS flips,
  which cannot be simulated in the test browser and are covered by code +
  static tests.

## Verification
- **Tests**: new `test_theme_three_way_system` (themeMode, system handling,
  change listener, meta ids, Auto span, CSS mode rules); live-map test
  extended for `applyTileTheme` + OS listener. **112 tests pass**, ruff clean.
- **Browser QA (local Chromium)** — full cycle observed:
  `dark → system(resolved dark) → light → dark` with correct stored values,
  visible span per mode, aria-labels, and meta media flipping; on /live the
  toggle then swapped tiles `World_Dark_Gray_Base → World_Light_Gray_Base`
  without reload, clusters/pins intact. Zero console errors; screenshots inspected.
- Docs regenerated to 3.79 (112-test dynamic count).

## Files
- `templates/base.html` (head init, metas, spans, toggle script)
- `templates/live.html` (applyTileTheme + OS listener), `static/css/app.css` (span rules)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL379.md`, `README.md` row
