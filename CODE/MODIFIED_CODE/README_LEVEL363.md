# Level 3.63 — Security headers round 2 (HSTS + CSP tightening)

## Changes
- **HSTS**: `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  is now sent on HTTPS deployments, gated on the same
  `FLASK_SECURE_COOKIES=1` env flag as the Secure session cookie
  (`render.yaml` already sets it, and Render serves HTTPS only). Local http
  dev sends no HSTS (browsers ignore it over http.com anyway). Deliberately
  no `preload` directive — that is a long-term domain commitment, not ours.
- **CSP tightening**: removed the now-dead Google Fonts hosts
  (`fonts.googleapis.com` from style-src, `fonts.gstatic.com` from font-src).
  No template has loaded webfonts since the 3.54 rewrite (system font stack;
  the only `@font-face` rules left are in orphaned legacy static assets, all
  self-hosted). Verified by grep over templates, tests and app.css.
- `LEVEL_VERSION` → **3.63**.

## Verification
- **Tests**: new `test_csp_fonts_removed_and_hsts_gate` (no Google hosts in
  CSP; no HSTS locally; HSTS present with `max-age=31536000` +
  `includeSubDomains` when the gate is patched on); level assert → 3.63.
  **102 tests pass**, ruff clean.
- **Local server with `FLASK_SECURE_COOKIES=1`** (production-like): curl shows
  the HSTS header and the tightened CSP verbatim; browser home renders
  styled, zero console errors.
- Docs regenerated to 3.63 (102-test dynamic count).

## Observation for next level
Cold `/live` (first hit after the 30-min cache expires, e.g. after a Render
dyno wakes) took **5.8s** locally vs 0.02s warm — sequential upstream
(Open-Meteo/OpenAQ) fetches for 10 cities. Parallelising the independent
city fetches is the natural Level 3.64.

## Files
- `app.py` (HSTS gate + header, CSP hosts, level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL363.md` (this file), `README.md` row
