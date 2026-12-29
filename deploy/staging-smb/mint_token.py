#!/usr/bin/env python3
"""Writes a test login token (HS256, 7 days) for the staging instance to <root>/secrets/<name>.token (mode 600). Prints only the file path.
Usage: mint_token.py [user-name]   (default: tester). Each user name is a separate customer in the encrypted store."""
import os
import sys
import time
from pathlib import Path

import jwt

root = Path(os.environ.get("STAGING_ROOT", Path.home() / "biap-smb-staging"))
name = sys.argv[1] if len(sys.argv) > 1 else "tester"
secret = (root / "secrets" / "jwt.secret").read_text().strip()
token = jwt.encode({"userId": f"staging-{name}", "exp": int(time.time()) + 7 * 86400}, secret, algorithm="HS256")
out = root / "secrets" / f"{name}.token"
fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as fh:
    fh.write(token if isinstance(token, str) else token.decode())
print(out)
