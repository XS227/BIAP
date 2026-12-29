"""BIAP internal accounting ledger: one SQLite file per tenant (tenant isolation), append-only hash-chained audit log, idempotency keys.

Stored: extracted fields, validation, entries. NOT stored: the uploaded file itself (only its SHA-256) - retention of the original
document is the customer's duty and is handled by the customer's own archive / accounting system."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from . import coa, journal, validate as val
from .money import D, s

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, sha256 TEXT UNIQUE, status TEXT, invoice TEXT, validation TEXT, differences TEXT, sources TEXT, created_at TEXT, deleted_at TEXT);
CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY, doc_id TEXT, status TEXT, period TEXT, body TEXT, version INTEGER, approved_by TEXT, approved_at TEXT, external TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, subject TEXT, detail TEXT, prev TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS idem(key TEXT PRIMARY KEY, response TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""


class LedgerError(ValueError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def tenant_dir(root: Path, tenant_id: str) -> Path:
    return Path(root) / "accounting" / hashlib.sha256(tenant_id.encode()).hexdigest()[:32]


class Ledger:
    def __init__(self, root: Path, tenant_id: str):
        self.tenant = tenant_id
        d = tenant_dir(root, tenant_id)
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = d / "ledger.sqlite3"
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self):
        self.db.close()

    # --- audit (append-only, hash-chained) ---------------------------------------------------------------------------------
    def audit(self, actor: str, action: str, subject: str, detail: Optional[dict] = None) -> int:
        prev = self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = prev["hash"] if prev else ""
        ts, body = now(), json.dumps(detail or {}, sort_keys=True, default=str)
        h = hashlib.sha256(f"{prev_hash}|{ts}|{actor}|{action}|{subject}|{body}".encode()).hexdigest()
        cur = self.db.execute("INSERT INTO audit(ts,actor,action,subject,detail,prev,hash) VALUES(?,?,?,?,?,?,?)", (ts, actor, action, subject, body, prev_hash, h))
        self.db.commit()
        return cur.lastrowid

    def audit_log(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT seq,ts,actor,action,subject,detail,prev,hash FROM audit ORDER BY seq")]

    def verify_audit(self) -> bool:
        prev = ""
        for r in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            h = hashlib.sha256(f"{prev}|{r['ts']}|{r['actor']}|{r['action']}|{r['subject']}|{r['detail']}".encode()).hexdigest()
            if r["prev"] != prev or r["hash"] != h:
                return False
            prev = r["hash"]
        return True

    # --- tenant chart, periods -----------------------------------------------------------------------------------------------
    def chart(self) -> dict:
        row = self.db.execute("SELECT value FROM meta WHERE key='chart'").fetchone()
        return json.loads(row["value"]) if row else coa.SAMPLE_CHART

    def set_chart(self, chart: dict, actor: str) -> None:
        errs = coa.validate_chart(chart)
        if errs:
            raise LedgerError("; ".join(errs))
        self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('chart',?)", (json.dumps(chart),))
        self.db.commit()
        self.audit(actor, "chart.set", "chart", {"accounts": len(chart["accounts"]), "sample": bool(chart.get("isSample"))})

    def periods(self) -> dict:
        row = self.db.execute("SELECT value FROM meta WHERE key='periods'").fetchone()
        return json.loads(row["value"]) if row else {}

    def set_period(self, period: str, status: str, actor: str) -> None:
        if status not in ("open", "closed"):
            raise LedgerError("period status must be open or closed")
        p = self.periods()
        p[period] = status
        self.db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('periods',?)", (json.dumps(p),))
        self.db.commit()
        self.audit(actor, "period.set", period, {"status": status})

    # --- documents ------------------------------------------------------------------------------------------------------------
    def _known(self, inv: dict, sha: str, exclude_id: Optional[str] = None) -> dict:
        org = (inv.get("supplier") or {}).get("orgNumber")
        name = (inv.get("supplier") or {}).get("name")
        dups, poss, names = [], [], set()
        for r in self.db.execute("SELECT id, sha256, invoice FROM documents WHERE deleted_at IS NULL"):
            if r["id"] == exclude_id:
                continue
            other = json.loads(r["invoice"])
            o_org, o_name = (other.get("supplier") or {}).get("orgNumber"), (other.get("supplier") or {}).get("name")
            same_sup = (org and o_org == org) or (not org and name and o_name and o_name.lower() == name.lower())
            if org and o_org == org and o_name:
                names.add(o_name)
            if r["sha256"] == sha:
                dups.append(r["id"])
            elif same_sup and inv.get("invoiceId") and other.get("invoiceId") == inv.get("invoiceId"):
                dups.append(r["id"])
            elif same_sup and (inv.get("totals") or {}).get("gross") and (other.get("totals") or {}).get("gross") == (inv["totals"]).get("gross") and other.get("issueDate") == inv.get("issueDate"):
                poss.append(r["id"])
        return {"duplicates": sorted(set(dups)), "possibleDuplicates": sorted(set(poss)), "supplierNames": sorted(names)}

    def register_document(self, actor: str, sha256: str, merged: dict, sources: list[str]) -> dict:
        """Validate + store the document and a DRAFT entry proposal. Idempotent on the content hash (a second upload returns the first)."""
        inv = merged["invoice"]
        existing = self.db.execute("SELECT id FROM documents WHERE sha256=? AND deleted_at IS NULL", (sha256,)).fetchone()
        if existing:
            self.audit(actor, "document.duplicate_upload", existing["id"], {"sha256": sha256})
            doc = self.get_document(existing["id"])
            doc["duplicateOfExisting"] = True
            return doc
        chart = self.chart()
        known = self._known(inv, sha256)
        v = val.validate(inv, differences=merged.get("differences", []), known=known, periods=self.periods(), accounts=chart["accounts"], vat_codes=chart.get("vatCodes"), jurisdiction=chart.get("jurisdiction", "NO"))
        did = "doc_" + uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,NULL)", (did, sha256, v["status"], json.dumps(inv), json.dumps(v), json.dumps(merged.get("differences", [])), json.dumps(sources), now()))
        self.db.commit()
        self.audit(actor, "document.registered", did, {"status": v["status"], "sources": sources, "issues": [i["code"] for i in v["issues"]]})
        if v["status"] != "blocked":
            self.propose_entry(actor, did)
        return self.get_document(did)

    def complete_document(self, actor: str, doc_id: str, fields: dict) -> dict:
        """The user types values the extraction left empty (or got wrong). Re-validates; when no blocking error is left, proposes a DRAFT entry
        (earlier drafts of this document are marked rejected/superseded). Refused once an entry of this document is approved or submitted."""
        from . import userfields
        cleaned, errors = userfields.clean(fields)
        if errors:
            raise LedgerError("invalid field value: " + "; ".join(f"{userfields.EDITABLE.get(k, k)}: {m}" for k, m in errors.items()))
        if not cleaned:
            raise LedgerError("no field to change")
        doc = self.get_document(doc_id)
        if any(e["status"] in ("approved", "submitted_draft") for e in doc["entries"]):
            raise LedgerError("an entry of this document is already approved; its fields cannot be changed")
        inv = userfields.apply(doc["invoice"], cleaned)
        changed = {k: {"from": _path_get(doc["invoice"], k), "to": v} for k, v in cleaned.items() if _path_get(doc["invoice"], k) != v}
        if not changed:
            raise LedgerError("the values are the same as the extracted ones")
        chart = self.chart()
        known = self._known(inv, doc["sha256"] or "", exclude_id=doc_id)
        v = val.validate(inv, differences=doc["differences"], known=known, periods=self.periods(), accounts=chart["accounts"], vat_codes=chart.get("vatCodes"), jurisdiction=chart.get("jurisdiction", "NO"))
        sources = doc["sources"] if "user" in doc["sources"] else doc["sources"] + ["user"]
        for e in doc["entries"]:
            if e["status"] == "draft":
                self.db.execute("UPDATE entries SET status='rejected' WHERE id=?", (e["id"],))
                self.audit(actor, "entry.superseded", e["id"], {"doc": doc_id, "reason": "document fields changed by the user"})
        self.db.execute("UPDATE documents SET status=?, invoice=?, validation=?, sources=? WHERE id=?", (v["status"], json.dumps(inv), json.dumps(v), json.dumps(sources), doc_id))
        self.db.commit()
        self.audit(actor, "document.fields_entered", doc_id, {"changed": changed, "status": v["status"], "issues": [i["code"] for i in v["issues"]]})
        if v["status"] != "blocked":
            self.propose_entry(actor, doc_id)
        return self.get_document(doc_id)

    def _live_validation(self, inv: dict, differences: list, stored: dict) -> dict:
        """Validate again with today's rules, so a record saved before a rule existed cannot slip past it. What depends on the other
        documents at registration time (duplicates, changed supplier name) is carried over from the stored result."""
        chart = self.chart()
        v = val.validate(inv, differences=differences, known={}, periods=self.periods(), accounts=chart["accounts"], vat_codes=chart.get("vatCodes"),
                         jurisdiction=chart.get("jurisdiction", "NO"))
        v["issues"] += [i for i in stored.get("issues", []) if i["code"] in ("duplicate", "possible_duplicate", "supplier_name_changed")]
        worst = {i["severity"] for i in v["issues"]}
        v["status"] = "blocked" if "error" in worst else "needs_review" if "warn" in worst else "ok"
        return v

    def get_document(self, doc_id: str) -> dict:
        r = self.db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if r is None or r["deleted_at"]:
            raise LedgerError("document not found")
        ents = [self._entry(e) for e in self.db.execute("SELECT * FROM entries WHERE doc_id=? ORDER BY created_at", (doc_id,))]
        inv, differences = json.loads(r["invoice"]), json.loads(r["differences"])
        v = self._live_validation(inv, differences, json.loads(r["validation"]))
        # three separate things: was it read, do the figures and tax hold together, may the current draft be approved
        missing = [f for f in ("invoiceId", "issueDate", "currency", "supplier.name", "supplier.country", "totals.net", "totals.vat", "totals.gross")
                   if _path_get(inv, f) in (None, "")]
        draft = next((e for e in ents if e["status"] == "draft"), None)
        if any(e["status"] in ("approved", "submitted_draft") for e in ents):
            reasons = ["already approved"]
        elif v["status"] == "blocked":
            reasons = [i["message"] for i in v["issues"] if i["severity"] == "error"]
        elif draft is None:
            reasons = ["there is no draft proposal"]
        else:
            reasons = journal.check_entry(draft, self.chart()) + journal.check_against_document(draft, inv)
        return {"id": r["id"], "sha256": r["sha256"], "status": v["status"], "invoice": inv, "validation": v,
                "extraction": {"status": "incomplete" if missing else "complete", "missing": missing},
                "approval": {"eligible": not reasons, "reasons": reasons},
                "differences": differences, "sources": json.loads(r["sources"]), "createdAt": r["created_at"], "entries": ents}

    def list_documents(self) -> list[dict]:
        out = []
        for r in self.db.execute("SELECT id,invoice,validation,differences,created_at FROM documents WHERE deleted_at IS NULL ORDER BY created_at DESC").fetchall():
            inv = json.loads(r["invoice"])
            status = self._live_validation(inv, json.loads(r["differences"]), json.loads(r["validation"]))["status"]
            out.append({"id": r["id"], "status": status, "invoiceId": inv.get("invoiceId"), "supplier": (inv.get("supplier") or {}).get("name"),
                        "gross": (inv.get("totals") or {}).get("gross"), "currency": inv.get("currency"), "issueDate": inv.get("issueDate"), "createdAt": r["created_at"]})
        return out

    def delete_document(self, actor: str, doc_id: str) -> None:
        """Retention/deletion: removes the extracted content of the document and its DRAFT entries; approved/submitted entries stay (accounting record)."""
        r = self.db.execute("SELECT id FROM documents WHERE id=? AND deleted_at IS NULL", (doc_id,)).fetchone()
        if not r:
            raise LedgerError("document not found")
        kept = self.db.execute("SELECT COUNT(*) c FROM entries WHERE doc_id=? AND status!='draft'", (doc_id,)).fetchone()["c"]
        self.db.execute("DELETE FROM entries WHERE doc_id=? AND status='draft'", (doc_id,))
        if kept:
            self.audit(actor, "document.delete_refused", doc_id, {"reason": "approved entries exist (accounting record)"})
            raise LedgerError("document has approved entries; they are accounting records and are kept")
        self.db.execute("UPDATE documents SET deleted_at=?, invoice='{}', validation='{}', differences='[]', sha256=NULL WHERE id=?", (now(), doc_id))
        self.db.commit()
        self.audit(actor, "document.deleted", doc_id, {})

    # --- entries --------------------------------------------------------------------------------------------------------------
    def _entry(self, r) -> dict:
        body = json.loads(r["body"])
        body.pop("status", None)
        return {**body, "id": r["id"], "docId": r["doc_id"], "status": r["status"], "period": r["period"], "version": r["version"], "approvedBy": r["approved_by"],
                "approvedAt": r["approved_at"], "external": json.loads(r["external"]) if r["external"] else None}

    def get_entry(self, entry_id: str) -> dict:
        r = self.db.execute("SELECT * FROM entries WHERE id=?", (entry_id,)).fetchone()
        if not r:
            raise LedgerError("entry not found")
        return self._entry(r)

    def propose_entry(self, actor: str, doc_id: str) -> dict:
        doc = self.get_document(doc_id)
        if doc["status"] == "blocked":
            raise LedgerError("document is blocked by validation errors; no entry is proposed")
        prop = journal.propose(doc["invoice"], self.chart())
        eid = "je_" + uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,NULL,NULL,NULL,?)", (eid, doc_id, "draft", prop.get("period"), json.dumps(prop), 1, now()))
        self.db.commit()
        self.audit(actor, "entry.proposed", eid, {"doc": doc_id, "open_lines": prop.get("openLines"), "balanced": prop.get("balanced")})
        return self.get_entry(eid)

    def repropose(self, actor: str, doc_id: str) -> dict:
        """A new draft for a document whose earlier drafts were all rejected. Never a second open or approved entry."""
        doc = self.get_document(doc_id)
        if any(e["status"] != "rejected" for e in doc["entries"]):
            raise LedgerError("this document already has an open or approved entry")
        self.propose_entry(actor, doc_id)
        return self.get_document(doc_id)

    def edit_entry(self, actor: str, entry_id: str, lines: list[dict], period: Optional[str] = None) -> dict:
        e = self.get_entry(entry_id)
        if e["status"] != "draft":
            raise LedgerError("only a draft entry can be edited")
        body = {k: e[k] for k in ("documentDate", "currency", "reasoning", "problems")}
        chart, old = self.chart(), e["lines"]
        new = []
        for i, l in enumerate(lines):
            row = {**l, "reasoning": l.get("reasoning") or "edited by the user"}
            if len(lines) == len(old):
                row["kind"] = old[i].get("kind")               # the kind of a line is the system's, not the client's
            review, _ = journal.asset_check(row, chart, e["documentDate"], e["currency"])
            proposed = row.pop("assetReview", None)
            if review:
                row["assetReview"] = review
            elif proposed and row.get("account") == chart.get("fixedAssetAccount") and "expenseAccount" in row:
                row["account"] = row.pop("expenseAccount")       # no longer a possible fixed asset: back to the expense account
            new.append(row)
        lines = body["lines"] = new
        deb = sum((D(l["amount"]) for l in lines if l.get("side") == "debit" and D(l.get("amount"))), Decimal(0))
        cre = sum((D(l["amount"]) for l in lines if l.get("side") == "credit" and D(l.get("amount"))), Decimal(0))
        body.update({"debitTotal": s(deb), "creditTotal": s(cre), "balanced": deb == cre, "openLines": [i for i, l in enumerate(lines) if not l.get("account")], "period": period or e["period"]})
        self.db.execute("UPDATE entries SET body=?, period=?, version=version+1 WHERE id=?", (json.dumps(body), body["period"], entry_id))
        self.db.commit()
        self.audit(actor, "entry.edited", entry_id, {"version": e["version"] + 1, "lines": len(lines),
                                                  "accounts": [x.get("account") for x in lines], "vatCodes": [x.get("vatCode") for x in lines],
                                                  "assetConfirmed": [x.get("account") for x in lines if x.get("assetReviewed")]})
        return self.get_entry(entry_id)

    def approve_entry(self, actor: str, entry_id: str, *, confirm: bool, expected_version: int) -> dict:
        if confirm is not True:
            raise LedgerError("explicit confirmation required")
        e = self.get_entry(entry_id)
        if e["status"] != "draft":
            raise LedgerError(f"entry is {e['status']}, not draft")
        if e["version"] != expected_version:
            raise LedgerError("the entry changed since you reviewed it; review the current version")
        if self.periods().get(e["period"]) == "closed":
            raise LedgerError(f"period {e['period']} is closed")
        doc = self.get_document(e["docId"])
        if doc["status"] == "blocked":
            raise LedgerError("document is blocked by validation errors")
        why = journal.check_entry(e, self.chart()) + journal.check_against_document(e, doc["invoice"])
        if why:
            raise LedgerError("cannot approve: " + "; ".join(why))
        self.db.execute("UPDATE entries SET status='approved', approved_by=?, approved_at=? WHERE id=?", (actor, now(), entry_id))
        self.db.commit()
        self.audit(actor, "entry.approved", entry_id, {"version": e["version"], "debit": e["debitTotal"], "credit": e["creditTotal"], "period": e["period"]})
        return self.get_entry(entry_id)

    def reject_entry(self, actor: str, entry_id: str, reason: str) -> dict:
        e = self.get_entry(entry_id)
        if e["status"] != "draft":
            raise LedgerError("only a draft entry can be rejected")
        self.db.execute("UPDATE entries SET status='rejected' WHERE id=?", (entry_id,))
        self.db.commit()
        self.audit(actor, "entry.rejected", entry_id, {"reason": reason[:300]})
        return self.get_entry(entry_id)

    def list_entries(self, status: Optional[str] = None) -> list[dict]:
        q = "SELECT * FROM entries" + (" WHERE status=?" if status else "") + " ORDER BY created_at"
        return [self._entry(r) for r in self.db.execute(q, (status,) if status else ())]

    # --- external submission (adapter, explicit second approval) ---------------------------------------------------------------
    def submit_external(self, actor: str, entry_id: str, adapter, *, idempotency_key: str, external_approval: bool, retries: int = 3, sleep=time.sleep) -> dict:
        if external_approval is not True:
            raise LedgerError("external submission needs its own explicit approval")
        if not idempotency_key:
            raise LedgerError("idempotency key required")
        prev = self.db.execute("SELECT response FROM idem WHERE key=?", (idempotency_key,)).fetchone()
        if prev:
            self.audit(actor, "external.replay", entry_id, {"key": idempotency_key})
            return json.loads(prev["response"])
        e = self.get_entry(entry_id)
        if e["status"] != "approved":
            raise LedgerError("only an approved entry can be sent")
        caps = adapter.capabilities()
        if not caps.get("createDraft"):
            self.audit(actor, "external.refused", entry_id, {"provider": adapter.name, "reason": "provider cannot create drafts"})
            raise LedgerError(f"{adapter.name} cannot create a draft voucher; nothing was sent. Enter the approved entry manually in that system.")
        last: Optional[Exception] = None
        for attempt in range(1, retries + 1):
            try:
                res = adapter.create_draft(e, idempotency_key=idempotency_key)
                break
            except adapter.Transient as exc:
                last = exc
                self.audit(actor, "external.retry", entry_id, {"attempt": attempt, "error": str(exc)[:200]})
                sleep(min(2 ** attempt, 8))
        else:
            self.audit(actor, "external.failed", entry_id, {"error": str(last)[:200]})
            raise LedgerError(f"provider unavailable after {retries} attempts: {last}")
        ext = {"provider": adapter.name, "draftId": res["draftId"], "state": "draft", "sentAt": now(), "idempotencyKey": idempotency_key}
        self.db.execute("UPDATE entries SET status='submitted_draft', external=? WHERE id=?", (json.dumps(ext), entry_id))
        out = {"entryId": entry_id, **ext}
        self.db.execute("INSERT INTO idem VALUES(?,?,?)", (idempotency_key, json.dumps(out), now()))
        self.db.commit()
        self.audit(actor, "external.draft_created", entry_id, {"provider": adapter.name, "draftId": res["draftId"], "key": idempotency_key})
        return out


def _path_get(d: dict, path: str):
    for p in path.split("."):
        d = d.get(p) if isinstance(d, dict) else None
        if d is None:
            return None
    return d
