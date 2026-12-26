"""Air Pollution Detector — Level 1 corrected Flask app.

What was fixed vs. the original TK123941 code:
- Real measured PM2.5 is used (never PM10*0.75-1.72), and PM2.5 is excluded
  from model features to avoid target leakage (NAQI is computed from it).
- dropna() data loss (78.5% of rows, 17/26 cities) replaced by per-city
  median imputation in ml_pipeline.preprocess_dataframe.
- Target is the official CPCB NAQI category (Good..Severe), not binary >115.
- Train/test split is by time, not random shuffle.
- Models are SAVED pipelines (preprocess + classifier) loaded for prediction;
  the old code retrained a DecisionTree on every prediction request and
  printed its result INVERTED (0 as "High Pollution").
- Duplicate NO2 form field in prediction.html removed; city selected by name.
- Level 3.23: JSON API (/healthz, /api/v1/lookup, /api/v1/predict, /api/v1/cities),
  security headers, cached Level-1 pipeline loading, secure-by-default debug flag.
- Level 3.24: forecast computation extracted to _run_forecast() shared by /forecast
  and GET /api/v1/forecast; module-level FORECAST_MODE_NOTES/FORECAST_HORIZONS.
- Level 3.25: upload/train state is per-visitor (server-side, cookie-token keyed)
  instead of one global STATE shared by everybody; session pipeline wins on /prediction.
- Level 3.29: snapshot-mode forecasts gain 80% prediction intervals (extended quantiles,
  all horizons) with an explicit coverage caveat; live/OpenAQ origins remain interval-free.
- Level 3.31: OpenAQ-mode forecasts gain the same intervals (same caveat pattern);
  live CAMS origins remain interval-free (model-on-model uncertainty would mislead).
- Level 3.43: dead legacy `index.html` nav links fixed (4 templates), friendly 404
  handler (JSON for /api/*), and a 204 favicon route.
- Level 3.44: 16 MB upload cap (MAX_CONTENT_LENGTH) with a friendly 413 handler,
  bounding upload memory on the 512 MB worker.
- Level 3.47: lookup covers every CPCB-snapshot city (283) for the snapshot week;
  forecast/dashboard remain the 10 trained/coordinate cities (honestly scoped).
- Level 3.48: served Level-1 detector is now city-blind (no City feature;
  model.joblib replaced after beating the city-aware model on both evaluations),
  so detection works for every city; prediction form lists all lookup cities.
- Level 3.50: pooled city-blind forecasters trained on 130 deep-history cities
  (dataset mode via per-city tails; snapshot mode for all 283 snapshot cities via
  snapshot-met weather); forecast city validation is now mode-aware.
- Level 3.52: pooled base quantiles trained + honest coverage measured; interval
  notes quote pooled holdout coverage instead of city-aware-era references.
- Level 3.54: entire UI rewritten -- shared base template + hand-rolled app.css
  design system replacing the FreeHTML5/Bootstrap-3 chrome on all 9 pages;
  SVG chart palette recoloured for the light theme.
- Level 3.55: dark mode -- persisted toggle (OS preference default, no-flash
  head init), CSS-variable dark palette incl. AQI category colours and SVG
  chart class overrides.
- Level 3.56: home top-cities snapshot strip, AQI severity meters on result
  cards, category-accent borders, zebra tables (UI polish pass).
- Level 3.57: Lighthouse a11y fixes on the rewritten UI -- button contrast
  variables (dark primary was 4.10:1, hover 2.14:1), in-prose link underlines,
  theme-toggle accessible name contains its visible label, enlarged Leaflet
  marker hit areas, solid focus outline.
- Level 3.58: /robots.txt + /sitemap.xml (were 404s hit by every crawler),
  inline SVG favicon asset, theme-color metas.
- Level 3.59: live-map tiles switched off tile.openstreetmap.org (403
  "Access blocked" policy blocks seen in QA; CARTO free tiles now require an
  API key) to theme-aware Esri Canvas basemaps (World_Light/Dark_Gray_Base
  chosen from data-theme, {z}/{y}/{x} order); CSP img/connect hosts updated.
- Level 3.60: static-asset cache-busting (?v=LEVEL_VERSION via context
  processor -- unversioned app.css was cached 12h across deploys); Leaflet
  JS deferred (init on DOMContentLoaded) + preconnect to the Esri tile host.
- Level 3.61: live-map pins clustered (MarkerCluster, plain-marker fallback)
  -- overlapping dense-cluster hit boxes were the last Lighthouse target-size
  failure on /live; pin hit-area CSS scoped to img markers, 44px cluster badges.
- Level 3.62: gzip response compression (stdlib, Accept-Encoding aware,
  >=1 KB text-like bodies; ETag weakened per encoding). Pre-flight recheck:
  weekly task Ready for Mon 2026-12-14 07:00; Docker CI unverifiable locally
  (no gh CLI on this machine).
- Level 3.63: security headers round 2 -- env-gated HSTS (same
  FLASK_SECURE_COOKIES gate as Secure cookies; render.yaml sets it), CSP
  Google Fonts hosts removed (no template loads webfonts since the 3.54
  rewrite; system font stack only).
- Level 3.64: /live stages (dashboard, all-cities, snapshot, OpenAQ) run
  concurrently -- cold load was 5.8s serial (warm-cache); OpenAQ's global
  pacing lock keeps the quota safe under overlap. Per-stage errors
  unchanged. OpenAQ latest-table candidates capped at max_locations
  (was 2x): each fetch pays the 1.1s pacing slot, so 24 candidates floored
  a truly cold load at ~26s (measured 27.2s once the disk cache expired).
- Level 3.65: orphaned legacy FreeHTML5 static bundle deleted (sass
  sources, jQuery-era js, icomoon/bootstrap fonts, demo images, legacy css:
  2.28 MB -> the 2 files templates actually use, app.css + favicon.svg).
  Guarded by a template-reference scan test.
- Level 3.66: unwanted pipeline UI removed -- Upload/View/Preprocess/Model
  pages, nav entries, routes and the per-visitor session/upload machinery
  deleted (Detect supersedes the step flow); Forecast Export CSV and Live
  Refresh buttons + handlers removed. Nav is now Home/Lookup/Detect/
  Forecast/Live Dashboard (+ dark-mode toggle). 16 MB POST cap kept.
- Level 3.67: live basemap swap on theme toggle (Esri light/dark layer
  exchanged without reload) + complete reduced-motion CSS (transitions and
  animations off, not just smooth scroll).
- Level 3.68: layout overhaul -- 1240px shell, no-wrap header (toggle no
  longer drops to a second row), growing form fields, two-column split
  rows for lookup/forecast result data, wider home cards, taller map.
- Level 3.69: mobile header -- theme toggle moved out of <nav> into the
  header flex row (brand+toggle row 1, scrollable links row 2 at <=980px);
  .field flex-basis guard at <=720px. Home performance trace: 0 long tasks.
- Level 3.70: print stylesheet (chrome/forms/map hidden, light-on-white
  variables even from dark mode incl. SVG chart classes, unbroken cards,
  expanded scroll tables). Station-history audit: still 1 cycle/city.
- Level 3.71: OpenAQ latest-table stale-while-revalidate -- disk rows aged
  30min-2h are served instantly while a single-flight background thread
  refetches (atomic disk write, process-cache entry popped on completion);
  older/absent caches still fetch synchronously.
- Level 3.72: Detect numeric inputs are type=number (min=0, step=any,
  inputmode=decimal) instead of free text. Full re-audit on current build:
  all 5 pages 100/100/100; /live trace 0 long tasks (max 42.7ms).
- Level 3.73: fetch_city_live fetches weather+air-quality concurrently
  (2-thread pool, weather error precedence unchanged) -- the last serial
  network pair on the /live critical path.
- Level 3.74: build_live_frame fetches CAMS + weather histories
  concurrently (CAMS error precedence unchanged) -- same pattern for the
  forecast live-mode origin builder.
- Level 3.75: lookup fetches the day's weather concurrently with the
  snapshot->OpenAQ->CAMS fallback chain (submitted up-front only when
  coords+past/today mean it will be used; error paths never wait for it).
- Level 3.76: post-declutter sweep -- operational files (weekly script,
  Dockerfile, CI workflows, render.yaml, DEPLOY.md) verified free of
  removed-route references (guard test); docs-generator present-tense
  upload/CSV-export/session prose corrected; docker example tags -> latest.
- Level 3.77: Cache-Control: private, no-cache on HTML pages (API/healthz
  remain no-store) so shared caches cannot serve stale per-request result
  pages. (OpenAQ location pagination investigated for parallel fetch and
  deliberately left sequential: the 1.1s pacing lock serializes starts
  anyway and prefetching wastes quota slots on short totals.)
- Level 3.78: subresource integrity (sha384, computed from the pinned CDN
  bytes) + crossorigin=anonymous on all four unpkg Leaflet/MarkerCluster
  assets loaded by /live.
- Level 3.79: three-way theme (Light/Dark/Auto-follows-OS) -- persisted
  preference with live OS-change handling, CSS-span toggle labels driven by
  data-theme-mode (no flash), theme-color metas following the resolved
  theme, map basemap swaps on toggle clicks and OS changes alike.
- Level 3.80: CSP script nonces -- per-request nonce (before_request +
  context processor) on all three inline scripts; script-src drops
  'unsafe-inline' (style-src keeps it for Leaflet inline styles).
- Level 3.81: bounded upstream timeouts on request paths (Open-Meteo pair
  15s/attempt, live-frame histories 20s, ERA5 weather 15s) so a hung
  upstream degrades gracefully instead of stalling the single worker past
  proxy timeouts; forced-colors (High Contrast) CSS support.
- Level 3.82: snapshot-frame weather fetch overlaps aggregation compute
  (dates from a cheap raw slice; measured aggregation 0.6-0.9s vs weather
  0.7s); OpenAQ client timeout 90s -> 30s.
- Level 3.83: ranked multi-city forecast table cached per (mode, horizon)
  -- warm dataset forecasts measured ~2.0s dominated by recomputing the
  identical 130-city ranking per POST. Home lookup form preselects Delhi.
- Level 3.84: theme toggle is symbol-only -- inline SVG sun/moon/monitor
  glyphs (currentColor) instead of text labels; mode conveyed by glyph +
  dynamic aria-label/title tooltip ("Theme: Auto -- toggle dark mode").
- Level 3.85: worldwide detection -- geocode any city/town/village (or
  lat,lon) to coordinates, then OpenAQ measured stations combined by a new
  inverse-distance-weighted algorithm, CAMS fallback; new lookup "place"
  path (page + API ?place=), Detect city is free text with datalist
  suggestions (the shipped model is city-blind).
- Level 3.86: worldwide forecast -- live/openaq modes accept any place
  (page Place field + API ?place=) via coordinates-generalised frame
  builders; dataset/snapshot remain India-trained with a clear rejection.
- Level 3.87: worldwide live dashboard -- ?place= geocodes any place for
  the weather/CAMS dashboard and nearby OpenAQ stations (coords fetchers
  + SWR latest-table generalised); the 10-city table/map stay the overview.
- Level 3.88: place marker on the dashboard map -- the geocoded place joins
  the overview map (fitBounds spans it) with its live PM2.5/temp popup.
- Level 3.89: friendly OpenAQ auth/quota error on the dashboard (401/403 ->
  "key rejected / quota exhausted" guidance instead of a raw HTTP error).
- Level 3.90: global IDW lookup fetches only the 4 nearest OpenAQ locations
  (far stations carry negligible 1/d^2 weight) -- halving worst-case paced
  sensor-fetch latency vs the 8-location median path.
- Level 3.91: US EPA AQI alongside NAQI on worldwide results -- 2024 EPA
  breakpoints (verified against the Federal Register table) with EPA
  truncation rules and µg/m³->ppm/ppb conversions, from daily medians.
- Level 3.92: CI fix -- model loading degrades gracefully (503) when the
  pickle's library (catboost) is absent instead of 500ing; this was the
  GitHub Actions test-job failure (light env never installs catboost).
"""
import gzip
import json
import os
import secrets
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, Response, g, jsonify, render_template, request, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from aqi import CATEGORIES, HEALTH_ADVISORY, NAQI_POLLUTANTS, SENSITIVE_GROUPS, advisory_for, compute_aqi
from ml_pipeline import FEATURES, NUMERIC_FEATURES

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
LAST_MODEL = MODEL_DIR / "last_model.joblib"
DEFAULT_MODEL = MODEL_DIR / "model.joblib"
FORECAST_MODEL_DIR = BASE_DIR / "models_forecast"
HOURLY_DATA = DATA_DIR / "hourly_city_aqi_weather.csv.gz"
CITIES_TAIL_DIR = DATA_DIR / "cities_tail"  # Level 3.50: per-training-city serving tails
_FORECAST_CACHE = {}

