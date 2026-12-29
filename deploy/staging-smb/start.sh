#!/usr/bin/env bash
# Starts the TEST instance on 127.0.0.1:${STAGING_PORT:-8301} (loopback only: reach it with an SSH tunnel). One process, pid in $ROOT/staging.pid.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ROOT="${STAGING_ROOT:-$HOME/biap-smb-staging}"
PORT="${STAGING_PORT:-8301}"
VENV_BIN="${STAGING_VENV_BIN:-$HOME/biap-global/BIAP/analysis/.venv-global/bin}"     # read-only use of the existing virtualenv
[ -f "$ROOT/secrets/staging.env" ] || { echo "run setup.sh first"; exit 1; }
if [ -f "$ROOT/staging.pid" ] && kill -0 "$(cat "$ROOT/staging.pid")" 2>/dev/null; then echo "already running (pid $(cat "$ROOT/staging.pid"))"; exit 0; fi
if ss -ltn | grep -q ":$PORT "; then echo "port $PORT is in use by another process: choose STAGING_PORT"; exit 1; fi
set -a; . "$ROOT/secrets/staging.env"; set +a
export BIAP_AUTH_JWT_SECRET="$(cat "$ROOT/secrets/jwt.secret")"
export PYTHONPATH="$REPO/analysis"
cd "$REPO/analysis"
nohup "$VENV_BIN/uvicorn" global_api_server:app --host 127.0.0.1 --port "$PORT" --workers 1 > "$ROOT/logs/staging.log" 2>&1 &
echo $! > "$ROOT/staging.pid"
echo "started pid $(cat "$ROOT/staging.pid") on 127.0.0.1:$PORT"
