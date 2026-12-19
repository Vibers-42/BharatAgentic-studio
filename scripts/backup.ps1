# Backs up everything the app stores: the Postgres database (accounts, projects, agents, chats, search index,
# audit log) and the uploads volume (original files, plus the key that encrypts saved database passwords and
# GitHub tokens unless APP_SECRET_KEY is set in .env). The stack must be running: docker compose up -d
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1            -> backups\<date-time>\
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -To D:\bk  -> D:\bk\<date-time>\
# Keep backups private: they hold user data and that key. backups\ is git-ignored. .env is not copied: keep it
# safe separately (a restore on another machine needs the same .env).
param([string]$To = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not $To) { $To = Join-Path $root "backups" }
$dir = Join-Path $To (Get-Date -Format "yyyy-MM-dd_HH-mm-ss")
New-Item -ItemType Directory -Force $dir | Out-Null

foreach ($svc in "db", "api") {
    if (-not (docker compose ps -q $svc)) { Write-Error "The $svc container is not running. Start the stack first: docker compose up -d"; exit 1 }
}

Write-Host "Backing up the database..."
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/bharat.dump'
if ($LASTEXITCODE) { Write-Error "pg_dump failed."; exit 1 }
docker compose cp db:/tmp/bharat.dump (Join-Path $dir "database.dump") | Out-Null
docker compose exec -T db rm -f /tmp/bharat.dump

Write-Host "Backing up uploaded files..."
docker compose exec -T api tar -czf /tmp/uploads.tgz -C /data/uploads .
if ($LASTEXITCODE) { Write-Error "Packing the uploads failed."; exit 1 }
docker compose cp api:/tmp/uploads.tgz (Join-Path $dir "uploads.tgz") | Out-Null
docker compose exec -T api rm -f /tmp/uploads.tgz

$migration = ("SELECT max(version) FROM schema_migrations;" | docker compose exec -T db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -tA')
@{ created = (Get-Date).ToString("o"); migration = "$migration".Trim(); git = (git rev-parse --short HEAD 2>$null) } |
    ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $dir "backup.json")

$db = [math]::Round((Get-Item (Join-Path $dir "database.dump")).Length / 1MB, 1)
$up = [math]::Round((Get-Item (Join-Path $dir "uploads.tgz")).Length / 1MB, 1)
Write-Host "Backup done: $dir (database $db MB, files $up MB)"
Write-Host "Restore it with: powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -From `"$dir`""