webapp = Flask(__name__)
# Level 3.44 (kept at 3.66): bound every POST body on the 512 MB worker;
# oversize requests get the friendly 413 handler below instead of a bare error.
webapp.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
LEVEL_VERSION = "3.92"

# Level 3.63: HSTS only on HTTPS deployments (same gate as Secure cookies).
_HSTS_ENABLED = os.environ.get("FLASK_SECURE_COOKIES", "0") == "1"


@webapp.before_request
def _set_csp_nonce():
    """Set a CSP nonce and reject oversized requests before route handling."""
    max_length = webapp.config.get("MAX_CONTENT_LENGTH")
    if max_length is not None and request.content_length is not None:
        if request.content_length > max_length:
            raise RequestEntityTooLarge()

    g.csp_nonce = secrets.token_hex(16)


@webapp.context_processor
def _inject_asset_version():
    """Level 3.60: ?v=<level> cache-busting for static assets (see base.html).
    Level 3.80: also exposes the request's CSP nonce to inline scripts."""
    nonce = getattr(g, "csp_nonce", None)
    if not nonce:
        nonce = g.csp_nonce = secrets.token_hex(16)
    return {"asset_version": LEVEL_VERSION, "nonce": nonce}


class ForecastUnavailable(Exception):
    """Model/forecast could not be served; str() is user-facing, .status the API HTTP code."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def _load_cached_model(path):
    """Load a joblib pipeline into _FORECAST_CACHE, evicting oldest beyond 3 models.

    Render's free tier caps RAM at 512 MB and each unpickled CatBoost pipeline
    costs tens of MB; unbounded caching across horizons/modes OOM-killed the
    worker (observed 502s). Cap keeps at most the 3 most recent pipelines.

    Level 3.92: a pickle whose classes need an absent library (e.g. CatBoost
    in the light CI/production-light env) raises ForecastUnavailable(503)
    instead of a raw ImportError 500.
    """
    if path not in _FORECAST_CACHE:
        try:
            loaded = joblib.load(path)
        except (ImportError, ModuleNotFoundError) as exc:
            raise ForecastUnavailable(
                "Saved model could not be loaded on this server (missing ML library, e.g. catboost). "
                "Install requirements.txt in the full environment.", status=503) from exc
        model_keys = [k for k in _FORECAST_CACHE if str(k).endswith(".joblib")]
        while len(model_keys) >= 3:
            del _FORECAST_CACHE[model_keys.pop(0)]
        _FORECAST_CACHE[path] = loaded
    return _FORECAST_CACHE[path]


_HOME_TOP_CACHE = None


def _home_top_cities():
    """Homepage snapshot strip data (Level 3.56): committed JSON, loaded once."""
    global _HOME_TOP_CACHE
    if _HOME_TOP_CACHE is None:
        try:
            _HOME_TOP_CACHE = json.loads((DATA_DIR / "home_top_cities.json").read_text(encoding="utf-8"))
        except Exception:
            _HOME_TOP_CACHE = {}
    return _HOME_TOP_CACHE


def load_saved_pipeline():
    # Saved file (last_model.joblib if present, else committed model.joblib)
    # through the bounded cache (Level 3.23). Level 3.66: the web training
    # flow (per-visitor session pipelines) was removed with the Model page.
    for path in (LAST_MODEL, DEFAULT_MODEL):
        if path.exists():
            try:
                return _load_cached_model(path)
            except ForecastUnavailable:
                continue  # unloadable in this env: try the next saved file, else None
    return None


def _day_of_week(ts):
    """Weekday (Mon=0) across pandas versions: dayofweek deprecated in pandas 3, day_of_week new in 2.2."""
    try:
        return ts.day_of_week
    except AttributeError:
        return ts.dayofweek


def _predict_category(pipeline, row):
    """Run a saved Level-1 pipeline on one feature row (shared by /prediction and the JSON API).

    Returns (category_name, confidence|None). CatBoost pipelines return a 2-D array
    from predict(); ravel() handles every model type.
    """
    features = pd.DataFrame([row])[FEATURES]
    category_idx = int(np.asarray(pipeline.predict(features)).ravel()[0])
    probability = None
    if hasattr(pipeline, "predict_proba"):
        try:
            probability = float(pipeline.predict_proba(features)[0][category_idx])
        except Exception:
            probability = None
    return CATEGORIES[category_idx], probability


@webapp.after_request
def _security_headers(response):
    """Level 3.23 hardening: clickjacking/MIME-sniffing/referrer leaks + a CSP that
    allows exactly what the templates load (Leaflet + Esri tiles on /live, inline
    scripts/styles; Google Fonts hosts dropped at 3.63 -- no template uses webfonts,
    fonts are the system stack). HSTS added on HTTPS deployments (3.63).
    script-src carries a per-request nonce since 3.80 (no unsafe-inline for
    scripts; style-src keeps it for Leaflet's inline styles)."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{getattr(g, 'csp_nonce', '')}' https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://unpkg.com; "
        "font-src 'self'; "
        "img-src 'self' data: https://unpkg.com https://server.arcgisonline.com; "
        "connect-src 'self' https://server.arcgisonline.com; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    if _HSTS_ENABLED:
        response.headers.setdefault("Strict-Transport-Security",
                                    "max-age=31536000; includeSubDomains")
    if request.path.startswith("/api/") or request.path == "/healthz":
        response.headers.setdefault("Cache-Control", "no-store")
    elif (response.mimetype or "").startswith("text/html"):
        # Level 3.77: HTML result pages are computed per request (city/date/
        # mode); keep shared caches from serving one visitor a stale page.
        response.headers.setdefault("Cache-Control", "private, no-cache")
    return response


_COMPRESSIBLE_MIMES = {"application/json", "application/xml", "image/svg+xml"}


@webapp.after_request
def _gzip_response(response):
    """Level 3.62: gzip text-like bodies >= 1 KB when the client accepts it
    (home HTML 18.5->4.7 KB, app.css 12.4->3.8 KB, cities JSON 8.2->1.9 KB)."""
    accepted = {p.split(";")[0].strip().lower()
                for p in request.headers.get("Accept-Encoding", "").split(",")}
    if "gzip" not in accepted:
        return response
    if response.headers.get("Content-Encoding"):
        return response
    mime = response.mimetype or ""
    if not (mime.startswith("text/") or mime in _COMPRESSIBLE_MIMES):
        return response
    if response.direct_passthrough:
        # Static files stream via a file iterator. Consume it once, only for
        # small known-size bodies (all our statics are far below 1 MB); the
        # size gate runs BEFORE consuming so we never strand an empty body.
        clen = response.content_length
        if clen is None or not 1024 <= clen <= 1_048_576:
            return response
        body = b"".join(response.response)
    else:
        body = response.get_data()
        if len(body) < 1024:
            return response
    gz = gzip.compress(body, compresslevel=6, mtime=0)
    response.set_data(gz)
    response.direct_passthrough = False
    response.headers["Content-Encoding"] = "gzip"
    response.headers["Content-Length"] = str(len(gz))
    response.headers.add("Vary", "Accept-Encoding")
    etag, _weak = response.get_etag()
    if etag:
        response.set_etag(etag + "-gzip", weak=True)
    return response


@webapp.errorhandler(413)
def _too_large(exc):
    """Level 3.44: friendly rejection for oversize requests (see MAX_CONTENT_LENGTH)."""
    if request.path.startswith("/api/"):
        return jsonify({"error": "Request too large (maximum 16 MB)."}), 413
    from forecasting.cities import LOOKUP_CITIES
    today_str = pd.Timestamp.now(tz="Asia/Kolkata").date().isoformat()
    return render_template("lookup.html", cities=LOOKUP_CITIES, selected_city="Delhi",
                           selected_date=today_str,
                           msg="Request too large: maximum size is 16 MB. "
                               "Please submit a smaller request."), 413


@webapp.route("/favicon.ico")
def favicon():
    """Level 3.43: browsers request this unconditionally; 204 avoids a noisy 404."""
    return Response(status=204)


@webapp.route("/robots.txt")
def robots_txt():
    """Level 3.58: crawlers request this unconditionally (was a noisy 404)."""
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /api/",
        f"Sitemap: {url_for('sitemap_xml', _external=True)}",
        "",
    ]
    return Response("\n".join(lines), mimetype="text/plain")


