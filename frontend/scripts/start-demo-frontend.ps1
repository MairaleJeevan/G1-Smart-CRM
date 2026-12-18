#Requires -Version 5.1
<#
.SYNOPSIS
Starts the frontend in Demo Mode (no sign-in) on http://127.0.0.1:5173.

.DESCRIPTION
Needs the demo API started by backend\scripts\start-demo-api.ps1. VITE_AUTH_MODE is set to demo
for this run only, so a value left from a session-mode start cannot send the browser to the
sign-in page. The values are restored afterwards; no .env file is read or changed by this script.
Neither value is a secret.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-demo-frontend.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$frontendRoot = Split-Path -Parent $PSScriptRoot
$vite = Join-Path $frontendRoot 'node_modules\vite\bin\vite.js'
$settings = @{
    VITE_AUTH_MODE             = 'demo'
    VITE_DEMO_API_BASE_PATH    = '/demo/api/v1'
    G1CRM_DEV_API_PROXY_TARGET = 'http://127.0.0.1:8000'
}

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host 'ERROR: Node.js was not found (22.12 or later is needed).' -ForegroundColor Red
    exit 1
}
if (-not (Test-Path -LiteralPath $vite -PathType Leaf)) {
    Write-Host "ERROR: Vite is not installed. Run 'npm ci' in $frontendRoot." -ForegroundColor Red
    exit 1
}
if (Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue) {
    Write-Host 'ERROR: Port 5173 is already in use. Stop the other frontend window with Ctrl+C first.' -ForegroundColor Red
    exit 1
}

$previous = @{}
foreach ($name in $settings.Keys) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
Push-Location -LiteralPath $frontendRoot
try {
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
    & node $vite
    $exitCode = $LASTEXITCODE
}
finally {
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
    Pop-Location
}
exit $exitCode
