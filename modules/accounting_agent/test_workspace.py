import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from modules.accounting_agent.workspace import Workspace, discover_sipress

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Workspace(Path(self.tmp.name)/"db")
        self.doc = dict(kind="purchase_invoice", supplier_id="123", invoice_id="INV-1",
                        currency="NOK", date="2026-12-04", net="100", vat="25",
                        gross="125", lines=[dict(net="100", vat="25")])
    def test_ingest_and_export(self):
        r = self.db.ingest("company-a", self.doc)
        self.assertEqual(r["status"], "REVIEW")
        e = self.db.export("company-a",r["draft_id"],"fiken")
        self.assertEqual(e["document"],self.doc)
        self.assertFalse(e["external_submission_enabled"])
        self.assertEqual(e["status"],"REVIEW_ONLY")
    def test_company_isolation(self):
        r = self.db.ingest("company-a", self.doc)
        self.assertEqual(self.db.list("company-b"),[])
        with self.assertRaises(LookupError):
            self.db.export("company-b",r["draft_id"])
        self.assertEqual(self.db.ingest("company-b",self.doc)["status"],"REVIEW")
    def test_duplicate_retry(self):
        r = self.db.ingest("company-a",self.doc)
        second = self.db.ingest("company-a",self.doc)
        self.assertEqual(second["status"],"EXISTING")
        self.assertEqual(r["draft_id"],second["draft_id"])
        self.assertEqual(len(self.db.list("company-a")),1)
    def test_conflicting_duplicate(self):
        self.db.ingest("company-a",self.doc)
        changed = copy.deepcopy(self.doc); changed["date"]="2026-12-05"
        self.assertEqual(self.db.ingest("company-a",changed)["status"],"BLOCK")
    def test_invalid_amount(self):
        self.doc["gross"]="126"
        self.assertEqual(self.db.ingest("company-a",self.doc)["status"],"BLOCK")
        self.assertEqual(self.db.list("company-a"),[])
    def test_tenant_mismatch(self):
        self.doc["company_id"]="company-b"
        with self.assertRaises(ValueError):
            self.db.ingest("company-a",self.doc)
    def test_bad_company(self):
        with self.assertRaises(ValueError): self.db.list("../company")
    def test_private_db(self):
        self.assertEqual(self.db.path.stat().st_mode & 0o777,0o600)
    def test_provider_catalog_no_keys(self):
        cli=Path(self.tmp.name)/"sipress"; cli.touch()
        with patch("modules.accounting_agent.workspace.subprocess.run",
                   return_value=SimpleNamespace(stdout='{"fiken":{"testConnection":[]},"unknown":{}}')) as run:
            catalog=discover_sipress(cli)
            self.assertEqual(list(catalog),["fiken"])
            self.assertFalse(catalog["fiken"]["external_submission_enabled"])
            self.assertEqual(run.call_args.kwargs["env"]["SIPRESS_KEYS"],"/dev/null/nonexistent")

if __name__ == "__main__":
    unittest.main()
