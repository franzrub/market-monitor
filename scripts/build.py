#!/usr/bin/env python3
"""data/*.json -> the weekly page: one self-contained HTML file, no scripts, no external assets."""
import csv, datetime as dt, html, json, math, os, urllib.parse
from refresh import r_key

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_HTML = os.environ.get("BUILD_OUT") or os.path.join(ROOT, "app", "index.html")
TILES = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq Composite"), ("^STOXX", "Europe (STOXX 600)"),
         ("FTSEMIB.MI", "FTSE MIB")]
CSS = """
:root{--navy:#1e3a5f;--up:#00704a;--down:#b3261e;--ink:#1c1c1a;--mute:#5c5b57;--line:#e3e1dc;--bg:#fbfaf8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:break-word}
.wrap{max-width:1080px;margin:0 auto;padding:40px 24px 72px}
h1{color:var(--navy);font-size:2rem;margin:0;letter-spacing:-.01em}
h2{color:var(--navy);font-size:1.3rem;margin:0 0 16px}
h3{font-size:1.05rem;margin:0;line-height:1.35}
p{margin:0}
header{border-bottom:2px solid var(--navy);padding-bottom:24px}
.dates{color:var(--mute);margin-top:4px}
.lede{font-size:1.2rem;max-width:46em;margin-top:16px}
section{margin-top:56px}
ul,ol{list-style:none;margin:0;padding:0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:24px}
.lab{color:var(--mute);font-size:.9rem}
.num{font-size:2rem;font-weight:600;line-height:1.2}
.legend{margin-top:8px;color:var(--mute);font-size:.8rem;line-height:1.6}.legend strong{color:var(--ink)}
.per{display:block;text-align:right;font-size:.8rem;font-weight:400;color:var(--mute);line-height:1.5}
.sub,.meta,.note{color:var(--mute);font-size:.875rem}
.up{color:var(--up)}.down{color:var(--down)}.flat{color:var(--mute)}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:48px}
.row{border-top:1px solid var(--line);padding:20px 0 22px}
.top{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}
.big{font-size:1.9rem;font-weight:700;line-height:1.1;white-space:nowrap;font-variant-numeric:tabular-nums}
dl{margin:12px 0;display:grid;gap:2px;font-size:.9rem}
dl div{display:grid;grid-template-columns:9.5em minmax(0,1fr);gap:8px}
dt{color:var(--mute)}dd{margin:0}
.tag{display:inline-block;margin-top:10px;font-size:.9rem;color:var(--mute)}
.tag.hot{color:var(--navy);font-weight:700;border:2px solid var(--navy);border-radius:4px;padding:2px 8px}
.pattern{font-size:1.15rem;font-weight:600;color:var(--navy);max-width:52em;margin-bottom:12px}
.region>.note{margin-bottom:28px}
.also{margin-top:40px}
.also li{display:flex;flex-wrap:wrap;justify-content:space-between;gap:2px 16px;border-top:1px solid var(--line);padding:10px 0;margin-top:0}
.also h3{color:var(--navy);margin-bottom:8px}
a{color:var(--navy);text-underline-offset:2px}
a:focus-visible,summary:focus-visible{outline:2px solid var(--navy);outline-offset:2px}
.watch{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:48px}
details{border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin-top:8px}
summary{min-height:48px;padding:12px 0;cursor:pointer;color:var(--navy);font-weight:600}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.9rem;margin-bottom:16px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:8px 0;border-top:1px solid var(--line);vertical-align:top}
th:first-child{text-align:left;width:52%;padding-right:8px;font-weight:500}
thead th{color:var(--mute);font-weight:500}
.tk{display:block;color:var(--mute);font-size:.78rem;font-weight:400}
.sectors li{display:grid;grid-template-columns:14em minmax(0,1fr) 4.5em;gap:16px;align-items:center;min-height:34px}
.track{position:relative;height:16px}
.track::before{content:"";position:absolute;left:50%;top:-6px;bottom:-6px;width:1px;background:#8a887f}
.bar{position:absolute;top:0;bottom:0}
.bar.pos{background:var(--up);border-radius:0 4px 4px 0}.bar.neg{background:var(--down);border-radius:4px 0 0 4px}
.sv{text-align:right;font-variant-numeric:tabular-nums}
.pol p{max-width:60em;margin-bottom:8px}
details ul{list-style:disc;padding-left:20px;margin-bottom:16px;max-width:56em}
footer{margin-top:40px}
@media (max-width:760px){.cols,.watch{grid-template-columns:minmax(0,1fr)}.wrap{padding:24px 16px 56px}
.sectors li{grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;padding:8px 0}
.sectors .track{grid-column:1/-1;grid-row:2;height:12px}.sectors .sv{grid-column:2;grid-row:1}
dl div{grid-template-columns:8.5em minmax(0,1fr)}}

h4{font-size:1.05rem;margin:0;line-height:1.35}
.region h3{color:var(--navy);margin-bottom:8px}
.notice{border:2px solid var(--navy);border-radius:4px;padding:10px 14px;margin:16px 0;color:var(--navy);font-weight:600}
.flag{border:1px solid var(--ink);border-radius:4px;padding:6px 10px;margin:8px 0;font-size:.9rem}
.news{display:inline-flex;align-items:center;min-height:44px}
.pol li{max-width:60em;margin-bottom:8px}
.pol a{overflow-wrap:anywhere}
"""

