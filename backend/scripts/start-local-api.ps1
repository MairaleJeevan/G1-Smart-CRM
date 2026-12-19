#Requires -Version 5.1
<#
.SYNOPSIS
Starts the authenticated G1 Smart CRM API on this computer.

.DESCRIPTION
Asks for the crm_app and crm_auth passwords at hidden prompts, checks the settings and both
database logins, then runs the API on http://127.0.0.1:8000 until Ctrl+C.

- The database is fixed: the approved local throwaway database. There is no parameter for it.
- Secrets go only into the environment of the API process. They are never printed, written to
  disk, passed as arguments or left in this PowerShell session.
- The API process starts without any inherited G1CRM_* or PG* variable, so a migration login
  set in this window cannot reach it.
- backend\.env is neither read nor changed: the settings look for .env in the working folder,
  and the API runs from backend\src, which has none.
- Demo mode is off. AI is off unless -OllamaAI or -ClaudeAI is given (not both).

.PARAMETER CheckOnly
Run every check, including both database logins, but do not start the API.

.PARAMETER OllamaAI
Turn AI on with the local Ollama model qwen3:4b at http://127.0.0.1:11434 (loopback only, no
API key, no fallback to Claude). Ollama must be running with the model installed. The
organization's own AI switch must also be on for the AI Copilot to appear.

.PARAMETER ClaudeAI
Turn AI on with Claude, the evaluated provider. Asks for your Anthropic API key at a hidden
prompt, after the two database passwords. The key goes only into the environment of the check
and the API process: it is never printed, saved or passed as an argument, and inherited
ANTHROPIC_* variables (ANTHROPIC_BASE_URL included) never reach the API. Claude calls are paid.
The organization's own AI switch must also be on.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-api.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-api.ps1 -OllamaAI

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-api.ps1 -ClaudeAI
#>
[CmdletBinding()]
param([switch]$CheckOnly, [switch]$OllamaAI, [switch]$ClaudeAI)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$BackendRoot = Split-Path -Parent $PSScriptRoot
$SourceRoot = Join-Path $BackendRoot 'src'
$PythonPath = Join-Path $BackendRoot '.venv\Scripts\python.exe'
$CheckScript = Join-Path $PSScriptRoot 'check_local_api.py'

$DatabaseName = 'g1crm_f3a_throwaway_20261214'
$ApiHost = '127.0.0.1'
$ApiPort = 8000
$OllamaUrl = 'http://127.0.0.1:11434'
$OllamaModel = 'qwen3:4b'

# Removed from every child process before its own values are set. UVICORN_* could name an env
# file or change the address; PYTHON* could change which code runs.
$InheritedVariablesRemoved =
    '^(G1CRM_|PG|ANTHROPIC_|UVICORN_|PYTHON|WEB_CONCURRENCY$|FORWARDED_ALLOW_IPS$)'

