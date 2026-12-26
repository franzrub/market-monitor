"""The register of past signals and the list of signals that line up. Synthetic data, no network."""
import copy, datetime as dt, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import register as g

W = (2026, 52)

def stock(**kw):
    m = {"company": "Acme", "week_pct": 3.0, "excess_pct": 1.0, "z": 1.8, "unusual": True, "above_200d": True, "from_high_pct": -2.0}
    m.update(kw); return m

def part(stocks, week="2026-W52", **kw):
    p = {"week": week, "stocks": stocks, "best": [], "worst": [], "lasting": []}
    p.update(kw); return p

def weekly(us=None, europe=None, watch=None, week="2026-W52"):
    return {"week": week, "regions": {"us": part(us or {}, week), "europe": part(europe or {}, week)},
            "watchlist": part(watch or {}, week), "results": []}

def one(week="2026-W52", symbol="AAA", type="best", region="us"):
    return {"week": week, "type": type, "region": region, "symbol": symbol, "company": symbol, "results": {}}

def bars(*points):
    """(iso week, weekday, close) -> bars."""
    return [(dt.date.fromisocalendar(2027 if w < 40 else 2026, w, d), c, c, 1) for w, d, c in points]

class LinesUp(unittest.TestCase):
    def names(self, d): return [x[0] for x in g.lines_up(d)]
    def test_every_condition_is_needed(self):
        us = {"OK": stock(company="ok"), "DOWN": stock(week_pct=-1), "USUAL": stock(unusual=False),
              "LAG": stock(excess_pct=-0.1), "BELOW": stock(above_200d=False), "NEW": stock(above_200d=None),
              "FAR": stock(from_high_pct=-5.1), "EDGE": stock(company="edge", from_high_pct=-5.0, z=1.6)}
        self.assertEqual(self.names(weekly(us)), ["OK", "EDGE"])
    def test_biggest_z_first_capped_at_five_across_regions(self):
        us = {f"U{i}": stock(company=f"u{i}", z=2 + i) for i in range(4)}
        eu = {f"E{i}.DE": stock(company=f"e{i}", z=2.5 + i) for i in range(4)}
        self.assertEqual(self.names(weekly(us, eu)), ["E3.DE", "U3", "E2.DE", "U2", "E1.DE"])
    def test_one_line_per_company(self):
        d = weekly({"GOOGL": stock(company="Alphabet Inc. (Class A)", z=3), "GOOG": stock(company="Alphabet Inc. (Class C)")},
                   watch={"GOOGL": stock(company="Alphabet Inc. (Class A)", z=3)})
        self.assertEqual(self.names(d), ["GOOGL"])
    def test_region_that_kept_old_data_is_left_out(self):
        d = weekly({"A": stock()}); d["regions"]["us"]["kept"] = True
        self.assertEqual(self.names(d), [])

class Logging(unittest.TestCase):
    def data(self, week="2026-W52"):
        d = weekly({"AAA": stock(company="A"), "BBB": stock(company="B", unusual=False)}, week=week)
        d["regions"]["us"].update(best=["AAA"], worst=["BBB"], lasting=["BBB"])
        return d
    def keys(self, reg): return sorted((e["week"], e["type"], e["symbol"]) for e in reg["entries"])
    def test_logs_each_type_with_its_fields(self):
        reg = g.log(g.empty(), self.data())
        self.assertEqual([k[1:] for k in self.keys(reg)],
                         [("best", "AAA"), ("lasting strength", "BBB"), ("lines up", "AAA"), ("worst", "BBB")])
        self.assertEqual({k for k in reg["entries"][0]}, {"week", "type", "region", "symbol", "company", "results"})
    def test_same_week_twice_adds_nothing(self):
        first = g.log(g.empty(), self.data())
        self.assertEqual(g.log(copy.deepcopy(first), self.data()), first)
        changed = self.data(); changed["regions"]["us"]["best"] = ["BBB"]
        self.assertEqual(g.log(copy.deepcopy(first), changed), first)
    def test_not_logged_again_for_four_weeks(self):
        reg = g.log(g.empty(), self.data("2026-W52"))
        for week in ("2026-W53", "2027-W01", "2027-W02"):
            reg = g.log(reg, self.data(week))
        self.assertEqual(len(reg["entries"]), 4)
        reg = g.log(reg, self.data("2027-W03"))                  # four weeks after week 52
        self.assertEqual(len(reg["entries"]), 8)
    def test_region_that_kept_old_data_logs_nothing(self):
        d = self.data(); d["regions"]["us"]["kept"] = True
        self.assertEqual(g.log(g.empty(), d)["entries"], [])
    def test_watchlist_china_name_is_its_own_region(self):
        d = weekly(watch={"600111.SS": stock()})
        self.assertEqual([(e["region"], e["type"]) for e in g.log(g.empty(), d)["entries"]], [("china", "lines up")])

