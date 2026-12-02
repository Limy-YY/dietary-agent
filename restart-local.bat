@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart-local.ps1" %*
pause
