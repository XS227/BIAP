"""Standalone BIAP Global API application.

Run this independently from the Iran production service while Global is under
development. This preserves the existing `/api/stock/*` production contract and
lets the mobile/web client point to a separate staging origin.
"""

from pathlib import Path
import subprocess

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

from global_release_routes import router as global_release_router
from global_accounting_routes import router as global_accounting_router
from global_smb_routes import router as global_smb_router
from global_smb_listed_routes import router as global_smb_listed_router
from global_smb_fin_routes import router as global_smb_fin_router
from global_smb_forecast_routes import router as global_smb_forecast_router
from global_smb_import_routes import router as global_smb_import_router
from global_routes import router as global_router
from global_source_routes import router as global_source_router
from global_markets.request_mode import StoredListsMiddleware


def _running_commit() -> str | None:
    """Commit of the checkout this process was started from (read once)."""
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent,
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


RUNNING_COMMIT = _running_commit()

app = FastAPI(title="BIAP Global research service")
# Scan/analysis JSON is >1 MB; nginx does not compress proxied responses, so
# compress at the application to keep mobile transfers short and abort-resistant.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
# Exchange lists are never downloaded inside a request; the daily universe_sync job refreshes the stored copies.
app.add_middleware(StoredListsMiddleware)
app.include_router(global_router)
app.include_router(global_accounting_router)
app.include_router(global_smb_router)
app.include_router(global_smb_listed_router)
app.include_router(global_smb_fin_router)
app.include_router(global_smb_forecast_router)
app.include_router(global_smb_import_router)
app.include_router(global_source_router)
app.include_router(global_release_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "biap-global",
        "liveTrading": False,
        "productionIranModified": False,
        "commit": RUNNING_COMMIT,
    }
