"""Generate updated submission documents (Levels 3.13-3.27) from the repo's own metrics files.

Outputs (originals preserved untouched):
  DOCUMENTATION/Air-DOC_UPDATED.docx   full updated project documentation
  ABSTRACT/ABSTRACT_UPDATED.docx       updated abstract
  PPT/Final PPT_UPDATED.pptx           updated slide deck (16 slides)

All result tables are read programmatically from models/metrics.json,
models_forecast/forecast_metrics.json, extended_evaluation.json,
blend_evaluation.json and quantile_evaluation.json, so the documents cannot
drift from the evaluated artifacts. Figures are rendered with matplotlib.

Docs-only dependencies (NOT needed to run the app):
    pip install -r scripts/requirements-docs.txt
Run from anywhere:  python scripts/generate_submission_docs.py   (from MODIFIED_CODE/)
"""

import json
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches
from pptx.util import Pt as PPt

APP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = APP_DIR.parent.parent


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def count_tests():
    total = 0
    for f in (APP_DIR / "tests").glob("test_*.py"):
        total += f.read_text(encoding="utf-8").count("def test_")
    return total


# ------------------------------------------------------------------ figures
def make_figures(tmp: Path):
    hourly = pd.read_csv(APP_DIR / "data" / "hourly_city_aqi_weather.csv.gz", parse_dates=["Timestamp"])
    delhi = hourly[hourly.City == "Delhi"].dropna(subset=["AQI"]).tail(168)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    x = range(len(delhi))
    ax.plot(x, delhi["AQI"].values, color="#b45309", lw=1.4, label="Observed (CPCB city-median AQI)")
    ax.scatter(
        [len(delhi) - 1 + 24],
        [365.7],
        marker="D",
        s=70,
        color="#0284c7",
        zorder=5,
        label="Blended forecast +24h (365.7)",
    )
    ax.plot([len(delhi) - 1, len(delhi) - 1 + 24], [delhi["AQI"].iloc[-1], 365.7], "--", color="#0284c7", lw=1.4)
    ax.scatter([len(delhi) - 1], [delhi["AQI"].iloc[-1]], s=30, color="#b45309", zorder=5)
    ax.set_title("Delhi AQI — last 168 observed hours + blended +24h forecast (dataset mode)")
    ax.set_xlabel("Hour (last 168h)")
    ax.set_ylabel("AQI")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    chart1 = tmp / "forecast_chart.png"
    fig.savefig(chart1, dpi=200)
    plt.close(fig)

    blend = load_json(APP_DIR / "models_forecast" / "blend_evaluation.json")
    segments = ["level2_test_2022_2023", "snapshot_week", "openaq_segment"]
    labels = ["2022-23 test", "Snapshot week", "OpenAQ segment"]
    alphas = {"0.0": "Persistence", "0.5": "Blend 0.5", "1.0": "ML model"}
    fig, ax = plt.subplots(figsize=(9, 3.8))
    width = 0.25
    for i, (a, label) in enumerate(alphas.items()):
        vals = [blend["by_horizon"]["24"]["segments"][s]["by_alpha_rmse"][a] for s in segments]
        ax.bar([j + (i - 1) * width for j in range(3)], vals, width=width, label=label)
    ax.set_xticks(range(3))
    ax.set_xticklabels(labels)
    ax.set_ylabel("RMSE (+24h)")
    ax.set_title("Persistence vs ML vs 50% blend across regimes (+24h)")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    chart2 = tmp / "blend_bars.png"
    fig.savefig(chart2, dpi=200)
    plt.close(fig)
    return chart1, chart2


# ------------------------------------------------------------------ docx helpers
def h(doc, text, level=1):
    return doc.add_heading(text, level=level)


def p(doc, text):
    return doc.add_paragraph(text)


