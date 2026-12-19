# Restores a backup made by scripts\backup.ps1. This REPLACES the current database and uploaded files with the
# backup's: everything added since that backup is lost. Use the same .env as when the backup was made.
#   powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -From backups\2026-12-20_10-00-00
# It asks you to type RESTORE first (or pass -Yes). A safety backup of the current state is made first unless you
# pass -NoSafetyBackup.
param([Parameter(Mandatory = $true)][string]$From, [switch]$Yes, [switch]$NoSafetyBackup)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$dump = Join-Path $From "database.dump"; $files = Join-Path $From "uploads.tgz"
foreach ($f in $dump, $files) { if (-not (Test-Path $f)) { Write-Error "Not a backup folder: $f is missing."; exit 1 } }
foreach ($svc in "db", "api") {
    if (-not (docker compose ps -q $svc)) { Write-Error "The $svc container is not running. Start the stack first: docker compose up -d"; exit 1 }
}

if (-not $Yes) {
    Write-Host "This replaces ALL current data (accounts, agents, chats, documents) with the backup in $From."
    if ((Read-Host "Type RESTORE to continue") -ne "RESTORE") { Write-Host "Cancelled. Nothing changed."; exit 1 }
}
if (-not $NoSafetyBackup) {
    Write-Host "Making a safety backup of the current state first..."
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "backup.ps1") -To (Join-Path $root "backups\before-restore")
    if ($LASTEXITCODE) { Write-Error "The safety backup failed, so nothing was restored."; exit 1 }
}

Write-Host "Stopping the app while restoring..."
docker compose stop web api | Out-Null

Write-Host "Restoring the database..."
docker compose cp $dump db:/tmp/bharat.dump | Out-Null
# The SQL runs from a script file inside the container: Windows PowerShell would strip its quotes otherwise.
docker compose cp (Join-Path $PSScriptRoot "restore-db.sh") db:/tmp/restore-db.sh | Out-Null
docker compose exec -T db sh /tmp/restore-db.sh
$dbFailed = $LASTEXITCODE
docker compose exec -T db rm -f /tmp/bharat.dump /tmp/restore-db.sh
if ($dbFailed) { Write-Error "Restoring the database failed. The safety backup is in backups\before-restore."; exit 1 }

Write-Host "Restoring uploaded files..."
docker compose start api | Out-Null
docker compose cp $files api:/tmp/uploads.tgz | Out-Null
docker compose exec -T api sh -c 'find /data/uploads -mindepth 1 -delete && tar -xzf /tmp/uploads.tgz -C /data/uploads && rm -f /tmp/uploads.tgz'
if ($LASTEXITCODE) { Write-Error "Restoring the files failed. The safety backup is in backups\before-restore."; exit 1 }

Write-Host "Restarting the app..."
docker compose restart api | Out-Null
docker compose start web | Out-Null
Write-Host "Restore done from $From. Open http://localhost:3000"
