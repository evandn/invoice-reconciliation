@echo off
rem Double-click to update the app to the latest version (keeps your uploads).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\update.ps1" %*
pause
