# The daily job on Windows: the same steps as deploy/daily.sh.
# Task Scheduler runs it at login and at 08:15 (deploy/install_windows_schedule.ps1).
# It stops early if today's data was already loaded, so logging in twice costs nothing.
# Run it by hand:  powershell -ExecutionPolicy Bypass -File deploy\daily_windows.ps1 -Force
param([switch]$Force)

$ErrorActionPreference = 'Continue'
$project = Split-Path -Parent $PSScriptRoot
Set-Location $project
$python = Join-Path $project '.venv\Scripts\python.exe'
$logDir = Join-Path $project 'logs'
$log = Join-Path $logDir 'daily.log'
$stamp = Join-Path $logDir 'last_success.txt'
New-Item -ItemType Directory -Force $logDir | Out-Null

function Write-Log([string]$text) {
    Add-Content -Path $log -Value $text -Encoding UTF8
    Write-Output $text
}

$today = Get-Date -Format 'yyyy-MM-dd'
if (-not $Force -and (Test-Path $stamp) -and ((Get-Content $stamp -TotalCount 1) -eq $today)) {
    Write-Log "=== $(Get-Date -Format 'yyyy-MM-dd HH:mm') already loaded today, nothing to do ==="
    exit 0
}

# Only one copy at a time.
$mutex = New-Object System.Threading.Mutex($false, 'Local\MandiPriceTrackerDaily')
if (-not $mutex.WaitOne(0)) { Write-Log 'Another run is still going, so this one stopped.'; exit 0 }

try {
    Write-Log "=== started $(Get-Date -Format 'yyyy-MM-dd HH:mm') ==="

    # The keys live in .env, which git ignores. Check that they are filled in without printing them.
    $envFile = Join-Path $project '.env'
    $envLines = @()
    if (Test-Path $envFile) { $envLines = Get-Content $envFile }
    $missing = @('DATA_GOV_API_KEY', 'MOTHERDUCK_TOKEN') | Where-Object {
        $name = $_
        -not ($envLines | Where-Object { $_ -match "^\s*$name\s*=\s*[^\s""']" -or $_ -match "^\s*$name\s*=\s*[""'][^""']" })
    }
    if ($missing) {
        Write-Log "=== STOPPED: fill in $($missing -join ' and ') in $envFile ==="
        exit 2
    }

    if (-not $env:DUCKDB_PATH) { $env:DUCKDB_PATH = 'md:mandi' }
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8

    function Invoke-Step([string[]]$stepArgs) {
        & $python @stepArgs 2>&1 | ForEach-Object { Add-Content -Path $log -Value "$_" -Encoding UTF8 }
        return ($LASTEXITCODE -eq 0)
    }

    # Just after login, Wi-Fi can take a minute or two. Any HTTP reply counts.
    function Wait-Network {
        for ($i = 0; $i -lt 24; $i++) {
            & curl.exe -s -m 5 -o NUL https://api.data.gov.in/
            $first = $LASTEXITCODE
            & curl.exe -s -m 5 -o NUL https://api.motherduck.com/
            if ($first -eq 0 -and $LASTEXITCODE -eq 0) { return }
            Start-Sleep -Seconds 5
        }
        Write-Log 'Network still not ready after 2 minutes; trying anyway.'
    }

    # Try again after 5, 10 and 15 minutes. Every step is safe to repeat.
    for ($attempt = 1; $attempt -le 4; $attempt++) {
        Wait-Network
        if ((Invoke-Step @('-m', 'pipeline.backfill', '--days', '7')) -and (Invoke-Step @('-m', 'pipeline.run_all'))) {
            Set-Content -Path $stamp -Value $today -Encoding ASCII
            Write-Log "=== finished $(Get-Date -Format 'HH:mm') on attempt $attempt ==="
            exit 0
        }
        if ($attempt -lt 4) {
            Write-Log "--- attempt $attempt failed at $(Get-Date -Format 'HH:mm'); trying again in $($attempt * 5) minutes ---"
            Start-Sleep -Seconds ($attempt * 300)
        }
    }
    Write-Log "=== FAILED after 4 attempts at $(Get-Date -Format 'HH:mm') ==="
    exit 1
}
finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
