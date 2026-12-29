"""Central data import routes (``/global/smb/import/preview`` and ``/import/commit``). Same flag and per-company scope as the other SMB routes.

Stateless: the file is sent with every call, processed in memory and never stored. ``preview`` saves nothing; ``commit`` saves only the modules the caller
approved (and, for modules that already hold data, listed in ``replace``). A bad file is a 422 with a readable message, never a 500.
"""
from __future__ import annotations

import base64
import binascii
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from global_markets.smb import enabled, import_plan as plan_mod, importer
from global_markets.smb.fields import MODULES
from global_markets.smb.store import CustomerStore, StoreCorrupt, StoreUnavailable
from global_markets.source_cache import data_root
from global_smb_routes import MAX_B64
from global_smb_scope import scoped_user

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB import"])


def _gate() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail="SMB modules disabled")


def _store() -> CustomerStore:
    return CustomerStore(data_root())


def _decode(b64: str) -> bytes:
    try:
        return base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="contentBase64 is not valid base64") from exc


class PreviewRequest(BaseModel):
    filename: str = Field(default="", max_length=200)
    contentBase64: str = Field(max_length=MAX_B64)
    module: Optional[str] = Field(default=None, max_length=30)


class CommitRequest(PreviewRequest):
    approve: list[str] = Field(default_factory=list, max_length=20)
    replace: list[str] = Field(default_factory=list, max_length=20)
    rows: Optional[dict[str, list[dict[str, Any]]]] = None
    expectSha256: Optional[str] = Field(default=None, max_length=64)


def _build(req: PreviewRequest, scope: str, rows: Optional[dict] = None) -> tuple[dict, str, Optional[str]]:
    content = _decode(req.contentBase64)
    store = _store()
    try:
        profile_cur = (store.get_profile(scope) or {}).get("currency")
        cache: dict = {}

        def existing(module: str):
            if module not in cache:
                cache[module] = store.get_dataset(scope, module)
            return cache[module]

        if rows:
            for mod, items in rows.items():
                if mod in MODULES and len(items) > importer.MAX_ROWS:
                    raise HTTPException(status_code=422, detail=f"more than {importer.MAX_ROWS} rows")
        plan = plan_mod.build_plan(req.filename, content, profile_cur=profile_cur, existing=existing, module=req.module, rows_override=rows)
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc
    except (plan_mod.PlanError, importer.ImportRejected) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:                                                       # noqa: BLE001 - a hostile or odd file must not become a 500
        raise HTTPException(status_code=422, detail=f"the file could not be processed ({type(exc).__name__})") from exc
    return plan, plan["kind"], profile_cur


@router.post("/import/preview")
def import_preview(req: PreviewRequest, scope: str = Depends(scoped_user)) -> dict:
    _gate()
    plan, _, _ = _build(req, scope)
    plan.pop("_entries", None)
    return plan


@router.post("/import/commit")
def import_commit(req: CommitRequest, scope: str = Depends(scoped_user)) -> dict:
    _gate()
    if scope.endswith(":c:demo"):
        raise HTTPException(status_code=409, detail="the demo company never receives imported data: create or select your own company first")
    plan, kind, profile_cur = _build(req, scope, req.rows)
    if req.expectSha256 and req.expectSha256 != plan["fileSha256"]:
        raise HTTPException(status_code=409, detail="the file differs from the one that was previewed: preview it again")
    if kind == "pdf" and not (req.rows or {}).get("risk"):
        return {"saved": [], "skipped": [{"module": m, "reason": "PDF figures must be reviewed and confirmed: send the confirmed rows"} for m in (req.approve or ["risk"])],
                "message": "Nothing was saved: figures read from a PDF are saved only after the user confirms them."}
    store = _store()
    try:
        hist = None
        try:
            from global_markets.smb.history import record_history
            hist = record_history
        except ImportError:
            hist = None

        def save(module: str, rows: list, source: str, extra: dict) -> None:
            store.put_dataset(scope, module, rows, source=source, confirmed=True, extra=extra)

        def note(module: str, summary: str) -> None:
            if hist:
                hist(store, scope, "import", module, summary)

        return plan_mod.commit(plan, approve=req.approve, replace=req.replace, kind=kind, profile_cur=profile_cur, save=save, note_history=note)
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc
