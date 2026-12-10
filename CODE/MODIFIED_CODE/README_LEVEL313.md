# Level 3.13 — Submission documents refreshed (documentation + PPT + abstract)

The original submission documents (`DOCUMENTATION/Air-DOC.docx`, `PPT/Final PPT.pptx` (59 slides),
`ABSTRACT/ABSTRACT.docx`) described only the pre-upgrade system. Updated companions are now generated:

| File | Contents |
|---|---|
| `DOCUMENTATION/Air-DOC_UPDATED.docx` | Full updated documentation mirroring the original structure (Introduction → System Analysis → Requirements → Design → Implementation & Results → Testing → Conclusion → Future/References): audit findings with evidence, Level 1–3.12 results tables, architecture/workflow, honest limitations. 105 paragraphs, 6 tables, 33 headings, 2 embedded figures. |
| `PPT/Final PPT_UPDATED.pptx` | 16-slide deck: problem, audit findings, levels overview, datasets, Level-1/2 result tables, future-holdout honesty + blend chart, intervals, live/OpenAQ, app features + forecast chart, architecture/testing/deployment, limitations, future scope, references/repo. |
| `ABSTRACT/ABSTRACT_UPDATED.docx` | Updated abstract + keywords reflecting all levels and verified headline numbers. |

**Originals are preserved untouched** alongside the updated files (git history shows one import
commit for them); use the `_UPDATED` files for submission/viva.

**Regenerable, not hand-edited:** `scripts/generate_submission_docs.py` reads the repo's own metrics
artifacts (`models/metrics.json`, `models_forecast/{forecast_metrics,extended_evaluation,blend_evaluation,quantile_evaluation}.json`),
renders the two charts with matplotlib, counts the unit tests from `tests/`, and writes all three
documents. Docs-only deps are isolated in `scripts/requirements-docs.txt` (app runtime unchanged).
Rerun after any retrain to refresh numbers:
```powershell
pip install -r scripts/requirements-docs.txt
python scripts/generate_submission_docs.py
```
Verified by reopening the outputs with python-docx/python-pptx (structure, tables, slide count and
key figures — F1 0.772, holdout RMSEs 60.5/47.7, interval 365.7–467.2 — all present).
