import unittest
from modules.accounting_agent.core import validate, AccountingAdapter

class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.doc = dict(supplier_id="123", invoice_id="INV-1", currency="NOK",
                        date="2026-12-04", net="100", vat="25", gross="125",
                        lines=[dict(net="100", vat="25")])
    def test_valid_requires_review(self):
        self.assertEqual(validate(self.doc)["status"], "REVIEW")
    def test_bad_total(self):
        self.doc["gross"] = "126"
        self.assertEqual(validate(self.doc)["status"], "BLOCK")
    def test_duplicate(self):
        self.assertEqual(validate(self.doc, [validate(self.doc)["duplicate_key"]])["status"], "BLOCK")
    def test_missing_lines(self):
        del self.doc["lines"]
        self.assertEqual(validate(self.doc)["status"], "BLOCK")
    def test_nonfinite(self):
        self.doc["vat"] = "NaN"
        self.assertEqual(validate(self.doc)["status"], "BLOCK")
    def test_no_external_write(self):
        with self.assertRaises(NotImplementedError):
            AccountingAdapter().submit("tenant", "draft", "approval")

if __name__ == "__main__":
    unittest.main()
