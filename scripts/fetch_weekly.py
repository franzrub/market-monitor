#!/usr/bin/env python3
"""The week's figures for the US list, the European list, the watchlist, sectors and indices.
Daily bars from Yahoo's chart API (no key). Writes data/weekly.json: metrics only, no price history.
Company lists come from the static CSV files in this repo's data/; the output honours MARKET_DASH_ROOT."""
import csv, datetime as dt, json, os, random, statistics, subprocess, sys, time, urllib.parse
from collections import Counter
import register

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
INPUTS = os.path.join(REPO, "data")
OUT = os.path.join(os.environ.get("MARKET_DASH_ROOT") or REPO, "data", "weekly.json")
Z_MIN, VOL_MIN, BIG_MOVE, DIV_MIN = 1.5, 2.0, 25.0, 1.0
INDICES = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq Composite", "^STOXX": "STOXX Europe 600",
           "FTSEMIB.MI": "FTSE MIB", "^VIX": "VIX"}
CHINA = "000001.SS"
SP500_TR = "^SP500TR"      # S&P 500 with dividends, for the comparison with the sector funds
US_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV", "Consumer Discretionary": "XLY",
          "Consumer Staples": "XLP", "Energy": "XLE", "Industrials": "XLI", "Materials": "XLB", "Utilities": "XLU",
          "Real Estate": "XLRE", "Communication Services": "XLC"}
# STOXX Europe 600 sector funds (iShares, Xetra), matched to Yahoo's industry names: prefix first, then sector
EU_INDUSTRY = {
    "Banks": "EXV1.DE", "Telecom": "EXV2.DE", "Auto Manufacturers": "EXV5.DE", "Auto Parts": "EXV5.DE",
    "Chemicals": "EXV7.DE", "Specialty Chemicals": "EXV7.DE", "Agricultural Inputs": "EXV7.DE",
    "Building": "EXV8.DE", "Engineering & Construction": "EXV8.DE",
    "Lodging": "EXV9.DE", "Restaurants": "EXV9.DE", "Travel Services": "EXV9.DE", "Resorts": "EXV9.DE",
    "Gambling": "EXV9.DE", "Leisure": "EXV9.DE", "Airlines": "EXV9.DE",
    "Insurance": "EXH5.DE", "Packaged Foods": "EXH3.DE", "Beverages": "EXH3.DE", "Confectioners": "EXH3.DE",
    "Farm Products": "EXH3.DE", "Luxury Goods": "EXH7.DE", "Apparel Manufacturing": "EXH7.DE",
    "Footwear": "EXH7.DE", "Furnishings": "EXH7.DE", "Residential Construction": "EXH7.DE",
    "Household & Personal Products": "EXH7.DE", "Tobacco": "EXH7.DE",
    "Internet Retail": "EXH8.DE", "Apparel Retail": "EXH8.DE", "Specialty Retail": "EXH8.DE",
    "Home Improvement Retail": "EXH8.DE", "Department Stores": "EXH8.DE", "Grocery Stores": "EXH8.DE",
    "Discount Stores": "EXH8.DE", "Auto & Truck Dealerships": "EXH8.DE"}
EU_SECTOR = {"Technology": "EXV3.DE", "Healthcare": "EXV4.DE", "Basic Materials": "EXV6.DE", "Energy": "EXH1.DE",
             "Financial Services": "EXH2.DE", "Consumer Defensive": "EXH3.DE", "Industrials": "EXH4.DE",
             "Communication Services": "EXH6.DE", "Utilities": "EXH9.DE", "Real Estate": "EXI5.DE",
             "Consumer Cyclical": "EXH7.DE"}

def europe_benchmark(sector, industry):
    return next((e for p, e in EU_INDUSTRY.items() if industry.startswith(p)), None) or EU_SECTOR.get(sector, "^STOXX")

# ---- calculations. A bar is (date, close, high, volume); a week is (ISO year, ISO week) ----
def iso(d): return tuple(d.isocalendar())[:2]
def monday(week): return dt.date.fromisocalendar(*week, 1)

def target_week(now):
    """The latest completed week: the current one only from Saturday (UTC)."""
    d = now.astimezone(dt.timezone.utc).date()
    return iso(d if d.weekday() >= 5 else d - dt.timedelta(days=d.weekday() + 1))

