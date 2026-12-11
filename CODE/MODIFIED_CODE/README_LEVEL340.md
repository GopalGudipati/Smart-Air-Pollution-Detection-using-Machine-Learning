# Level 3.40 — Production-path sweep: Open-Meteo 429 retry + Secure session cookie

## Production sweep (live Render, this level's starting point)
| Path | Result |
|---|---|
| `GET /api/v1/lookup?city=Delhi&date=2026-12-05` | ✅ 200, `source: openaq` (measured stations), AQI 327 Very Poor, ML agrees — first live proof of the OpenAQ fallback (snapshot date verified at 3.23) |
| `GET /api/v1/forecast?mode=live` (CAMS) | ⚠️ HTTP 502 in 1–2 s — root-caused below |
| Session isolation (two cookie jars, `/load`+`/view`) | ✅ A/B isolation holds on Render; cookie `HttpOnly`, no `Secure` flag |
| `/live?city=Patna` station card | ✅ 200, IGSC Planetarium card renders (all-city data live since 3.30) |

## Root cause: Open-Meteo 429 on Render's shared egress IP
The live-mode 502 is the app's *own* graceful JSON (`live data could not be built (HTTP
Error 429: Too Many Requests). Try snapshot mode.`) — no crash, no OOM (local
`build_live_frame` takes 2.1 s / 337 rows). Render's shared egress IP is rate-limited by
Open-Meteo; locally the same call succeeds. `forecasting/live.py:_fetch_json` — the single
funnel for all Open-Meteo calls — had **no retry**.

## Fix
- **`_fetch_json` bounded retry** (3 attempts): retries HTTP 429/5xx and network errors with
  2 s/5 s backoff (honouring `Retry-After`, capped at 30 s); non-retryable 4xx raise
  immediately; persistent failures still surface as the caller's graceful error after ~12 s
  worst case. 5 new unit tests (mocked urlopen: success, 429→success with [2.0, 5.0] sleeps,
  Retry-After honoured, persistent 503 raises after 3, 400 immediate). 73 tests total pass.
- **`SESSION_COOKIE_SECURE` env-gated** (`FLASK_SECURE_COOKIES=1`): set in `render.yaml`
  (HTTPS-only deployment), unset locally so http dev flows keep working. Verified in a fresh
  interpreter: `Set-Cookie: session=…; Secure; HttpOnly; Path=/; SameSite=Lax`.
- `LEVEL_VERSION` → **3.40**; docs regenerated (73-test count dynamic; ranges → 3.40).

## Honest limits
Retry helps transient bursts; a persistent shared-IP quota on Render may still 429 for a
while — live mode then still returns the graceful 502 JSON (snapshot mode is the recommended
measured origin regardless, per its long-standing labelling).

## Post-deploy finding + fixup (same level, second commit)
The first deployment's retry waits (delays 2 s/5 s, Retry-After capped at 30 s; worst case
~70 s across the two fetches in `build_live_frame`) exceeded Render's proxy timeout:
production live-mode returned Render's **HTML** 502 gateway page instead of the app's JSON
error — worse than the pre-fix fast-fail. Fixed by capping the total wait budget
(delays 1 s/2 s, Retry-After capped at 3 s → worst case ~15 s across both fetches, well
under the proxy limit) and updating the two affected test expectations. Secure cookie
verified on production (`Secure; HttpOnly; Path=/; SameSite=Lax`).
