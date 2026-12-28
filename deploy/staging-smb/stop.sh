#!/usr/bin/env bash
# Stops only the test instance started by start.sh (by the pid it wrote).
ROOT="${STAGING_ROOT:-$HOME/biap-smb-staging}"
if [ -f "$ROOT/staging.pid" ] && kill -0 "$(cat "$ROOT/staging.pid")" 2>/dev/null; then kill "$(cat "$ROOT/staging.pid")" && rm -f "$ROOT/staging.pid" && echo stopped; else echo "not running"; rm -f "$ROOT/staging.pid"; fi
