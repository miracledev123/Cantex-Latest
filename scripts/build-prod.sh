#!/usr/bin/env bash
# Production build hook for the api-server artifact. Installs the Python bot
# worker + vendored cantex_sdk so the runtime entrypoint can spawn
# `python -m cantex_swap_worker`, then builds the Node API server.
set -euo pipefail

echo "[build-prod] installing python bot worker dependencies"
python -m pip install --upgrade pip >/dev/null
python -m pip install \
  ./vendor/cantex_sdk \
  ./bot-worker

echo "[build-prod] verifying python imports"
python -c "import cantex_swap_worker, cantex_sdk; print('[build-prod] python imports OK')"

echo "[build-prod] building api server"
pnpm --filter @workspace/api-server run build

echo "[build-prod] done"
