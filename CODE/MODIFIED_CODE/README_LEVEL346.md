# Level 3.46 — Repository hygiene audit (secrets, size, stale examples)

## Audit results (345 tracked files)
- **Secrets scan: clean.** Regex sweep (`api-key` assignments with long tokens, `sk-…`,
  `ghp_…`) over every tracked text file: **0 hits**. The only env-like tracked file is
  `CODE/MODIFIED_CODE/.env.example`; the real `.env` (OpenAQ key) is untracked and
  dockerignored, as designed since Level 3.6.
- **Repo size: ~101 MiB** of loose objects (`git count-objects`), largest single files:
  `data/cpcb-aqi.csv.gz` 17.9 MB, `data/latest-air-quality.parquet` 14.6 MB,
  `data/hourly_city_aqi_weather.csv.gz` 7.5 MB — all far under GitHub's 100 MB/file limit.
  Growth pace from here is bounded: weekly OpenAQ/station archives add ~1–2 MB/week.
- **Stale example tags refreshed**: `DEPLOY.md` Docker examples `level322` → `level345`;
  submission-doc generator install text `level326` → `level345` (regenerated docs).

## Files
- `DEPLOY.md` (example tags), `scripts/generate_submission_docs.py` (tag + ranges → 3.46)
- Regenerated `ABSTRACT/DOCUMENTATION/PPT/*_UPDATED.*` (ranges 3.46; `/healthz` app level stays **3.44** — no app change)
- `README_LEVEL346.md` (this file), `README.md` row

No code behaviour changes. Remaining milestones stay time-gated: first automated weekly run
Mon 2026-12-14 07:00, station-history accumulation (~8 weekly cycles to a trainable
station forecaster), and the next upstream CPCB snapshot whenever Vonter publishes one.
