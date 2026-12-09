$ErrorActionPreference = 'Stop'

$medmapRoot = Split-Path -Parent $PSScriptRoot
$webDirectory = Join-Path $medmapRoot 'apps\web'
$env:MEDMAP_USE_HTTPS = '0'

Write-Host 'Desktop URL: http://127.0.0.1:5173'

Push-Location $webDirectory
try {
    # First run on a fresh copy (a teammate's PC, 2026-12-10).
    if (-not (Test-Path -LiteralPath (Join-Path $webDirectory 'node_modules'))) { & corepack pnpm install }
    & corepack pnpm dev
} finally {
    Pop-Location
}
