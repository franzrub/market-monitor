#!/usr/bin/env python3
"""Build the two static company lists. Run by hand when the indices change, not weekly.
  data/universe_europe.csv  members of seven national indices (Wikipedia index pages),
                            each symbol checked on Yahoo; sector and industry are Yahoo's.
  data/universe_us.csv      S&P 500 (datasets project), GICS sector and sub-industry."""
import csv, datetime, html.parser, io, json, os, re, subprocess, sys, time, urllib.parse

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
WIKI = "https://en.wikipedia.org/wiki/"
US_CSV = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
# order matters: a company listed twice keeps the listing of the first index
INDICES = [("FTSE 100", "FTSE_100_Index", ".L", "Company"), ("DAX", "DAX", ".DE", "Company"),
           ("CAC 40", "CAC_40", ".PA", "Company"), ("FTSE MIB", "FTSE_MIB", ".MI", "Company"),
           ("IBEX 35", "IBEX_35", ".MC", "Company"), ("AEX", "AEX_index", ".AS", "Company"),
           ("SMI", "Swiss_Market_Index", ".SW", "Name")]
COUNTRY = {".L": "United Kingdom", ".DE": "Germany", ".PA": "France", ".MI": "Italy",
           ".MC": "Spain", ".AS": "Netherlands", ".SW": "Switzerland"}
FIELDS = ["symbol", "company", "country", "sector", "industry", "index", "source", "checked"]
LEGAL = r"\b(s\.?p\.?a|s\.?a|s\.?e|a\.?g|n\.?v|plc|ltd|limited|group|holding|holdings|company|se|sa|nv|ag|spa|the)\b"

class _Tables(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.tables, self.stack, self.cell, self.skip = [], [], None, 0
    def handle_starttag(self, t, a):
        if t in ("sup", "style"): self.skip += 1
        elif t == "table": self.stack.append([])
        elif t == "tr" and self.stack: self.stack[-1].append([])
        elif t in ("td", "th") and self.stack and self.stack[-1]: self.cell = []
    def handle_endtag(self, t):
        if t in ("sup", "style"): self.skip -= 1
        elif t == "table" and self.stack: self.tables.append(self.stack.pop())
        elif t in ("td", "th") and self.cell is not None:
            self.stack[-1][-1].append(" ".join("".join(self.cell).split())); self.cell = None
    def handle_data(self, d):
        if self.cell is not None and not self.skip: self.cell.append(d)

def members(page, name_col):
    """[(ticker, company)] from the largest table that has both columns."""
    p = _Tables(); p.feed(page)
    best = []
    for t in p.tables:
        if not t or "Ticker" not in t[0] or name_col not in t[0]: continue
        i, j = t[0].index("Ticker"), t[0].index(name_col)
        rows = [(r[i], r[j]) for r in t[1:] if len(r) > max(i, j) and r[i]]
        if len(rows) > len(best): best = rows
    return best

def yahoo_symbol(ticker, suffix):
    t = ticker.strip().upper()
    if re.search(r"\.(L|DE|PA|MI|MC|AS|SW)$", t): return t
    return t.rstrip(".").replace(".", "-") + suffix

def _key(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(LEGAL, "", name.lower().replace(".", "")))

def dedupe(rows):
    """One row per company: same symbol or same company name -> first one wins."""
    kept, dropped, seen = [], [], {}
    for r in rows:
        keys = (r["symbol"], _key(r["company"]))
        first = next((seen[k] for k in keys if k in seen), None)
        if first: dropped.append((r, first)); continue
        for k in keys: seen[k] = r
        kept.append(r)
    return kept, dropped

def curl(url, agent="Mozilla/5.0"):
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-L", "--max-time", "30", "-A", agent, "-w", "\n%{http_code}", url],
                           capture_output=True)
        if r.returncode == 0:
            body, code = r.stdout.rsplit(b"\n", 1)
            if code == b"200": return body.decode("utf-8")
            if code == b"404": return ""
            if code in (b"401", b"403", b"429") and attempt == 3:
                sys.exit(f"blocked with HTTP {code.decode()} at {url.split('?')[0]}; stopping")
        time.sleep(3 * 2 ** attempt)
    return ""

def search(q):
    time.sleep(0.4)
    body = curl("https://query1.finance.yahoo.com/v1/finance/search?newsCount=0&quotesCount=6&q=" + urllib.parse.quote(q))
    return [x for x in json.loads(body or "{}").get("quotes", []) if x.get("quoteType") == "EQUITY"]

def has_bars(sym):
    time.sleep(0.4)
    body = curl(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=1mo&interval=1d")
    try:
        return sum(c is not None for c in json.loads(body)["chart"]["result"][0]["indicators"]["quote"][0]["close"]) >= 10
    except Exception:
        return False

def verify(ticker, company, suffix):
    """Yahoo's record for this member, or None. Falls back to a search by company name."""
    sym = yahoo_symbol(ticker, suffix)
    hit = next((x for x in search(sym) if x["symbol"] == sym), None)
    if not hit or not has_bars(sym):
        hit = next((x for x in search(company) if x["symbol"].endswith(suffix) and has_bars(x["symbol"])), None)
    return hit

def write(name, rows):
    with open(os.path.join(DATA, name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n"); w.writeheader(); w.writerows(rows)

def main():
    today = datetime.date.today().isoformat()
    us = [{"symbol": r["Symbol"].replace(".", "-"), "company": r["Security"], "country": "United States",
           "sector": r["GICS Sector"], "industry": r["GICS Sub-Industry"], "index": "S&P 500",
           "source": US_CSV, "checked": today} for r in csv.DictReader(io.StringIO(curl(US_CSV)))]
    if len(us) < 490: sys.exit(f"S&P 500 list too short: {len(us)}")
    write("universe_us.csv", us); print("US", len(us))
    rows, failed = [], []
    for index, page, suffix, col in INDICES:
        got = members(curl(WIKI + page, "market-monitor-universe/1.0"), col)
        print(index, len(got), "members on the page", flush=True)
        if len(got) < 18: sys.exit(f"{index}: members table not found")
        for ticker, company in got:
            hit = verify(ticker, company, suffix)
            if not hit or not hit.get("sector") or not hit.get("industry"):
                failed.append((index, ticker, company, "no sector/industry" if hit else "not found on Yahoo")); continue
            sym = hit["symbol"]
            if sym != yahoo_symbol(ticker, suffix): print("  resolved", ticker, "->", sym)
            rows.append({"symbol": sym, "company": " ".join((hit.get("longname") or company).split()),
                         "country": COUNTRY[sym[sym.rindex("."):]], "sector": hit["sector"],
                         "industry": hit["industry"].replace("\u2014", " - "), "index": index,
                         "source": WIKI + page, "checked": today})
    kept, dropped = dedupe(rows)
    write("universe_europe.csv", kept)
    print("Europe", len(kept))
    for name, *_ in INDICES: print(" ", name, sum(r["index"] == name for r in kept))
    for r, first in dropped: print("  duplicate", r["index"], r["symbol"], "= kept", first["index"], first["symbol"])
    for x in failed: print("  DROPPED", *x)

if __name__ == "__main__": main()
