#!/usr/bin/env python3
"""Create the SMB store master key file (mode 600). Refuses to overwrite, and refuses a path inside a git checkout. Prints no key.
Usage: python scripts/smb_generate_key.py /path/outside/repo/smb-master.key   then set BIAP_SMB_MASTER_KEY_FILE to that path."""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from global_markets.smb.store import generate_key_text  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    path = Path(argv[1]).expanduser().resolve()
    if path.exists():
        print("refusing: file exists")
        return 1
    inside = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    if inside.returncode == 0 and inside.stdout.strip() == "true":
        print("refusing: the key must live outside any git checkout")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(generate_key_text())
    print(f"key written to {path} (mode 600)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