def E(s): return html.escape(str("" if s is None else s))
def day(s):
    try: d = dt.date.fromisoformat(s) if "-" in s else dt.datetime.strptime(s, "%m/%d/%Y").date()
    except (TypeError, ValueError): return E(s)
    return f"{d.day} {d:%b}"
def pct(x): return f"{x:+.1f}%"
def cls(x): return "up" if round(x, 1) > 0 else "down" if round(x, 1) < 0 else "flat"
def span(x): return f'<span class="{cls(x)}">{pct(x)}</span>'
def times(x): return f"{math.floor(x * 10) / 10:.1f}x"      # floored: a normal 1.497 must not read 1.5x
def rose(x): return "rose" if round(x, 1) > 0 else "fell" if round(x, 1) < 0 else "was flat,"
def moved(x): return f"{rose(x)} {abs(x):.1f}%"
def link(url, text):
    return f'<a href="{E(url)}" rel="noopener noreferrer">{E(text)}</a>' if str(url).startswith("https://") else E(text)

def bench_name(b):
    return {"^GSPC": "S&amp;P 500", "000001.SS": "Shanghai", "^STOXX": "STOXX 600"}.get(b, "sector")

def where(symbol, m, kind):
    if kind == "europe": return f'{E(symbol)} · {E(m["country"])} · {E(m["industry"])}'
    if m.get("sector"): return f'{E(symbol)} · {E(m["sector"])}'
    return E(symbol) + (" · China A-share, priced in CNY" if m["benchmark"] == "000001.SS" else " · not in the S&amp;P 500")

def tag_line(m):
    z, vol = m.get("z"), m.get("vol_ratio")
    size = None if z is None else f"{times(abs(z))} its usual week"
    if not m["unusual"]:
        return '<p class="tag">Normal swing for this stock' + (f" ({size})" if size else "") + "</p>"
    why = size if z is not None and abs(z) >= 1.5 else f"on volume, {times(vol)} its usual"
    return f'<p class="tag hot">Unusual for this stock ({why})</p>'

def row(symbol, m, kind):
    a = m.get("above_200d")
    trend = "not enough history" if a is None else ("Above" if a else "Below") + " 200-day average"
    volume = "not available" if m.get("vol_ratio") is None else (
        times(m["vol_ratio"]) + " its usual" + (" (holiday week)" if m.get("days", 5) < 5 else ""))
    note = f'<p class="flag">{E(m["note"])}</p>' if m.get("note") else ""
    news = f"https://finance.yahoo.com/quote/{urllib.parse.quote(symbol)}/news/"
    return f"""<li class="row" data-symbol="{E(symbol)}">
<div class="top"><div><h4>{E(m["company"])}</h4><p class="meta">{where(symbol, m, kind)}</p></div>
<p class="big {cls(m["week_pct"])}">{pct(m["week_pct"])}<span class="per">this week</span></p></div>
{tag_line(m)}{note}
<dl><div><dt>Versus {bench_name(m["benchmark"])}</dt><dd>{span(m["excess_pct"])}</dd></div>
<div><dt>Volume</dt><dd>{volume}</dd></div>
<div><dt>Long-term trend</dt><dd>{trend}, {abs(m["from_high_pct"]):.0f}% under 52-week high</dd></div></dl>
<a class="news" href="{E(news)}" rel="noopener noreferrer" aria-label="Recent news on {E(m["company"])}">Recent news</a></li>"""

def vix_legend(level):
    """Three plain bands, the current one in bold. The cut-offs are common rules of thumb."""
    now = 0 if level < 15 else 1 if level <= 30 else 2
    bands = ("Below 15: calm", "15 to 30: normal", "Above 30: fear")
    return '<ul class="legend">' + "".join(
        f"<li><strong>{b} (now)</strong></li>" if i == now else f"<li>{b}</li>" for i, b in enumerate(bands)) + "</ul>"

