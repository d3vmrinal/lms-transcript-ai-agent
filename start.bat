@echo off
rem Starts the tutor on Windows. "start.bat --local" = this computer only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
pause
