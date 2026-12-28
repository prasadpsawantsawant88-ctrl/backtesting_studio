#!/usr/bin/env bash
# One-command start for macOS / Linux:  ./start.sh   (on a Mac you can also double-click start.command)
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
[ -z "$PY" ] && { echo "Python 3.11+ is required. Download it from https://www.python.org/downloads/ (or on a Mac with Homebrew:  brew install python)."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || { echo "Python 3.11 or newer is required. Yours is: $("$PY" --version). On a Mac the built-in python3 is often too old: install a newer one from https://www.python.org/downloads/ or with  brew install python"; exit 1; }
if [ ! -x .venv/bin/python ]; then echo "First run: creating a Python environment..."; "$PY" -m venv .venv; fi
# Install, build if the code changed, back up the database, then run (see launch.py)
code=0; .venv/bin/python launch.py || code=$?
if [ "$code" -eq 3 ]; then echo "Rebuilding the Python environment..."; "$PY" -m venv --clear .venv; exec .venv/bin/python launch.py; fi
exit "$code"
