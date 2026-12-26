"""Calculations of the weekly digest, on synthetic daily bars. No network."""
import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch_weekly as f

W = (2026, 52)                       # Mon 21 Dec 2026
MON = dt.date(2026, 12, 21)
UTC = dt.timezone.utc

def bars(closes, last_monday=MON, volume=100, skip=()):
    """One close per week (oldest first), repeated on every weekday of that week."""
    out = []
    for i, c in enumerate(closes):
        monday = last_monday - dt.timedelta(weeks=len(closes) - 1 - i)
        for d in range(5):
            day = monday + dt.timedelta(days=d)
            if day not in skip: out.append((day, c, c, volume))
    return out

def noisy(n, step=0.01, start=100.0):
    """n weekly closes that alternate +step and -step."""
    out = [start]
    for i in range(n - 1): out.append(out[-1] * (1 + (step if i % 2 else -step)))
    return out

class WeekSelection(unittest.TestCase):
    def at(self, *a): return f.target_week(dt.datetime(*a, tzinfo=UTC))
    def test_weekend_reports_the_week_just_ended(self):
        self.assertEqual(self.at(2026, 12, 26, 6), W)     # Saturday
        self.assertEqual(self.at(2026, 12, 27, 23), W)    # Sunday
    def test_midweek_run_reports_the_last_completed_week(self):
        self.assertEqual(self.at(2026, 12, 23, 12), (2026, 51))   # Wednesday
        self.assertEqual(self.at(2026, 12, 25, 23), (2026, 51))   # Friday: week not over
        self.assertEqual(self.at(2026, 12, 28, 6), W)             # Monday
    def test_year_boundary(self):
        self.assertEqual(self.at(2027, 1, 4, 6), (2026, 53))
    def test_unfinished_week_bars_are_ignored(self):
        b = bars([100, 110]) + [(dt.date(2026, 12, 28), 999, 999, 100)]
        self.assertAlmostEqual(f.week_move(b, W)["week_pct"], 10)

class WeekMove(unittest.TestCase):
    def test_last_close_to_last_close(self):
        m = f.week_move(bars([100, 95]), W)
        self.assertAlmostEqual(m["week_pct"], -5)
        self.assertEqual((m["start_date"], m["end_date"], m["days"]), ("2026-12-18", "2026-12-25", 5))
        self.assertAlmostEqual(m["points"], -5)
    def test_holiday_uses_the_last_day_that_traded(self):
        m = f.week_move(bars([100, 102], skip={dt.date(2026, 12, 25), dt.date(2026, 12, 18)}), W)
        self.assertEqual((m["start_date"], m["end_date"], m["days"]), ("2026-12-17", "2026-12-24", 4))
        self.assertAlmostEqual(m["week_pct"], 2)
    def test_no_bar_in_either_week_gives_none(self):
        self.assertIsNone(f.week_move(bars([100], MON), W))
        self.assertIsNone(f.week_move(bars([100, 101], MON - dt.timedelta(weeks=1)), W))

class GapAndLabel(unittest.TestCase):
    def test_gap_is_stock_minus_benchmark(self):
        m = f.metrics(bars([100, 103]), bars([100, 101]), W)
        self.assertAlmostEqual(m["excess_pct"], 2)
        self.assertAlmostEqual(m["bench_pct"], 1)
    def test_z_needs_26_prior_weekly_gaps(self):
        flat = [100.0] * 60
        self.assertIsNone(f.metrics(bars(noisy(27)), bars(flat[:27]), W)["z"])     # 25 prior gaps
        self.assertIsNotNone(f.metrics(bars(noisy(28)), bars(flat[:28]), W)["z"])  # 26 prior gaps
    def test_z_is_gap_over_its_own_usual_gap(self):
        closes = noisy(53)
        closes.append(closes[-1] * 1.05)
        m = f.metrics(bars(closes), bars([100.0] * 54), W)
        self.assertEqual(m["weeks_history"], 52)
        self.assertAlmostEqual(m["z"], 5 / m["excess_sd_pct"])
        self.assertTrue(0.9 < m["excess_sd_pct"] < 1.1)
        self.assertTrue(m["unusual"])
    def test_gap_edge_at_1_5(self):
        self.assertTrue(f.is_unusual(1.5, None))
        self.assertTrue(f.is_unusual(-1.5, None))
        self.assertFalse(f.is_unusual(1.4999, None))
    def test_volume_edge_at_2(self):
        self.assertTrue(f.is_unusual(None, 2.0))
        self.assertFalse(f.is_unusual(0.2, 1.9999))
        self.assertFalse(f.is_unusual(None, None))
    def test_volume_is_daily_average_against_prior_20_weeks(self):
        b = bars([100] * 22)
        b = [(d, c, h, 250 if d >= MON else v) for d, c, h, v in b]
        self.assertAlmostEqual(f.metrics(b, bars([100] * 22), W)["vol_ratio"], 2.5)

