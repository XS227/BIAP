"""Demo rows for every SMB module, read from the fixture files in ``demo/`` (byte copies of docs/smb/samples and docs/smb/templates; fictional company).

Read at request time through the normal CSV importer, so the demo goes through exactly the same checks as a user's file. Never saved by the server.
"""
from __future__ import annotations

from pathlib import Path

from . import importer
from .fields import MODULES

LABEL = "Demo data (fictional company)"
NOTES = "Fictional figures for a made-up Nordic company. Nothing here is real. Review them in the form, change what you like, then save."
_DIR = Path(__file__).parent / "demo"


def demo(module: str) -> dict:
    if module not in MODULES:
        raise KeyError(module)
    result = importer.from_csv(module, (_DIR / f"{module}.csv").read_bytes())
    return {"module": module, "label": LABEL, "rows": result["rows"], "notes": NOTES}
