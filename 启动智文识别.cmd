@echo off
setlocal
set "VSCMD_SKIP_SENDTELEMETRY=1"
set "DOTNET_CLI_TELEMETRY_OPTOUT=1"
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\src"
set "TEMP=%CD%\.tmp"
set "TMP=%TEMP%"
if not exist ".tmp" mkdir ".tmp"
".venv\Scripts\pythonw.exe" -m docextract.desktop
if errorlevel 1 pause
