@echo off
rem teldownweb: open the Telegram Media Extractor app in the browser (Win+R, teldownweb).
setlocal
title teldownweb - Telegram Media Extractor
cd /d "%~dp0.."
call scripts\prepare.cmd || (pause & exit /b 1)
".venv\Scripts\python.exe" -m telegram_downloader --gui
if errorlevel 1 pause
