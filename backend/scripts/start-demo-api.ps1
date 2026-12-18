#Requires -Version 5.1
<#
.SYNOPSIS
Starts the G1 Smart CRM API in Demo Mode with the local Ollama model, on http://127.0.0.1:8000.

.DESCRIPTION
For a local demonstration only:
- Demo Mode: fictional CRM data held in memory, no sign-in, no database. Nothing is created,
  seeded or migrated, and PostgreSQL is not contacted.
- AI on, with the provider Ollama at http://127.0.0.1:11434. There is no fallback to Claude.

Before starting, it checks that the virtual environment exists, that port 8000 is free, and that
Ollama is running with the model installed. If a check fails, it stops and says why: AI is never
switched off silently.

The API process gets only these settings. Inherited G1CRM_*, PG*, ANTHROPIC_*, UVICORN_* and
PYTHON* variables are removed for the run and restored afterwards. backend\.env is neither read
nor changed: the API runs from backend\src, which has no .env.

Start the frontend with frontend\scripts\start-demo-frontend.ps1.

.PARAMETER Model
The Ollama model. Default qwen3:4b.

.PARAMETER CheckOnly
Run the checks without starting the API.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-demo-api.ps1
#>
[CmdletBinding()]
param(
    [string]$Model = 'qwen3:4b',
    [switch]$CheckOnly
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$BackendRoot = Split-Path -Parent $PSScriptRoot
$SourceRoot = Join-Path $BackendRoot 'src'
$PythonPath = Join-Path $BackendRoot '.venv\Scripts\python.exe'
$OllamaUrl = 'http://127.0.0.1:11434'
$ApiPort = 8000
$Removed = '^(G1CRM_|PG|ANTHROPIC_|UVICORN_|PYTHON|WEB_CONCURRENCY$|FORWARDED_ALLOW_IPS$)'

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    Stop-WithError "The virtual environment was not found at $PythonPath."
}
if (Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue) {
    Stop-WithError "Port $ApiPort is already in use. Stop the other API window with Ctrl+C first."
}
try {
    $tags = Invoke-RestMethod -Uri "$OllamaUrl/api/tags" -TimeoutSec 5
}
catch {
    Stop-WithError "Ollama is not running at $OllamaUrl. Start the Ollama app, then try again."
}
$installed = @($tags.models | ForEach-Object { $_.name })
if ($installed -notcontains $Model) {
    Stop-WithError "The Ollama model $Model is not installed. Run: ollama pull $Model"
}
Write-Host "Checks passed: port $ApiPort is free, Ollama is running, $Model is installed."
if ($CheckOnly) { exit 0 }

$settings = @{
    G1CRM_DEMO_MODE       = 'true'
    G1CRM_AI_ENABLED      = 'true'
    G1CRM_AI_PROVIDER     = 'ollama'
    G1CRM_OLLAMA_BASE_URL = $OllamaUrl
    G1CRM_OLLAMA_MODEL    = $Model
}
$saved = @{}
Get-ChildItem Env: | Where-Object { $_.Name -match $Removed } | ForEach-Object {
    $saved[$_.Name] = $_.Value
}
Push-Location -LiteralPath $SourceRoot
try {
    foreach ($name in $saved.Keys) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
    Write-Host "Demo API with Ollama ($Model) on http://127.0.0.1:$ApiPort. Stop it with Ctrl+C."
    & $PythonPath -m uvicorn --factory g1crm.api.app:create_app --host 127.0.0.1 --port $ApiPort
    $exitCode = $LASTEXITCODE
}
finally {
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    foreach ($name in $saved.Keys) {
        [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
    }
    Pop-Location
}
exit $exitCode
