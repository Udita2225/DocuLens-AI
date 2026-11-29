#!/usr/bin/env bash
# DocuLens AI - one-command start for macOS/Linux (needs Python 3.10+ and Node.js 18+).
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Python 3.10+ is required"; exit 1; }
command -v npm >/dev/null || { echo "Node.js 18+ is required"; exit 1; }
[ -d backend/.venv ] || python3 -m venv backend/.venv
. backend/.venv/bin/activate
pip install -q -r backend/requirements.txt
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  echo "Created backend/.env - set AI_API_KEY in it, then run ./run.sh again (AI features need it)."
  exit 0
fi
( cd frontend && { [ -d node_modules ] || npm install; } && npm run build )
cd backend
echo "DocuLens AI is starting at http://127.0.0.1:8000  (Ctrl+C to stop)"
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
