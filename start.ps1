# start.ps1 - run the tutor on Windows and (optionally) put it on the internet.
# The Mac/Linux version is start.sh. Easiest way to run this one: start.bat
#
#   .\start.bat            app + public link via Cloudflare quick tunnel
#   .\start.bat --local    app on this computer only (http://localhost:8501)
#
# Ctrl+C stops everything. The computer stays awake while this runs.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Local = ($args -contains "--local") -or ($args -contains "-local")
New-Item -ItemType Directory -Force data, bin | Out-Null
$env:PYTHONUTF8 = "1"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Stop-WithMessage($text) { Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }

function Test-Url($url) {
    try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}

function Wait-Url($url, $seconds) {
    for ($i = 0; $i -lt $seconds; $i++) { if (Test-Url $url) { return $true }; Start-Sleep 1 }
    return $false
}

# ---- 1. settings from .env --------------------------------------------------
if (Test-Path .env) {
    foreach ($line in Get-Content .env -Encoding UTF8) {
        if ($line -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $name = $Matches[1]; $value = $Matches[2]
            if ($value -match '^"(.*)"$' -or $value -match "^'(.*)'$") { $value = $Matches[1] }
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
}
if (-not $env:NUM_WORKERS) { $env:NUM_WORKERS = "1" }

if (-not $Local) {
    # Never open a public link with missing, default, short or shared passwords
    $env:PUBLIC_MODE = "1"
    foreach ($name in "APP_PASSWORD", "ADMIN_PASSWORD") {
        $value = [Environment]::GetEnvironmentVariable($name, "Process")
        if (-not $value -or $value -like "change-me*") {
            Stop-WithMessage "Not opening a public link: $name is not set. Edit .env (copy .env.example to .env if it doesn't exist)."
        }
        if ($value.Length -lt 10) { Stop-WithMessage "Not opening a public link: $name is too short (use at least 10 characters)." }
    }
    if ($env:APP_PASSWORD -ceq $env:ADMIN_PASSWORD) { Stop-WithMessage "Not opening a public link: the two passwords are the same." }
}

# ---- 2. Python environment --------------------------------------------------
$Python = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
if ($env:VIRTUAL_ENV) { $Python = Join-Path $env:VIRTUAL_ENV "Scripts\python.exe" }
if (-not (Test-Path $Python)) { Stop-WithMessage "venv not found. See 'Setup' in README.md." }

$Started = @()      # everything this script starts, so it can stop it again
try {
    # ---- 3. Ollama -----------------------------------------------------------
    $OllamaUrl = "http://127.0.0.1:11434/api/version"
    if (-not (Test-Url $OllamaUrl)) {
        if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Stop-WithMessage "Ollama isn't installed. Get it from ollama.com." }
        Write-Host "Starting Ollama..."
        $env:OLLAMA_NUM_PARALLEL = $env:NUM_WORKERS
        $Started += Start-Process ollama -ArgumentList "serve" -NoNewWindow -PassThru `
            -RedirectStandardOutput data\ollama.out.log -RedirectStandardError data\ollama.log
        if (-not (Wait-Url $OllamaUrl 30)) { Stop-WithMessage "Ollama didn't start. Open the Ollama app and try again." }
    }
    Write-Host "Ollama is running" -ForegroundColor Green

    # ---- 4. Streamlit --------------------------------------------------------
    if (Test-Url "http://127.0.0.1:8501/_stcore/health") { Stop-WithMessage "The tutor is already running in another window. Close that one first." }
    $App = Start-Process $Python -ArgumentList "-m", "streamlit", "run", "server.py" -NoNewWindow -PassThru `
        -RedirectStandardOutput data\streamlit.log -RedirectStandardError data\streamlit.err.log
    $Started += $App
    if (-not (Wait-Url "http://127.0.0.1:8501/_stcore/health" 90)) { Stop-WithMessage "App didn't start - see data\streamlit.err.log" }
    Write-Host "App running at http://localhost:8501   (admin: http://localhost:8501/admin)" -ForegroundColor Green

    # Keep the computer awake (display may sleep) for as long as this window is open
    try {
        $Power = Add-Type -PassThru -Name Power -Namespace Tutor -MemberDefinition `
            '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
        $Power::SetThreadExecutionState([uint32]2147483649) | Out-Null       # stay on + don't sleep
        Write-Host "This computer will stay awake while the tutor runs (keep it plugged in)"
    } catch { Write-Host "Couldn't keep the computer awake automatically; check your sleep settings." }

    # ---- 5. Cloudflare quick tunnel (public link, no account needed) ----------
    if (-not $Local) {
        $Tunnel = Join-Path $PSScriptRoot "bin\cloudflared.exe"
        if (-not (Test-Path $Tunnel)) {
            Write-Host "Downloading cloudflared..."
            $ProgressPreference = "SilentlyContinue"
            Invoke-WebRequest "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile "$Tunnel.part" -UseBasicParsing
            Move-Item "$Tunnel.part" $Tunnel
        }
        Remove-Item data\tunnel.log -ErrorAction SilentlyContinue
        $Started += Start-Process $Tunnel -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8501" -NoNewWindow -PassThru `
            -RedirectStandardOutput data\tunnel.out.log -RedirectStandardError data\tunnel.log
        $Url = $null
        for ($i = 0; $i -lt 40 -and -not $Url; $i++) {
            Start-Sleep 1
            $hit = Select-String -Path data\tunnel.log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hit) { $Url = $hit.Matches[0].Value }
        }
        if ($Url) {
            [IO.File]::WriteAllText((Join-Path $PSScriptRoot "data\public_url.txt"), "$Url`n")
            Write-Host ""
            Write-Host "Public link:   $Url" -ForegroundColor Cyan
            Write-Host "Kill switch:   $Url/admin   (open this on your phone)" -ForegroundColor Cyan
            Write-Host ""
            Write-Host "The link changes every time you run this."
        } else {
            Write-Host "Tunnel didn't come up - see data\tunnel.log. The app still works on this computer." -ForegroundColor Yellow
        }
    }
    Write-Host "Press Ctrl+C to stop."
    while (-not $App.HasExited) { Start-Sleep 1 }
    Write-Host "The app stopped - see data\streamlit.err.log" -ForegroundColor Yellow
}
finally {
    Write-Host "Stopping..."
    $ErrorActionPreference = "Continue"      # one failed stop mustn't skip the others
    foreach ($p in $Started) {
        # /T also stops child processes (a venv's python.exe starts the real one)
        if ($p -and -not $p.HasExited) { & taskkill /PID $p.Id /T /F 2>&1 | Out-Null }
    }
    Remove-Item data\public_url.txt -ErrorAction SilentlyContinue
}
