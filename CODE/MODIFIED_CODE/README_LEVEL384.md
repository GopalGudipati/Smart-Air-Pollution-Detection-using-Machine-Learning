# Level 3.84 — Symbol-only theme toggle (SVG sun / moon / monitor)

## Change
The header theme toggle no longer shows text names. It renders three
inline SVG glyphs (18×18, `currentColor` stroke so they follow the theme):
- **sun** (circle + rays) for Light,
- **moon** (crescent) for Dark,
- **monitor** (screen + stand) for Auto/system.

The CSS `data-theme-mode` span switching from 3.79 is unchanged (the spans
now wrap SVGs and stay `aria-hidden`). Accessibility is preserved without
visible text: the button's `aria-label` and `title` tooltip are synced by
the toggle script to e.g. "Theme: Auto — toggle dark mode", and with no
visible text label there is no label/content mismatch (Lighthouse button
audit still passes — verified 100/100/100 after the change). Behaviour,
persistence, OS following, meta theme-color and map swap are untouched.

## Verification
- **Tests**: three-way theme test updated — exactly 3 inline `<svg>` glyphs,
  `t-auto` span present, no "Light theme</span>" text. **116 tests pass**, ruff clean.
- **Browser QA (local)**: full cycle dark→Auto→light — each state shows
  exactly one 18×18 glyph (moon/monitor/sun), `btnText` empty, aria-label
  and title track the mode; screenshots show the moon pill in dark mode and
  sun pill in light mode; Lighthouse home 100/100/100; zero console errors.
- Docs regenerated to 3.84 (116-test dynamic count).

## Files
- `templates/base.html` (SVG glyphs, aria/title sync), `static/css/app.css` (glyph sizing)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL384.md`, `README.md` row
