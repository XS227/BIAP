#!/usr/bin/env python3
"""Write docs/SMB_DATA_GUIDE.md and docs/smb/templates/* from the SMB data contract. No network. Usage: python scripts/export_smb_templates.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from global_markets.smb import templates  # noqa: E402
from global_markets.smb.fields import ORDER  # noqa: E402


def main() -> None:
    (ROOT / "docs" / "SMB_DATA_GUIDE.md").write_text(templates.guide_markdown(), encoding="utf-8")
    out = ROOT / "docs" / "smb" / "templates"
    out.mkdir(parents=True, exist_ok=True)
    for module in ORDER:
        (out / f"{module}.csv").write_text(templates.csv_template(module), encoding="utf-8", newline="")
    (out / "BIAP_SMB_templates.xlsx").write_bytes(templates.xlsx_template())
    print("written", len(ORDER), "csv templates, 1 xlsx, 1 guide")


if __name__ == "__main__":
    main()
