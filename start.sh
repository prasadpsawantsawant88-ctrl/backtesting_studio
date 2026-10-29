#!/usr/bin/env bash
# One-command start for macOS / Linux:  ./start.sh
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
[ -z "$PY" ] && { echo "Python 3.11+ is required: https://www.python.org/downloads/"; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || { echo "Python 3.11 or newer is required."; exit 1; }
if [ ! -x .venv/bin/python ]; then echo "First run: creating a Python environment..."; "$PY" -m venv .venv; fi
if [ ! -f .venv/.installed ]; then .venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements.txt && touch .venv/.installed; fi
if [ ! -f frontend/out/index.html ]; then
  command -v npm >/dev/null || { echo "Install Node.js LTS from https://nodejs.org/ and run again."; exit 1; }
  (cd frontend && npm install && npm run build)
fi
(sleep 4; (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:8000) || (command -v open >/dev/null && open http://127.0.0.1:8000) || true) &
echo "Backtesting Studio is running at http://127.0.0.1:8000  (Ctrl+C to stop)"
exec .venv/bin/python -m uvicorn backend.main:app --port 8000
