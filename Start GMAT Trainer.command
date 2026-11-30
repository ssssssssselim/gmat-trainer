#!/bin/zsh
# Starts the GMAT Trainer server and opens it in a Chrome app-mode window.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
PORT=8765
if [ ! -d web/dist ] || [ -n "$(find web/src -newer web/dist -print -quit)" ]; then
  (cd web && npm run build) || { echo "Front-end build failed"; read; exit 1; }
fi
.venv/bin/uvicorn server.main:app --host 0.0.0.0 --port $PORT &
SERVER_PID=$!
trap "kill $SERVER_PID 2>/dev/null" EXIT
for i in {1..40}; do curl -s "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 0.25; done
if [ -d "/Applications/Google Chrome.app" ]; then
  open -na "Google Chrome" --args --app="http://127.0.0.1:$PORT" --start-fullscreen
else
  open "http://127.0.0.1:$PORT"
fi
echo "GMAT Trainer running on port $PORT. Close this window to stop it."
wait $SERVER_PID
