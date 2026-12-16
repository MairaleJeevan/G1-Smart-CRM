#Requires -Version 5.1
<#
.SYNOPSIS
Starts the frontend in session mode (real sign-in) on http://127.0.0.1:5173.

.DESCRIPTION
Needs the API started by backend\scripts\start-local-api.ps1. VITE_AUTH_MODE and the proxy
target are set for this run only and restored afterwards; no .env file is read or changed by
this script. Neither value is a secret.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-frontend.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$frontendRoot = Split-Path -Parent $PSScriptRoot
$vite = Join-Path $frontendRoot 'node_modules\vite\bin\vite.js'
$settings = @{
    VITE_AUTH_MODE             = 'session'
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