_SITEMAP_PAGES = [
    ("/", "weekly", "1.0"),
    ("/lookup", "weekly", "0.9"),
    ("/forecast", "weekly", "0.8"),
    ("/live", "daily", "0.8"),
    ("/prediction", "monthly", "0.7"),
]


@webapp.route("/sitemap.xml")
def sitemap_xml():
    """Level 3.58: public GET pages for search engines (absolute URLs)."""
    base = request.host_url.rstrip("/")
    urls = "".join(
        f"<url><loc>{base}{path}</loc><changefreq>{freq}</changefreq>"
        f"<priority>{prio}</priority></url>"
        for path, freq, prio in _SITEMAP_PAGES)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f"{urls}</urlset>")
    return Response(xml, mimetype="application/xml")


@webapp.errorhandler(404)
def _not_found(exc):
    """Level 3.43: friendly 404 -- JSON for /api/*, the lookup page (with message) otherwise."""
    if request.path.startswith("/api/"):
        return jsonify({"error": f"Not found: {request.path}"}), 404
    from forecasting.cities import LOOKUP_CITIES
    today_str = pd.Timestamp.now(tz="Asia/Kolkata").date().isoformat()
    return render_template("lookup.html", cities=LOOKUP_CITIES, selected_city="Delhi",
                           selected_date=today_str,
                           msg=f"Page not found: {request.path} — use the lookup below or the navigation above."), 404


