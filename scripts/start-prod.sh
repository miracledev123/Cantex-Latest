#!/usr/bin/env bash
# Production entrypoint that runs BOTH the Node API server and the Python bot
# worker in a single VM deployment. The worker is supervised so it auto-restarts
# if it crashes, and shutdown signals are forwarded to both processes.
set -uo pipefail

echo "[start-prod] launching CANTEX-SWAP (API + worker)"

# Make sure the locally-installed Python packages (cantex_sdk, worker) are on
# the path. The build step installs them into the user site dir.
export PYTHONPATH="${PYTHONPATH:-}:$(pwd)/bot-worker/src:$(pwd)/vendor/cantex_sdk/src"

# Supervisor loop for the bot worker — it must stay alive 24/7.
(
  while true; do
    echo "[start-prod] starting bot worker..."
    python -m cantex_swap_worker || echo "[start-prod] worker exited with code $?"
    echo "[start-prod] worker stopped, restarting in 3s..."
    sleep 3
  done
) &
WORKER_PID=$!

shutdown() {
  echo "[start-prod] shutdown signal, stopping worker (pid=$WORKER_PID)"
  kill -TERM "$WORKER_PID" 2>/dev/null || true
  wait "$WORKER_PID" 2>/dev/null || true
  exit 0
}
trap shutdown SIGTERM SIGINT

# Run the API server in the foreground; if it exits, the deployment restarts us.
exec node --enable-source-maps artifacts/api-server/dist/index.mjs
