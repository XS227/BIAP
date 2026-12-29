#!/usr/bin/env bash
# Run as root:  bash enable-https-route.sh [apply|rollback|check]      (default: apply)
# Adds ONE location block "/smb-test/" to the production site's TLS server block, proxying to the test API on 127.0.0.1:8301.
# Safety: timestamped backup first; "nginx -t" must pass or the backup is restored and nothing is reloaded; only "reload" (no restart);
# nothing else in the file is changed; idempotent. Requests without "Authorization: Bearer <token>" get 401 from nginx, and the API itself
# rejects any invalid or expired token with 401 as well. No token is stored in nginx.
set -euo pipefail
CONF=/etc/nginx/sites-enabled/biap-dadashi
MARK_BEGIN="# BEGIN smb-test (test API, token required)"
MARK_END="# END smb-test"
ANCHOR="    # BIAP_GLOBAL_API_ROUTE"
BACKUP_DIR=/root/nginx-backups
TOKEN_FILE="${TOKEN_FILE:-/home/ubuntu/biap-smb-staging/secrets/tester.token}"
HOST="${HOST:-biap.dadashi.no}"

block() { cat <<'BLK'
    # BEGIN smb-test (test API, token required)
    location ^~ /smb-test/ {
        if ($http_authorization !~ "^Bearer [A-Za-z0-9._~+/=-]{20,}$") { return 401 '{"detail":"authentication required"}'; }
        proxy_pass http://127.0.0.1:8301/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 12m;
        proxy_connect_timeout 5s;
        proxy_read_timeout 120s;
        add_header Cache-Control "no-store" always;
        default_type application/json;
    }
    # END smb-test
BLK
}

check() {
  echo "-- without token (expect 401)";      curl -s -o /dev/null -w "%{http_code}\n" "https://$HOST/smb-test/global/smb/spec"
  echo "-- wrong token (expect 401)";        curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer 0123456789012345678901234567890123456789" "https://$HOST/smb-test/global/smb/spec"
  if [ -r "$TOKEN_FILE" ]; then echo "-- valid token (expect 200)"; curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $(cat "$TOKEN_FILE")" "https://$HOST/smb-test/global/smb/spec"; fi
  echo "-- main site unaffected (expect 200/301/302)"; curl -s -o /dev/null -w "%{http_code}\n" "https://$HOST/global/"
}

case "${1:-apply}" in
check) check; exit 0;;
rollback)
  last=$(ls -1t "$BACKUP_DIR"/biap-dadashi.* 2>/dev/null | head -1); [ -n "$last" ] || { echo "no backup found"; exit 1; }
  cp -p "$last" "$CONF" && nginx -t && systemctl reload nginx && echo "rolled back to $last"; exit 0;;
apply) ;;
*) echo "usage: $0 [apply|rollback|check]"; exit 2;;
esac

[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
grep -q "$MARK_BEGIN" "$CONF" && { echo "already installed; running checks"; check; exit 0; }
[ "$(grep -c -x -F "$ANCHOR" "$CONF")" = 1 ] || { echo "anchor line not found exactly once; not touching the file"; exit 1; }
curl -s -o /dev/null -w "test API on 127.0.0.1:8301 answers %{http_code} (401 expected without token)\n" http://127.0.0.1:8301/global/smb/spec

mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
BK="$BACKUP_DIR/biap-dadashi.$(date -u +%Y%m%dT%H%M%SZ)"; cp -p "$CONF" "$BK"; echo "backup: $BK"

TMP=$(mktemp); block > "$TMP"
python3 - "$CONF" "$TMP" "$ANCHOR" <<'PY'
import sys
conf, blk, anchor = sys.argv[1:4]
s = open(conf).read(); b = open(blk).read()
assert s.count(anchor + "\n") == 1
open(conf, "w").write(s.replace(anchor + "\n", b + anchor + "\n", 1))
PY
rm -f "$TMP"

if nginx -t; then
  systemctl reload nginx && echo "nginx reloaded"
else
  echo "nginx -t FAILED: restoring backup, no reload"; cp -p "$BK" "$CONF"; nginx -t; exit 1
fi
check
echo "Address for the app (Test server): https://$HOST/smb-test"
echo "Undo: bash $0 rollback"
