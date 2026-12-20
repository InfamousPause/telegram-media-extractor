@echo off
rem Creates or updates the app's Python environment. Called by the launchers.
rem Usage: call scripts\prepare.cmd   (from the project folder)
if exist ".venv\Scripts\python.exe" goto check

echo First start: setting things up. This takes a minute or two and only happens once.
echo.
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation, then try again.
  exit /b 1
)

:check
rem Reinstall only when the dependency files changed since the last install.
".venv\Scripts\python.exe" -c "import os,sys;m='.venv/.installed';sys.exit(0 if os.path.exists(m) and os.path.getmtime(m)>=max(os.path.getmtime(f) for f in ('pyproject.toml','requirements.txt')) else 1)" && exit /b 0

echo Installing the app's components...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt -e .
if errorlevel 1 (
  echo.
  echo Setup failed. Check your internet connection and try again.
  exit /b 1
)
type nul > ".venv\.installed"
exit /b 0
