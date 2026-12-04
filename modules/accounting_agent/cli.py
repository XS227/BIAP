import argparse
import json
from pathlib import Path
from .documents import extract, MAX_BYTES
from .core import validate

def main():
    parser = argparse.ArgumentParser(description="BIAP local accounting agent; no external posting")
    parser.add_argument("action", choices=["extract", "validate"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    with args.file.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        parser.error("File too large")
    result = extract(data) if args.action == "extract" else validate(json.loads(data))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result["status"] == "BLOCK" else 0

if __name__ == "__main__":
    raise SystemExit(main())
