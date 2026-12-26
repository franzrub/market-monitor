import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import make_universe_europe as u

def row(sym, co): return {"symbol": sym, "company": co}

class Dedupe(unittest.TestCase):
    def test_same_symbol_in_two_indices_is_kept_once(self):
        kept, dropped = u.dedupe([row("AIR.PA", "Airbus SE"), row("AIR.PA", "Airbus SE")])
        self.assertEqual([r["symbol"] for r in kept], ["AIR.PA"])
        self.assertEqual(len(dropped), 1)
    def test_double_listing_keeps_the_first(self):
        kept, dropped = u.dedupe([row("ULVR.L", "Unilever PLC"), row("UNA.AS", "Unilever plc"),
                                  row("STMPA.PA", "STMicroelectronics N.V."), row("STMMI.MI", "STMicroelectronics NV")])
        self.assertEqual([r["symbol"] for r in kept], ["ULVR.L", "STMPA.PA"])
    def test_different_companies_are_not_merged(self):
        kept, _ = u.dedupe([row("SAN.PA", "Sanofi"), row("SAN.MC", "Banco Santander, S.A."),
                            row("MRK.DE", "Merck KGaA")])
        self.assertEqual(len(kept), 3)

class Symbols(unittest.TestCase):
    def test_suffix_added_and_london_dot_becomes_dash(self):
        self.assertEqual(u.yahoo_symbol("BT.A", ".L"), "BT-A.L")
        self.assertEqual(u.yahoo_symbol("NOVN", ".SW"), "NOVN.SW")
    def test_ticker_that_already_has_a_suffix_is_kept(self):
        self.assertEqual(u.yahoo_symbol("AIR.PA", ".DE"), "AIR.PA")

class Tables(unittest.TestCase):
    def test_reads_the_members_table_by_its_headers(self):
        page = ("<table><tr><th>Year</th></tr><tr><td>1</td></tr></table>"
                "<table><tr><th>Company</th><th>Ticker</th></tr>"
                "<tr><td><a>Acme</a><sup class='reference'>[1]</sup></td><td>ACM</td></tr></table>")
        self.assertEqual(u.members(page, "Company"), [("ACM", "Acme")])

if __name__ == "__main__": unittest.main()
