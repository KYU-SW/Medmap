param([switch]$Lan)
$ErrorActionPreference = 'Stop'

$medmapRoot = Split-Path -Parent $PSScriptRoot
$webDirectory = Join-Path $medmapRoot 'apps\web'
$env:MEDMAP_USE_HTTPS = '0'

Write-Host 'Desktop URL: http://127.0.0.1:5173'
if ($Lan) {
    # Phone on the same Wi-Fi (docs/MOBILE_TEST.md). Anyone on that Wi-Fi can reach the page and the STT API through it.
    $env:MEDMAP_HOST = '0.0.0.0'
    Write-Host 'Also open on this Wi-Fi: http://<this PC IP>:5173 (test sentences only)'
}

Push-Location $webDirectory
try {
    # First run on a fresh copy (a teammate's PC, 2026-12-10).
    if (-not (Test-Path -LiteralPath (Join-Path $webDirectory 'node_modules'))) { & corepack pnpm install }
    & corepack pnpm dev
} finally {
    Pop-Location
}