@webapp.route("/")
def index():
    from forecasting.cities import LOOKUP_CITIES
    today_str = pd.Timestamp.now(tz="Asia/Kolkata").date().isoformat()
    return render_template("index.html", cities=LOOKUP_CITIES, today_date=today_str,
                           selected_city="Delhi", top_cities=_home_top_cities())


@webapp.route("/lookup", methods=["GET", "POST"])
def lookup():
    """Level 3.21: the simple path -- user gives only city + date, system fetches everything.
    Level 3.47: any LOOKUP_CITIES city works (283 snapshot cities for snapshot-week dates;
    the 10 coordinate cities keep OpenAQ/CAMS fallbacks outside that week)."""
    from forecasting.cities import LOOKUP_CITIES
    from forecasting.lookup import build_lookup, build_lookup_global

    today_str = pd.Timestamp.now(tz="Asia/Kolkata").date().isoformat()
    city = request.values.get("city", "Delhi")
    date_str = request.values.get("date", today_str)
    place = (request.values.get("place") or "").strip()  # Level 3.85: worldwide form
    if city not in LOOKUP_CITIES:
        city = "Delhi"
    if request.method != "POST":
        return render_template("lookup.html", cities=LOOKUP_CITIES, selected_city=city,
                               selected_date=date_str)
    try:
        result = build_lookup_global(place, date_str) if place else build_lookup(city, date_str)
    except (ValueError, LookupError) as exc:
        return render_template("lookup.html", cities=LOOKUP_CITIES, selected_city=city,
                               selected_date=date_str, msg=str(exc))
    return render_template("lookup.html", cities=LOOKUP_CITIES, selected_city=city,
                           selected_date=date_str, result=result)


@webapp.route("/prediction", methods=["GET", "POST"])
def prediction():
    from forecasting.cities import LOOKUP_CITIES

    if request.method != "POST":
        return render_template("prediction.html", cities=LOOKUP_CITIES)
    pipeline = load_saved_pipeline()
    if pipeline is None:
        return render_template("prediction.html", cities=LOOKUP_CITIES,
                               msg="No trained model found. Run train.py first.")
    try:
        date_value = request.form.get("date") or pd.Timestamp.today().strftime("%Y-%m-%d")
        parsed_date = pd.to_datetime(date_value)
        row = {"City": request.form["city"],
               "month": parsed_date.month, "dayofweek": _day_of_week(parsed_date)}
        for field in NUMERIC_FEATURES:
            if field in ("month", "dayofweek"):
                continue
            row[field] = float(request.form[field])
    except (KeyError, ValueError) as exc:
        return render_template("prediction.html", cities=LOOKUP_CITIES,
                               msg=f"Please fill every field with a valid number/date (problem: {exc}).")
    category, probability = _predict_category(pipeline, row)
    msg = f"Predicted AQI Category: {category}"
    if probability is not None:
        msg += f" (confidence {probability * 100:.1f}%)"
    return render_template("prediction.html", cities=LOOKUP_CITIES, msg=msg, category=category,
                           advisory=HEALTH_ADVISORY[category])


FORECAST_HORIZONS = (1, 24, 72, 168)

FORECAST_MODE_NOTES = {
    "dataset": "Origin: last hour of the CPCB 2017-2023 training dataset (measured AQI + ERA5 weather).",
    "snapshot": "Origin: last hour of the CPCB measured snapshot week (2026-01-01 IST; city-median AQI from station readings + ERA5 weather), forecast with the Level-3.7 extended model (retrained incl. that week; see README_LEVEL36/37 for the future-holdout evaluation of the shipped model). Freshest measured origin available without an API key.",
    "live": "EXPERIMENTAL live mode: origin is the current hour; features are CAMS-model AQI (last 14 days, ~45 km grid) + live weather history. Validation vs CPCB over the snapshot week: correlation ~0.25, RMSE ~107-119 AQI (Delhi/Mumbai) -- indicative demo only, prefer snapshot mode for measured forecasts.",
    "openaq": "Measured ground stations via OpenAQ v3 (requires OPENAQ_API_KEY): last 14 days of hourly measurements near the city aggregated to city-hour median AQI + live weather history. Origin is the latest OpenAQ hour.",
}