def notice(text): return f'<p class="notice" role="status">{text}</p>'

def kept_notice(p):
    return notice(f'This part did not update on the last run: showing the week to {day(p["end_date"])}.') if p.get("kept") else ""

def pattern_text(g, stocks):
    names = ", ".join(E(stocks[s]["company"]) for s in g["members"])
    return f'{len(g["members"])} of the {g["of"]} biggest {g["side"]} were in {E(g["industry"])} ({names})'

def region(kind, title, p, best_n):
    head = f'<section class="region" aria-labelledby="{kind}"><h2 id="{kind}">{title}</h2>'
    if not p: return head + notice("No data for this region on the last run.") + "</section>"
    st = p["stocks"]
    pattern = ("Pattern: " + "; ".join(pattern_text(g, st) for g in p["pattern"]) + "." if p["pattern"] else
               "No clear pattern: no industry has 3 or more names among the 10 biggest falls or rises.")
    def column(name, keys, empty):
        body = "".join(row(s, st[s], kind) for s in keys) or f'<li class="row">{empty}</li>'
        return f'<div class="col"><h3>{name}</h3><ol>{body}</ol></div>'
    also = "".join(
        f'<li data-also="{E(s)}"><span><strong>{E(st[s]["company"])}</strong> <span class="meta">'
        f'{where(s, st[s], kind)}</span></span><span>{span(st[s]["week_pct"])} on the week, '
        f'{span(st[s]["excess_pct"])} vs {bench_name(st[s]["benchmark"])}</span></li>' for s in p["also"])
    also = f'<div class="also"><h3>Also unusual, smaller moves</h3><ul>{also}</ul></div>' if also else ""
    about = ("" if kind == "us" else f' Companies from seven national indices (list of {day(p["list_checked"])}). '
             "Moves are in local currency.")
    what = "S&amp;P 500 listings" if kind == "us" else "companies"
    return (head + kept_notice(p) + f'<p class="pattern">{pattern}</p>'
            f'<p><strong>{len(p["unusual"])}</strong> of {p["analysed"]} {what} moved in an unusual way.</p>'
            f'<p class="note">A research shortlist, not advice.{about}</p>'
            f'<div class="cols">{column(f"{best_n} best of the week", p["best"], "No stock rose this week.")}'
            f'{column(f"{best_n} worst of the week", p["worst"], "No stock fell this week.")}</div>{also}</section>')

def watchlist(p):
    head = '<section aria-labelledby="w"><h2 id="w">Your watchlist</h2>'
    if not p or not p["stocks"]: return head + notice("No watchlist data on the last run.") + "</section>"
    st = p["stocks"]
    order = sorted(st, key=lambda s: -st[s]["week_pct"])
    hot = [s for s in order if st[s]["unusual"]]
    rest = [s for s in order if not st[s]["unusual"]]
    shown = (f'<ul class="watch">{"".join(row(s, st[s], "watch") for s in hot)}</ul>' if hot
             else "<p>Nothing unusual on your watchlist this week.</p>")
    trs = "".join(
        f'<tr><th scope="row">{E(st[s]["company"])}<span class="tk">{E(s)}</span></th><td>{span(st[s]["week_pct"])}</td>'
        f'<td>{span(st[s]["excess_pct"])}<span class="tk">vs {bench_name(st[s]["benchmark"])}</span></td></tr>' for s in rest)
    folded = (f'<details><summary>The other {len(rest)} names on your watchlist</summary><table><thead><tr>'
              f'<th scope="col">Company</th><th scope="col">Week</th><th scope="col">Gap</th></tr></thead>'
              f"<tbody>{trs}</tbody></table></details>") if rest else ""
    gone = f'<p class="note">No data this week for {E(", ".join(p["missing"]))}.</p>' if p["missing"] else ""
    return head + kept_notice(p) + shown + folded + gone + "</section>"

def sectors(p):
    if not p or not p.get("sectors"): return ""
    rows = p["sectors"]
    mx = max(abs(x["vs_sp500"]) for x in rows) or 1
    bars = ""
    for x in rows:
        v = x["vs_sp500"]; w = abs(v) / mx * 50
        pos = f"left:50%;width:{w:.2f}%" if v >= 0 else f"right:50%;width:{w:.2f}%"
        bars += (f'<li title="{E(x["sector"])}: {pct(x["week_pct"])} on the week"><span>{E(x["sector"])}</span>'
                 f'<span class="track" aria-hidden="true"><span class="bar {"pos" if v >= 0 else "neg"}" style="{pos}"></span></span>'
                 f'<span class="sv {cls(v)}">{pct(v)}</span></li>')
    return (f'<section aria-labelledby="s"><h2 id="s">US sectors against the S&amp;P 500</h2>{kept_notice(p)}'
            f"<p class=\"note\">Each sector fund's weekly change minus the S&amp;P 500's. Right of the line did better.</p>"
            f'<ul class="sectors">{bars}</ul></section>')

