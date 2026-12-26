import os, sys, tempfile, unittest
os.environ["MARKET_DASH_ROOT"] = tempfile.mkdtemp()      # the module makes its cache folder on import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch_trump as t

class ReuseWithoutPdfCache(unittest.TestCase):
    def test_a_report_already_read_is_not_fetched_again(self):
        filing = {"label": "278 Transaction", "url": "https://x/$FILE/a.pdf", "date": "2099-01-01"}
        seen = {"url": filing["url"], "ok": True, "coverage": 0.9, "rows": [{"n": 1}]}
        out = t.transactions([filing], "2026-07-01", [seen])
        self.assertEqual(out, [{**seen, "after_annual": True}])
    def test_a_poorly_read_or_deferred_report_is_tried_again(self):
        self.assertFalse(t.reusable({"ok": False, "method": "OCR deferred"}))
        self.assertFalse(t.reusable({"ok": True, "coverage": 0.2, "method": "text layer"}))
        self.assertTrue(t.reusable({"ok": True, "coverage": 0.2, "method": "tesseract OCR"}))

if __name__ == "__main__": unittest.main()