def _run_forecast(city, mode, horizon, group="general", coords=None):
    """Level 3.24: shared forecast computation behind /forecast (HTML) and GET /api/v1/forecast.

    Assumes city/horizon/mode already validated by the caller. Raises ForecastUnavailable
    (503 model missing, 502 origin data build failed, 404 no usable history) with the same
    user-facing messages as the old inline view branches. Returns core results; page-only
    extras (chart, multi-city table) stay in the HTML view.
    """
    from forecasting.features import FEATURES as FORECAST_FEATURES
    from forecasting.features import add_forecast_features, category_for_aqi

    model_path = FORECAST_MODEL_DIR / f"forecast_model_h{horizon}.joblib"
    if mode == "snapshot":
        # Deployment model for the snapshot origin: retrained on extended measured
        # history (incl. the snapshot week itself; its +24h target is beyond training).
        extended_path = FORECAST_MODEL_DIR / f"forecast_model_h{horizon}_extended.joblib"
        if extended_path.exists():
            model_path = extended_path
    if not model_path.exists():
        raise ForecastUnavailable(
            "Forecast model not found. Run: python -m forecasting.train_forecast", status=503)
    if model_path not in _FORECAST_CACHE:
        _load_cached_model(model_path)
    pipeline = _FORECAST_CACHE[model_path]
    # Level 3.9: equal blend with persistence (alpha=0.5). Alpha tuned on the
    # 2022-23 test segment (0.9) did not transfer to future segments, whereas
    # 0.5 is near-best on every evaluated segment -- see README_LEVEL39.md.
    from forecasting.blend import BlendedForecaster
    pipeline = BlendedForecaster(pipeline, alpha=0.5)
    blend_note = ("Forecast = 0.5 x ML model + 0.5 x persistence (current AQI). "
                  "Equal blending was the robust choice across all evaluated regimes "
                  "(README_LEVEL39); a past-tuned alpha=0.9 did not transfer.")
    try:
        if mode == "snapshot":
            cache_key = f"snapshot_frame:{city}"
            if cache_key not in _FORECAST_CACHE:
                from forecasting.live_forecast import build_snapshot_frame
                _FORECAST_CACHE[cache_key] = build_snapshot_frame(city)
            city_rows = _FORECAST_CACHE[cache_key]
        elif mode == "live":
            # Level 3.86: coords set => worldwide place (live/openaq modes only).
            frame_key = f"geo:{coords[0]:.4f},{coords[1]:.4f}" if coords else city
            cache_key = f"live_frame:{frame_key}"
            cached = _FORECAST_CACHE.get(cache_key)
            if cached is None or (time.monotonic() - cached[0]) >= 1800:
                if coords:
                    from forecasting.live_forecast import build_live_frame_coords
                    _FORECAST_CACHE[cache_key] = (time.monotonic(),
                                                  build_live_frame_coords(coords[0], coords[1], city))
                else:
                    from forecasting.live_forecast import build_live_frame
                    _FORECAST_CACHE[cache_key] = (time.monotonic(), build_live_frame(city))
            city_rows = _FORECAST_CACHE[cache_key][1]
        elif mode == "openaq":
            frame_key = f"geo:{coords[0]:.4f},{coords[1]:.4f}" if coords else city
            cache_key = f"openaq_frame:{frame_key}"
            cached = _FORECAST_CACHE.get(cache_key)
            if cached is None or (time.monotonic() - cached[0]) >= 1800:
                if coords:
                    from forecasting.openaq import build_openaq_frame_coords
                    _FORECAST_CACHE[cache_key] = (time.monotonic(),
                                                  build_openaq_frame_coords(coords[0], coords[1], city))
                else:
                    from forecasting.openaq import build_openaq_frame
                    _FORECAST_CACHE[cache_key] = (time.monotonic(), build_openaq_frame(city))
            city_rows = _FORECAST_CACHE[cache_key][1]
        else:
            # Level 3.50: dataset origins come from per-city trailing files for the
            # pooled training cities (memory-safe); the legacy 10-city file is the
            # fallback if a tail is missing.
            tail_path = CITIES_TAIL_DIR / f"{city}.csv.gz"
            if tail_path.exists():
                cache_key = f"city_tail:{city}"
                if cache_key not in _FORECAST_CACHE:
                    _FORECAST_CACHE[cache_key] = pd.read_csv(tail_path, parse_dates=["Timestamp"])
                city_rows = _FORECAST_CACHE[cache_key]
            else:
                from forecasting.cities import FORECAST_CITIES
                if city not in FORECAST_CITIES:
                    raise ForecastUnavailable(
                        f"No dataset history for {city} (dataset mode covers the training cities).",
                        status=404)
                if "hourly" not in _FORECAST_CACHE:
                    # float32/category dtypes: halves cached-dataset RAM (512MB free-tier survival)
                    _hourly_dtypes = {"City": "category",
                                      **{c: "float32" for c in ["AQI", "stations_reporting", "temp_c", "humidity_pct",
                                                                "wind_speed_kph", "wind_direction_deg", "pressure_hpa",
                                                                "precipitation_mm"]}}
                    _FORECAST_CACHE["hourly"] = pd.read_csv(HOURLY_DATA, parse_dates=["Timestamp"], dtype=_hourly_dtypes)
                city_rows = _FORECAST_CACHE["hourly"][_FORECAST_CACHE["hourly"]["City"] == city]
    except Exception as exc:
        raise ForecastUnavailable(
            f"{mode} data could not be built ({exc}). Try snapshot mode.", status=502) from exc
    featured = add_forecast_features(city_rows, horizon=horizon)
    usable = featured[featured["AQI_current"].notna()]
    if usable.empty:
        raise ForecastUnavailable(
            f"No usable AQI history found for {city} in {mode} mode.", status=404)
    last = usable.iloc[[-1]]
    predicted = float(np.clip(np.asarray(pipeline.predict(last[FORECAST_FEATURES]), dtype=float).ravel()[0], 0, None))
    category = category_for_aqi(predicted)
    # Level 3.12: 80% prediction interval from raw CatBoost quantiles widened to
    # include the blended point (endpoint-blending quantiles with persistence
    # destroys coverage: 0.51 vs raw 0.76-0.80 -- see README_LEVEL312).
    # Level 3.29: also shown for snapshot origins (preferred measured mode) using
    # the extended quantiles, with an explicit caveat in the note: quoted coverage
    # comes from dataset-origin future segments; snapshot-origin coverage has not
    # been prospectively validated (extended snapshot-week coverage is in-sample).
    # Level 3.31: OpenAQ origins join on the same terms (their extended-quantile
    # segment coverage is likewise in-sample). Live (CAMS) origins remain
    # interval-free: quantifying model-on-model uncertainty would mislead.
    interval, interval_note = None, None
    if mode in ("dataset", "snapshot", "openaq") and horizon in FORECAST_HORIZONS:
        try:
            from forecasting.blend import blend_interval
            q_models = {}
            used_extended_quantiles = False
            for qname in ("q10", "q90"):
                qpath = FORECAST_MODEL_DIR / f"forecast_model_h{horizon}_{qname}.joblib"
                qpath_ext = FORECAST_MODEL_DIR / f"forecast_model_h{horizon}_{qname}_extended.joblib"
                if qpath_ext.exists():
                    qpath, used_extended_quantiles = qpath_ext, True
                if qpath.exists():
                    if qpath not in _FORECAST_CACHE:
                        _load_cached_model(qpath)
                    q_models[qname] = float(np.asarray(_FORECAST_CACHE[qpath].predict(last[FORECAST_FEATURES]), dtype=float).ravel()[0])
            if len(q_models) == 2:
                lo, hi = blend_interval(float(last["AQI_current"].iloc[0]), q_models["q10"], q_models["q90"],
                                        alpha=1.0, point=predicted)
                interval = (round(lo, 1), round(hi, 1))
                # Level 3.52: prefer pooled-quantile coverage evidence (honest base-quantile
                # holdouts from quantile_pooled_evaluation.json) over the city-aware-era
                # quantile_evaluation.json ranges.
                pooled_entry = None
                pooled_path = FORECAST_MODEL_DIR / "quantile_pooled_evaluation.json"
                if pooled_path.exists():
                    try:
                        pooled_entry = json.loads(pooled_path.read_text()).get("by_horizon", {}).get(str(horizon))
                    except Exception:
                        pooled_entry = None
                if pooled_entry:
                    base_cov = pooled_entry["time_split_pooled_base"]["coverage"]
                    snap_cov = pooled_entry["snapshot_week_base"]["coverage"]
                    interval_note = (f"Pooled quantiles widened to include the blended point; pooled base "
                                     f"quantiles measured {base_cov:.0%} coverage on the pooled time-split holdout "
                                     f"(snapshot-week prospective coverage {snap_cov:.0%}; README_LEVEL352).")
                else:
                    qeval_path = FORECAST_MODEL_DIR / ("quantile_evaluation.json" if horizon == 24
                                                       else f"quantile_evaluation_h{horizon}.json")
                    if qeval_path.exists():
                        coverages = [s["raw_quantile_interval"]["coverage"]
                                     for s in json.loads(qeval_path.read_text()).get("segments", {}).values()
                                     if isinstance(s, dict) and "raw_quantile_interval" in s]
                        if coverages:
                            if used_extended_quantiles:
                                interval_note = (f"Extended quantiles (trained incl. recent segments), widened to include the blended point; "
                                                 f"shipped-regime quantiles measured {min(coverages):.0%}-{max(coverages):.0%} coverage on future segments "
                                                 f"(README_LEVEL317).")
                            else:
                                interval_note = (f"Raw CatBoost quantiles widened to include the blended point; "
                                                 f"measured coverage {min(coverages):.0%}-{max(coverages):.0%} across evaluated segments.")
                if mode == "snapshot":
                    base_note = interval_note or "Extended quantiles widened to include the blended point."
                    interval_note = (f"Snapshot origin: {base_note} "
                                     f"Extended quantiles served here are in-sample on the snapshot week and "
                                     f"their coverage there is not prospectively validated.")
                elif mode == "openaq":
                    base_note = interval_note or "Extended quantiles widened to include the blended point."
                    interval_note = (f"OpenAQ origin: {base_note} "
                                     f"OpenAQ-origin coverage is not prospectively validated (extended quantiles "
                                     f"were trained incl. OpenAQ segments, so segment coverage is in-sample).")
        except Exception:
            interval, interval_note = None, None
    return {
        "city": city, "mode": mode, "horizon": horizon, "group": group, "coords": coords,
        "pipeline": pipeline, "city_rows": city_rows, "last": last,
        "predicted": predicted, "category": category,
        "interval": interval, "interval_note": interval_note,
        "blend_note": blend_note, "advisory": advisory_for(category, group),
    }