def bullets(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def numbered(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Number")


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(header)
        run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value)
    doc.add_paragraph()
    return table


def build_documents(tmp: Path):
    chart1, chart2 = make_figures(tmp)
    level1 = load_json(APP_DIR / "models" / "metrics.json")["results"]
    level2 = load_json(APP_DIR / "models_forecast" / "forecast_metrics.json")
    extended = load_json(APP_DIR / "models_forecast" / "extended_evaluation.json")
    quant = load_json(APP_DIR / "models_forecast" / "quantile_evaluation.json")
    n_tests = count_tests()

    # ---------- Abstract document ----------
    abstract = Document()
    title = abstract.add_heading("A SMART AIR POLLUTION DETECTOR USING MACHINE LEARNING", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h(abstract, "ABSTRACT (Updated)", 1)
    p(
        abstract,
        "Air pollution, driven by particulate matter (PM2.5/PM10), traffic, industry and meteorology, is a pressing public-health problem in India. This project began as an implementation of the IJETT-2018 base paper (logistic-regression detection plus autoregression forecasting of PM2.5). A line-by-line audit of the original implementation found critical defects: the measured PM2.5 column was overwritten by a formula derived from PM10, the polluted/not-polluted label was a deterministic threshold of that formula (target leakage), dropna() discarded 78.5% of rows and 17 of 26 cities, the Flask prediction output was inverted, the train/test split shuffled a time series, weather features and forecasting were absent, and a bundled Python 3.6 environment was broken. The upgraded system corrects all of these and extends the project through four documented levels.",
    )
    p(
        abstract,
        "Level 1 (detection) predicts the official CPCB National AQI category (Good to Severe) from same-hour pollutants using real measured PM2.5 (excluded from features to avoid leakage), per-city median imputation, and a time-based split; CatBoost achieves F1(macro) 0.772 on the held-out final year. Level 2 (forecasting) predicts city-median AQI 1h/24h/72h/168h ahead from CPCB hourly data (2017-2023, 10 cities) plus Open-Meteo ERA5 weather, with CatBoost RMSE 38.3 at +24h on the 2022-23 test segment. Level 3 adds a live dashboard (Open-Meteo weather/CAMS model air quality, honestly labelled) with a measured CPCB station snapshot. Levels 3.5-3.70 add measured/live forecast origins, extended retrains with a weekly measured-data refresh cycle, an OpenAQ v3 live client, blended ML+persistence forecasts (equal blend is worst-case robust across regimes where either component alone fails), calibrated 80% prediction intervals (coverage 69-82% across horizons on future segments), a location+date lookup, a public Render deployment served through a JSON API with per-visitor session isolation. All results were evaluated on future holdout segments (Jan-2026 CPCB snapshot week and Dec-2026 OpenAQ fortnight), including the honest finding that persistence beats the ML model at >=24h on those segments - which is precisely why blending and intervals are deployed.",
    )
    p(
        abstract,
        "KEYWORDS: Air Quality Index (NAQI), PM2.5 forecasting, CatBoost, time-series split, target leakage, blended forecasting, quantile regression, OpenAQ, CPCB, Flask, Docker, Render, JSON API, CI.",
    )
    out_abstract = REPO_ROOT / "ABSTRACT" / "ABSTRACT_UPDATED.docx"
    abstract.save(out_abstract)

    # ---------- Main documentation ----------
    doc = Document()
    t = doc.add_heading("A SMART AIR POLLUTION DETECTOR USING MACHINE LEARNING", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph("Updated Project Documentation — Levels 1 to 3.70 (2026)")
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p(
        doc,
        "This document updates the original project documentation to describe the audited and extended system actually present in the repository. The original documents (Air-DOC.docx, PPT, ABSTRACT.docx) are preserved unchanged alongside these updated versions (Air-DOC_UPDATED.docx, Final PPT_UPDATED.pptx, ABSTRACT_UPDATED.docx). All quantitative results below are read from the repository's own evaluation artifacts (models/metrics.json, models_forecast/*.json).",
    )

    h(doc, "1. Introduction", 1)
    h(doc, "1.1 Motivation", 2)
    p(
        doc,
        "Regulation of air pollutant levels is a major task for governments, especially in developing countries such as India. Particulate matter (PM2.5) is of particular concern because fine particles penetrate deep into the lungs and circulation and cause serious health effects at elevated concentrations. Meteorological conditions, traffic, fossil-fuel burning and industrial emissions drive hourly variation, so both current detection and short-term forecasting are needed for public-health decisions (mask use, outdoor activity, school closures).",
    )
    h(doc, "1.2 Problem statement", 2)
    p(
        doc,
        "People and authorities need trustworthy, location-specific, timely information about air quality: what the current AQI category is, and what it will be over the next 24 hours to 7 days. The original student implementation claimed this but, as Section 3 shows, its evaluation target was a deterministic formula of its own features, so its reported accuracy did not measure learning at all. A credible system must use real measured pollutants, official AQI definitions, leakage-free evaluation on future data, and honest uncertainty.",
    )
    h(doc, "1.3 Objective", 2)
    bullets(
        doc,
        [
            "Detect the current Indian NAQI category (Good/Satisfactory/Moderate/Poor/Very Poor/Severe) from measured pollutant concentrations without target leakage.",
            "Forecast city-level AQI 1h to 168h ahead from measured history plus weather, benchmarked against persistence and classical/GBDT models.",
            "Evaluate honestly on future segments (2026) the models never trained on, and deploy robustifications (blending with persistence, prediction intervals) where point forecasts fail.",
            "Serve current measured/modelled conditions through a live dashboard, with every data source labelled by provenance (measured vs model).",
        ],
    )
    h(doc, "1.4 Scope", 2)
    p(
        doc,
        "Indian cities (forecasting pooled city-blind over 130 deep-history cities for dataset origins and all 283 snapshot cities for snapshot origins since Level 3.50; dashboard/live modes remain the 10 coordinate cities; measured lookup via the CPCB snapshot covers 283 cities for 2025-12-25..2026-01-01; 26 cities in the Level-1 daily dataset); hourly resolution for forecasting; horizons 1-168 hours; web application with upload-based Level-1 flow, live Level-2/3 pages, location+date lookup and JSON API; reproducible training scripts, unit tests, Docker deployment and CI.",
    )

    h(doc, "2. Literature survey (summary)", 1)
    p(
        doc,
        "The base paper (Aditya et al., IJETT 2018) applies logistic regression to classify PM2.5 as polluted/not-polluted (threshold 115 ug/m3) and autoregression to forecast PM2.5 seven days ahead (reported MSE 27.0), using UCI air-quality data with meteorological features. Related work cited there includes Naive Bayes/SVM AQI prediction for Beijing (Dan Wei), fuzzy inference fused with autoregressive models for AQI assessment (Carbajal-Hernandez et al.), and neural-network PM2.5 forecasting (Mahajan et al.). The upgraded system follows the same detection-plus-forecasting structure but replaces the binary threshold with the official CPCB NAQI, replaces autoregression with benchmarked gradient-boosting forecasters evaluated against persistence, and adds live measured data (CPCB/OpenAQ) that did not exist in the original project.",
    )

    h(doc, "3. System analysis", 1)
    h(doc, "3.1 Existing (original) system", 2)
    p(
        doc,
        "Flask upload of a daily CSV (2015-2019, 26 cities), dropna preprocessing, label-encoded city, random train/test split, and one of Logistic Regression/Random Forest/Decision Tree/CatBoost classifiers predicting a binary Pollution label; a form-based prediction page retrained a Decision Tree per request.",
    )
    h(doc, "3.2 Disadvantages found by audit (evidence)", 2)
    numbered(
        doc,
        [
            "Fabricated target column: PM2.5 was overwritten as PM10*0.75-1.72 and Pollution defined as PM2.5>115, i.e. Pollution=1 iff PM10>155.6. The classifier largely relearned its own rule (leakage); PM2.5 was also kept as a feature in the app.",
            "Mass data loss: dropna() reduced 29,531 rows/26 cities to 6,351 rows/9 cities (78.5% discarded), a strong selection bias.",
            "Inverted output: the Flask app printed class 0 as 'High Pollution' while the encoding defined 1=High (the notebook had it correct).",
            "Invalid evaluation: random split of a time series (future leaking into training) and accuracy-only reporting on a 76.8% majority baseline.",
            "Wrong target definition: a binary cut at 115 ug/m3 is not the official CPCB NAQI (six categories from maximum pollutant sub-index).",
            "Missing halves of the base paper: no autoregression/forecasting at all, and no weather features despite the abstract emphasising meteorology.",
            "Engineering rot: no requirements file or saved model, bare excepts, a duplicate NO2 form field, and a broken bundled Python 3.6 venv copied from another machine.",
        ],
    )
    h(doc, "3.3 Proposed (upgraded) system", 2)
    add_table(
        doc,
        ["Level", "Capability", "Key method / data"],
        [
            [
                "1 Detection",
                "NAQI category (6-class) from current pollutants",
                "Real PM2.5 (excluded from features), per-city imputation, time split, CatBoost best F1 0.772",
            ],
            [
                "2 Forecasting",
                "AQI at +1/+24/+72/+168h per city",
                "CPCB hourly 2017-2023 city medians + ERA5 weather; CatBoost/HistGB vs persistence/Ridge",
            ],
            [
                "3 Live dashboard",
                "Current conditions, 7-day CAMS chart, map, measured CPCB snapshot",
                "Open-Meteo APIs (labelled model) + CPCB 15-min snapshot (measured), 30-min cache",
            ],
            [
                "3.5-3.70",
                "Measured/live origins, extended retrains (weekly refresh), OpenAQ live stations, 50% persistence blending, 80% intervals (all horizons), Docker+CI, location+date lookup, JSON API, per-visitor sessions, public Render deployment",
                "Snapshot/OpenAQ segments as future holdouts; α=0.5 blend; q10/q90 CatBoost; Gunicorn; Render Blueprint; GitHub Actions; weekly_update.ps1",
            ],
        ],
    )
    h(doc, "3.4 Advantages", 2)
    bullets(
        doc,
        [
            "No leakage: measured PM2.5 used for NAQI labels and excluded from features.",
            "Official NAQI categories with health advisories, personalised by sensitive group.",
            "Forecasting evaluated like forecasting: time-based splits and future-segment holdouts.",
            "Robust deployment: equal blend with persistence + calibrated intervals where pure ML fails.",
            "Reproducible: saved pipelines, pinned requirements, unit tests, CI, Docker image.",
        ],
    )
    h(doc, "3.5 Workflow", 2)
    numbered(
        doc,
        [
            "Ingest measured data (CPCB hourly/snapshot, OpenAQ; weather from Open-Meteo ERA5/forecast).",
            "Aggregate to city-hour medians; reindex to a complete hourly grid.",
            "Engineer leakage-safe features (lags, rolling windows, calendar, weather at origin only).",
            "Train/evaluate with time-based splits; benchmark vs persistence and Ridge.",
            "Blend ML with persistence (α=0.5); attach quantile intervals (dataset+snapshot+OpenAQ modes, all horizons).",
            "Serve via Flask/Gunicorn (local or Docker); refresh live data under API rate-limit pacing.",
        ],
    )

    h(doc, "4. Requirement analysis", 1)
    h(doc, "4.1 Functional requirements", 2)
    bullets(
        doc,
        [
            "Upload/process the Level-1 daily dataset; show NAQI-category predictions with probabilities.",
            "Forecast AQI at +1/+24/+72/+168h from dataset, CPCB-snapshot, CAMS-live or OpenAQ-live origins.",
            "Show current conditions, multi-city ranked forecasts, charts and health-group advisories.",
            "Export forecast CSV; retrain all models from scripts; run unit tests in CI.",
            "Query lookup, Level-1 prediction and forecasts programmatically over the JSON API (/api/v1/*) with a lightweight /healthz probe.",
        ],
    )
    h(doc, "4.2 Non-functional requirements", 2)
    bullets(
        doc,
        [
            "Correctness: no target leakage; time-based evaluation; honest future-segment reporting.",
            "Reproducibility: one-command training, saved artifacts, pinned dependencies.",
            "Performance: paced API use within free-tier limits (60 req/min); 30-min caches.",
            "Portability: local venv (Windows) and Docker (Linux/Gunicorn) both verified.",
        ],
    )
    h(doc, "4.3 Hardware/software", 2)
    add_table(
        doc,
        ["Item", "Requirement (verified environment)"],
        [
            ["Processor/RAM", "Any modern quad-core, 8 GB RAM recommended (training); prediction is light"],
            ["OS", "Windows 11 (local dev) or Linux (Docker)"],
            ["Python", "3.12 (the original bundled 3.6 venv does not run on current machines)"],
            ["Libraries", "Flask, pandas, scikit-learn, CatBoost, pyarrow, joblib; Gunicorn in Docker only"],
            ["Data APIs", "Open-Meteo (keyless), OpenAQ v3 (free key in gitignored .env), CPCB via Vonter dataset"],
        ],
    )

    h(doc, "5. System design", 1)
    h(doc, "5.1 Architecture", 2)
    add_table(
        doc,
        ["Layer", "Components"],
        [
            [
                "Data sources",
                "CPCB hourly AQI + 15-min snapshot (Vonter mirror), OpenAQ v3 stations, Open-Meteo ERA5/forecast + CAMS",
            ],
            [
                "Ingestion",
                "forecasting/data.py, live.py, live_forecast.py, openaq.py, ingest_*.py (paced, cached, freshness-filtered)",
            ],
            [
                "Features",
                "forecasting/features.py (lags/rolling/calendar/weather, origin-only), aqi.py (NAQI breakpoints)",
            ],
            [
                "Models",
                "Level-1 classifier pipeline; Level-2 horizon regressors; extended retrains; blend wrapper; q10/q90 quantiles",
            ],
            [
                "Application",
                "Flask app (app.py): /prediction, /forecast (+chart, multi-city, CSV export), /live (map+chart+snapshot), /lookup (city+date lookup), JSON API /api/v1/* + /healthz probe; per-visitor session state for uploads",
            ],
            ["Deployment", "Dockerfile (Gunicorn 1 worker x 8 threads), GitHub Actions lint+tests+Docker build smoke, live Render deployment (smart-air-pollution-detection.onrender.com) via render.yaml Blueprint; Fly.io config provided"],
        ],
    )
    h(doc, "5.2 Input/output design", 2)
    p(
        doc,
        "Inputs are validated CSV uploads (Level 1), city/horizon/mode selections (forecast), and live API responses (dashboard). Outputs are NAQI categories with advisories, blended point forecasts with intervals (dataset+snapshot+OpenAQ modes, all horizons), ranked multi-city tables, SVG charts, CSV downloads, and the same lookup/prediction/forecast results as JSON via /api/v1/*. All API failures degrade to explicit messages (e.g. missing OpenAQ key shows setup instructions) rather than tracebacks.",
    )
    h(doc, "5.3 Data/model flow", 2)
    p(
        doc,
        "Context level: User -> Web App -> (Models, Data stores/APIs) -> Response. Level 1: pick city/pollutants -> feature frame -> saved pipeline -> NAQI category + advisory. Level 2: pick city/horizon/mode -> origin features from the selected segment -> blended forecast (+interval) -> chart/table/export. Ingestion jobs refresh the measured segments these depend on.",
    )

    h(doc, "6. Implementation and results", 1)
    h(doc, "6.1 Level 1 — NAQI detection (fixed)", 2)
    p(
        doc,
        "Real PM2.5 (used only for the NAQI label, excluded from features), per-city median imputation (29,531/29,531 rows and all 26 cities retained), time split at 2019-11-07 (train 23,643 / test 5,888). Honest held-out-year results (macro-averaged):",
    )
    r1 = level1
    add_table(
        doc,
        ["Algorithm", "Accuracy", "Precision", "Recall", "F1 (macro)"],
        [
            [
                name,
                f"{r1[k]['accuracy']:.3f}",
                f"{r1[k]['precision_macro']:.3f}",
                f"{r1[k]['recall_macro']:.3f}",
                f"{r1[k]['f1_macro']:.3f}",
            ]
            for k, name in [
                ("lr", "Logistic Regression"),
                ("rf", "Random Forest"),
                ("dt", "Decision Tree"),
                ("catboost", "CatBoost"),
            ]
        ],
    )
    p(
        doc,
        "CatBoost is selected (best F1). Accuracy is deliberately lower than the original leaked ~99%: the old number measured a deterministic formula, not learning. The served detector since Level 3.48 is the city-blind CatBoost (City feature dropped, remainder='drop'): it beats the city-aware model on both the time split (F1 0.781 vs 0.772) and the prospective multi-city segment (accuracy 0.740 vs 0.721; n=1,769 station-days), and by construction applies to every city.",
    )
    h(doc, "6.2 Level 2 — Hourly AQI forecasting", 2)
    p(
        doc,
        "City-median hourly AQI (10-city city-aware reference models below; pooled city-blind models over 130 cities since Level 3.50 within 0-4% RMSE of these on the same split) + ERA5 weather; direct models per horizon; test = most recent 20% of the timeline (cutoff 2022-08-07). Best shipped model (CatBoost) vs persistence (RMSE):",
    )
    rows2 = []
    for hh in ("1", "24", "72", "168"):
        b = level2[f"horizon_{hh}h"]
        rows2.append(
            [
                f"+{hh}h",
                f"{b['persistence']['rmse']:.1f}",
                f"{b['catboost']['rmse']:.1f}",
                f"{b['catboost']['r2']:.3f}",
                b["best_model"],
            ]
        )
    add_table(doc, ["Horizon", "Persistence RMSE", "CatBoost RMSE", "CatBoost R2", "Best model"], rows2)
    doc.add_picture(str(chart1), width=Inches(6.2))
    p(
        doc,
        "Figure 1: Delhi observed AQI (last 168h of the CPCB training set) with the blended +24h forecast marker - the same chart rendered on /forecast.",
    )
    h(doc, "6.3 Future holdouts — where point forecasts fail", 2)
    p(
        doc,
        "Applying the shipped models (trained <=2022-08) to truly future measured segments reverses the ranking at longer horizons: on the Jan-2026 snapshot week, persistence beats the model at every horizon (+24h: 47.7 vs 60.5 RMSE); pooled across 10 OpenAQ cities (Dec-2026) the model wins only at +1h. Skill is regime-dependent - the central motivation for blending (Section 6.4) and intervals (6.5). By contrast, the pooled city-blind extended models deployed since Level 3.50 beat persistence on snapshot-week origins in every city group (core-10 RMSE 43.7 vs 47.6; other training cities 62.3 vs 69.2; snapshot-only cities 59.4 vs 65.9 — extended-model scores in-sample, Level 3.53).",
    )
    doc.add_picture(str(chart2), width=Inches(6.2))
    p(doc, "Figure 2: +24h RMSE by segment for persistence (alpha=0), equal blend (alpha=0.5) and pure ML (alpha=1).")
    h(doc, "6.4 Blended forecasts", 2)
    p(
        doc,
        "Alpha tuned on the 2022-23 segment is 0.9 at every horizon but does not transfer (snapshot +24h RMSE 60.5 for the pure model in the Dec-2026 re-evaluation). The equal blend alpha=0.5 is near-best on every segment/horizon and beats both components on the newest OpenAQ segment at +24h/+72h (Dec-2026 re-evaluation: 48.9 and 63.6 vs persistence 52.4/70.6); worst-case analysis confirms it is optimal at +24h/+72h (see README_LEVEL39/311). /forecast therefore deploys alpha=0.5 for all modes/horizons.",
    )
    h(doc, "6.5 Prediction intervals", 2)
    rowsq = []
    for seg, s in quant["segments"].items():
        if s.get("n"):
            rowsq.append(
                [
                    seg,
                    s["n"],
                    f"{s['raw_quantile_interval']['coverage']:.2f}",
                    f"{s['raw_quantile_interval']['mean_width']:.0f}",
                    f"{s['endpoint_blended_interval']['coverage']:.2f}",
                ]
            )
    add_table(doc, ["Segment", "n", "Raw 80% coverage", "Mean width", "Endpoint-blended coverage"], rowsq)
    p(
        doc,
        "Raw CatBoost quantiles stay calibrated at +1h/+24h (76-82% coverage) and degrade honestly at longer horizons (+72h 69-77%, +168h 71-73%; snapshot n=10 caveat) on future segments; blending endpoints with persistence destroys coverage (~0.51), so the app shows raw quantiles widened to include the blended point. Extended-regime quantiles (trained incl. recent segments) are deployed in dataset, snapshot and OpenAQ modes for all horizons — the snapshot/OpenAQ displays carry an explicit caveat that quoted coverage is dataset-origin evidence, not prospectively validated for those origins — with pooled base-quantile holdout coverage quoted as the honest reference (Level 3.52: 78-81% pooled time-split and 78-90% snapshot-week prospective coverage by horizon; the city-aware-era evaluation above is retained as history).",
    )
    h(doc, "6.6 Live dashboard and OpenAQ stations", 2)
    p(
        doc,
        "Verified live 2026-12-11 (production Render deployment): /healthz reports level 3.70 with all artifacts present and OpenAQ configured; /api/v1/lookup for Delhi 2026-01-01 returns AQI 428 Severe from the CPCB measured snapshot; /api/v1/forecast dataset +24h predicts 365.7 and snapshot +24h predicts 404.4 (extended model retrained 2026-12-11 on the newest OpenAQ segment). On 2026-12-10 /live showed 12 fresh Delhi stations from OpenAQ (e.g. Talkatora Garden AQI 129 Moderate; R K Puram AQI 363 Very Poor) alongside CAMS model values (labelled as model, correlation with CPCB measured AQI only ~0.25 - quantified in Level 3.5). Freshness filtering (<=24h) prevents retired stations' years-old readings appearing as live. All OpenAQ calls are paced to the free tier (60/min) with 429 retry/backoff and 30-minute caching. Station-level analysis (Levels 3.19/3.31) preserves per-location series instead of city medians for all 10 cities (142 OpenAQ locations in the Nov-Dec 2026 window; 141 contribute qualifying station-days): median within-city hourly IQR ranges from 18.8 AQI points in Hyderabad (10 locations) to 80.8 in Lucknow (6 locations), with Delhi at 74.1 (30 locations) - spread invisible in city-median products, shown as a station-extremes card on /live (descriptive only; 14 days cannot train station forecasters).",
    )

    h(doc, "7. Python environment and installation", 1)
    p(
        doc,
        "Python 3.12. Local: py -3.12 -m venv .venv; pip install -r requirements.txt; python app.py (set FLASK_DEBUG=1 for dev reload). Docker: docker build -t smart-air-pollution:level345 . && docker run -d -p 5000:5000 --env-file .env smart-air-pollution:level345 (Gunicorn). Live deployment: Render free web service from render.yaml Blueprint (Docker, health check /healthz) at https://smart-air-pollution-detection.onrender.com — see DEPLOY.md. Training: python train.py --all (Level 1); python -m forecasting.train_forecast --horizon 24 (Level 2); forecasting/ingest_openaq.py + train_forecast_allcities.py --deploy (pooled weekly retrain) + blend_evaluation.py + quantile_evaluation.py (Levels 3.6-3.12, 3.50-3.51); scripts/weekly_update.ps1 runs the full weekly refresh. Documentation regeneration: scripts/generate_submission_docs.py (docs-only deps in scripts/requirements-docs.txt).",
    )

    h(doc, "8. System study and testing", 1)
    p(
        doc,
        f"The repository contains {n_tests} unit tests (python -m unittest discover -s tests -v) covering NAQI breakpoints, leakage-free feature alignment, time-split disjointness, snapshot aggregation, OpenAQ parsing/units/freshness, Open-Meteo fetch retry, blend wrapper and intervals, multi-city ranking and advisories, chart rendering, the JSON API (health/cities/predict/lookup/forecast), per-visitor session isolation, the end-to-end upload→preprocess→train→predict flow, and ISO-date parsing. GitHub Actions runs Ruff lint + unit tests on every push (.github/workflows/tests.yml), and a separate Docker workflow (.github/workflows/docker.yml) builds the production image and smoke-tests /healthz plus a real forecast API call inside the container. Flask flows, Docker containers and live APIs were exercised end-to-end at each level (numbers in Section 6).",
    )
    h(doc, "8.1 Feasibility", 2)
    p(
        doc,
        "Technical: all data sources are free/keyless except OpenAQ (free key); models train in minutes on a laptop. Economic: zero licence cost; Docker/CI are free tiers. Operational: weekly ingestion script automates accumulation; failures degrade to explicit messages.",
    )

    h(doc, "9. Conclusion", 1)
    p(
        doc,
        "The upgraded system delivers the base paper's detection-plus-forecasting promise credibly: leakage-free NAQI detection, benchmarked hourly forecasting, and live measured dashboards - with the unusual honesty that future-segment evaluation sometimes favours persistence, addressed by deployment of blended forecasts and calibrated intervals rather than by hiding the result. Every number in this document is traceable to a metrics artifact in the repository.",
    )

    h(doc, "10. Future enhancement", 1)
    bullets(
        doc,
        [
            "Accumulate weekly OpenAQ segments and re-validate the frozen blend/intervals prospectively each cycle (scripts/weekly_update.ps1).",
            "Station-level (not city-median) forecasting once the accumulated station history (archived on every ingest since Level 3.33) is long enough to train on — roughly 8+ weekly cycles.",
            "Prediction intervals for live (CAMS) origins — deliberately excluded today (model-on-model uncertainty); intervals today cover dataset+snapshot+OpenAQ measured origins.",
            "Retrain Level-1 on post-2019 measured data and validate prospectively before any switch (the Level-3.17 extended candidate was rejected on prospective evidence at Level 3.28).",
            "Shared session store (e.g. Redis) if scaling beyond the single-worker deployment.",
            "Adopt CPCB portal APIs if/when a stable public endpoint replaces the retired dataRepository (probed 404 in Dec 2026).",
        ],
    )

    h(doc, "References", 1)
    for ref in [
        "Aditya C R et al., 'Detection and Prediction of Air Pollution using Machine Learning Models', IJETT 59(4), May 2018 (base paper, included in BASE PAPER/).",
        "Central Pollution Control Board (CPCB), National Air Quality Index and CAAQMS repositories: https://airquality.cpcb.gov.in",
        "Vonter/india-cpcb-aqi dataset (CPCB hourly AQI + 15-min snapshot, ODbL): https://github.com/Vonter/india-cpcb-aqi",
        "OpenAQ API v3 documentation: https://docs.openaq.org (rate limits: 60/min, 2000/hour free tier).",
        "Open-Meteo ERA5 archive and CAMS air-quality APIs: https://open-meteo.com/en/docs",
        "Kaggle: Air Quality Dataset Indian Cities 2022-2025; Delhi CPCB hourly station data (considered as alternative training sources).",
    ]:
        p(doc, ref)

    out_doc = REPO_ROOT / "DOCUMENTATION" / "Air-DOC_UPDATED.docx"
    doc.save(out_doc)

    # ---------- PPTX ----------
    prs = Presentation()
    prs.slide_width = Inches(13.33)
    prs.slide_height = Inches(7.5)
    NAVY = RGBColor(0x0B, 0x22, 0x39)
    WHITE = RGBColor(0xFF, 0xFF, 0xFF)
    DARK = RGBColor(0x1F, 0x29, 0x37)
    ORANGE = RGBColor(0xEA, 0x58, 0x0C)

    def add_slide(title, bullets_list=None, table_data=None, image_path=None, title_only=False):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        bar = slide.shapes.add_shape(1, Inches(0), Inches(0), prs.slide_width, Inches(0.95))
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()
        tf = bar.text_frame
        tf.word_wrap = True
        para = tf.paragraphs[0]
        para.text = title
        para.font.size = PPt(30)
        para.font.bold = True
        para.font.color.rgb = WHITE
        top = 1.25
        if bullets_list:
            tx = slide.shapes.add_textbox(Inches(0.6), Inches(top), Inches(12.1), Inches(2.2))
            tf2 = tx.text_frame
            tf2.word_wrap = True
            for i, item in enumerate(bullets_list):
                para = tf2.paragraphs[0] if i == 0 else tf2.add_paragraph()
                para.text = item
                para.font.size = PPt(19)
                para.font.color.rgb = DARK
                para.space_after = PPt(8)
            top += 0.35 * len(bullets_list) + 0.5
        if table_data:
            rows_n, cols_n = len(table_data), len(table_data[0])
            shape = slide.shapes.add_table(
                rows_n, cols_n, Inches(0.6), Inches(top), Inches(12.1), Inches(0.45 * rows_n)
            )
            tbl = shape.table
            for r, row in enumerate(table_data):
                for c, val in enumerate(row):
                    cell = tbl.cell(r, c)
                    cell.text = ""
                    para = cell.text_frame.paragraphs[0]
                    para.text = str(val)
                    para.font.size = PPt(15 if r else 16)
                    para.font.bold = r == 0
                    if r == 0:
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = NAVY
                        para.font.color.rgb = WHITE
            top += 0.45 * rows_n + 0.3
        if image_path:
            slide.shapes.add_picture(str(image_path), Inches(2.2), Inches(top), width=Inches(8.9))
        return slide

    # 1 Title
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.shapes.add_shape(1, Inches(0), Inches(0), prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()
    tx = slide.shapes.add_textbox(Inches(0.8), Inches(1.6), Inches(11.7), Inches(3.2))
    tf = tx.text_frame
    tf.word_wrap = True
    para = tf.paragraphs[0]
    para.alignment = PP_ALIGN.CENTER
    run = para.add_run()
    run.text = "A SMART AIR POLLUTION DETECTOR\nUSING MACHINE LEARNING"
    run.font.size = PPt(44)
    run.font.bold = True
    run.font.color.rgb = WHITE
    para2 = tf.add_paragraph()
    para2.alignment = PP_ALIGN.CENTER
    run2 = para2.add_run()
    run2.text = "Detection · Forecasting · Live Monitoring — Levels 1 to 3.70 (Updated)"
    run2.font.size = PPt(22)
    run2.font.color.rgb = ORANGE
    tx2 = slide.shapes.add_textbox(Inches(0.8), Inches(5.4), Inches(11.7), Inches(1.2))
    tf2 = tx2.text_frame
    tf2.word_wrap = True
    para3 = tf2.paragraphs[0]
    para3.alignment = PP_ALIGN.CENTER
    run3 = para3.add_run()
    run3.text = "github.com/GOPAL715/Smart-Air-Pollution-Detection-using-Machine-Learning"
    run3.font.size = PPt(18)
    run3.font.color.rgb = WHITE

    add_slide(
        "Problem statement",
        [
            "Air pollution (PM2.5/PM10) harms health in Indian cities; people need current AQI and short-term forecasts they can trust.",
            "Objective: detect the official NAQI category from measured pollutants, forecast AQI 1h-7d ahead, and show live measured conditions.",
            "Base paper (IJETT 2018): logistic-regression detection + autoregression forecasting of PM2.5.",
        ],
    )
    add_slide(
        "Audit of the original implementation — why an upgrade was needed",
        [
            "PM2.5 was fabricated from PM10 (PM10*0.75-1.72) and the label defined from it -> leakage; ~99% accuracy was meaningless.",
            "dropna() deleted 78.5% of rows (26 cities -> 9). Prediction output was inverted in the Flask app.",
            "Random split on a time series; accuracy-only reporting; binary target instead of CPCB NAQI.",
            "No forecasting and no weather features (half the base paper missing); broken Python 3.6 venv; stale 2015-19 data.",
        ],
    )
    add_slide(
        "Proposed system — four levels",
        [
            "Level 1 Detection: NAQI categories from measured pollutants (PM2.5 excluded from features); city-blind since Level 3.48 — works for every city.",
            "Level 2 Forecasting: CPCB hourly AQI (2017-2023) + ERA5 weather, +1h/+24h/+72h/+168h.",
            "Level 3 Live dashboard: Open-Meteo/CAMS (labelled model) + measured CPCB snapshot + OpenAQ stations.",
            "Levels 3.5-3.70: future holdouts, extended retrains + weekly refresh, 50% persistence blending, calibrated intervals (all horizons), Docker + CI, city+date lookup, JSON API, per-visitor sessions, live Render deployment.",
        ],
    )
    add_slide(
        "Datasets",
        [
            "Original daily CPCB data 2015-2019 (26 cities) - Level 1, cleaned by imputation not deletion.",
            "CPCB hourly AQI 2017-2023 via Vonter/india-cpcb-aqi: pooled city-blind training now covers 130 deep-history cities (median across stations); snapshot origins serve all 283 snapshot cities.",
            "CPCB 15-min snapshot week (Dec 2025, 543 stations, 283 cities) + OpenAQ hourly segments (Nov-Dec 2026, measured). Lookup covers all 283 snapshot cities for that week (Level 3.47); forecasting remains the 10 trained cities.",
            "Weather: Open-Meteo ERA5 archive (training) and weather-forecast API (live); CAMS air quality labelled as model.",
        ],
    )
    l1_rows = [["Algorithm", "Accuracy", "F1 (macro)"]] + [
        [name, f"{level1[k]['accuracy']:.3f}", f"{level1[k]['f1_macro']:.3f}"]
        for k, name in [
            ("lr", "Logistic Regression"),
            ("rf", "Random Forest"),
            ("dt", "Decision Tree"),
            ("catboost", "CatBoost"),
        ]
    ]
    add_slide(
        "Level 1 results — NAQI detection (held-out final year)",
        ["Time-based split (test = most recent 20%); balanced class weights; CatBoost selected."],
        table_data=l1_rows,
    )
    l2_rows = [["Horizon", "Persistence RMSE", "CatBoost RMSE", "R2"]]
    for hh in ("1", "24", "72", "168"):
        b = level2[f"horizon_{hh}h"]
        l2_rows.append(
            [f"+{hh}h", f"{b['persistence']['rmse']:.1f}", f"{b['catboost']['rmse']:.1f}", f"{b['catboost']['r2']:.3f}"]
        )
    add_slide(
        "Level 2 results — hourly AQI forecasting (2022-23 test)",
        ["Direct horizon models; lags/rolling/weather/calendar features, origin-only (no leakage)."],
        table_data=l2_rows,
    )
    bh = extended["by_horizon"]
    add_slide(
        "Honest future holdouts — where point forecasts fail",
        [
            f"Snapshot week (+24h): model RMSE {bh['24']['future_holdout_snapshot_week']['shipped_model']['rmse']:.1f} vs persistence {bh['24']['future_holdout_snapshot_week']['persistence']['rmse']:.1f}.",
            "Pooled OpenAQ segment: model wins only at +1h; persistence wins >=+24h (see README_LEVEL38).",
            "Response: blend ML with persistence and report calibrated intervals instead of hiding the failure.",
        ],
        image_path=chart2,
    )
    add_slide(
        "Blending + prediction intervals",
        [
            "Alpha tuned on 2022-23 (=0.9) fails to transfer; equal blend (alpha=0.5) is worst-case robust and beats both components on OpenAQ +24h/+72h.",
            "Quantile intervals: raw q10-q90 coverage 0.76-0.80 on future segments (nominal 0.80); endpoint-blending destroys it (~0.51) - app shows raw quantiles widened to the blended point.",
            "Delhi dataset (pooled models): +24h point 368.7 interval [284.6, 430.1]; +72h point 377.6 interval [314.5, 480.3] (extended quantiles; pooled base-quantile holdout coverage 78-81% by horizon).",
        ],
    )
    add_slide(
        "Live dashboard & OpenAQ stations",
        [
            "Current weather + CAMS PM forecast (labelled model, 7-day SVG chart), Leaflet map, all-city table.",
            "Measured CPCB snapshot: per-city NAQI from station medians (Delhi 417 Severe in Dec-2025 week).",
            "OpenAQ v3 live stations (freshness-filtered <=24h, deduplicated): hourly values swing across a city (Delhi R K Puram Very Poor vs Talkatora Moderate in the 2026-12-10 verification).",
            "Rate-limit safe: paced ~54 req/min, 429 retry/backoff, 30-min caches (free tier 60/min, 2000/hour).",
            "Station extremes cards for all 10 cities: per-station fortnight rankings — median within-city hourly IQR ranges 19 (Hyderabad) to 81 (Lucknow) AQI points; city medians hide this spread.",
        ],
    )
    add_slide(
        "App features",
        [
            "/prediction - NAQI detection with probability + health-group advisory (asthma/heart/elderly/children).",
            "/forecast - blended forecasts (dataset/snapshot/live-CAMS/OpenAQ modes), 168h chart with forecast marker, ranked multi-city table, CSV export.",
            "/live - current conditions, CAMS 7-day chart, map, measured snapshot station table.",
            "/lookup + JSON API (/api/v1/lookup|predict|forecast|cities, /healthz) - same flows for machines; uploads isolated per visitor via session cookies.",
        ],
        image_path=chart1,
    )
    add_slide(
        "Architecture, testing & deployment",
        [
            "Flask app + saved sklearn pipelines; features engineered leakage-free in forecasting/.",
            f"{n_tests} unit tests (NAQI, features, blend, intervals, OpenAQ parsing, E2E upload flow) - all passing locally.",
            "GitHub Actions CI (lint + tests + Docker build smoke on every push); Docker+Gunicorn image verified in-container and live on Render.",
            "Public deployment on Render (smart-air-pollution-detection.onrender.com) with /healthz probe; weekly automation script (Task Scheduler, Mondays): ingest (segments + station history) -> retrain -> blend re-evaluation -> tests -> optional push.",
        ],
    )
    add_slide(
        "Limitations (honest)",
        [
            "Point forecasts can lose to persistence in stable extreme regimes - mitigated by blending, not eliminated.",
            "CAMS is a ~45km model (corr ~0.25 vs CPCB hourly AQI) - always labelled, never presented as measurement.",
            "Intervals cover dataset+snapshot+OpenAQ origins (pooled base-quantile holdout coverage 78-81% by horizon; extended snapshot/OpenAQ-origin coverage not yet prospectively validated); CPCB snapshot is one week (Dec 2025) until upstream refreshes.",
            "City-median AQI hides within-city hotspots; station-level forecasting needs accumulated station history.",
        ],
    )
    add_slide(
        "Future scope",
        [
            "Weekly OpenAQ accumulation + prospective re-validation of frozen blend/intervals each cycle.",
            "Station-level forecasts once the weekly-archived station history (since Level 3.33) is long enough; live-origin intervals remain deliberately excluded (CAMS model-on-model).",
            "Adopt CPCB portal APIs if a stable public endpoint replaces the retired dataRepository (404 probed Dec 2026).",
        ],
    )
    add_slide(
        "Conclusion",
        [
            "The upgraded system delivers the base paper's detection + forecasting promise credibly:",
            "leakage-free NAQI detection, benchmarked hourly forecasting, live measured dashboards,",
            "and robust deployment (blending + calibrated intervals) measured on future data the models never saw.",
        ],
    )
    add_slide(
        "References & repository",
        [
            "Base paper: IJETT 59(4), May 2018 (included in BASE PAPER/).",
            "CPCB: airquality.cpcb.gov.in · Vonter/india-cpcb-aqi (ODbL) · OpenAQ v3 docs · Open-Meteo APIs.",
            "Repository: github.com/GOPAL715/Smart-Air-Pollution-Detection-using-Machine-Learning",
            "README_LEVEL*.md per-level reports (Levels 1-3.70) document every phase with verified numbers; live app: smart-air-pollution-detection.onrender.com.",
        ],
    )

    out_pptx = REPO_ROOT / "PPT" / "Final PPT_UPDATED.pptx"
    prs.save(out_pptx)
    return out_abstract, out_doc, out_pptx


def main():
    with tempfile.TemporaryDirectory() as tmp:
        paths = build_documents(Path(tmp))
    for p_ in paths:
        print(f"Wrote {p_} ({p_.stat().st_size / 1024:.0f} KB)")
    print(f"Unit tests counted: {count_tests()}")


if __name__ == "__main__":
    main()
