# Level 3.41 — Production route sweep: orphan legacy templates removed

## Sweep (live Render deployment, 2026-12-11)
All 15 probed routes: app pages/APIs **200** (`/`, `/lookup`, `/load`, `/view`, `/preprocess`,
`/model`, `/prediction`, `/forecast`, `/live?city=Delhi`, `/healthz`, `/api/v1/healthz`,
`/api/v1/cities`); legacy pages **404** (`/about`, `/contact`, `/services`).

Header/a11y spot-checks on production responses:
- Security headers **present** (CSP, `X-Frame-Options: DENY`, `nosniff`, Permissions/Referrer
  policies) — Cloudflare lowercases header names on the edge, which initially looked like
  absence in a case-sensitive probe; raw `curl -sI` confirms they are served.
- `lang`, `<title>` and viewport meta present on `/`, `/lookup`, `/forecast`, `/prediction`,
  `/live`; `/prediction` carries 13 aria-labels (Level-3.20 form labelling).

## Finding & fix
`templates/about.html`, `services.html`, `contact.html` are unmodified **FreeHTML5 demo
content** ("Retina Ready", "Jean Smith" leadership, "Free html5 templates Made by
FreeHTML5.co") left over from the original template. They have no routes and no links from
any app page (their only `.html` hrefs point at each other), so they 404 — correctly for
demo boilerplate, but as dead weight in the repo. Publishing them via new routes would put
template marketing copy on the production domain, so instead they are **deleted** (git
history preserves them if ever needed). No code references existed (verified by grep).

## Tests
New `TestRouteSweep` in `tests/test_api.py`: all GET page routes render 200 (CI-safe,
no network/model loads), and `/about|/contact|/services` are 404. 75 tests total pass;
ruff clean. Docs regenerated to 3.41 (app level correctly stays **3.40**).

## Files
- Deleted: `templates/about.html`, `templates/services.html`, `templates/contact.html`
- `tests/test_api.py` (route sweep tests)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL341.md`, `README.md` row

No notebook this level (precedent Levels 3.32/3.36: verification-only change). App code
unchanged; the next scheduled weekly run remains Mon 2026-12-14 07:00.
