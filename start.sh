#!/usr/bin/env bash
# One-command start for macOS / Linux:  ./start.sh   (on a Mac you can also double-click start.command)
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
[ -z "$PY" ] && { echo "Python 3.11+ is required. Download it from https://www.python.org/downloads/ (or on a Mac with Homebrew:  brew install python)."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || { echo "Python 3.11 or newer is required. Yours is: $("$PY" --version). On a Mac the built-in python3 is often too old: install a newer one from https://www.python.org/downloads/ or with  brew install python"; exit 1; }
if [ ! -x .venv/bin/python ]; then echo "First run: creating a Python environment..."; "$PY" -m venv .venv; fi
if [ ! -f .venv/.installed ]; then .venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements.txt && touch .venv/.installed; fi
if [ ! -f frontend/out/index.html ]; then
  command -v npm >/dev/null || { echo "Install Node.js LTS from https://nodejs.org/ (or on a Mac with Homebrew:  brew install node) and run again."; exit 1; }
  (cd frontend && npm install && npm run build)
fi
(sleep 4; (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:8000) || (command -v open >/dev/null && open http://127.0.0.1:8000) || true) &
echo "Backtesting Studio is running at http://127.0.0.1:8000  (Ctrl+C to stop)"
exec .venv/bin/python -m uvicorn backend.main:app --port 8000
