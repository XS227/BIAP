"""FastAPI dependency that turns (token user, X-BIAP-Company header) into the storage scope key of one company.

``scoped_user`` replaces ``require_user_id`` on every SMB data route: the route code is unchanged and still passes "the user" to the store, but the
store now addresses that company's own encrypted file. A company id that does not belong to the caller is a 404 (never silently the main company).
"""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, HTTPException

from auth import require_user_id
from global_markets.smb import companies
from global_markets.smb.store import CustomerStore, StoreCorrupt, StoreUnavailable
from global_markets.source_cache import data_root


def scoped_user(user: str = Depends(require_user_id), x_biap_company: Optional[str] = Header(default=None)) -> str:
    try:
        return companies.resolve(CustomerStore(data_root()), user, x_biap_company)
    except companies.CompanyError as exc:
        raise HTTPException(status_code=404, detail="unknown company") from exc
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc
