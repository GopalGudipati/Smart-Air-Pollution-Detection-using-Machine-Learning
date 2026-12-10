# Level 3.20 — UI polish pass (shared stylesheet, accessibility, nav consistency)

Driven by the Level-3.15 browser visual QA, which found the legacy template pages (photo
background, near-transparent inputs, inconsistent navs) far weaker than the custom
`/forecast` + `/live` pages. This level polishes them without changing any Flask routes,
form field names, or model behaviour.

## Changes
- **Shared stylesheet** `static/css/modern-ui.css`, linked after `style.css` on all six legacy
  templates (index/load/view/preprocess/model/prediction): darkened photo overlay
  (rgba(11,34,57,.55)) + heading text-shadow, solid high-contrast inputs/selects/textareas
  with readable placeholders, rounded buttons, readable dataset-table cells.
- **Accessibility:** `<html lang="en">` on all legacy templates; `aria-label` added to every
  form control (prediction: 13 — city select, date, 11 pollutant inputs from placeholders;
  load: file input; model: algorithm select; preprocess: split input). Baseline Lighthouse
  on `/prediction` was Accessibility **0.79** (html-has-lang, label, select-name failures);
  after fixes: **1.00 / Best Practices 1.00 / SEO 1.00**, zero failures, zero console errors.
- **Navigation consistency:** Forecast + Live Dashboard links added to load/view/preprocess/model
  navs (prediction already had them from 3.15; index gained Model/Prediction), and view's dead
  `href="#"` Model link now points to `/model`. Inline black-on-photo nav styles removed from view.
- **View-page defect fixed:** its header lacked the photo background class, so the white H1 rendered
  invisible on white — header now uses the same `gtco-cover` photo treatment (verified by screenshot).
- **Forecast page:** stale heading/intro updated (Levels 2–3.12, OpenAQ mode mentioned).

## Verification (real Chromium via in-app browser)
- `/prediction`: Lighthouse **1.00/1.00/1.00** after fixes (was 0.79 accessibility); screenshot shows solid inputs + complete nav
- `/load` → upload real dataset in browser → "Data Loaded Successfully" → `/view` table readable, heading visible over photo
- `/forecast` + `/live` re-checked (chart, interval, multi-city table, map with fitBounds, OpenAQ/snapshot tables) — no console errors
- 32/32 unit tests pass; ruff clean (templates/CSS not lint targets; no Python changes this level except none)
- Docker rebuilt as `smart-air-pollution:level320`, verified in-container (`modern-ui.css` link + aria City served)
- Operational note: with `FLASK_DEBUG=0`, Flask caches Jinja templates — restart the server after template edits (found during QA)

## Files
- `static/css/modern-ui.css` (new), `templates/{index,load,view,preprocess,model,prediction,forecast}.html`
- Release: tagged **v1.3.0** at this level.