def stock(pct, industry="x", unusual=False, company=None):
    return {"week_pct": pct, "industry": industry, "unusual": unusual, "company": company}

def named(**kw):
    for s, m in kw.items(): m["company"] = m["company"] or s
    return kw

class Lists(unittest.TestCase):
    def test_one_line_per_company(self):
        s = named(GOOGL=stock(9, company="Alphabet Inc. (Class A)"), GOOG=stock(8, company="Alphabet Inc. (Class C)"),
                  A=stock(1), B=stock(-1))
        r = f.rank(s, 5)
        self.assertEqual(r["best"], ["GOOGL", "A"])
        self.assertEqual(r["worst"], ["B"])
    def test_also_unusual_excludes_shown_and_is_capped(self):
        s = named(**{f"S{i}": stock(20 - i, unusual=True) for i in range(12)})
        r = f.rank(s, 3)
        self.assertEqual(f.also(s, r, 5), ["S3", "S4", "S5", "S6", "S7"])
    def test_pattern_needs_three_of_one_industry(self):
        s = named(A=stock(-9, "chips"), B=stock(-8, "chips"), C=stock(-7, "banks"), D=stock(5, "oil"))
        self.assertEqual(f.pattern_of(s, f.rank(s, 5)), [])
        s["C"]["industry"] = "chips"
        self.assertEqual(f.pattern_of(s, f.rank(s, 5)),
                         [{"side": "falls", "industry": "chips", "members": ["A", "B", "C"], "of": 3}])
    def test_pattern_only_counts_the_ten_biggest(self):
        s = {f"S{i}": stock(30 - i, f"i{i}") for i in range(12)}
        for k in ("S0", "S1", "S10"): s[k]["industry"] = "chips"
        named(**s)
        self.assertEqual(f.pattern_of(s, f.rank(s, 5)), [])

class Dividends(unittest.TestCase):
    def test_fund_payout_is_not_a_fall(self):
        b = bars([100, 98])                                        # 2 paid on the Monday, nothing really lost
        a = f.with_dividends(b, [(MON, 2.0)])
        self.assertAlmostEqual(f.week_move(a, W)["week_pct"], 0)
        self.assertAlmostEqual(f.metrics(bars([100, 100]), a, W)["excess_pct"], 0)
        self.assertEqual(f.with_dividends(b, []), b)
    def test_own_dividend_counts_in_the_gap_only(self):
        b = bars([100, 96])
        m = f.metrics(b, bars([100, 100]), W, f.with_dividends(b, [(MON, 4.0)]))
        self.assertAlmostEqual(m["week_pct"], -4); self.assertAlmostEqual(m["excess_pct"], 0)
    M = {"start_date": "2026-12-18", "end_date": "2026-12-24", "start": 100.0, "week_pct": -6.0}
    def test_dividend_this_week_is_named(self):
        self.assertIn("4.0%", f.dividend_note(self.M, [(dt.date(2026, 12, 21), 4.0)]))
        self.assertIn("-2.0%", f.dividend_note(self.M, [(dt.date(2026, 12, 21), 4.0)]))
    def test_small_or_earlier_dividend_is_ignored(self):
        self.assertIsNone(f.dividend_note(self.M, [(dt.date(2026, 12, 21), 0.9)]))
        self.assertIsNone(f.dividend_note(self.M, [(dt.date(2026, 12, 18), 4.0)]))

