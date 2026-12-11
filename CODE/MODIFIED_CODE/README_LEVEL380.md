# Level 3.80 — CSP script nonces (no more script 'unsafe-inline')

## Change
`script-src` previously allowed `'unsafe-inline'`, so any injected inline
script would execute. It now carries a **per-request nonce**:
- `before_request` mints `g.csp_nonce = secrets.token_hex(16)`; the context
  processor exposes it as `{{ nonce }}` (generating and storing one if a
  render somehow happens without the hook).
- All three inline scripts carry it: the pre-paint theme init (base head),
  the theme toggle (base body end), and the Leaflet init (live.html).
  External Leaflet/MarkerCluster scripts remain allowlisted by origin +
  SRI (3.78).
- `_security_headers` emits `script-src 'self' 'nonce-<token>' https://unpkg.com`.
- `style-src` deliberately keeps `'unsafe-inline'`: Leaflet positions
  tiles/markers via inline `style` attributes, which nonces cannot cover.
- `LEVEL_VERSION` → **3.80**.

## Verification
- **Tests**: new `test_csp_script_nonce` — header nonce exists, script-src
  has no unsafe-inline, style-src still does, and every inline `nonce=` in
  the HTML equals the header value. `test_gzip_compression` now normalises
  per-request nonces before its byte-identity comparison (they legitimately
  differ across requests). **113 tests pass**, ruff clean.
- **Browser QA (local, Chromium)**: hard reload of /live — theme init ran
  (mode resolved from storage), toggle click cycled light→dark and
  persisted, Leaflet + cluster plugin loaded with 8/8 tiles, **zero console
  errors** (a nonce mismatch would CSP-block all three inline scripts and
  error loudly). Note: browsers hide nonce values from DOM reads after
  execution, so execution itself is the proof.
- Docs regenerated to 3.80 (113-test dynamic count).

## Files
- `app.py` (nonce hook/processor/CSP, level bump/docstring)
- `templates/base.html` + `templates/live.html` (nonce attrs), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL380.md`, `README.md` row