@webapp.route("/forecast", methods=["GET", "POST"])
def forecast():
    """Level-2/3.5: hourly AQI forecast. `mode` selects the forecast origin:

    dataset  last hour of the CPCB 2017-2023 training set (measured + ERA5).
    snapshot last hour of the CPCB measured snapshot week (2026-01-01 IST,
             city-median AQI from station readings + ERA5 weather).
    live     EXPERIMENTAL: current hour, features from CAMS-model AQI
             (last 14 days) + live weather history. CAMS-vs-CPCB validation
             over the snapshot week gave correlation ~0.25 / RMSE ~110 AQI,
             so live mode is an indicative demo -- snapshot is preferred.
    The origin/target times and mode note are shown on the page.
    Computation lives in _run_forecast() (shared with GET /api/v1/forecast, Level 3.24).
    """
    from forecasting.cities import FORECAST_CITIES, LOOKUP_CITIES, SNAPSHOT_CITIES, TRAINING_CITIES

    if request.method != "POST":
        return render_template("forecast.html", cities=LOOKUP_CITIES,
                               selected_city="Delhi", horizon=24, selected_mode="dataset",
                               selected_group="general", mode_note=FORECAST_MODE_NOTES["dataset"])
    city = request.form.get("city", "Delhi")
    mode = request.form.get("mode", "dataset")
    if mode not in FORECAST_MODE_NOTES:
        mode = "dataset"
    group = request.form.get("group", "general")
    if group not in SENSITIVE_GROUPS:
        group = "general"
    try:
        horizon = int(request.form.get("horizon", 24))
    except ValueError:
        horizon = 24
    # Level 3.86: worldwide Place field (live/openaq modes only, via coords).
    place = (request.form.get("place") or "").strip()
    coords = None
    if place:
        from forecasting.geo import resolve_place
        resolved = resolve_place(place)
        if resolved is None:
            return render_template("forecast.html", cities=LOOKUP_CITIES, selected_city=city,
                                   horizon=horizon, selected_mode=mode, mode_note=FORECAST_MODE_NOTES[mode],
                                   msg=f"Could not find place '{place}'. Try a city, town, village or lat,lon.")
        if mode in ("dataset", "snapshot"):
            return render_template("forecast.html", cities=LOOKUP_CITIES, selected_city=city,
                                   horizon=horizon, selected_mode=mode, mode_note=FORECAST_MODE_NOTES[mode],
                                   msg="Worldwide places support the live (CAMS) and OpenAQ modes; "
                                       "dataset/snapshot models are trained on Indian cities.")
        coords = (resolved["lat"], resolved["lon"])
        city = f"{resolved['name']}, {resolved['country']}" if resolved.get("country") else resolved["name"]
    # Level 3.50: city validity is mode-aware (dataset = training cities,
    # snapshot = all snapshot cities, live/openaq = coordinate cities).
    allowed_cities = {"dataset": TRAINING_CITIES, "snapshot": SNAPSHOT_CITIES}.get(mode, FORECAST_CITIES)
    if horizon not in FORECAST_HORIZONS or (not place and city not in allowed_cities):
        return render_template("forecast.html", cities=LOOKUP_CITIES, selected_city=city,
                               horizon=horizon, selected_mode=mode, mode_note=FORECAST_MODE_NOTES[mode],
                               msg="Please choose a listed city and horizon.")
    try:
        result = _run_forecast(city, mode, horizon, group, coords=coords)
    except ForecastUnavailable as exc:
        return render_template("forecast.html", cities=LOOKUP_CITIES, selected_city=city,
                               horizon=horizon, selected_mode=mode,
                               mode_note=FORECAST_MODE_NOTES[mode], msg=str(exc))
    city_rows = result["city_rows"]
    last = result["last"]
    predicted = result["predicted"]
    category = result["category"]
    interval = result["interval"]
    interval_note = result["interval_note"]
    pipeline = result["pipeline"]
    blend_note = result["blend_note"]
    recent = (city_rows.dropna(subset=["AQI"]).tail(24)
              .assign(time_str=lambda d: d["Timestamp"].dt.strftime("%Y-%m-%d %H:%M"))[["time_str", "AQI"]]
              .values.tolist())
    from forecasting.live import svg_line_chart
    recent168 = city_rows.dropna(subset=["AQI"]).tail(168)
    chart_svg = svg_line_chart(
        recent168["Timestamp"].dt.strftime("%m-%d %H:%M").tolist(),
        recent168["AQI"].tolist(),
        title=f"{city} AQI — last 7 days observed + forecast",
        unit="AQI",
        forecast_point=(horizon, predicted, f"+{horizon}h {predicted:.0f}"))
    # Level 3.11: ranked multi-city table (dataset/snapshot modes only -- live modes
    # would need per-city API fetches; single-city result above already covers them).
    cities_table = None
    if mode in ("dataset", "snapshot"):
        try:
            # Level 3.83: the ranked table depends only on (mode, horizon) --
            # frames and model files are immutable within a process -- so
            # cache it instead of recomputing 130-city features per POST
            # (warm dataset forecasts measured ~2s, dominated by this).
            table_key = f"cities_table:{mode}:h{horizon}"
            if table_key in _FORECAST_CACHE:
                cities_table = _FORECAST_CACHE[table_key]
            else:
                from forecasting.multi_city import predict_all_cities
                if mode == "dataset":
                    # Level 3.50: ranked table over all training cities from per-city tails.
                    frames = {}
                    for c in TRAINING_CITIES:
                        key = f"city_tail:{c}"
                        if key not in _FORECAST_CACHE:
                            tail_path = CITIES_TAIL_DIR / f"{c}.csv.gz"
                            if not tail_path.exists():
                                raise FileNotFoundError(tail_path)
                            _FORECAST_CACHE[key] = pd.read_csv(tail_path, parse_dates=["Timestamp"])
                        frames[c] = _FORECAST_CACHE[key]
                else:
                    from forecasting.live_forecast import build_snapshot_frame
                    frames = {}
                    for c in FORECAST_CITIES:
                        key = f"snapshot_frame:{c}"
                        if key not in _FORECAST_CACHE:
                            _FORECAST_CACHE[key] = build_snapshot_frame(c)
                        frames[c] = _FORECAST_CACHE[key]
                cities_table = predict_all_cities(frames, pipeline, horizon=horizon)
                _FORECAST_CACHE[table_key] = cities_table
        except Exception:
            cities_table = None
    return render_template(
        "forecast.html", cities=LOOKUP_CITIES, selected_city=city, horizon=horizon,
        selected_mode=mode, mode_note=FORECAST_MODE_NOTES[mode], blend_note=blend_note, chart_svg=chart_svg,
        interval=interval, interval_note=interval_note,
        cities_table=cities_table, selected_group=group,
        origin_time=str(last["Timestamp"].iloc[0]), target_time=str(last["target_timestamp"].iloc[0]),
        current_aqi=float(last["AQI_current"].iloc[0]), predicted_aqi=round(predicted, 1),
        predicted_category=category, advisory=advisory_for(category, group), recent_rows=recent)


