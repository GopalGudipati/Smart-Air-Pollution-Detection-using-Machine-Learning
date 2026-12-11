# Level 3.62 — Gzip response compression (+ deferred pre-flight rechecks)

## Changes
- **Gzip compression** (stdlib only, no new dependency): an `after_request`
  handler compresses text-like bodies ≥ 1 KB when the client sends
  `Accept-Encoding: gzip`. Sets `Content-Encoding: gzip`, correct
  `Content-Length`, `Vary: Accept-Encoding`, and weakens any strong ETag to
  a `-gzip` weak validator. Already-encoded responses are left alone.
  Measured: home HTML 18,527 → 4,733 bytes (−74%), `app.css` 12,364 → 3,803,
  `/api/v1/cities` JSON 8,180 → 1,943.
- **Static passthrough handling**: Flask serves static files as
  `direct_passthrough` file iterators (initially skipped, so CSS stayed
  identity). The handler now consumes the iterator once for known-size
  bodies within 1 KB–1 MB (size gate checked *before* consuming, so an
  iterator is never stranded empty), then replaces it with the gzipped bytes.
- `LEVEL_VERSION` → **3.62**.

## Deferred pre-flight rechecks (from earlier levels)
- **Weekly scheduled task** `\SmartAirPollutionWeekly`: State **Ready**,
  NextRun **Mon 2026-12-14 07:00**, LastRun never (result 267011 =
  0x41303 "task has not yet run") — first automated cycle still pending,
  push branch sandbox-proven at 3.39.
- **Docker CI**: still cannot be read from this machine — no `gh` CLI
  installed and the GitHub API 404s unauthenticated for this repo. The
  workflow file is unchanged since the locally-verified Docker smoke steps
  were mirrored into it at 3.32; remains an open verification item.

## Verification
- **Tests**: new `test_gzip_compression` — identity by default, gzip when
  accepted (decompressed body byte-identical, < ½ size, Vary set), static CSS
  compresses despite passthrough, small `/healthz` body untouched. Level
  assert → 3.62. **101 tests pass**, ruff clean.
- **Local server + curl**: home gzip 4,733 vs identity 18,527 bytes; CSS
  `Content-Encoding: gzip`, `ETag: W/"…-gzip"`, `Content-Length: 3803`;
  `--compressed` round-trip OK.
- **Browser QA**: home renders fully styled from gzipped HTML/CSS (computed
  dark bg `#0b1520`, hero gradient), zero console errors.
- Docs regenerated to 3.62 (101-test dynamic count).

## Files
- `app.py` (gzip handler, level bump/docstring)
- `tests/test_api.py` (gzip test), `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL362.md` (this file), `README.md` row
