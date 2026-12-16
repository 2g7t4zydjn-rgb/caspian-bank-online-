#!/usr/bin/env bash
# One-command local start.
#   bash start.sh            -> prepares everything, builds the web UI if needed, starts http://localhost:8000
#   bash start.sh backend    -> starts only the backend API (skips the web UI build)
# Safe to run again: it reuses backend/.venv, frontend-react/dist and backend/data.
set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-all}"
PORT="${PORT:-8000}"

say()  { printf '\n== %s\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "ERROR: '$1' is not installed. $2"; exit 1; }; }

need python3 "Install it from https://www.python.org/downloads/ (or run: xcode-select --install)."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || { echo "ERROR: Python 3.10 or newer is required (you have $(python3 --version))."; exit 1; }

say "Backend environment (first run installs packages, this can take a few minutes)"
[ -d backend/.venv ] || python3 -m venv backend/.venv
# shellcheck disable=SC1091
source backend/.venv/bin/activate
pip install -q --disable-pip-version-check -r backend/requirements.txt

if [ "$MODE" != "backend" ] && [ ! -d frontend-react/dist ]; then
  need npm "Install Node.js 18+ from https://nodejs.org, or run: bash start.sh backend"
  say "Building the web interface (first run only)"
  (cd frontend-react && npm install --no-audit --no-fund && npm run build)
fi

# The first admin account is created only when there is no database yet.
if [ ! -f backend/data/app.db ] && [ -z "${DATABASE_URL:-}" ]; then
  if [ -z "${ADMIN_FIN:-}" ]; then read -r -p "Choose the admin FIN (7 letters/digits, e.g. ADM1234): " ADMIN_FIN; fi
  if [ -z "${ADMIN_PASSWORD:-}" ]; then read -r -s -p "Choose the admin password (min 10 characters, not shown): " ADMIN_PASSWORD; echo; fi
  case "$ADMIN_FIN" in
    [A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]) ;;
    *) echo "ERROR: the FIN must be exactly 7 letters/digits."; exit 1 ;;
  esac
  [ "${#ADMIN_PASSWORD}" -ge 10 ] || { echo "ERROR: the password needs at least 10 characters."; exit 1; }
  export ADMIN_FIN ADMIN_PASSWORD
fi

if [ "$MODE" = "backend" ]; then say "Backend only: API docs at http://localhost:$PORT/docs  (stop with Ctrl+C)"
else say "Open http://localhost:$PORT in your browser  (stop with Ctrl+C)"; fi
cd backend
exec uvicorn app.main:app --port "$PORT"
