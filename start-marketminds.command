#!/bin/bash
# Double-click to start MarketMinds (server + AI worker + website). Close this window to stop.
cd "$(dirname "$0")" || exit 1
set -a; source ./marketminds.env; set +a
if [ -z "$GROQ_API_KEY" ]; then echo "Add your Groq key to marketminds.env first, save, then run this again."; read -r; exit 1; fi
if ! curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null; then echo "Starting Ollama..."; open -a Ollama; sleep 8; fi
ollama list | grep -q embeddinggemma || ollama pull embeddinggemma
PY=backend/.venv/bin/python
echo "Checking Python packages..."; $PY -m pip install -q -r backend/requirements.txt || { echo "pip failed"; read -r; exit 1; }
$PY backend/manage.py migrate || { echo "Database setup failed"; read -r; exit 1; }
mkdir -p logs
$PY backend/manage.py runserver 127.0.0.1:8000 > logs/server.log 2>&1 &
$PY backend/manage.py run_ai_worker > logs/worker.log 2>&1 &
trap 'kill $(jobs -p) 2>/dev/null' EXIT
echo; echo "MarketMinds is starting. Website: http://localhost:5173  (close this window to stop)"; echo
npm run dev -- --host 127.0.0.1 --port 5173