def clean(bars):
    """Drop a single broken bar: a close 5 times away from both neighbours."""
    far = lambda a, b: a > 5 * b or b > 5 * a
    return [x for i, x in enumerate(bars)
            if not (0 < i < len(bars) - 1 and far(x[1], bars[i-1][1]) and far(x[1], bars[i+1][1]))]

def upto(bars, week):
    end = monday(week) + dt.timedelta(days=6)
    return [x for x in bars if x[0] <= end]

def weekly_closes(bars):
    return {iso(d): (d, c) for d, c, _, _ in bars}

def with_dividends(bars, divs):
    """The same bars with earlier closes lowered by each dividend, so a payout does not look like a fall.
    Sector funds all pay on the same day each quarter; without this a whole sector seems to lag that week."""
    out, factor, left = [], 1.0, sorted(divs, reverse=True)
    for i in range(len(bars) - 1, -1, -1):
        d, c, h, v = bars[i]
        while left and left[0][0] > d:
            _, x = left.pop(0)
            if i < len(bars) - 1 and 0 < x < c / 2: factor *= 1 - x / c
        out.append((d, c * factor, h * factor, v))
    return out[::-1]

def week_move(bars, week):
    w = weekly_closes(bars)
    prev = iso(monday(week) - dt.timedelta(days=7))
    if week not in w or prev not in w: return None
    (d0, a), (d1, b) = w[prev], w[week]
    return {"start_date": d0.isoformat(), "end_date": d1.isoformat(), "start": a, "end": b,
            "week_pct": (b / a - 1) * 100, "points": b - a, "days": sum(iso(x[0]) == week for x in bars)}

def returns(closes):
    """Week-on-week returns, only between weeks at most 14 days apart."""
    ks = sorted(closes)
    return {k: closes[k][1] / closes[a][1] - 1 for a, k in zip(ks, ks[1:]) if (monday(k) - monday(a)).days <= 14}

def is_unusual(z, vol_ratio):
    return bool((z is not None and abs(z) >= Z_MIN) or (vol_ratio is not None and vol_ratio >= VOL_MIN))

def above_200d(bars):
    closes = [x[1] for x in bars]
    return closes[-1] > statistics.mean(closes[-200:]) if len(closes) >= 200 else None

def change(bars, week, back, skip=0):
    """% from the last close of the week `back` weeks ago to that of the week `skip` weeks ago."""
    w = weekly_closes(bars)
    a, b = (iso(monday(week) - dt.timedelta(weeks=n)) for n in (back, skip))
    return (w[b][1] / w[a][1] - 1) * 100 if a in w and b in w else None

def gap_over(bars, bench, week, weeks):
    a, b = change(upto(bars, week), week, weeks), change(upto(bench, week), week, weeks)
    return None if a is None or b is None else a - b

def breadth(stocks):
    """Share that rose this week, and share above the 200-day average now and 4 weeks ago (same names)."""
    share = lambda xs: 100 * sum(xs) / len(xs) if xs else None
    both = [m for m in stocks.values() if m.get("above_200d") is not None and m.get("above_200d_4w") is not None]
    return {"rose": share([m["week_pct"] > 0 for m in stocks.values()]), "above": share([m["above_200d"] for m in both]),
            "above_4w": share([m["above_200d_4w"] for m in both])}

def lasting(stocks, n):
    """Highest return from 52 to 4 weeks ago among names still above their 200-day average."""
    out, seen = [], set()
    for s in sorted((s for s in stocks if stocks[s].get("strength_pct") is not None and stocks[s]["above_200d"]),
                    key=lambda s: -stocks[s]["strength_pct"]):
        k = company_key(stocks[s]["company"])
        if k not in seen: seen.add(k); out.append(s)
    return out[:n]