class Results(unittest.TestCase):
    index = bars((52, 4, 100), (3, 3, 100), (3, 5, 100), (4, 5, 102))
    def settle(self, stock_bars, week=(2027, 3), entries=None, gone=()):
        reg = {**g.empty(), "entries": entries or [one()]}
        data = {"^GSPC": self.index}
        if stock_bars is not None: data["AAA"] = stock_bars
        return g.settle(reg, week, data, set(gone)), reg
    def test_nothing_before_the_due_week(self):
        out, _ = self.settle(bars((52, 4, 10), (3, 5, 11)), week=(2027, 2))
        self.assertEqual(out, [])
    def test_change_minus_index_on_the_due_week(self):
        out, _ = self.settle(bars((52, 4, 10), (3, 5, 11), (4, 5, 99)))
        self.assertEqual([(r["horizon"], round(r["value"], 4)) for r in out], [("4", 10.0)])
    def test_holiday_week_uses_its_last_close(self):
        out, _ = self.settle(bars((52, 3, 9), (52, 4, 10), (3, 3, 12)))
        self.assertAlmostEqual(out[0]["value"], 20.0)
    def test_split_between_signal_and_due_date_changes_nothing(self):
        before = self.settle(bars((52, 4, 10), (3, 5, 11)))[0]
        after = self.settle(bars((52, 4, 5), (3, 5, 5.5)))[0]     # the fresh download restates both ends
        self.assertAlmostEqual(before[0]["value"], after[0]["value"])
    def test_no_close_in_the_due_week_is_no_price(self):
        self.assertEqual(self.settle(bars((52, 4, 10), (2, 5, 11)))[0][0]["value"], None)
        self.assertEqual(self.settle(None, gone=["AAA"])[0][0]["value"], None)
    def test_a_failed_download_is_tried_again_not_recorded(self):
        self.assertEqual(self.settle(None)[0], [])
    def test_no_index_no_result(self):
        reg = {**g.empty(), "entries": [one()]}
        self.assertEqual(g.settle(reg, (2027, 3), {"AAA": bars((52, 4, 10), (3, 5, 11))}, set()), [])
    def test_results_are_frozen(self):
        e = one(); e["results"] = {"4": 1.5}
        out, _ = self.settle(bars((52, 4, 10), (3, 5, 20)), entries=[e])
        self.assertEqual(out, [])
        reg = {**g.empty(), "entries": [e]}
        g.apply(reg, [{"week": "2026-W52", "type": "best", "symbol": "AAA", "horizon": "4", "value": 9.0}])
        self.assertEqual(e["results"]["4"], 1.5)
    def test_open_symbols_until_all_three_results(self):
        a, b = one(), one(symbol="BBB"); b["results"] = {"4": 1, "13": None, "26": 2}
        self.assertEqual(g.open_entries({**g.empty(), "entries": [a, b]}), [a])

class Table(unittest.TestCase):
    def rows(self, values):
        entries = [dict(one(symbol=f"S{i}"), results={"4": v}) for i, v in enumerate(values)]
        return next(r for r in g.table({**g.empty(), "entries": entries}) if r["type"] == "best")
    def test_below_twenty_priced_results_no_average(self):
        r = self.rows([1.0] * 19 + [None])
        self.assertEqual((r["logged"], r["h"]["4"]["n"], r["h"]["4"]["no_price"]), (20, 19, 1))
        self.assertNotIn("avg", r["h"]["4"])
    def test_from_twenty_average_and_share_that_beat(self):
        r = self.rows([2.0] * 15 + [-2.0] * 5)
        self.assertAlmostEqual(r["h"]["4"]["avg"], 1.0)
        self.assertAlmostEqual(r["h"]["4"]["beat"], 75.0)
    def test_first_possible_result_is_four_weeks_after_the_first_signal(self):
        self.assertEqual(g.first_result({**g.empty(), "entries": [one()]}), dt.date(2027, 1, 22))

class File(unittest.TestCase):
    def test_missing_file_is_an_empty_register_but_a_damaged_one_is_an_error(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "signals.json")
        self.assertEqual(g.load(p), g.empty())
        open(p, "w").write("{half")
        with self.assertRaises(ValueError): g.load(p)
        with self.assertRaises(ValueError): g.update(p, weekly())
        self.assertEqual(open(p).read(), "{half")
    def test_update_writes_entries_and_results(self):
        p = os.path.join(tempfile.mkdtemp(), "signals.json")
        d = weekly({"AAA": stock()}); d["regions"]["us"]["best"] = ["AAA"]
        g.update(p, d)
        later = weekly(week="2027-W03")
        later["results"] = [{"week": "2026-W52", "type": "best", "symbol": "AAA", "horizon": "4", "value": 2.5}]
        g.update(p, later)
        best = [e for e in json.load(open(p))["entries"] if e["type"] == "best"]
        self.assertEqual(best[0]["results"], {"4": 2.5})
        self.assertEqual(os.listdir(os.path.dirname(p)), ["signals.json"])

if __name__ == "__main__": unittest.main()