@webapp.route("/live")
def live():
    """Level-3 live dashboard: Open-Meteo weather + CAMS forecast (model,
    labelled as such) and the latest CPCB measured station snapshot with a
    measured city NAQI. APIs are cached 30 minutes.
    The CPCB snapshot file downloads itself on first use (~14 MB).
    Level 3.64: dashboard/all-cities/snapshot/OpenAQ stages run concurrently.
    Level 3.87: ?place= geocodes any place for the dashboard + nearby OpenAQ
    stations (the all-cities table/map stay the 10-city overview)."""
    from forecasting import live as live_mod
    from forecasting.cities import FORECAST_CITIES

    city = request.args.get("city", "Delhi")
    if city not in FORECAST_CITIES:
        city = "Delhi"
    # Level 3.87: ?place= worldwide dashboard (geocoded coordinates; the
    # 10-city table/map below stay the quick-switch overview).
    place = (request.values.get("place") or "").strip()
    coords = None
    place_label = None
    place_error = None
    if place:
        from forecasting.geo import resolve_place
        resolved = resolve_place(place)
        if resolved is None:
            place_error = f"Could not find place '{place}'. Try a city, town, village or lat,lon."
        else:
            coords = (resolved["lat"], resolved["lon"])
            place_label = f"{resolved['name']}, {resolved['country']}" if resolved.get("country") else resolved["name"]
    display_city = place_label or city
    force = False  # Level 3.66: Refresh button removed; caches expire naturally.
    msg, dashboard, chart_svg = None, None, ""
    snapshot = None
    openaq_table, openaq_error = None, None
    from forecasting import openaq as openaq_mod

    def _dashboard_task():
        if place_error:
            return None, "", place_error
        try:
            if coords:
                dash = live_mod.get_city_dashboard_coords(coords[0], coords[1], display_city, force=force)
            else:
                dash = live_mod.get_city_dashboard(city, force=force)
            chart = ""
            hourly = dash["hourly"]
            if "pm2_5_cams" in hourly:
                chart = live_mod.svg_line_chart(
                    hourly["Timestamp"].dt.strftime("%m-%d %H:%M").tolist(),
                    hourly["pm2_5_cams"].tolist(),
                    title=f"{display_city} CAMS PM2.5 forecast", unit="µg/m³")
            return dash, chart, None
        except Exception as exc:
            return None, "", (f"Live weather/air-quality fetch failed ({exc}). "
                              "Check the internet connection and retry.")

    def _all_cities_task():
        try:
            return live_mod.fetch_all_cities_current(force=force)
        except Exception:
            return []

    def _snapshot_task():
        try:
            return live_mod.snapshot_city_view(live_mod.load_snapshot(), display_city), None
        except Exception as exc:
            return None, f"CPCB snapshot unavailable ({exc})."

    def _openaq_task():
        try:
            if coords:
                return live_mod._cached(
                    f"openaq_latest_geo:{coords[0]:.4f},{coords[1]:.4f}",
                    lambda: openaq_mod.fetch_latest_table_coords(coords[0], coords[1], display_city, force=force),
                    force=force), None
            return live_mod._cached(
                f"openaq_latest:{city}",
                lambda: openaq_mod.fetch_city_latest_table(city, force=force), force=force), None
        except Exception as exc:
            text = str(exc)
            # Level 3.89: key/quota failures read as a raw HTTP error today;
            # say what to actually check instead.
            if "401" in text or "403" in text or "Unauthorized" in text:
                text = ("OpenAQ API key rejected (401/403) — the configured key is invalid or "
                        "its quota is exhausted. Check OPENAQ_API_KEY on the server.")
            return None, text

    # Level 3.64: the four stages are independent (distinct upstreams/caches),
    # so run them concurrently instead of serially (cold /live was 5.8s).
    # OpenAQ pacing stays enforced inside its client (global 1.1s slot lock),
    # so overlapping it with Open-Meteo cannot burst the per-minute quota.
    # Per-stage error handling and msg assembly order are unchanged.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            "dashboard": pool.submit(_dashboard_task),
            "all_cities": pool.submit(_all_cities_task),
            "snapshot": pool.submit(_snapshot_task),
        }
        if openaq_mod.is_configured():
            futures["openaq"] = pool.submit(_openaq_task)
        dashboard, chart_svg, dash_msg = futures["dashboard"].result()
        all_cities = futures["all_cities"].result()
        snapshot, snap_msg = futures["snapshot"].result()
        if "openaq" in futures:
            openaq_table, openaq_error = futures["openaq"].result()
    if dash_msg:
        msg = dash_msg
    if snap_msg:
        msg = (msg + " " if msg else "") + snap_msg
    station_analysis = None
    if not place:  # precomputed per-city files exist only for the 10 dashboard cities
        try:
            station_path = DATA_DIR / f"station_analysis_{city}.json"
            if station_path.exists():
                station_analysis = json.loads(station_path.read_text(encoding="utf-8"))
        except Exception:
            station_analysis = None
    # Level 3.88: place marker joins the overview map (fitBounds includes it).
    map_cities = all_cities
    if coords and dashboard:
        place_marker = {"city": display_city, "lat": coords[0], "lon": coords[1],
                        "pm2_5_cams": dashboard["aq_current"].get("pm2_5"),
                        "temp_c": dashboard["weather_current"].get("temperature_2m")}
        map_cities = [*all_cities, place_marker]
    return render_template(
        "live.html", cities=FORECAST_CITIES, selected_city=display_city, msg=msg,
        dashboard=dashboard, chart_svg=chart_svg, all_cities=all_cities,
        map_cities=map_cities, snapshot=snapshot, station_analysis=station_analysis,
        openaq_configured=openaq_mod.is_configured(), openaq_table=openaq_table,
        openaq_error=openaq_error)


@webapp.route("/healthz")
@webapp.route("/api/v1/healthz")
def healthz():
    """Level 3.23: lightweight liveness probe for Render/Fly health checks.

    Deliberately loads NO model and NO dataset -- it only checks that the web
    process is up and that the committed artifacts exist on disk, so a probe
    can never OOM the 512 MB free-tier worker (the old probe path was /lookup).
    """
    try:
        from forecasting.openaq import is_configured
        openaq_configured = bool(is_configured())
    except Exception:
        openaq_configured = False
    return jsonify({
        "status": "ok",
        "level": LEVEL_VERSION,
        "timestamp": pd.Timestamp.now(tz="Asia/Kolkata").isoformat(),
        "openaq_configured": openaq_configured,
        "artifacts": {
            "level1_model_present": LAST_MODEL.exists() or DEFAULT_MODEL.exists(),
            "forecast_h24_present": (FORECAST_MODEL_DIR / "forecast_model_h24.joblib").exists(),
            "hourly_dataset_present": HOURLY_DATA.exists(),
        },
    })


@webapp.route("/api/v1/cities")
def api_cities():
    """Level 3.23: the 10 forecast cities with coordinates (for maps/clients).
    Level 3.47: also snapshot_cities (283 CPCB-snapshot cities) and lookup_cities (their
    union -- every city /api/v1/lookup accepts)."""
    from forecasting.cities import CITY_COORDS, LOOKUP_CITIES, SNAPSHOT_CITIES, TRAINING_CITIES
    return jsonify({
        "cities": list(CITY_COORDS.keys()),
        "coordinates": {city: {"lat": lat, "lon": lon} for city, (lat, lon) in CITY_COORDS.items()},
        "snapshot_cities": SNAPSHOT_CITIES,
        "lookup_cities": LOOKUP_CITIES,
        "training_cities": TRAINING_CITIES,
    })


@webapp.route("/api/v1/lookup")
def api_lookup():
    """Level 3.23: JSON twin of /lookup -- same build_lookup() report, machine-readable.

    GET /api/v1/lookup?city=Delhi&date=2026-01-01   (date defaults to today, IST)
    Level 3.85: ?place=London (or "lat,lon") instead of city for worldwide lookup.
    400 = bad city/date/place, 404 = no data source has that place+date.
    """
    from forecasting.lookup import build_lookup, build_lookup_global

    city = request.args.get("city", "Delhi")
    place = (request.args.get("place") or "").strip()
    date_str = request.args.get("date") or pd.Timestamp.now(tz="Asia/Kolkata").date().isoformat()
    try:
        result = build_lookup_global(place, date_str) if place else build_lookup(city, date_str)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    payload = dict(result)
    payload["pollutants"] = [
        {"pollutant": name, "value": value, "unit": unit}
        for name, value, unit in result["pollutants"]
    ]
    return jsonify(payload)


