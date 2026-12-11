<#
.SYNOPSIS
  Weekly Level-3.10 update cycle: ingest fresh OpenAQ measurements, retrain the
  extended models (all horizons), re-evaluate the frozen 0.5 blend, and
  optionally commit + push the refreshed artifacts.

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
  NOTE: /forecast OpenAQ-mode and this script share the free-tier budget
  (60 req/min, 2000/hour per key) -- all OpenAQ calls in this codebase are paced.
#>
param(
    [string[]]$Cities = @(),
    [switch]$Push,
    [switch]$SkipIngest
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
Invoke-Step "Retrain extended models (all horizons)" @("-m", "forecasting.retrain_extended")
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
        git -C $RepoRoot commit -m "Weekly update ${stamp}: OpenAQ ingestion + extended retrain + blend re-evaluation"
        git -C $RepoRoot push
        Write-Host "`nCommitted and pushed weekly update."
    }
}
Write-Host "`nWeekly update complete."
