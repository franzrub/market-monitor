import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import refresh as r

def part(cov, date): return {"coverage": cov, "end_date": date}
def week(us, eu, date):
    return {"fetched_at": date, "regions": {"us": part(us, date), "europe": part(eu, date)},
            "watchlist": part(1.0, date), "market": {"^GSPC": {"week_pct": 1}}, "errors": []}

class CoverageFallback(unittest.TestCase):
    def test_all_regions_good(self):
        merged, problems = r.merge_weekly(week(1, .9, "new"), week(1, 1, "old"))
        self.assertEqual(problems, [])
        self.assertEqual(merged["regions"]["europe"]["end_date"], "new")
    def test_bad_region_keeps_its_last_good_data(self):
        merged, problems = r.merge_weekly(week(1, .899, "new"), week(1, 1, "old"))
        self.assertEqual(merged["regions"]["europe"]["end_date"], "old")
        self.assertTrue(merged["regions"]["europe"]["kept"])
        self.assertEqual(merged["regions"]["us"]["end_date"], "new")
        self.assertNotIn("kept", merged["regions"]["us"])
        self.assertEqual(len(problems), 1)
        self.assertIn("europe", problems[0])
    def test_bad_region_with_nothing_older_is_left_out(self):
        merged, problems = r.merge_weekly(week(.5, 1, "new"), None)
        self.assertIsNone(merged["regions"]["us"])
        self.assertEqual(len(problems), 1)
    def test_nothing_usable_raises(self):
        with self.assertRaises(ValueError):
            r.merge_weekly(week(.1, .1, "new"), week(1, 1, "old"))
    def test_kept_twice_stays_marked(self):
        old, _ = r.merge_weekly(week(1, .5, "w2"), week(1, 1, "w1"))
        merged, _ = r.merge_weekly(week(1, .5, "w3"), old)
        self.assertEqual(merged["regions"]["europe"]["end_date"], "w1")
    def test_watchlist_survives_a_holiday_on_one_exchange(self):
        new = week(1, 1, "new"); new["watchlist"] = part(17 / 19, "new")     # China closed
        merged, problems = r.merge_weekly(new, week(1, 1, "old"))
        self.assertEqual((merged["watchlist"]["end_date"], problems), ("new", []))
    def test_mostly_empty_watchlist_keeps_the_last_good_one(self):
        new = week(1, 1, "new"); new["watchlist"] = part(.4, "new")
        merged, problems = r.merge_weekly(new, week(1, 1, "old"))
        self.assertEqual(merged["watchlist"]["end_date"], "old")
    def test_missing_market_figure_is_a_problem(self):
        new = week(1, 1, "new"); new["errors"] = ["^VIX: 404"]
        _, problems = r.merge_weekly(new, None)
        self.assertEqual(problems, ["^VIX: 404"])

class Register(unittest.TestCase):
    """run_one touches data/signals.json only after it has promoted a new weekly file."""
    def run_weekly(self, fetcher):
        root = tempfile.mkdtemp()
        for d in ("data", "scripts"): os.makedirs(os.path.join(root, d))
        open(os.path.join(root, "scripts", "fake.py"), "w").write(fetcher)
        keep = r.ROOT, r.DATA
        r.ROOT, r.DATA = root, os.path.join(root, "data")
        try:
            return r.run_one("weekly", "fake.py", "weekly.json", 30, lambda d: True), r.DATA
        finally:
            r.ROOT, r.DATA = keep
    FETCH = """import json, os
s = {"company": "A", "week_pct": 1, "excess_pct": 1, "z": 2, "unusual": True, "above_200d": True, "from_high_pct": 0}
p = lambda: {"week": "2026-W52", "coverage": 1, "stocks": {"AAA": s}, "best": ["AAA"], "worst": [], "lasting": []}
d = {"week": "2026-W52", "regions": {"us": p(), "europe": p()}, "watchlist": p(), "market": {}, "errors": [], "results": []}
json.dump(d, open(os.path.join(os.environ["MARKET_DASH_ROOT"], "data", "weekly.json"), "w"))
"""
    def test_successful_run_logs(self):
        (ok, _), data = self.run_weekly(self.FETCH)
        self.assertTrue(ok)
        self.assertTrue(json.load(open(os.path.join(data, "signals.json")))["entries"])
    def test_failed_run_leaves_no_register(self):
        (ok, _), data = self.run_weekly(self.FETCH + "raise SystemExit(1)")
        self.assertFalse(ok)
        self.assertEqual(os.listdir(data), [])

if __name__ == "__main__": unittest.main()
