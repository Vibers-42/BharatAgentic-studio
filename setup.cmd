@echo off
rem Double-click to set up and start BharatAgent Studio (Windows). Needs Docker Desktop.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
echo.
pause