def pelosi_lines(p, status, watch):
    if not p or not p.get("ok") or status.get("ok") is False:
        return ["<strong>Pelosi:</strong> the search failed on the last run, so we do not know whether anything new was filed."]
    new = set(p.get("new_keys") or [])
    mine = {w["symbol"].replace("-", ".") for w in watch}
    out = []
    for r in p.get("rows", []):
        if r_key(r) not in new: continue
        verb = {"BUY": "bought", "SELL": "sold", "SELL (partial)": "sold part of", "EXCHANGE": "exchanged"}.get(r["type"], r["type"])
        what = r.get("ticker") or r.get("asset", "")
        flag = " On your watchlist." if r.get("ticker") in mine else ""
        out.append(f'<strong>Pelosi</strong> {E(verb)} {E(what)} ({E(r.get("class_label"))}), {E(r.get("amount"))}, '
                   f'traded {day(r.get("date"))}, filed {day(r.get("disclosed"))}.{flag} {link(r.get("doc"), "Filing")}')
    return out or ["<strong>Pelosi:</strong> no new disclosures since the last update."]

def trump_lines(t, status, watch):
    if not t or not t.get("ok") or t.get("discovery_error") or status.get("ok") is False:
        return ["<strong>Trump:</strong> the search failed on the last run, so we do not know whether anything new was filed."]
    new = set(t.get("new_reports") or [])
    out = []
    for x in t.get("transaction_reports") or []:
        if x["url"] not in new: continue
        if not x.get("ok"):
            out.append(f'<strong>Trump:</strong> a transaction report posted {day(x["filed"])} could not be read. {link(x["url"], "Report")}')
            continue
        text = " ".join(r["description"].upper() for r in x["rows"])
        hits = ", ".join(w["symbol"] for w in watch if w["oge_name"] and w["oge_name"] in text)
        out.append(f'<strong>Trump:</strong> report posted {day(x["filed"])}, about {x["buys"]} buys and {x["sells"]} sales '
                   f'read from scanned pages.{" Watchlist names traded: " + E(hits) + "." if hits else ""} {link(x["url"], "Report")}')
    return out or ["<strong>Trump:</strong> no new transaction reports since the last update."]

def summary(d):
    m, us = d["market"], d["regions"]["us"]
    out, first = [], []
    if "^GSPC" in m:
        short = " in a holiday-shortened week" if m["^GSPC"].get("days", 5) < 5 else ""
        first.append(f'The S&amp;P 500 {moved(m["^GSPC"]["week_pct"])}{short}')
    if "^STOXX" in m: first.append(f'Europe\'s STOXX 600 {moved(m["^STOXX"]["week_pct"])}')
    if first: out.append(" and ".join(first) + ".")
    second = []
    if us and us.get("sectors"):
        up = sum(x["week_pct"] > 0 for x in us["sectors"])
        second.append(f'{up} of {len(us["sectors"])} US sectors rose')
    if "^VIX" in m:
        v = m["^VIX"]
        second.append(f'the VIX fear gauge {"fell" if v["points"] < 0 else "rose"} to {v["end"]:.1f}')
    if second:
        t = " and ".join(second) + "."
        out.append(t[0].upper() + t[1:])
    found = [f'{len(g["members"])} of the {g["of"]} biggest {name} {g["side"]} were in {E(g["industry"])}'
             for k, name in (("us", "US"), ("europe", "European"))
             for g in ((d["regions"].get(k) or {}).get("pattern") or [])[:1]]
    if found: out.append("; ".join(found) + ".")
    return " ".join(out)

