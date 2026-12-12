"""Accounting & ERP agent routes (issue #141, phase 1). Flag ``AI_ACCOUNTING_ENABLED`` (default off -> 404). Every route needs a user token;
the user id is the tenant (one SQLite file per tenant). Uploaded files are processed in memory and are not stored (only their SHA-256)."""
from __future__ import annotations

import base64
import binascii
import hashlib
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_user_id
from global_markets.accounting import advisor, adapters, docextract, enabled, ocr, validate as val
from global_markets.accounting.ledger import Ledger, LedgerError
from global_markets.source_cache import data_root

router = APIRouter(prefix="/global/accounting", tags=["BIAP Global Accounting"])
MAX_B64 = 14 * 1024 * 1024


def _gate() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail="accounting module disabled")


def _ledger(user: str) -> Ledger:
    return Ledger(data_root(), user)


class UploadRequest(BaseModel):
    filename: str = Field(max_length=200)
    contentBase64: Optional[str] = Field(default=None, max_length=MAX_B64)
    qrPayloads: list[str] = Field(default_factory=list, max_length=10)


class FieldsRequest(BaseModel):
    fields: dict[str, str] = Field(min_length=1, max_length=12)


class LinesRequest(BaseModel):
    lines: list[dict]
    period: Optional[str] = None


class ApproveRequest(BaseModel):
    confirm: bool
    expectedVersion: int


class SubmitRequest(BaseModel):
    provider: str = "sandbox"
    idempotencyKey: str = Field(min_length=8, max_length=80)
    externalApproval: bool


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=600)


def _call(fn):
    try:
        return fn()
    except LedgerError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/status")
def status(user: str = Depends(require_user_id)):
    _gate()
    return {"enabled": True, "providers": adapters.MATRIX, **ocr.status(),
            "note": "Only the sandbox provider is implemented. Nothing is posted or paid by BIAP."}


@router.post("/documents")
def upload(req: UploadRequest, user: str = Depends(require_user_id)):
    _gate()
    content = b""
    if req.contentBase64:
        try:
            content = base64.b64decode(req.contentBase64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="contentBase64 is not valid base64") from exc
    if not content and not req.qrPayloads:
        raise HTTPException(status_code=422, detail="send a file and/or scanned QR/barcode payloads")
    sha = hashlib.sha256(content + b"|" + "|".join(req.qrPayloads).encode()).hexdigest()
    merged = docextract.extract(req.filename, content, req.qrPayloads) if content else docextract.extract("scan.txt", b"", req.qrPayloads)
    if not merged["sourcesPresent"]:
        raise HTTPException(status_code=422, detail={"message": "nothing could be extracted", "notes": merged["notes"]})
    led = _ledger(user)
    try:
        doc = led.register_document(user, sha, merged, merged["sourcesPresent"])
        return {**doc, "notes": merged["notes"], "qr": merged["qr"], "ocr": merged.get("ocr")}
    finally:
        led.close()


@router.get("/documents")
def documents(user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return {"documents": led.list_documents()}
    finally:
        led.close()


@router.get("/documents/{doc_id}")
def document(doc_id: str, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.get_document(doc_id))
    finally:
        led.close()


@router.get("/field-spec")
def field_spec(user: str = Depends(require_user_id)):
    _gate()
    from global_markets.accounting import userfields
    return {"editable": [{"path": k, "label": v} for k, v in userfields.EDITABLE.items()], "required": list(val.REQUIRED)}


@router.put("/documents/{doc_id}/fields")
def complete_fields(doc_id: str, req: FieldsRequest, user: str = Depends(require_user_id)):
    """The user types missing or wrong header fields; the document is re-validated and, when nothing blocks it, a DRAFT journal proposal is created."""
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.complete_document(user, doc_id, req.fields))
    finally:
        led.close()


@router.post("/documents/{doc_id}/propose")
def repropose(doc_id: str, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.repropose(user, doc_id))
    finally:
        led.close()


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        _call(lambda: led.delete_document(user, doc_id))
        return {"deleted": doc_id}
    finally:
        led.close()


@router.put("/entries/{entry_id}")
def edit_entry(entry_id: str, req: LinesRequest, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.edit_entry(user, entry_id, req.lines, req.period))
    finally:
        led.close()


@router.post("/entries/{entry_id}/approve")
def approve(entry_id: str, req: ApproveRequest, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.approve_entry(user, entry_id, confirm=req.confirm, expected_version=req.expectedVersion))
    finally:
        led.close()


@router.post("/entries/{entry_id}/reject")
def reject(entry_id: str, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return _call(lambda: led.reject_entry(user, entry_id, "rejected by user"))
    finally:
        led.close()


@router.get("/entries")
def entries(status: Optional[str] = None, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return {"entries": led.list_entries(status)}
    finally:
        led.close()


@router.post("/entries/{entry_id}/submit")
def submit(entry_id: str, req: SubmitRequest, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        try:
            adapter = adapters.get_adapter(req.provider, led.chart())
        except KeyError as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        return _call(lambda: led.submit_external(user, entry_id, adapter, idempotency_key=req.idempotencyKey, external_approval=req.externalApproval))
    finally:
        led.close()


@router.get("/audit")
def audit(user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return {"verified": led.verify_audit(), "log": led.audit_log()}
    finally:
        led.close()


@router.get("/chart")
def get_chart(user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        return led.chart()
    finally:
        led.close()


@router.put("/chart")
def put_chart(chart: dict, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        _call(lambda: led.set_chart(chart, user))
        return led.chart()
    finally:
        led.close()


@router.post("/advisor")
def ask(req: AskRequest, user: str = Depends(require_user_id)):
    _gate()
    led = _ledger(user)
    try:
        docs = [led.get_document(d["id"]) for d in led.list_documents()]
        res = advisor.answer(req.question, documents=docs, entries=led.list_entries(), chart=led.chart())
        led.audit(user, "advisor.asked", "advisor", {"confidence": res["confidence"], "used": res["usedData"][:10]})
        return res
    finally:
        led.close()
