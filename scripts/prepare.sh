#!/usr/bin/env bash
# Creates or updates the app's Python environment. Sourced by the launchers.
set -e
if [ ! -x .venv/bin/python ]; then
  echo "First start: setting things up. This takes a minute or two and only happens once."
  if ! command -v python3 >/dev/null; then
    echo "Python 3.11 or newer is needed: https://www.python.org/downloads/" >&2
    exit 1
  fi
  python3 -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ pyproject.toml -nt .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  echo "Installing the app's components..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt -e .
  touch .venv/.installed
fi
