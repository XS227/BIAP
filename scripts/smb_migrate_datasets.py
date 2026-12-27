#!/usr/bin/env python3
"""Copy the old shared business-dataset JSON file into per-customer encrypted files. The source is only read, never changed or deleted. Default is a dry run.
Usage: BIAP_SMB_MASTER_KEY_FILE=... python scripts/smb_migrate_datasets.py /var/lib/biap/business_datasets.json [--apply]   Prints counts only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from global_markets.smb.store import CustomerStore, migrate_shared_json  # noqa: E402
from global_markets.source_cache import data_root  # noqa: E402


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    print(migrate_shared_json(Path(args[0]), CustomerStore(data_root()), dry_run="--apply" not in argv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