def metrics(bars, bench, week, paid=None):
    """`paid`: the same bars with dividends, used only for the gap to the benchmark. The rest is plain price."""
    bars, bench, paid = upto(bars, week), upto(bench, week), upto(paid or bars, week)
    m, b = week_move(bars, week), week_move(bench, week)
    if not m or not b: return None
    rs, rb = returns(weekly_closes(paid)), returns(weekly_closes(bench))
    gaps = [rs[k] - rb[k] for k in sorted(rs) if k < week and k in rb][-52:]
    excess = week_move(paid, week)["week_pct"] - b["week_pct"]
    z = sd = None
    if len(gaps) >= 26:
        sd = statistics.stdev(gaps) * 100
        if sd > 1e-9: z = excess / sd
    now = [v for d, _, _, v in bars if iso(d) == week and v > 0]
    old = [v for d, _, _, v in bars if monday(week) - dt.timedelta(weeks=20) <= d < monday(week) and v > 0]
    vol = statistics.mean(now) / statistics.mean(old) if now and len(old) >= 40 else None
    end = dt.date.fromisoformat(m["end_date"])
    high = max(h for d, _, h, _ in bars if end - dt.timedelta(days=365) < d <= end)
    m.update(bench_pct=b["week_pct"], excess_pct=excess, excess_sd_pct=sd, z=z, weeks_history=len(gaps), vol_ratio=vol,
             above_200d=above_200d(bars), above_200d_4w=above_200d(upto(bars, iso(monday(week) - dt.timedelta(weeks=4)))),
             strength_pct=change(bars, week, 52, 4),
             from_high_pct=(m["end"] / high - 1) * 100, unusual=is_unusual(z, vol))
    return m

def big_move_note(week_pct, splits, week):
    """Text for a move above 25%, so a split or a bad figure is not read as news."""
    if abs(week_pct) <= BIG_MOVE: return None
    near = [ratio for d, ratio in splits if monday(week) - dt.timedelta(days=7) <= d <= monday(week) + dt.timedelta(days=6)]
    if near: return f"Move above 25% with a {near[0]} stock split around this week. The figure may be distorted."
    return "Move above 25%: no split in the price data explains it. Check the news before relying on it."

def dividend_note(m, divs):
    """Text when the share went ex-dividend this week: the price drops by about that much, holders lose nothing."""
    paid = sum(x for d, x in divs if m["start_date"] < d.isoformat() <= m["end_date"]) / m["start"] * 100
    if paid < DIV_MIN: return None
    return f"A dividend of about {paid:.1f}% came off the price this week. Without it the move would be {m['week_pct'] + paid:+.1f}%."

def full_week(symbols, data, week):
    """Symbols with both weekly closes that traded up to the last day most of their exchange did."""
    moves = {s: week_move(upto(data[s], week), week) for s in symbols if s in data}
    suffix = lambda s: s[s.rfind("."):] if "." in s else ""
    ends = {}
    for s, m in moves.items():
        if m: ends.setdefault(suffix(s), Counter())[m["end_date"]] += 1
    return [s for s in symbols if moves.get(s) and moves[s]["end_date"] == ends[suffix(s)].most_common(1)[0][0]]

def company_key(name): return name.split(" (Class")[0]

def rank(stocks, n):
    """order: every company once, best week first. best/worst: the n biggest rises and falls."""
    order, seen = [], set()
    for s in sorted(stocks, key=lambda s: -stocks[s]["week_pct"]):
        k = company_key(stocks[s]["company"])
        if k not in seen: seen.add(k); order.append(s)
    return {"order": order, "best": [s for s in order if stocks[s]["week_pct"] > 0][:n],
            "worst": [s for s in order[::-1] if stocks[s]["week_pct"] < 0][:n]}

def also(stocks, ranked, n):
    shown = set(ranked["best"] + ranked["worst"])
    rest = [s for s in ranked["order"] if stocks[s]["unusual"] and s not in shown]
    return sorted(rest, key=lambda s: -abs(stocks[s]["week_pct"]))[:n]

def pattern_of(stocks, ranked):
    """Industries with 3+ names among the 10 biggest falls or rises."""
    found, order = [], ranked["order"]
    for side, rows in (("falls", [s for s in order[::-1] if stocks[s]["week_pct"] < 0][:10]),
                       ("rises", [s for s in order if stocks[s]["week_pct"] > 0][:10])):
        groups = {}
        for s in rows: groups.setdefault(stocks[s]["industry"], []).append(s)
        for name, members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            if len(members) >= 3: found.append({"side": side, "industry": name, "members": members, "of": len(rows)})
    return found

# ---- fetching ----
class Blocked(Exception): pass
_blocked = [0]

