import os, sys, unittest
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
    def test_missing_market_figure_is_a_problem(self):
        new = week(1, 1, "new"); new["errors"] = ["^VIX: 404"]
        _, problems = r.merge_weekly(new, None)
        self.assertEqual(problems, ["^VIX: 404"])

if __name__ == "__main__": unittest.main()
