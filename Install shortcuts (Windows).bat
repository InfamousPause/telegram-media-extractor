@echo off
rem Double-click once to make Win+R "teldown" and "teldownweb" work.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install-shortcuts.ps1"
pause