def yahoo(symbol, start, end):
    """(bars, splits, dividends). Yahoo answers 429 to Python's own HTTP stack, so this goes through curl."""
    ts = lambda d: int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
    reason = ""
    for attempt in range(4):
        url = (f"https://query{1 + attempt % 2}.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
               f"?period1={ts(start)}&period2={ts(end)}&interval=1d&events=split,div")
        r = subprocess.run(["curl", "-sS", "-L", "--max-time", "25", "-A", "Mozilla/5.0", "-w", "\n%{http_code}", url],
                           capture_output=True)
        body, code = r.stdout.rsplit(b"\n", 1) if r.returncode == 0 else (r.stderr, b"0")
        if code == b"200" and body.startswith(b'{"chart"'):
            _blocked[0] = 0
            return parse(json.loads(body))
        if code == b"404": raise LookupError("not found (404)")
        reason = f"HTTP {code.decode()}"
        if code in (b"401", b"403", b"429", b"999"):
            _blocked[0] += 1
            if _blocked[0] >= 6: raise Blocked(f"Yahoo is blocking requests ({reason})")
        time.sleep(5 * 2 ** attempt + random.random())
    raise IOError(reason or "no answer")

def parse(doc):
    r = doc["chart"]["result"][0]
    q, off = r["indicators"]["quote"][0], r["meta"].get("gmtoffset") or 0
    day = lambda t: dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date()
    bars = {day(t): (c, h or c, v or 0) for t, c, h, v in
            zip(r.get("timestamp", []), q.get("close", []), q.get("high", []), q.get("volume", [])) if c}
    splits = [(day(s["date"]), s["splitRatio"]) for s in ((r.get("events") or {}).get("splits") or {}).values()]
    divs = [(day(x["date"]), x["amount"]) for x in ((r.get("events") or {}).get("dividends") or {}).values()]
    return clean([(d, *bars[d]) for d in sorted(bars)]), splits, divs

def read_csv(name):
    with open(os.path.join(INPUTS, name), encoding="utf-8") as f: return list(csv.DictReader(f))

# ---- assembly ----
def measure(rows, bars, splits, divs, week):
    """{symbol: metrics} for the rows (symbol, company, ..., benchmark) that have a full week."""
    have = full_week([r["symbol"] for r in rows], bars, week)
    out = {}
    for r in rows:
        s = r["symbol"]
        if s not in have or r["benchmark"] not in bars: continue
        bench = with_dividends(bars[r["benchmark"]], divs.get(r["benchmark"], []))
        m = metrics(bars[s], bench, week, with_dividends(bars[s], divs.get(s, [])))
        if not m: continue
        m.update({k: r[k] for k in ("company", "country", "sector", "industry", "benchmark") if k in r})
        notes = [big_move_note(m["week_pct"], splits.get(s, []), week), dividend_note(m, divs.get(s, []))]
        if any(notes): m["note"] = " ".join(n for n in notes if n)
        out[s] = m
    return out

def part(rows, stocks, week, now):
    common = lambda key: Counter(m[key] for m in stocks.values()).most_common(1)[0][0] if stocks else None
    return {"week": "%d-W%02d" % week, "fetched_at": now.isoformat(), "listed": len(rows), "analysed": len(stocks),
            "coverage": len(stocks) / len(rows) if rows else 0, "missing": [r["symbol"] for r in rows if r["symbol"] not in stocks],
            "start_date": common("start_date"), "end_date": common("end_date"), "days": common("days"), "stocks": stocks}

def region(rows, bars, splits, divs, week, now, n_best, n_also):
    stocks = measure(rows, bars, splits, divs, week)
    ranked = rank(stocks, n_best)
    out = part(rows, stocks, week, now)
    out.update(best=ranked["best"], worst=ranked["worst"], also=also(stocks, ranked, n_also),
               unusual=[s for s in ranked["order"] if stocks[s]["unusual"]], pattern=pattern_of(stocks, ranked),
               list_checked=rows[0].get("checked"),
               breadth=breadth(stocks), lasting=lasting(stocks, n_best))
    return out

def rounded(x):
    if isinstance(x, float): return round(x, 4)
    if isinstance(x, dict): return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, list): return [rounded(v) for v in x]
    return x

