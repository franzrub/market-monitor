#!/usr/bin/env python3
"""The signals that line up this week, and data/signals.json: the register of past signals.
An entry holds no price. A result is computed once, from one fresh split-adjusted download for both
ends, as the stock's change minus its index's over the same dates, and is then frozen."""
import datetime as dt, json, os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "signals.json")
HORIZONS = (4, 13, 26)
INDEX = {"us": "^GSPC", "europe": "^STOXX", "china": "000001.SS"}
TYPES = ("lines up", "best", "worst", "lasting strength")
REPEAT_WEEKS, MIN_RESULTS = 4, 20

def week_of(text): return (int(text[:4]), int(text[-2:]))
def monday(text): return dt.date.fromisocalendar(*week_of(text), 1)
def company_key(name): return name.split(" (Class")[0]

def parts(weekly):
    """(name, part) for the parts that updated; one that kept old data gives no signal."""
    all_parts = [*weekly["regions"].items(), ("watchlist", weekly["watchlist"])]
    return [(k, p) for k, p in all_parts if p and not p.get("kept")]

def lines_up(weekly, limit=5):
    """[(symbol, part name, metrics)]: rose, unusual, beat the benchmark, in a long uptrend, near its high."""
    found = [(s, name, m) for name, p in parts(weekly) for s, m in p["stocks"].items()
             if m["week_pct"] > 0 and m["unusual"] and m["excess_pct"] > 0 and m.get("above_200d") is True
             and m["from_high_pct"] >= -5]
    out, seen = [], set()
    for s, name, m in sorted(found, key=lambda x: -(x[2]["z"] if x[2].get("z") is not None else float("-inf"))):
        k = company_key(m["company"])
        if k not in seen: seen.add(k); out.append((s, name, m))
    return out[:limit]

# ---- the register ----
def empty(): return {"done": {}, "entries": []}

def region_of(symbol, part):
    if part != "watchlist": return part
    return "china" if symbol.endswith((".SS", ".SZ")) else "us"

def log(reg, weekly):
    """Add this week's signals. A part is logged once per week; a symbol and type not again for 4 weeks."""
    picked = {}
    for s, name, m in lines_up(weekly): picked.setdefault(name, []).append(("lines up", s, m))
    for name, p in parts(weekly):
        week = p["week"]
        if week in reg["done"].get(name, []): continue
        new = picked.get(name, [])
        if name != "watchlist":
            new = new + [(t, s, p["stocks"][s]) for t, key in (("best", "best"), ("worst", "worst"), ("lasting strength", "lasting"))
                         for s in p.get(key, [])]
        for type_, s, m in new:
            if any(e["symbol"] == s and e["type"] == type_ and abs((monday(week) - monday(e["week"])).days) < 7 * REPEAT_WEEKS
                   for e in reg["entries"]): continue
            reg["entries"].append({"week": week, "type": type_, "region": region_of(s, name), "symbol": s,
                                   "company": m["company"], "results": {}})
        reg["done"].setdefault(name, []).append(week)
    return reg

def open_entries(reg):
    return [e for e in reg["entries"] if any(str(h) not in e["results"] for h in HORIZONS)]

def settle(reg, week, bars, gone):
    """Results now due, as [{week, type, symbol, horizon, value}]. value None means no price at the due date.
    bars: {symbol: [(date, close, ...)]} from this run; gone: symbols Yahoo no longer knows. A symbol in
    neither failed to download and is tried again next time."""
    out = []
    def last_in(series, monday_):
        iso = monday_.isocalendar()[:2]
        rows = [x for x in series if x[0].isocalendar()[:2] == iso]
        return rows[-1] if rows else None
    def on_or_before(series, day):
        rows = [x for x in series if day - dt.timedelta(days=7) < x[0] <= day]
        return rows[-1][1] if rows else None
    for e in open_entries(reg):
        s, index = e["symbol"], bars.get(INDEX[e["region"]], [])
        if s not in bars and s not in gone: continue
        for h in HORIZONS:
            if str(h) in e["results"]: continue
            due = monday(e["week"]) + dt.timedelta(weeks=h)
            if due.isocalendar()[:2] > week or not last_in(index, due): continue
            a, b = last_in(bars.get(s, []), monday(e["week"])), last_in(bars.get(s, []), due)
            value = None
            if a and b:
                i0, i1 = on_or_before(index, a[0]), on_or_before(index, b[0])
                if i0 is None or i1 is None: continue
                value = round((b[1] / a[1] - i1 / i0) * 100, 4)
            out.append({"week": e["week"], "type": e["type"], "symbol": s, "horizon": str(h), "value": value})
    return out

def apply(reg, results):
    by_key = {(e["week"], e["type"], e["symbol"]): e for e in reg["entries"]}
    for r in results:
        e = by_key.get((r["week"], r["type"], r["symbol"]))
        if e: e["results"].setdefault(r["horizon"], r["value"])
    return reg

def table(reg):
    """One row per type: number logged and, per horizon, priced results, "no price", and from
    MIN_RESULTS up the average gap and the share that beat the index."""
    rows = []
    for t in TYPES:
        mine = [e for e in reg["entries"] if e["type"] == t]
        row = {"type": t, "logged": len(mine), "h": {}}
        for h in map(str, HORIZONS):
            got = [e["results"][h] for e in mine if h in e["results"]]
            priced = [v for v in got if v is not None]
            cell = {"n": len(priced), "no_price": len(got) - len(priced)}
            if len(priced) >= MIN_RESULTS:
                cell.update(avg=sum(priced) / len(priced), beat=100 * sum(v > 0 for v in priced) / len(priced))
            row["h"][h] = cell
        rows.append(row)
    return rows

def first_result(reg):
    """Friday of the week in which the first 4-week result falls due."""
    if not reg["entries"]: return None
    return min(monday(e["week"]) for e in reg["entries"]) + dt.timedelta(weeks=HORIZONS[0], days=4)

# ---- the file ----
def load(path=PATH):
    """A missing file is an empty register. A damaged one raises ValueError: never overwrite it."""
    if not os.path.exists(path): return empty()
    with open(path, encoding="utf-8") as f: reg = json.load(f)
    if not isinstance(reg.get("entries"), list) or not isinstance(reg.get("done"), dict):
        raise ValueError("signals.json has the wrong shape")
    return reg

def update(path, weekly):
    reg = log(apply(load(path), weekly.get("results", [])), weekly)
    with open(path + ".new", "w", encoding="utf-8") as f: json.dump(reg, f, indent=1, ensure_ascii=False)
    os.replace(path + ".new", path)
