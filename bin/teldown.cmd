@echo off
rem teldown: download from Telegram in a terminal window (Win+R, teldown).
setlocal
title teldown - Telegram Media Extractor
cd /d "%~dp0.."
call scripts\prepare.cmd || (pause & exit /b 1)
".venv\Scripts\python.exe" -m telegram_downloader --interactive
