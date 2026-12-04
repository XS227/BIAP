import unittest
from unittest.mock import patch
from types import SimpleNamespace
from .documents import extract

class DocumentTests(unittest.TestCase):
    def test_reject_unknown(self):
        with self.assertRaises(ValueError):
            extract(b"unknown")
    def test_empty(self):
        with self.assertRaises(ValueError):
            extract(b"")
    @patch("modules.accounting_agent.documents.subprocess.run")
    def test_pdf(self, run):
        run.return_value = SimpleNamespace(stdout=b"Invoice 123")
        self.assertEqual(extract(b"%PDF-1.4")["text"], "Invoice 123")
        self.assertEqual(run.call_args.args[0][0], "pdftotext")
    @patch("modules.accounting_agent.documents.subprocess.run")
    def test_image(self, run):
        run.return_value = SimpleNamespace(stdout=b"")
        self.assertEqual(extract(b"\xff\xd8\xff")["status"], "MANUAL_EXTRACTION_REQUIRED")
