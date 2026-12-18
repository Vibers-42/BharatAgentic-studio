# BharatAgent Studio - one-step setup for Windows.
#
# Double-click setup.cmd, or run in PowerShell from this folder:
#   powershell -ExecutionPolicy Bypass -File setup.ps1
#
# What it does (safe to run again; it skips what is already done):
#   1. checks Docker Desktop is installed and starts it if needed
#   2. creates .env from .env.example with a random database password, and asks for your free API keys
#   3. builds and starts the app (docker compose up -d --build)
#   4. downloads the embedding model (needed for documents) and, if you want, a small local chat model
#   5. optionally creates a demo account with ready documents, a database and agents
#   6. opens http://localhost:3000
#
# Options:
#   -Yes          accept every default without asking (keeps empty API keys empty)
#   -NoLocalModel skip the 2 GB local chat model
#   -NoDemo       skip the demo account
param(
    [switch]$Yes,
    [switch]$NoLocalModel,
    [switch]$NoDemo,
    [string]$EnvFile = "",   # for testing: write a different env file and stop
    [switch]$EnvOnly
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root
if (-not $EnvFile) { $EnvFile = Join-Path $Root ".env" }

function Write-Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Write-Ok($text) { Write-Host "    $text" -ForegroundColor Green }
function Write-Note($text) { Write-Host "    $text" -ForegroundColor Yellow }
function Stop-Setup($text) { Write-Host ""; Write-Host "Setup stopped: $text" -ForegroundColor Red; exit 1 }

function Ask-YesNo($question, [bool]$default = $true) {
    if ($Yes) { return $default }
    $hint = if ($default) { "[Y/n]" } else { "[y/N]" }
    $answer = Read-Host "    $question $hint"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $default }
    return $answer.Trim().ToLower().StartsWith("y")
}

# ------------------------------------------------------------------ .env
function Get-EnvValue([string[]]$lines, [string]$key) {
    foreach ($l in $lines) { if ($l -match "^\s*$key=(.*)$") { return $Matches[1].Trim() } }
    return $null
}

function Set-EnvValue([System.Collections.Generic.List[string]]$lines, [string]$key, [string]$value) {
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$key=") { $lines[$i] = "$key=$value"; return }
    }
    $lines.Add("$key=$value")
}

function New-RandomSecret([int]$length = 24) {
    $chars = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    $bytes = New-Object byte[] $length
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Initialize-Env {
    Write-Step "Settings (.env)"
    $example = Join-Path $Root ".env.example"
    if (-not (Test-Path $EnvFile)) {
        if (-not (Test-Path $example)) { Stop-Setup ".env.example is missing. Pull the repository again." }
        Copy-Item $example $EnvFile
        Write-Ok "Created .env from .env.example."
    } else {
        Write-Ok ".env already exists; keeping your values."
    }
    $lines = New-Object System.Collections.Generic.List[string]
    (Get-Content $EnvFile -Encoding UTF8) | ForEach-Object { $lines.Add($_) }
    $changed = $false

    $pw = Get-EnvValue $lines "POSTGRES_PASSWORD"
    if ([string]::IsNullOrWhiteSpace($pw) -or $pw -eq "change-me") {
        Set-EnvValue $lines "POSTGRES_PASSWORD" (New-RandomSecret 24)
        Write-Ok "Generated a random database password."
        $changed = $true
    }

    $keys = @(
        @{ Key = "GROQ_API_KEY"; Name = "Groq"; Url = "https://console.groq.com/keys"; Why = "main model, fast and free" },
        @{ Key = "GEMINI_API_KEY"; Name = "Gemini"; Url = "https://aistudio.google.com/apikey"; Why = "backup model, free tier" }
    )
    foreach ($k in $keys) {
        if (-not [string]::IsNullOrWhiteSpace((Get-EnvValue $lines $k.Key))) { Write-Ok "$($k.Name) key is set."; continue }
        if ($Yes) { Write-Note "No $($k.Name) key yet ($($k.Why)). Add $($k.Key)= in .env later."; continue }
        Write-Host "    $($k.Name) API key ($($k.Why)). Get one free at $($k.Url)"
        $value = Read-Host "    Paste it here, or press Enter to skip"
        if (-not [string]::IsNullOrWhiteSpace($value)) {
            Set-EnvValue $lines $k.Key $value.Trim()
            Write-Ok "Saved the $($k.Name) key."
            $changed = $true
        } else {
            Write-Note "Skipped. You can add $($k.Key)= in .env later and run setup again."
        }
    }

    if ($changed) {
        # UTF-8 without a byte-order mark: Docker Compose reads the file as is.
        [System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
    }
    $haveCloud = -not [string]::IsNullOrWhiteSpace((Get-EnvValue $lines "GROQ_API_KEY")) -or
                 -not [string]::IsNullOrWhiteSpace((Get-EnvValue $lines "GEMINI_API_KEY"))
    return $haveCloud
}

if ($EnvOnly) { $null = Initialize-Env; exit 0 }

Write-Host "BharatAgent Studio setup" -ForegroundColor Magenta
Write-Host "Folder: $Root"

# ------------------------------------------------------------------ Docker
Write-Step "Docker"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Stop-Setup "Docker Desktop is not installed. Install it from https://www.docker.com/products/docker-desktop/ , start it once, then run this setup again."
}
docker info --format "{{.ServerVersion}}" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    $candidates = @("$env:ProgramFiles\Docker\Docker\Docker Desktop.exe", "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe",
                    "$env:LOCALAPPDATA\Docker\Docker Desktop.exe")
    $exe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $exe) { Stop-Setup "Docker is installed but not running. Start Docker Desktop, wait until it says it is running, then run setup again." }
    Write-Note "Starting Docker Desktop (this can take a minute)..."
    Start-Process $exe
    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep 5
        docker info --format "{{.ServerVersion}}" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    }
    if (-not $ready) { Stop-Setup "Docker Desktop did not start within 5 minutes. Open it, wait until it is running, then run setup again." }
}
Write-Ok "Docker is running."
docker compose version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Setup "'docker compose' is not available. Update Docker Desktop." }

