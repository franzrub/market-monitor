import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build as b

def stock(**kw):
    m = {"company": "Acme <b>", "country": "Italy", "sector": "Industrials", "industry": "Tools & Co", "benchmark": "EXH4.DE",
         "week_pct": 3.2, "excess_pct": -1.0, "z": 1.497, "vol_ratio": 1.0, "unusual": False, "above_200d": True,
         "from_high_pct": -4, "days": 5, "start_date": "2026-12-18", "end_date": "2026-12-24"}
    m.update(kw); return m

def part(stocks, **kw):
    p = {"stocks": stocks, "best": list(stocks), "worst": [], "also": [], "unusual": [], "pattern": [], "analysed": len(stocks),
         "listed": len(stocks), "start_date": "2026-12-18", "end_date": "2026-12-24", "days": 4, "missing": [], "list_checked": "2026-12-26"}
    p.update(kw); return p

def weekly(**kw):
    return {"week": "2026-W52", "market": {}, "errors": [], "watchlist": part({}),
            "regions": {"us": part({}, sectors=[]), "europe": part({"ACM.MI": stock()}, **kw)}}

class Page(unittest.TestCase):
    def test_external_text_is_escaped(self):
        h = b.page(weekly(), None, None, [], {})
        self.assertIn("Acme &lt;b&gt;", h); self.assertNotIn("Acme <b>", h)
        self.assertIn("Tools &amp; Co", h)
    def test_european_row_shows_country_symbol_and_news_link(self):
        h = b.page(weekly(), None, None, [], {})
        self.assertIn("ACM.MI · Italy", h)
        self.assertIn('href="https://finance.yahoo.com/quote/ACM.MI/news/"', h)
    def test_a_normal_move_never_reads_as_the_threshold(self):
        self.assertIn("1.4x its usual week", b.page(weekly(), None, None, [], {}))
    def test_kept_region_is_announced(self):
        self.assertIn("did not update", b.page(weekly(kept=True), None, None, [], {}))
    def test_whole_price_failure_and_partial_failure_read_differently(self):
        old = b.page(weekly(), None, None, [], {"weekly": {"ok": False, "age_hours": 170}})
        self.assertIn("price update failed", old)
        self.assertNotIn("Part of", old)
        new = b.page(weekly(), None, None, [], {"weekly": {"ok": False, "age_hours": 0.1}})
        self.assertIn("Part of the price update failed", new)
    def test_failed_searches_are_stated(self):
        h = b.page(weekly(), {"ok": True, "rows": [], "new_keys": []}, {"ok": True, "discovery_error": "x"}, [],
                   {"pelosi": {"ok": False}, "trump": {"ok": True}})
        self.assertEqual(h.count("search failed"), 2)
    def test_no_data_at_all_still_builds(self):
        self.assertIn("No price data", b.page(None, None, None, [], {}))
    def test_empty_line_up_is_said(self):
        self.assertIn("No stock met all the conditions this week.", b.page(weekly(), None, None, [], {}))
    def test_register_says_too_early_and_first_date(self):
        reg = {"entries": [{"week": "2026-W52", "type": "best", "region": "us", "symbol": "A", "company": "A", "results": {}}]}
        h = b.page(weekly(), None, None, [], {}, reg)
        self.assertIn('too early<span class="tk">(0 of 20)</span>', h); self.assertIn("22 Jan 2027", h)
    def test_register_shows_signed_average_from_twenty(self):
        e = {"week": "2026-W52", "type": "worst", "region": "us", "symbol": "A", "company": "A", "results": {"4": -1.25}}
        h = b.page(weekly(), None, None, [], {}, {"entries": [e] * 20})
        self.assertIn('<span class="down">-1.2%</span>', h); self.assertIn("0% beat the index", h)
    def test_damaged_register_is_said_not_shown_as_empty(self):
        self.assertIn("could not be read", b.page(weekly(), None, None, [], {}, None))
    def test_breadth_lasting_and_sector_columns(self):
        d = weekly(breadth={"rose": 60.0, "above": 55.0, "above_4w": 50.0}, lasting=["ACM.MI"])
        d["regions"]["europe"]["stocks"]["ACM.MI"]["strength_pct"] = 41.0
        d["regions"]["us"]["sectors"] = [{"sector": "Energy", "week_pct": 1, "vs_sp500": -1, "gap_4w": 2.0, "gap_13w": None}]
        h = b.page(d, None, None, [], {})
        for text in ("60% of companies rose", "55% are above their 200-day average", "50% four weeks", "+41.0%</span> from a year to a month ago", "+2.0%", "n/a"):
            self.assertIn(text, h)
    def test_no_mockup_label_or_external_assets(self):
        h = b.page(weekly(), None, None, [], {})
        self.assertNotIn("Mock-up", h)
        for bad in ("<script", "@import", "url(", " src="): self.assertNotIn(bad, h)

class VixLegend(unittest.TestCase):
    def test_marks_the_current_band(self):
        for level, band in ((14.8, "Below 15: calm"), (15, "15 to 30: normal"), (30, "15 to 30: normal"), (30.1, "Above 30: fear")):
            self.assertIn(f"<strong>{band} (now)</strong>", b.vix_legend(level))

if __name__ == "__main__": unittest.main()