function ConvertFrom-PasswordPrompt {
    param([System.Security.SecureString]$Value, [string]$Label, [string]$Noun = 'password')

    if ($null -eq $Value -or $Value.Length -eq 0) {
        throw "No $Noun was entered for $Label. The API was not started."
    }
    $pointer = [IntPtr]::Zero
    try {
        $pointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
        $plain = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        if ($pointer -ne [IntPtr]::Zero) {
            [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
    }
    # Ctrl+V at a hidden prompt can enter a control character instead of the clipboard text.
    if ($plain -match '[\x00-\x1F\x7F]') {
        throw ("The $Noun for $Label contains a control character. Paste with a right-click " +
            'instead of Ctrl+V, or type it. The API was not started.')
    }
    return $plain
}

function Read-LoginPassword {
    param([string]$Role)

    $secure = Read-Host -Prompt "Password for $Role" -AsSecureString
    try {
        return ConvertFrom-PasswordPrompt -Value $secure -Label $Role
    }
    finally {
        if ($null -ne $secure) { $secure.Dispose() }
    }
}

function Read-AnthropicKey {
    # The value is checked only for presence and control characters, never shown or logged.
    $secure = Read-Host -Prompt 'Anthropic API key' -AsSecureString
    try {
        return ConvertFrom-PasswordPrompt -Value $secure -Label 'Claude' -Noun 'API key'
    }
    finally {
        if ($null -ne $secure) { $secure.Dispose() }
    }
}

function New-ChildProcess {
    # Arguments must never contain a secret: other programs can read a command line.
    param([string]$Arguments, [hashtable]$Environment, [switch]$CaptureOutput)

    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $PythonPath
    $info.Arguments = $Arguments
    $info.WorkingDirectory = $SourceRoot
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = [bool]$CaptureOutput
    foreach ($name in @($info.EnvironmentVariables.Keys)) {
        if ($name -match $InheritedVariablesRemoved) { $info.EnvironmentVariables.Remove($name) }
    }
    foreach ($name in $Environment.Keys) {
        $info.EnvironmentVariables[$name] = [string]$Environment[$name]
    }
    return [System.Diagnostics.Process]::Start($info)
}

function Wait-ChildProcess {
    param([System.Diagnostics.Process]$Process)

    try {
        # Short waits, so that Ctrl+C reaches this script as well as the child process.
        while (-not $Process.WaitForExit(250)) { }
        return $Process.ExitCode
    }
    finally {
        if (-not $Process.HasExited -and -not $Process.WaitForExit(15000)) { $Process.Kill() }
        $Process.Dispose()
    }
}

function New-JwtSigningKey {
    $process = New-ChildProcess -Environment @{} -CaptureOutput `
        -Arguments '-I -c "import secrets; print(secrets.token_urlsafe(48))"'
    $key = $process.StandardOutput.ReadToEnd().Trim()
    $exitCode = Wait-ChildProcess $process
    if ($exitCode -ne 0 -or $key -notmatch '^[A-Za-z0-9_-]{64}$') {
        throw 'The JWT signing key could not be generated. The API was not started.'
    }
    return $key
}

function New-ApiEnvironment {
    param([string]$AppPassword, [string]$AuthPassword, [string]$SigningKey, [string]$AnthropicKey)

    $environment = @{
        G1CRM_ENVIRONMENT      = 'development'
        G1CRM_DEBUG            = 'false'
        G1CRM_DEMO_MODE        = 'false'
        G1CRM_AI_ENABLED       = 'false'
        G1CRM_DB_HOST          = '127.0.0.1'
        G1CRM_DB_PORT          = '5432'
        G1CRM_DB_NAME          = $DatabaseName
        G1CRM_DB_USER          = 'crm_app'
        G1CRM_DB_PASSWORD      = $AppPassword
        G1CRM_DB_AUTH_USER     = 'crm_auth'
        G1CRM_DB_AUTH_PASSWORD = $AuthPassword
        G1CRM_JWT_SIGNING_KEY  = $SigningKey
    }
    if ($OllamaAI) {
        $environment['G1CRM_AI_ENABLED'] = 'true'
        $environment['G1CRM_AI_PROVIDER'] = 'ollama'
        $environment['G1CRM_OLLAMA_BASE_URL'] = $OllamaUrl
        $environment['G1CRM_OLLAMA_MODEL'] = $OllamaModel
    }
    if ($ClaudeAI) {
        $environment['G1CRM_AI_ENABLED'] = 'true'
        $environment['G1CRM_AI_PROVIDER'] = 'claude'
        $environment['G1CRM_ANTHROPIC_API_KEY'] = $AnthropicKey
    }
    return $environment
}

function Get-OllamaProblem {
    # A problem message, or $null when Ollama runs on this computer with the model installed.
    try {
        $tags = Invoke-RestMethod -Uri "$OllamaUrl/api/tags" -TimeoutSec 5
    }
    catch {
        return "Ollama is not running at $OllamaUrl. Start the Ollama app, then try again."
    }
    if (@($tags.models | ForEach-Object { $_.name }) -notcontains $OllamaModel) {
        return "The Ollama model $OllamaModel is not installed. Run: ollama pull $OllamaModel"
    }
    return $null
}

function Get-AIMode {
    if ($ClaudeAI) { return 'claude' }
    if ($OllamaAI) { return 'ollama' }
    return 'off'
}

# The AI mode is not a secret; the check refuses any AI setting that does not match it.
function Get-CheckArguments { return '"' + $CheckScript + '" --ai ' + (Get-AIMode) }

function Get-ApiArguments {
    return "-m uvicorn --factory g1crm.api.app:create_app --host $ApiHost --port $ApiPort"
}

function Test-PortInUse {
    param([int]$Port)

    $properties = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties()
    return @($properties.GetActiveTcpListeners() | Where-Object { $_.Port -eq $Port }).Count -gt 0
}

function Assert-Prerequisites {
    if ($ClaudeAI -and $OllamaAI) {
        throw 'Choose -ClaudeAI or -OllamaAI, not both. The API was not started.'
    }
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "Python was not found at $PythonPath. Create the virtual environment first (README)."
    }
    if (-not (Test-Path -LiteralPath $CheckScript -PathType Leaf)) {
        throw "The settings check was not found at $CheckScript."
    }
    if (Test-Path -LiteralPath (Join-Path $SourceRoot '.env')) {
        throw "There is a .env file in $SourceRoot. The API would read it, so it was not started."
    }
    if (-not $CheckOnly -and (Test-PortInUse $ApiPort)) {
        throw ("Port $ApiPort is already in use, probably by another API window. " +
            'Stop it there with Ctrl+C, then run this script again.')
    }
    if ($OllamaAI) {
        $problem = Get-OllamaProblem
        if ($problem) { throw $problem }
    }
}

function Start-LocalApi {
    Assert-Prerequisites
    $ai = switch (Get-AIMode) {
        'claude' { 'AI on: Claude (paid Anthropic API)' }
        'ollama' { "AI on: local Ollama $OllamaModel" }
        default { 'AI off' }
    }
    Write-Host "Database: $DatabaseName on 127.0.0.1 ($ai, demo mode off)"

    $environment = $null
    try {
        $appPassword = Read-LoginPassword 'crm_app'
        $authPassword = Read-LoginPassword 'crm_auth'
        $anthropicKey = if ($ClaudeAI) { Read-AnthropicKey } else { '' }
        $environment = New-ApiEnvironment `
            -AppPassword $appPassword `
            -AuthPassword $authPassword `
            -SigningKey (New-JwtSigningKey) `
            -AnthropicKey $anthropicKey
        $appPassword = $authPassword = $anthropicKey = $null

        Write-Host 'Checking the settings and both database logins (read-only)...'
        $check = New-ChildProcess -Arguments (Get-CheckArguments) -Environment $environment
        if ((Wait-ChildProcess $check) -ne 0) {
            throw 'The checks failed (see above). The API was not started.'
        }
        if ($CheckOnly) { return 0 }

        Write-Host "Starting http://${ApiHost}:$ApiPort (Ctrl+C stops it)"
        $api = New-ChildProcess -Arguments (Get-ApiArguments) -Environment $environment
    }
    finally {
        if ($null -ne $environment) { $environment.Clear() }
    }
    return Wait-ChildProcess $api
}

# Dot-sourcing (". .\start-local-api.ps1", as the tests do) only defines the functions.
if ($MyInvocation.InvocationName -ne '.') {
    try {
        $exitCode = Start-LocalApi
    }
    catch {
        Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
        exit 1
    }
    if ($exitCode -ne 0) { Write-Host "The API stopped with exit code $exitCode." }
    exit $exitCode
}