$haveCloud = Initialize-Env

# ------------------------------------------------------------------ build and start
Write-Step "Building and starting the app (the first time downloads a few GB; later runs take seconds)"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) {
    Stop-Setup "docker compose could not start the app (see the messages above). On a slow connection just run setup again; finished downloads are kept. If a port is busy, close the program using port 3000 or 8000."
}

Write-Note "Waiting for the api to be ready..."
$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://localhost:8000/health
        if ($r.StatusCode -eq 200) { $healthy = $true; break }
    } catch { }
    Start-Sleep 5
}
if (-not $healthy) { Stop-Setup "The api did not become ready in 5 minutes. See: docker compose logs api" }
Write-Ok "The app is running."

# ------------------------------------------------------------------ models
function Install-Model([string]$name, [string]$size) {
    $have = docker compose exec -T ollama ollama list 2>$null | Select-String -SimpleMatch $name
    if ($have) { Write-Ok "$name is already installed."; return $true }
    Write-Note "Downloading $name ($size). If the connection drops it retries and continues where it stopped."
    for ($try = 1; $try -le 5; $try++) {
        docker compose exec -T ollama ollama pull $name
        if ($LASTEXITCODE -eq 0) { Write-Ok "$name installed."; return $true }
        Write-Note "Download interrupted (try $try of 5). Retrying..."
        Start-Sleep 5
    }
    Write-Note "Could not download $name. Run setup again later to continue."
    return $false
}

Write-Step "AI models (run on this computer)"
$embed = Install-Model "bge-m3" "about 1.2 GB, needed to read documents"
if (-not $NoLocalModel) {
    $why = if ($haveCloud) { "Optional: a small local chat model for offline use and 'Local only' mode" } else { "You have no cloud API key, so you need a local chat model to get answers" }
    Write-Host "    $why (qwen2.5:3b, about 2 GB)."
    if (Ask-YesNo "Download it now?" $true) { $null = Install-Model "qwen2.5:3b" "about 2 GB" }
}

# ------------------------------------------------------------------ demo
$demoDone = $false
if (-not $NoDemo -and $embed) {
    Write-Step "Demo data"
    if (Ask-YesNo "Create a demo account with ready documents, a clinic database and four agents?" $true) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\demo-setup.ps1")
        if ($LASTEXITCODE -eq 0) { $demoDone = $true } else { Write-Note "The demo setup failed (see above). The app still works; you can register your own account." }
    }
}

# ------------------------------------------------------------------ done
Write-Step "Done"
Write-Ok "Open http://localhost:3000"
if ($demoDone) {
    Write-Ok "Sign in with the demo account above. Its password is in the file .env.demo-account in this folder."
} else {
    Write-Ok "Click 'Get started' to create your account."
}
if (-not $haveCloud) { Write-Note "No cloud API key is set: answers come from the local model only. Add GROQ_API_KEY in .env and run setup again for faster, better answers." }
Write-Host ""
Write-Host "    Next time: start Docker Desktop, then run setup again (or: docker compose up -d)." -ForegroundColor Gray
Write-Host "    Stop the app: docker compose stop" -ForegroundColor Gray
Start-Process "http://localhost:3000"
