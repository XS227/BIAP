"""SMB V2 financial intelligence route (scoped like every SMB data route): GET /global/smb/financial-intel.

Reads only the calling company's own encrypted file (datasets, profile and, for a listed company, its ``public`` section). Nothing is written, no network
call, no AI. The same block is added to POST /compute/risk as ``financialIntelligence`` through ``financial_intel.attach`` (hook in global_smb_routes.py).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from global_markets.smb import enabled, financial_intel
from global_markets.smb.store import CustomerStore, StoreCorrupt, StoreUnavailable
from global_markets.source_cache import data_root
from global_smb_scope import scoped_user

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB"])


def _gate() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail="SMB modules disabled")


@router.get("/financial-intel")
def get_financial_intel(user: str = Depends(scoped_user)) -> dict:
    _gate()
    try:
        data = CustomerStore(data_root()).load(user)
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc
    return financial_intel.compute(data.get("datasets", {}), data.get("profile"), data.get("public"))
