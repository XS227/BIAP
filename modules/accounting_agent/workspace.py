"""Local company-scoped accounting intake and SIpress adapter discovery.

No provider writes, credentials or automatic posting. A draft is not a ledger entry.
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
from .core import validate

PROVIDERS = ("tripletex", "fiken", "poweroffice", "visma", "fortnox", "economic")
KINDS = ("purchase_invoice", "sales_invoice", "expense_receipt")
TENANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

def checked_tenant(value):
    if not isinstance(value, str) or not TENANT.fullmatch(value):
        raise ValueError("Invalid company ID")
    return value

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def now():
    return datetime.now(timezone.utc).isoformat()

class Workspace:
    """Trusted local operator API. A future HTTP layer must authenticate company access."""
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        os.close(fd)
        if path.stat().st_mode & 0o077:
            raise PermissionError("Accounting database must be private (0600)")
        self.path = path
        with closing(self.connect()) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS drafts (
                company TEXT NOT NULL, id TEXT NOT NULL, fingerprint TEXT NOT NULL,
                document TEXT NOT NULL, created TEXT NOT NULL,
                PRIMARY KEY(company,id), UNIQUE(company,fingerprint)
            );
            CREATE TABLE IF NOT EXISTS events (
                company TEXT NOT NULL, draft_id TEXT NOT NULL,
                action TEXT NOT NULL, created TEXT NOT NULL
            );
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def ingest(self, company, doc):
        company = checked_tenant(company)
        if not isinstance(doc, dict):
            raise ValueError("Document must be an object")
        if doc.get("kind") not in KINDS:
            raise ValueError("Unsupported document kind")
        if "company_id" in doc and doc["company_id"] != company:
            raise ValueError("Company ID mismatch")
        if not isinstance(doc.get("currency"), str) or not re.fullmatch(r"[A-Z]{3}", doc["currency"]):
            raise ValueError("Expected three-letter currency")
        report = validate(doc)
        if report["status"] == "BLOCK":
            return report
        source = canonical(doc)
        draft_id = hashlib.sha256(source.encode()).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id,document FROM drafts WHERE company=? AND fingerprint=?",
                             (company, report["duplicate_key"])).fetchone()
            if old:
                return {"status": "EXISTING" if old[1] == source else "BLOCK",
                        "draft_id": old[0], "requires_human_review": True,
                        "errors": [] if old[1] == source else ["Conflicting document number"]}
            db.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",
                       (company, draft_id, report["duplicate_key"], source, now()))
            db.execute("INSERT INTO events VALUES (?,?,?,?)", (company, draft_id, "INGEST", now()))
        return {"status": "REVIEW", "draft_id": draft_id, "requires_human_review": True}

    def list(self, company):
        with closing(self.connect()) as db:
            return [{"draft_id": i, "created": t, "status": "REVIEW"}
                    for i,t in db.execute("SELECT id,created FROM drafts WHERE company=? ORDER BY created",
                                          (checked_tenant(company),))]

    def export(self, company, draft_id, provider=None):
        company = checked_tenant(company)
        if provider is not None and provider not in PROVIDERS:
            raise ValueError("Unknown provider")
        with closing(self.connect()) as db, db:
            row = db.execute("SELECT document FROM drafts WHERE company=? AND id=?",
                             (company,draft_id)).fetchone()
            if row is None:
                raise LookupError("Draft not found in company")
            doc = json.loads(row[0])
            db.execute("INSERT INTO events VALUES (?,?,?,?)", (company,draft_id,"EXPORT",now()))
        return {"schema": "biap.accounting.review.v1", "company_id": company,
                "draft_id": draft_id, "provider": provider, "document": doc,
                "status": "REVIEW_ONLY", "requires_human_review": True,
                "external_submission_enabled": False}

def discover_sipress(cli):
    """Get deployed adapter operation names without reading any tenant credentials."""
    cli = Path(cli).resolve(strict=True)
    env = dict(os.environ)
    env["SIPRESS_KEYS"] = "/dev/null/nonexistent"
    result = subprocess.run(["php", str(cli), "accounting", "list"], env=env,
                            capture_output=True, text=True, timeout=15, check=True)
    catalog = json.loads(result.stdout)
    if not isinstance(catalog, dict):
        raise ValueError("Unexpected SIpress catalog")
    return {p: {"operations": catalog[p], "external_submission_enabled": False}
            for p in PROVIDERS if p in catalog}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(Path.home()/".local/state/biap/accounting.sqlite3"))
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("providers"); p.add_argument("--sipress-cli", required=True)
    p = subs.add_parser("ingest"); p.add_argument("company"); p.add_argument("file")
    p = subs.add_parser("list"); p.add_argument("company")
    p = subs.add_parser("export"); p.add_argument("company"); p.add_argument("draft_id")
    p.add_argument("--provider", choices=PROVIDERS)
    a = parser.parse_args()
    if a.action == "providers":
        result = discover_sipress(a.sipress_cli)
    else:
        workspace = Workspace(a.db)
        if a.action == "ingest":
            with open(a.file, encoding="utf-8") as file:
                result = workspace.ingest(a.company, json.load(file))
        elif a.action == "list":
            result = workspace.list(a.company)
        else:
            result = workspace.export(a.company,a.draft_id,a.provider)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if isinstance(result, dict) and result.get("status") == "BLOCK":
        raise SystemExit(2)

if __name__ == "__main__":
    main()