def main():
    now = dt.datetime.now(dt.timezone.utc)
    week = target_week(now)
    start, end = monday(week) - dt.timedelta(weeks=61), monday(week) + dt.timedelta(days=8)
    # past signals still waiting for a result are followed even after they leave the lists
    errors, gone = [], set()
    try:
        reg = register.load()
    except ValueError as e:
        reg = register.empty(); errors.append(f"signals.json unreadable: {e}")
    waiting = register.open_entries(reg)
    start = min([start] + [register.monday(e["week"]) - dt.timedelta(days=7) for e in waiting])
    us, eu, watch = read_csv("universe_us.csv"), read_csv("universe_europe.csv"), read_csv("watchlist.csv")
    for r in us: r["benchmark"] = US_ETF[r["sector"]]
    for r in eu: r["benchmark"] = europe_benchmark(r["sector"], r["industry"])
    in_us = {r["symbol"]: r for r in us}
    for r in watch:
        s = r["symbol"]
        r.update({k: v for k, v in in_us.get(s, {}).items() if k in ("company", "country", "sector", "industry", "benchmark")})
        r.setdefault("benchmark", CHINA if s.endswith((".SS", ".SZ")) else "^GSPC")

    market = list(INDICES) + [SP500_TR, CHINA] + list(US_ETF.values()) + sorted({r["benchmark"] for r in eu})
    symbols = list(dict.fromkeys(market + [r["symbol"] for r in us + eu + watch] + [e["symbol"] for e in waiting]))
    bars, splits, divs, began = {}, {}, {}, time.time()
    print(f"week {week[0]}-W{week[1]:02d}: {len(symbols)} symbols", flush=True)
    for i, s in enumerate(symbols):
        try:
            b, splits[s], divs[s] = yahoo(s, start, end)
            bars[s] = upto(b, week)
        except Blocked as e:
            sys.exit(f"{e} after {i} symbols; stopping")
        except Exception as e:
            if isinstance(e, LookupError): gone.add(s)
            print("  FAIL", s, e, flush=True)
            if s in market: errors.append(f"{s}: {e}")
        if i % 100 == 99: print(f"  {i + 1} symbols, {time.time() - began:.0f} s", flush=True)
        time.sleep(0.35 + random.random() * 0.2)

    # a European sector fund with no usable week or too little history gives way to the STOXX 600
    for r in eu:
        b = bars.get(r["benchmark"], [])
        if not week_move(b, week) or len(returns(weekly_closes(b))) < 27: r["benchmark"] = "^STOXX"
    errors = [e for e in errors if not e.startswith("EX")]

    indices = {}
    for s, name in INDICES.items():
        m = week_move(bars.get(s, []), week)
        if m: indices[s] = {"name": name, **m}
        elif not any(e.startswith(s + ":") for e in errors): errors.append(f"{s}: no data for the week")
    sectors = []
    for name, etf in US_ETF.items():
        fund, sp = with_dividends(bars.get(etf, []), divs.get(etf, [])), bars.get(SP500_TR) or bars.get("^GSPC", [])
        m = week_move(fund, week)
        if m and week_move(sp, week):
            sectors.append({"sector": name, "etf": etf, "week_pct": m["week_pct"],
                            "vs_sp500": gap_over(fund, sp, week, 1),
                            **{f"gap_{n}w": gap_over(fund, sp, week, n) for n in (4, 13)}})
    us_part = region(us, bars, splits, divs, week, now, 5, 5)
    us_part["sectors"] = sorted(sectors, key=lambda x: -x["vs_sp500"])
    out = {"fetched_at": now.isoformat(), "week": "%d-W%02d" % week, "seconds": round(time.time() - began),
           "symbols": len(symbols), "errors": errors, "market": indices,
           "results": register.settle(reg, week, bars, gone),
           "regions": {"us": us_part, "europe": region(eu, bars, splits, divs, week, now, 3, 3)},
           "watchlist": part(watch, measure(watch, bars, splits, divs, week), week, now)}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rounded(out), f, indent=0, ensure_ascii=False)
    for k, p in [*out["regions"].items(), ("watchlist", out["watchlist"])]:
        print(f"{k}: {p['analysed']}/{p['listed']} ({p['coverage']:.1%}), missing {p['missing'][:15]}")
    print("seconds", out["seconds"], "errors", errors)

if __name__ == "__main__": main()
