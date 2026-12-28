#!/usr/bin/env bash
# Creates an isolated TEST instance of BIAP Global with the small-company modules on. Does not touch any production service,
# unit, timer or the production data directory (it only READS from it, with cp). Safe to run again: existing files are kept.
# Usage: deploy/staging-smb/setup.sh            (root dir defaults to ~/biap-smb-staging; override with STAGING_ROOT)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ROOT="${STAGING_ROOT:-$HOME/biap-smb-staging}"
SRC="${PROD_DATA_DIR:-/var/lib/biap-global}"
PY="${STAGING_PYTHON:-python3}"
mkdir -p "$ROOT/data" "$ROOT/secrets" "$ROOT/logs"; chmod 700 "$ROOT/secrets"
# 1) data: a COPY of the read-only reference data (ledgers, universe, fundamentals ...). Never written back.
for d in analysis-ledger universe fx sector-reference source-index shares fundamentals history market scan-cache; do
  if [ -d "$SRC/$d" ] && [ ! -d "$ROOT/data/$d" ]; then cp -a "$SRC/$d" "$ROOT/data/$d"; fi
done
# 2) secrets (mode 600, outside the repository). Values are never printed.
[ -f "$ROOT/secrets/smb-master.key" ] || "$PY" "$REPO/scripts/smb_generate_key.py" "$ROOT/secrets/smb-master.key" >/dev/null
if [ ! -f "$ROOT/secrets/jwt.secret" ]; then umask 077; "$PY" -c 'import secrets;print(secrets.token_urlsafe(48))' > "$ROOT/secrets/jwt.secret"; fi
chmod 600 "$ROOT/secrets/"* 
# 3) environment file read by start.sh
if [ ! -f "$ROOT/secrets/staging.env" ]; then
  umask 077
  cat > "$ROOT/secrets/staging.env" <<ENV
BIAP_GLOBAL_DATA_DIR=$ROOT/data
SMB_MODULES_ENABLED=1
BIAP_SMB_MASTER_KEY_FILE=$ROOT/secrets/smb-master.key
# BIAP_AUTH_JWT_SECRET is loaded from the jwt.secret file by start.sh; no token is accepted without it.
# Accounting connections (fill only when you have the provider credentials; see NIGHT_REPORT "When I create keys"):
# BIAP_TRIPLETEX_CONSUMER_TOKEN=
# BIAP_FIKEN_CLIENT_ID=
# BIAP_FIKEN_CLIENT_SECRET=
ENV
fi
chmod 600 "$ROOT/secrets/staging.env"
echo "staging root: $ROOT (data copied from $SRC, secrets mode 600)"