@webapp.route("/api/v1/predict", methods=["POST"])
def api_predict():
    """Level 3.23: JSON twin of the /prediction form (saved Level-1 pipeline).

    Body (JSON): {"city": "Delhi", "date": "2026-01-01", "PM10": ..., "NO": ...,
    "NO2": ..., "NOx": ..., "NH3": ..., "CO": ..., "SO2": ..., "O3": ...,
    "Benzene": ..., "Toluene": ..., "Xylene": ...}
    Units: ug/m3 for every pollutant except CO (mg/m3) -- same as the training
    data and the HTML form. PM2.5 is accepted optionally; it is excluded from
    the model features (leakage) but used to also return the measured NAQI.
    400 = missing/invalid/non-numeric field, 503 = no trained model on the server.
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Expected a JSON object body with city, date and pollutant fields."}), 400
    bad_fields = []
    city = payload.get("city")
    if not isinstance(city, str) or not city.strip():
        bad_fields.append("city")
        city = None
    try:
        parsed_date = pd.to_datetime(payload.get("date") or pd.Timestamp.now(tz="Asia/Kolkata").date())
        if pd.isna(parsed_date):
            raise ValueError("unparseable date")
    except (TypeError, ValueError):
        bad_fields.append("date")
        parsed_date = None
    row = {}
    for field in NUMERIC_FEATURES:
        if field in ("month", "dayofweek"):
            continue
        try:
            row[field] = float(payload[field])
        except (KeyError, TypeError, ValueError):
            bad_fields.append(field)
    if bad_fields:
        return jsonify({"error": "Missing or invalid field(s); all of city and the 11 pollutant "
                                  "features are required numbers.",
                        "missing_or_invalid": bad_fields}), 400
    pipeline = load_saved_pipeline()
    if pipeline is None:
        return jsonify({"error": "No trained model found on this server. Run train.py first."}), 503
    row.update({"City": city, "month": parsed_date.month, "dayofweek": _day_of_week(parsed_date)})
    category, probability = _predict_category(pipeline, row)
    body = {
        "category": category,
        "confidence": round(probability, 4) if probability is not None else None,
        "advisory": HEALTH_ADVISORY[category],
        "city": city,
        "date": str(parsed_date.date()),
    }
    naqi_inputs = {p: payload[p] for p in NAQI_POLLUTANTS if p in payload}
    if naqi_inputs:
        aqi_value, _idx, naqi_category, dominant = compute_aqi(naqi_inputs)
        if aqi_value is not None:
            body["naqi"] = {"aqi": aqi_value, "category": naqi_category,
                            "dominant_pollutant": dominant}
    return jsonify(body)


@webapp.route("/api/v1/forecast")
def api_forecast():
    """Level 3.24: JSON twin of /forecast (same _run_forecast computation).

    GET /api/v1/forecast?city=Delhi&horizon=24&mode=dataset&group=general
      city    mode-dependent (Level 3.50): dataset = training cities (130),
              snapshot = all 283 snapshot cities, live/openaq = 10 coordinate cities
      horizon 1 | 24 | 72 | 168 hours (default 24)
      mode    dataset (default) | snapshot | live | openaq -- see mode_note in the response
      group   general | asthma | heart | elderly | children (advisory personalisation)
    400 = invalid city/horizon/mode/group (all problems listed); 503/502/404 mirror
    _run_forecast's ForecastUnavailable (model missing / origin data failed / no history).
    The 80% prediction interval is present in dataset, snapshot and OpenAQ modes
    (all horizons; snapshot/OpenAQ notes carry their coverage caveats, Level 3.29/3.31).
    Live mode has no interval (CAMS model-on-model uncertainty).
    """
    from forecasting.cities import FORECAST_CITIES, SNAPSHOT_CITIES, TRAINING_CITIES

    city = request.args.get("city", "Delhi")
    mode = request.args.get("mode", "dataset")
    group = request.args.get("group", "general")
    try:
        horizon = int(request.args.get("horizon", 24))
    except ValueError:
        horizon = None
    invalid = {}
    # Level 3.85/3.86: ?place= is the worldwide path (live/openaq via coords);
    # ?city= keeps the mode-aware India validity below untouched.
    place = (request.args.get("place") or "").strip()
    coords = None
    resolved = None
    if place:
        from forecasting.geo import resolve_place
        resolved = resolve_place(place)
        if resolved is None:
            invalid["place"] = "could not resolve place; try a city/town/village name or lat,lon"
        elif mode in ("dataset", "snapshot"):
            invalid["mode"] = "dataset/snapshot modes are India-trained; use live or openaq for worldwide places"
        else:
            coords = (resolved["lat"], resolved["lon"])
            city = f"{resolved['name']}, {resolved['country']}" if resolved.get("country") else resolved["name"]
    # Level 3.50: mode-aware city validity (dataset=training, snapshot=all snapshot,
    # live/openaq=coordinate cities). Invalid mode falls back to the coordinate set
    # for the city hint; the mode error itself is reported separately below.
    mode_cities = {"dataset": TRAINING_CITIES, "snapshot": SNAPSHOT_CITIES}.get(mode, FORECAST_CITIES)
    if not place and city not in mode_cities:
        invalid["city"] = f"for mode={mode} choose one of the {len(mode_cities)} allowed cities (see /api/v1/cities)"
    if horizon not in FORECAST_HORIZONS:
        invalid["horizon"] = "choose one of 1, 24, 72, 168"
    if mode not in FORECAST_MODE_NOTES:
        invalid["mode"] = f"choose one of {sorted(FORECAST_MODE_NOTES)}"
    if group not in SENSITIVE_GROUPS:
        invalid["group"] = f"choose one of {SENSITIVE_GROUPS}"
    if invalid:
        return jsonify({"error": "Invalid forecast parameter(s).", "invalid": invalid}), 400
    try:
        result = _run_forecast(city, mode, horizon, group, coords=coords)
    except ForecastUnavailable as exc:
        return jsonify({"error": str(exc)}), exc.status
    last = result["last"]
    interval = result["interval"]
    payload = {
        "city": city, "mode": mode, "horizon_hours": horizon, "group": group,
        "origin_time": str(last["Timestamp"].iloc[0]),
        "target_time": str(last["target_timestamp"].iloc[0]),
        "current_aqi": float(last["AQI_current"].iloc[0]),
        "predicted_aqi": round(result["predicted"], 1),
        "predicted_category": result["category"],
        "advisory": result["advisory"],
        "blend": {"alpha": 0.5, "note": result["blend_note"]},
        "interval": {"low": interval[0], "high": interval[1], "note": result["interval_note"]}
        if interval else None,
        "mode_note": FORECAST_MODE_NOTES[mode],
    }
    if resolved is not None:
        payload["place"] = resolved
    return jsonify(payload)


if __name__ == "__main__":
    # Secure by default (Level 3.23): the Werkzeug debugger/reloader only when
    # FLASK_DEBUG=1 is set explicitly. Docker/Render already set FLASK_DEBUG=0.
    webapp.run(host=os.environ.get("FLASK_HOST", "127.0.0.1"),
               debug=os.environ.get("FLASK_DEBUG", "0") == "1", port=5000)
