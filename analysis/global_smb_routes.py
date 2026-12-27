"""SMB module routes: a small unlisted company enters its own data and the modules calculate on it. Flag ``SMB_MODULES_ENABLED`` (default off -> 404).

Every route needs a user token; the user id is the tenant (one encrypted file per customer). Uploaded files are processed in memory and not kept; only the
validated rows the user saved are stored (encrypted). A PDF is only ever *extracted for review*: nothing is stored or calculated from it until the user
confirms the figures. No network call, no LLM.
"""
from __future__ import annotations

import base64
import binascii
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from auth import require_user_id
from global_markets.smb import NOTICE_EN, NOTICE_FA, enabled, importer, modules, templates
from global_markets.smb.fields import MODULES, ORDER, spec
from global_markets.smb.store import CustomerStore, StoreCorrupt, StoreUnavailable
from global_markets.source_cache import data_root

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB"])
MAX_B64 = 17 * 1024 * 1024


def _gate() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail="SMB modules disabled")


def _module(name: str) -> str:
    if name not in MODULES:
        raise HTTPException(status_code=404, detail="unknown module")
    return name


def _store() -> CustomerStore:
    return CustomerStore(data_root())


def _guard(fn):
    try:
        return fn()
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc


def _decode(b64: str) -> bytes:
    try:
        return base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="contentBase64 is not valid base64") from exc


class DatasetRequest(BaseModel):
    rows: Optional[list[dict[str, Any]]] = Field(default=None, max_length=importer.MAX_ROWS)
    filename: Optional[str] = Field(default=None, max_length=200)
    contentBase64: Optional[str] = Field(default=None, max_length=MAX_B64)
    source: str = Field(default="manual", pattern="^(manual|csv|xlsx|pdf)$")
    confirmed: bool = False
    dryRun: bool = False


class PdfRequest(BaseModel):
    contentBase64: str = Field(max_length=MAX_B64)


@router.get("/spec")
def get_spec(_: str = Depends(require_user_id)) -> dict:
    _gate()
    return {"modules": [spec(m) for m in ORDER], "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}, "markets": ["NO", "SE", "DK", "FI"]}


@router.get("/templates/{module}.csv")
def get_template(module: str, _: str = Depends(require_user_id)) -> Response:
    _gate()
    return Response(templates.csv_template(_module(module)), media_type="text/csv; charset=utf-8")


@router.get("/templates.xlsx")
def get_workbook(_: str = Depends(require_user_id)) -> Response:
    _gate()
    return Response(templates.xlsx_template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/pdf/extract")
def pdf_extract(req: PdfRequest, _: str = Depends(require_user_id)) -> dict:
    _gate()
    try:
        return importer.extract_pdf(_decode(req.contentBase64))
    except importer.ImportRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/datasets/{module}")
def put_dataset(module: str, req: DatasetRequest, user: str = Depends(require_user_id)) -> dict:
    _gate()
    _module(module)
    try:
        if req.contentBase64:
            content = _decode(req.contentBase64)
            name = (req.filename or "").lower()
            if name.endswith(".csv"):
                result, source = importer.from_csv(module, content), "csv"
            elif name.endswith(".xlsx"):
                result, source = importer.from_excel(module, content), "xlsx"
            else:
                raise HTTPException(status_code=422, detail="file must be .csv or .xlsx (for PDF use /pdf/extract, review, then send the confirmed rows)")
        elif req.rows is not None:
            result, source = importer.from_records(module, req.rows), req.source
        else:
            raise HTTPException(status_code=422, detail="send rows or a file")
    except importer.ImportRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if source == "pdf" and not req.confirmed:
        raise HTTPException(status_code=422, detail="figures extracted from a PDF must be confirmed by the user before they are saved")
    out = {"module": module, "source": source, "ok": result["ok"], "rowCount": len(result["rows"]), "issues": result["issues"][:50],
           "missingColumns": result["missingColumns"], "unknownColumns": result["unknownColumns"], "saved": False}
    if result["ok"] and not req.dryRun:
        out["dataset"] = _guard(lambda: _store().put_dataset(user, module, result["rows"], source=source, confirmed=True))
        out["saved"] = True
    return out


@router.get("/datasets")
def list_datasets(user: str = Depends(require_user_id)) -> dict:
    _gate()
    return {"datasets": _guard(lambda: _store().list_datasets(user))}


@router.get("/datasets/{module}")
def get_dataset(module: str, user: str = Depends(require_user_id)) -> dict:
    _gate()
    data = _guard(lambda: _store().get_dataset(user, _module(module)))
    if not data:
        raise HTTPException(status_code=404, detail="no data saved for this module")
    return {"module": module, **data}


@router.delete("/datasets/{module}")
def delete_dataset(module: str, user: str = Depends(require_user_id)) -> dict:
    _gate()
    return {"deleted": _guard(lambda: _store().delete_dataset(user, _module(module)))}


@router.post("/compute/{module}")
def compute(module: str, user: str = Depends(require_user_id)) -> dict:
    _gate()
    data = _guard(lambda: _store().get_dataset(user, _module(module)))
    if not data or not data.get("confirmed"):
        return {"module": module, "available": False, "reason": "needs_private_data", "missingColumns": [c.name for c in MODULES[module].columns if c.required],
                "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}}
    result = modules.compute(module, data["rows"])
    return {**result, "inputRows": len(data["rows"]), "source": data.get("source"), "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}}