class BigMoves(unittest.TestCase):
    def test_small_move_has_no_note(self):
        self.assertIsNone(f.big_move_note(25.0, [], W))
    def test_big_move_without_split_is_flagged(self):
        self.assertIn("no split", f.big_move_note(-31.0, [], W))
    def test_split_in_the_week_is_named(self):
        self.assertIn("2:1", f.big_move_note(-50.0, [(dt.date(2026, 12, 22), "2:1")], W))
    def test_single_broken_bar_is_dropped(self):
        b = bars([100, 100])
        b[2] = (b[2][0], 1.0, 1.0, 100)
        self.assertEqual(len(f.clean(b)), 9)

class Trend(unittest.TestCase):
    def test_strength_leaves_out_the_last_month(self):
        closes = [100.0] * 60
        closes[-53], closes[-5] = 80.0, 120.0                     # 52 weeks ago and 4 weeks ago
        closes[-1] = 500.0
        self.assertAlmostEqual(f.metrics(bars(closes), bars([100] * 60), W)["strength_pct"], 50)
    def test_strength_needs_a_full_year(self):
        self.assertIsNone(f.metrics(bars([100] * 52), bars([100] * 52), W)["strength_pct"])
    def test_above_200_day_average_four_weeks_earlier(self):
        closes = [100.0] * 56 + [50.0] * 4
        closes[-5] = 150.0
        m = f.metrics(bars(closes), bars([100] * 60), W)
        self.assertEqual((m["above_200d"], m["above_200d_4w"]), (False, True))
    def test_breadth_shares(self):
        s = {"A": dict(week_pct=1, above_200d=True, above_200d_4w=False), "B": dict(week_pct=-1, above_200d=False, above_200d_4w=False),
             "C": dict(week_pct=0, above_200d=True, above_200d_4w=True), "D": dict(week_pct=2, above_200d=None, above_200d_4w=None)}
        b = f.breadth(s)
        self.assertEqual((b["rose"], round(b["above"], 1), round(b["above_4w"], 1)), (50.0, 66.7, 33.3))
    def test_lasting_strength_needs_an_uptrend_and_one_line_per_company(self):
        m = lambda co, v, up=True: {"company": co, "strength_pct": v, "above_200d": up}
        s = {"A": m("Acme (Class A)", 90), "B": m("Acme (Class C)", 89), "C": m("c", 200, False),
             "D": m("d", None), "E": m("e", 10), "F": m("f", 50)}
        self.assertEqual(f.lasting(s, 3), ["A", "F", "E"])
    def test_sector_gap_over_several_weeks(self):
        etf, spx = bars([100] * 10 + [100, 105, 108, 109, 110]), bars([100] * 10 + [100, 100, 100, 100, 104])
        self.assertAlmostEqual(f.gap_over(etf, spx, W, 4), 6)
        self.assertIsNone(f.gap_over(bars([1, 1]), spx, W, 4))

class Regions(unittest.TestCase):
    def test_europe_benchmark_by_industry_then_sector(self):
        self.assertEqual(f.europe_benchmark("Financial Services", "Banks - Diversified"), "EXV1.DE")
        self.assertEqual(f.europe_benchmark("Technology", "Semiconductors"), "EXV3.DE")
        self.assertEqual(f.europe_benchmark("Something new", "Unknown"), "^STOXX")
    def test_coverage_counts_only_names_with_a_full_week(self):
        data = {"A.L": bars([1, 1]), "B.L": bars([1, 1]), "C.L": bars([1, 1], skip={dt.date(2026, 12, 25)}),
                "D.L": bars([1], MON - dt.timedelta(weeks=1))}
        self.assertEqual(f.full_week(["A.L", "B.L", "C.L", "D.L", "E.L"], data, W), ["A.L", "B.L"])

if __name__ == "__main__": unittest.main()
