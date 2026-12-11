<#
.SYNOPSIS
  Weekly Level-3.10 update cycle: ingest fresh OpenAQ measurements (city segments +
  station-level history), retrain the pooled all-cities models (all horizons,
  deployed to canonical serving names with backup-once semantics -- Level 3.51;
  previously this step ran retrain_extended, which would have overwritten the
  pooled canonical models with city-aware ones), re-evaluate the frozen 0.5 blend,
  and optionally commit + push the refreshed artifacts.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\weekly_update.ps1
  powershell -ExecutionPolicy Bypass -File scripts\weekly_update.ps1 -Cities Delhi,Mumbai -Push

.NOTES
  Requires OPENAQ_API_KEY (env var or .env next to app.py; see .env.example).
  Schedule weekly with Windows Task Scheduler, e.g.:
    schtasks /create /tn "SmartAirPollutionWeekly" /sc WEEKLY /d MON /tr "powershell -ExecutionPolicy Bypass -File C:\path\to\MODIFIED_CODE\scripts\weekly_update.ps1 -Push"
  Each run replaces data/hourly_openaq_extended.csv.gz with the latest 14-day
  windows; rename previous outputs (hourly_openaq_YYYY-WW.csv.gz) to accumulate
  a long measured history for future retrains.
  Station step (skip with -SkipStations): re-ingests per-location series for all
  cities (or the -Cities subset); station_ingest archives the previous segment
  first (data/station_archive/, Level 3.33). Per-city failures are warnings and
  never block the retrain/push steps. Adds ~30-40 min of paced OpenAQ calls.
  NOTE: /forecast OpenAQ-mode and this script share the free-tier budget
  (60 req/min, 2000/hour per key) -- all OpenAQ calls in this codebase are paced.
#>
param(
    [string[]]$Cities = @(),
    [switch]$Push,
    [switch]$SkipIngest,
    [switch]$SkipStations
)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Venv python not found at $Python (create it: py -3.12 -m venv .venv; pip install -r requirements.txt)" }
Set-Location $Root

function Invoke-Step([string]$Title, [string[]]$Arguments) {
    Write-Host "`n=== $Title ===" -ForegroundColor Cyan
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $Title (exit $LASTEXITCODE)" }
}

# Archive the previous OpenAQ segment by ISO week so accumulation is cumulative
# (forecasting.retrain_extended loads data/archive/hourly_openaq_*.csv.gz automatically).
$archiveDir = Join-Path $Root "data\archive"
New-Item -ItemType Directory -Force $archiveDir | Out-Null
$currentSegment = Join-Path $Root "data\hourly_openaq_extended.csv.gz"
if (Test-Path $currentSegment) {
    # ISO week label via the Thursday rule. The previous Get-Date -Format "yyyy-'W'ww"
    # produced a literal "2026-Www" filename under Windows PowerShell 5.1 (no "ww"
    # expansion, and System.Globalization.ISOWeek is unavailable there) -- Level 3.26.
    $d = Get-Date
    $thursday = $d.AddDays(3 - (([int]$d.DayOfWeek + 6) % 7))
    $jan1 = Get-Date -Date "$($thursday.Year)-01-01"
    $firstThursday = $jan1.AddDays(3 - (([int]$jan1.DayOfWeek + 6) % 7))
    $weekNum = [int](($thursday - $firstThursday).TotalDays / 7) + 1
    $week = "{0}-W{1:D2}" -f $thursday.Year, $weekNum
    $dest = Join-Path $archiveDir "hourly_openaq_${week}.csv.gz"
    if (-not (Test-Path $dest)) {
        Copy-Item $currentSegment $dest
        Write-Host "Archived previous OpenAQ segment -> $dest"
    }
}

if (-not $SkipIngest) {
    if ($Cities.Count -gt 0) {
        Invoke-Step "Ingest OpenAQ ($($Cities -join ', '))" @("-m", "forecasting.ingest_openaq", "--cities") + $Cities
    } else {
        Invoke-Step "Ingest OpenAQ (all cities)" @("-m", "forecasting.ingest_openaq")
    }
}

# Station-level refresh (Level 3.34): re-ingest per-location series so the archived
# history keeps accumulating toward a future station forecaster (station_ingest
# archives the previous segment before overwriting). Per-city failures warn and
# continue -- one city's outage must not block the model refresh below.
if (-not $SkipStations) {
    Write-Host "`n=== Station ingest (all cities, accumulates history) ===" -ForegroundColor Cyan
    $stationCities = @("Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad", "Lucknow", "Patna")
    if ($Cities.Count -gt 0) { $stationCities = $Cities }
    $stationFailures = @()
    foreach ($cityName in $stationCities) {
        & $Python -m forecasting.station_ingest --city $cityName
        if ($LASTEXITCODE -ne 0) {
            $stationFailures += $cityName
            Write-Host "WARNING: station ingest failed for ${cityName} (exit $LASTEXITCODE, continuing)" -ForegroundColor Yellow
        }
    }
    if ($stationFailures.Count -gt 0) {
        Write-Host "Station ingest failures: $($stationFailures -join ', ')" -ForegroundColor Yellow
    }
}
Invoke-Step "Retrain pooled all-cities models + deploy (all horizons)" @("-m", "forecasting.train_forecast_allcities", "--deploy")
Invoke-Step "Re-evaluate frozen 0.5 blend on newest segments" @("-m", "forecasting.blend_evaluation")
Invoke-Step "Run unit tests" @("-m", "unittest", "discover", "-s", "tests")

if ($Push) {
    $RepoRoot = Split-Path $Root -Parent | Split-Path -Parent  # MODIFIED_CODE -> CODE -> repo root
    $changes = git -C $RepoRoot status --porcelain
    if ([string]::IsNullOrWhiteSpace($changes)) {
        Write-Host "`nNo changes to commit."
    } else {
        $stamp = Get-Date -Format "yyyy-MM-dd"
        git -C $RepoRoot add -A
        if ($LASTEXITCODE -ne 0) { throw "git add failed (exit $LASTEXITCODE)" }
        git -C $RepoRoot commit -m "Weekly update ${stamp}: OpenAQ ingestion + extended retrain + blend re-evaluation"
        if ($LASTEXITCODE -ne 0) { throw "git commit failed (exit $LASTEXITCODE)" }
        # Explicit HEAD refspec + exit checks (Level 3.39): plain `git push` fails when
        # no upstream is configured, and PowerShell does not throw on native-command
        # failures -- the pre-fix script printed "Committed and pushed" even when the
        # push had failed (found by sandbox simulation). Fail loudly instead.
        git -C $RepoRoot push origin HEAD
        if ($LASTEXITCODE -ne 0) { throw "git push failed (exit $LASTEXITCODE) -- artifacts are committed locally but NOT pushed; fix the remote/auth and push manually." }
        Write-Host "`nCommitted and pushed weekly update."
    }
}
Write-Host "`nWeekly update complete."