def method(d):
    us, eu = d["regions"]["us"] or {}, d["regions"]["europe"] or {}
    return f"""<details><summary>How this page is made</summary>
<ul>
<li>Week: last close of the previous week to last close of the latest completed week, on each market's own calendar. Prices are adjusted for splits; dividends are not included, but a row says so when one of 1% or more came off the price that week.</li>
<li>Universe: {us.get("analysed", 0)} S&amp;P 500 listings and {eu.get("analysed", 0)} European companies from the FTSE 100, DAX, CAC 40, FTSE MIB, IBEX 35, AEX and SMI (list of {day(eu.get("list_checked"))}), plus your watchlist.</li>
<li>Best and worst are a plain ranking by weekly price change, one line per company.</li>
<li>A move is called unusual for a stock if its gap to its benchmark is at least 1.5x its usual weekly gap (measured over up to 52 earlier weeks), or its average daily volume is at least 2x that of the previous 20 weeks. The thresholds are our own choice.</li>
<li>Benchmarks: US stocks against their sector fund; European stocks against the matching STOXX Europe 600 sector fund, or the STOXX 600. Those funds are priced in euros, so for British and Swiss shares the gap also includes currency moves. Watchlist names outside the S&amp;P 500 are compared with the S&amp;P 500, the Chinese ones with the Shanghai Composite.</li>
<li>The pattern line counts industries with 3 or more names among the 10 biggest falls or rises (GICS sub-industry in the US, Yahoo's industry in Europe).</li>
<li>No causes are given. Use the news link and check before drawing conclusions. A large weekly move does not predict the next one.</li>
<li>Data: Yahoo Finance daily prices, company lists from the datasets project on GitHub and Wikipedia, US House Clerk and Office of Government Ethics filings.</li>
</ul></details>"""

def page(d, pel, trump, watch, status):
    body, title, dates, lede = "", "Market Monitor", "", ""
    if not d:
        body = notice("No price data is available yet.")
    else:
        us, eu = d["regions"]["us"], d["regions"]["europe"]
        span_of = d["market"].get("^GSPC") or us or eu
        title = f'Market Monitor: week to {day(span_of["end_date"])} {span_of["end_date"][:4]}'
        dates = (f'<p class="dates">Week: {day(span_of["start_date"])} to {day(span_of["end_date"])} '
                 f'{span_of["end_date"][:4]}, close to close</p>')
        lede = f'<p class="lede">{summary(d)}</p>'
        w = status.get("weekly") or {}
        age = w.get("age_hours")
        if w.get("stale") or (w.get("ok") is False and (age is None or age > 12)):   # nothing new was written
            body = notice(f'The price update failed on the last run. Figures are for the week to {day(span_of["end_date"])}.')
        elif w.get("ok") is False:
            body = notice("Part of the price update failed on the last run.")
        tiles = ""
        for k, label in TILES:
            x = d["market"].get(k)
            tiles += (f'<li><p class="lab">{E(label)}</p><p class="num {cls(x["week_pct"])}">{pct(x["week_pct"])}</p>'
                      f'<p class="sub">to {day(x["end_date"])}</p></li>' if x else
                      f'<li><p class="lab">{E(label)}</p><p class="sub">not available</p></li>')
        v = d["market"].get("^VIX")
        tiles += (f'<li><p class="lab">VIX (expected swings)</p><p class="num">{v["end"]:.1f}</p>'
                  f'<p class="sub">{v["points"]:+.1f} points, to {day(v["end_date"])}</p>{vix_legend(v["end"])}</li>' if v else
                  '<li><p class="lab">VIX</p><p class="sub">not available</p></li>')
        body += (f'<section aria-labelledby="m"><h2 id="m">The market this week</h2><ul class="tiles">{tiles}</ul></section>'
                 + region("us", "United States", us, 5) + region("europe", "Europe", eu, 3)
                 + watchlist(d["watchlist"]) + sectors(us))
    lines = pelosi_lines(pel, status.get("pelosi") or {}, watch) + trump_lines(trump, status.get("trump") or {}, watch)
    body += ('<section class="pol" aria-labelledby="p"><h2 id="p">Politicians</h2><ul>'
             + "".join(f"<li>{x}</li>" for x in lines) + "</ul></section>")
    foot = f"<footer>{method(d)}</footer>" if d else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="icon" href="data:,"><style>{CSS}</style></head>
<body><div class="wrap">
<header><h1>Market Monitor</h1>{dates}{lede}</header>
<main>{body}{foot}</main></div></body></html>"""

def load(name):
    try:
        with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f: return json.load(f)
    except Exception:
        return None

def main():
    try: status = json.loads(os.environ.get("RUN_STATUS") or "{}")
    except Exception: status = {}
    with open(os.path.join(ROOT, "data", "watchlist.csv"), encoding="utf-8") as f: watch = list(csv.DictReader(f))
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page(load("weekly.json"), load("pelosi.json"), load("trump.json"), watch, status))
    print("written", OUT_HTML)

if __name__ == "__main__": main()
