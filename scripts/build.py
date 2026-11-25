#!/usr/bin/env python3
"""Render data/*.json into one self-contained HTML page.
All CSS inline, sparklines are inline SVG, no external assets, no runtime JS calls.
Never fails the whole page on one bad source."""
import json, os, sys, html, datetime, math
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TZ = ZoneInfo("Europe/Rome")
OUT_HTML = os.environ.get("BUILD_OUT") or os.path.join(ROOT, "app", "index.html")
try:
    STATUS = json.loads(os.environ.get("RUN_STATUS") or "{}")
except Exception:
    STATUS = {}

WATCH_TICKERS = {"BRK.B", "BRK-B", "GOOGL", "NVDA", "PANW", "AMZN", "AVGO", "VST", "AXON",
                 "TEM", "LLY", "TXN", "INTC", "MU", "USAR", "UBER", "IBM", "SNDK"}
ACR = {"Etf": "ETF", "Inc": "Inc.", "Llc": "LLC", "Lp": "LP", "Us": "U.S.", "Spdr": "SPDR",
       "S&p": "S&P", "Nvidia": "NVIDIA", "Ibm": "IBM", "Reit": "REIT", "Corp": "Corp.", "Tr": "Trust"}

def load(name):
    try:
        return json.load(open(os.path.join(ROOT, "data", name)))
    except Exception:
        return None

# issuer-name fragments used to spot watchlist names inside OGE free-text descriptions
WATCH_NAMES = {"NVDA": "NVIDIA", "AVGO": "BROADCOM", "GOOGL": "ALPHABET", "AMZN": "AMAZON",
               "IBM": "INTERNATIONAL BUSINESS MACH", "LLY": "LILLY", "TXN": "TEXAS INSTRUMENT",
               "INTC": "INTEL CORP", "MU": "MICRON", "UBER": "UBER TECH", "PANW": "PALO ALTO",
               "VST": "VISTRA", "AXON": "AXON ENTERPRISE", "TEM": "TEMPUS", "USAR": "USA RARE EARTH",
               "BRK.B": "BERKSHIRE"}

def watch_hit(desc):
    d = (desc or "").upper()
    return next((tk for tk, nm in WATCH_NAMES.items() if nm in d), None)

def esc(s): return html.escape(str(s if s is not None else ""))
def nice(s): return " ".join(ACR.get(w, w) for w in s.title().split())

def fmt(v, cur="", idx=False):
    if v is None: return "n/a"
    sym = {"USD": "$", "EUR": "€", "CNY": "¥"}.get(cur, "")
    if idx: return f"{sym}{v:,.0f}"
    return f"{sym}{v:,.2f}" if abs(v) < 10000 else f"{sym}{v:,.0f}"

def cls_of(v, eps=0.0005):
    return "up" if v is not None and v > eps else ("down" if v is not None and v < -eps else "flat")

def pct(v, small=False, neutral=False):
    if v is None: return '<span class="muted">n/a</span>'
    c = cls_of(v)
    a = "▲" if c == "up" else ("▼" if c == "down" else "▬")
    if neutral and abs(v) < 2: return f'<span class="chg flat sm"><span class="arw" aria-hidden="true">▬</span>{v:+.2f}%</span>'
    if neutral and abs(v) >= 2: return f'<span class="chg {c} sm"><span class="arw" aria-hidden="true">{"▲" if c=="up" else "▼"}</span>{v:+.2f}%</span>'
    return f'<span class="chg {c}{" sm" if small else ""}"><span class="arw" aria-hidden="true">{a}</span>{v:+.2f}%</span>'

def spark(vals, w=86, h=22):
    """Inline SVG sparkline, no library, no external asset."""
    vals = [v for v in (vals or []) if v is not None]
    if len(vals) < 3:
        return '<span class="muted sm">—</span>'
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    n = len(vals)
    pts = " ".join(f"{i*(w-2)/(n-1)+1:.1f},{h-1-((v-lo)/span)*(h-2):.1f}" for i, v in enumerate(vals))
    up = vals[-1] >= vals[0]
    col = "#0a7d5a" if up else "#b3261e"
    last_x, last_y = (w - 1), h - 1 - ((vals[-1] - lo) / span) * (h - 2)
    return (f'<svg class="spk" width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">'
            f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.5" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="1.9" fill="{col}"/></svg>')

_CTX = {"spx": None}   # the ^GSPC record, set in main(); trend badges are relative to it

def _g(ch):
    """Decorative glyph: hidden from screen readers (the text next to it carries the meaning)."""
    return f'<span aria-hidden="true">{ch}</span>'

def range_tag(w):
    """Near high/low = within 3% of the 52-week high/low (one definition everywhere)."""
    fh, fl = w.get("from_high_pct"), w.get("from_low_pct")
    if fh is not None and fh >= -3: return '<span class="rtag hi">near high</span>'
    if fl is not None and fl <= 3: return '<span class="rtag lo">near low</span>'
    return ""

def zfmt(w):
    z = w.get("z")
    if z is None:
        return ('<span class="muted sm" title="not enough history or no variance">n/a</span>')
    c = "unu" if abs(z) >= 2 else ("" if abs(z) >= 1 else "faint")
    return f'<span class="zs {c}">{z:+.1f}\u03c3</span>'

def rvfmt(w):
    r = w.get("rvol")
    if r is None: return '<span class="muted sm">n/a</span>'
    c = "unu" if r >= 2 else ("" if r >= 1 else "faint")
    return f'<span class="zs {c}">{r:.1f}\u00d7</span>'

def unusual(w):
    return (w.get("z") is not None and abs(w["z"]) >= 2) or (w.get("rvol") is not None and w["rvol"] >= 2)

def trend_rel(w, spx=None):
    """+1 if both 5d and 1M returns beat the S&P 500's by >= 3 pp, -1 if both trail by >= 3 pp."""
    spx = spx or _CTX.get("spx")
    if not spx: return 0
    w5, m1, s5, s1 = w.get("week_pct"), w.get("month_pct"), spx.get("week_pct"), spx.get("month_pct")
    if None in (w5, m1, s5, s1): return 0
    if w5 - s5 >= 3 and m1 - s1 >= 3: return 1
    if w5 - s5 <= -3 and m1 - s1 <= -3: return -1
    return 0

def stretched(w):
    z = w.get("z"); rv = w.get("rvol")
    if z is None or abs(z) < 2: return False
    return rv is None or rv < 1.5

def signal_tags(w):
    """Every signal that applies to a name (used for the filter and the quiet/no-signal split)."""
    t = []
    if unusual(w): t.append("str" if stretched(w) else "unu")
    if w.get("new_52w_high"): t.append("newhi")
    if w.get("new_52w_low"): t.append("newlo")
    tr = trend_rel(w)
    if tr == 1: t.append("outperf")
    elif tr == -1: t.append("lag")
    fh, fl = w.get("from_high_pct"), w.get("from_low_pct")
    if fh is not None and fh >= -3: t.append("nearhi")
    if fl is not None and fl <= 3: t.append("nearlo")
    return t

def classify(w):
    """Primary badge (html, tag) for a name; priority: unusual > new extreme > vs-S&P > near extreme."""
    tags = signal_tags(w)
    if "unu" in tags or "str" in tags:
        if "str" in tags:
            return ('<span class="badge stretch">' + _g(chr(8764)) + ' Stretched (vol&lt;1.5' + chr(215) + ')</span>', "str")
        z, rv = w.get("z"), w.get("rvol")
        label = ""
        if z and abs(z) >= 2 and rv and rv >= 2:
            label = f'{z:+.1f}' + chr(963) + f' {rv:.1f}' + chr(215)
        elif z and abs(z) >= 2:
            label = f'{z:+.1f}' + chr(963)
        elif rv and rv >= 2:
            label = f'{rv:.1f}' + chr(215)
        return ('<span class="badge unu">' + _g(chr(9889)) + f' Unusual<span class="mini">{label}</span></span>', "unu")
    if "newhi" in tags:
        return ('<span class="badge hi">new 52w high</span>', "newhi")
    if "newlo" in tags:
        return ('<span class="badge lo">new 52w low</span>', "newlo")
    if "outperf" in tags:
        return ('<span class="badge trend-up" title="5d and 1M returns both beat the S&amp;P 500 by 3+ percentage points">'
                + _g(chr(9650)) + ' Beating S&amp;P (5d/1M)</span>', "outperf")
    if "lag" in tags:
        return ('<span class="badge trend-dn" title="5d and 1M returns both trail the S&amp;P 500 by 3+ percentage points">'
                + _g(chr(9660)) + ' Trailing S&amp;P (5d/1M)</span>', "lag")
    if "nearhi" in tags:
        return ('<span class="badge hi">' + _g(chr(9670)) + ' Within 3% of 52w high</span>', "nearhi")
    if "nearlo" in tags:
        return ('<span class="badge lo">' + _g(chr(9671)) + ' Within 3% of 52w low</span>', "nearlo")
    return ("", "")

def setup_badges(w, in_pelosi=False):
    badge, _ = classify(w)
    if in_pelosi:
        badge += ('<span class="badge pel" title="This ticker appears in Pelosi filings">'
                  + _g(chr(9733)) + ' Pelosi</span>')
    return badge

def setup_tags(w):
    tags = signal_tags(w)
    if not tags and w.get("verified") is False:
        tags = ["verify"]
    return " ".join(tags)

def _load_prev():
    try: return json.load(open(os.path.join(ROOT, "data", "prev_state.json")))
    except: return None

def _prev_exists():
    return os.path.exists(os.path.join(ROOT, "data", "prev_state.json"))

def _rkey(r):
    """Identity of a disclosure row; ticker-less assets fall back to the name."""
    return "|".join(str(r.get(k) or (r.get("asset", "") if k == "ticker" else ""))
                    for k in ("date", "ticker", "type", "amount"))

def build_delta(q, p, prev, tr=None):
    if not q or not q.get("watchlist") or not prev: return ""
    wl = q["watchlist"]
    nu = {w["requested"] for w in wl if unusual(w)}
    nh = {w["requested"] for w in wl if w.get("new_52w_high")}
    nl = {w["requested"] for w in wl if w.get("new_52w_low")}
    pu, ph, pl = set(), set(), set()
    if prev and "watchlist" in prev:
        for w in prev["watchlist"]:
            t = w["requested"]; z = w.get("z"); rv = w.get("rvol")
            if (z is not None and abs(z) >= 2) or (rv is not None and rv >= 2): pu.add(t)
            if w.get("new_52w_high"): ph.add(t)
            if w.get("new_52w_low"): pl.add(t)
    
    bullets = []
    nn = nu - pu
    if nn:
        dts = []
        for t in sorted(nn):
            w = next((x for x in wl if x["requested"]==t), None)
            if w: dts.append(f'<b>{esc(t)}</b> {w.get("chg_pct",0):+.2f}% ({w.get("z",0):+.1f}\u03c3)')
        bullets.append(("unu", f"New unusual moves ({len(nn)})", " \u00b7 ".join(dts)))
    ex = pu - nu
    if ex: bullets.append(("quiet", "Returned to normal", ", ".join(sorted(ex))))
    nhh = nh - ph; nll = nl - pl
    if nhh or nll:
        parts = []
        if nhh: parts.append("new highs: " + ", ".join(sorted(nhh)))
        if nll: parts.append("new lows: " + ", ".join(sorted(nll)))
        bullets.append(("flag", "52-week extremes", "; ".join(parts)))
    if p and p.get("new_keys"):
        nk = set(p.get("new_keys") or [])
        fr = [r for r in p.get("rows",[]) if _rkey(r) in nk]
        if fr:
            txt = " \u00b7 ".join(
                f'<b>{esc(r["ticker"])}</b> {esc(r["type"])} {esc(r["amount"])}'
                + (" (on watchlist)" if (r.get("ticker") or "").upper() in WATCH_TICKERS else "")
                for r in fr[:4])
            bullets.append(("new", f"New Pelosi disclosure{'s' if len(fr)>1 else ''}", txt))
    if tr and tr.get("new_reports"):
        nrep = [x for x in (tr.get("transaction_reports") or []) if x["url"] in set(tr["new_reports"])]
        if nrep:
            bullets.append(("new", f"New Trump 278-T report{'s' if len(nrep)>1 else ''} ({len(nrep)})",
                            " \u00b7 ".join(esc(x["filed"]) for x in nrep[:4])))
    if not bullets:
        return ""
    items = "".join(f'<li class="b-{c}"><span class="bl">{t}</span><span class="bd">{d}</span></li>'
                    for c,t,d in bullets)
    return f'<div class="delta-strip"><h3>Since last run</h3><ul>{items}</ul></div>'

def save_prev_state(q, p, tr):
    if not q or not q.get("watchlist"): return
    snap = {"watchlist": [],
            "pelosi_keys": list({_rkey(r) for r in p.get("rows",[])}) if p and p.get("rows") else [],
            "trump_annual": (tr.get("source_url"), tr.get("annual_date")) if tr else None}
    for w in q["watchlist"]:
        snap["watchlist"].append({k: w[k] for k in ("requested","z","rvol","chg_pct",
            "week_pct","month_pct","from_high_pct","from_low_pct","new_52w_high","new_52w_low")
            if k in w and w[k] is not None})
    json.dump(snap, open(os.path.join(ROOT, "data", "prev_state.json"), "w"))

def rangebar(w):
    pos, hi, lo = w.get("range_pos"), w.get("wk52_high"), w.get("wk52_low")
    if pos is None:
        return '<span class="muted sm">n/a</span>'
    frm, fl = w.get("from_high_pct"), w.get("from_low_pct")
    tag = (f'{frm:+.1f}% from high' if frm is not None else "") + \
          (f' \u00b7 {fl:+.1f}% from low' if fl is not None else "")
    edge = " edge" if pos >= 97 or pos <= 3 else ""
    return (f'<div class="rb{edge}" title="{fmt(lo, w.get("currency"))} – {fmt(hi, w.get("currency"))}">'
            f'<div class="rbt"><i style="left:{pos:.1f}%"></i></div>'
            f'<span class="rbl">{range_tag(w)} <em>{tag}</em></span></div>')

def stale_banner(key, label):
    st = STATUS.get(key)
    if not st or (st.get("ok") and not st.get("stale")): return ""
    age = st.get("age_hours")
    when = f"{age:.0f} h old" if isinstance(age, (int, float)) else "age unknown"
    return ('<div class="stalebar">⚠ <strong>Stale — showing the last good '
            f'{esc(label)} data</strong><span>This section did not refresh on the latest run '
            f'({esc(st.get("detail") or "refresh failed")}); figures below are {when}.</span></div>')

def unavailable(msg):
    return f'<div class="unavail"><strong>Data unavailable</strong><span>{esc(msg)}</span></div>'

# ------------------------------------------------------------------ today strip
VIX_RANGE = {"calm": "&lt;15", "normal": "15\u201320", "elev": "20\u201330", "fear": "&gt;30", "panic": "&gt;40"}

def _spx_vs_50d(spx):
    """True/False: S&P 500 last vs the mean of its last 50 daily closes; None if not computable."""
    cl = [c for _, c in (spx or {}).get("closes", []) if c is not None]
    if len(cl) < 50 or spx.get("last") is None: return None
    return spx["last"] >= sum(cl[-50:]) / 50

def regime_line(q):
    macro = {m["symbol"]: m for m in q.get("macro", [])}
    vix = macro.get("^VIX")
    if not vix: return ""
    spx = next((i for i in q.get("indices", []) if i["symbol"] == "^GSPC"), None)
    v = vix["last"]
    above = _spx_vs_50d(spx)
    if v < 20 and above is True: read = "risk-on"
    elif v > 25 or (v > 20 and above is False): read = "risk-off"
    else: read = "mixed"
    _, zkey, zlab, _ = _vix_zone(v)
    zlab = {"fear": "Fear", "panic": "Panic"}.get(zkey, zlab)
    col = "var(--up)" if read == "risk-on" else ("var(--down)" if read == "risk-off" else "var(--mut)")
    why = f'VIX {v:.2f} \u2014 {zlab} ({VIX_RANGE[zkey]})'
    if above is not None:
        why += " \u00b7 S&amp;P " + ("above" if above else "below") + " 50-day average"
    return (f'<div class="regime-bar"><span class="regime-dot" style="background:{col}"></span>'
            f'<strong>{read.replace("-", " ").title()}</strong>'
            f'<span class="regime-why"> \u2014 {why}</span></div>')

def build_today(q, p, tr=None):
    if not q or not (q.get("watchlist") or q.get("indices")):
        return ('<div class="hero"><h2 class="hero-h">Today</h2>'
                + unavailable("No market data on this run — see the stale notes below.") + "</div>")
    wl = q.get("watchlist", [])
    bullets = []

    unu = [w for w in wl if unusual(w)]
    unu.sort(key=lambda w: -(abs(w["z"]) if w.get("z") is not None else 0))
    if unu:
        bullets.append(("unu", f"Unusual moves ({len(unu)})", " · ".join(
            f'<b>{esc(w["requested"])}</b> {w["chg_pct"]:+.2f}%'
            + (f' <span class="mini">{w["z"]:+.1f}\u03c3</span>' if w.get("z") is not None else '')
            + (f' <span class="mini">{w["rvol"]:.1f}\u00d7 vol</span>' if w.get("rvol") else '')
            for w in unu[:5])))

    nh = [w for w in wl if w.get("new_52w_high")]
    nl = [w for w in wl if w.get("new_52w_low")]
    if nh or nl:
        parts = []
        if nh: parts.append("touched a new 52-week <b>high</b> today: " + ", ".join(esc(w["requested"]) for w in nh))
        if nl: parts.append("touched a new 52-week <b>low</b> today: " + ", ".join(esc(w["requested"]) for w in nl))
        bullets.append(("flag", "New 52-week extremes", "; ".join(parts)))
    near_h = [w for w in wl if not w.get("new_52w_high") and w.get("from_high_pct") is not None
              and w["from_high_pct"] >= -3]
    near_l = [w for w in wl if not w.get("new_52w_low") and w.get("from_low_pct") is not None
              and w["from_low_pct"] <= 3]
    if near_h or near_l:
        parts = []
        if near_h: parts.append("within 3% of 52-week <b>high</b>: " + ", ".join(
            f'{esc(w["requested"])} ({w["from_high_pct"]:+.1f}%)' for w in sorted(near_h, key=lambda w: -w["from_high_pct"])))
        if near_l: parts.append("within 3% of 52-week <b>low</b>: " + ", ".join(
            f'{esc(w["requested"])} ({w["from_low_pct"]:+.1f}%)' for w in sorted(near_l, key=lambda w: w["from_low_pct"])))
        bullets.append(("near", "Pressing the range", "; ".join(parts)))

    if p and p.get("ok"):
        newk = set(p.get("new_keys") or [])
        fresh = [r for r in p.get("rows", []) if _rkey(r) in newk]
        if fresh:
            ov = [r for r in fresh if (r.get("ticker") or "").upper() in WATCH_TICKERS]
            txt = " · ".join(f'<b>{esc(r["ticker"])}</b> {esc(r["type"])} {esc(r["amount"])}'
                             + (" (on watchlist)" if (r.get("ticker") or "").upper() in WATCH_TICKERS else "")
                             for r in fresh[:4])
            bullets.append(("new", f"New Pelosi disclosure{'s' if len(fresh) > 1 else ''}"
                            + (f" — {len(ov)} on watchlist" if ov else ""), txt))

    # new Trump 278-T reports: count, filing dates, and which watchlist names they trade
    if tr:
        newu = set(tr.get("new_reports") or [])
        fresh_t = [x for x in tr.get("transaction_reports", []) if x.get("url") in newu]
        if fresh_t:
            names = {}
            for x in fresh_t:
                for r in x.get("rows", []) if x.get("ok") else []:
                    tk = watch_hit(r.get("description"))
                    if tk:
                        names.setdefault(tk, set()).add("buy" if r.get("type") == "BUY" else "sell")
            dates = ", ".join(esc(x.get("filed", "")) for x in fresh_t)
            txt = f"posted {dates}"
            if names:
                txt += " · watchlist names traded: " + ", ".join(
                    f'<b>{esc(tk)}</b> ({"/".join(sorted(v))})' for tk, v in sorted(names.items()))
            unread = sum(1 for x in fresh_t if not x.get("ok"))
            if unread:
                txt += f" · {unread} not readable yet"
            bullets.append(("new", f"New Trump 278-T report{'s' if len(fresh_t) > 1 else ''}", txt))

    fails = []
    if tr and tr.get("discovery_error"):
        fails.append("Trump 278-T list not verified")
    for k, v in (STATUS or {}).items():
        if isinstance(v, dict) and not v.get("ok"):
            fails.append(f"{esc(k)} did not refresh (showing last good data)")
    if fails:
        bullets.append(("warn", "Data check failed", "; ".join(fails)))

    bullets = bullets[:8]
    items = "".join(
        f'<li class="b-{c}"><span class="bl">{t}</span><span class="bd">{d}</span></li>'
        for c, t, d in bullets)
    body = (f'<ul class="bullets">{items}</ul>' if items else
            '<div class="quiet-hero">Quiet session \u2014 nothing crossed a signal threshold.</div>')
    return ('<div class="hero"><h2 class="hero-h">Today <span>\u2014 what to look at first</span></h2>'
            + regime_line(q) + body + '</div>')

# ------------------------------------------------------------------ sections
IDX_SHORT = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^DJI": "Dow", "FTSEMIB.MI": "FTSE MIB"}

def macro_strip(q):
    if not q: return ""
    chips = ""
    for i in q.get("indices", []):
        if i.get("last") is None or i.get("chg_pct") is None: continue
        c = cls_of(i["chg_pct"])
        a = "▲" if c == "up" else ("▼" if c == "down" else "▬")
        chips += (f'<div class="chip"><span class="cl">{esc(IDX_SHORT.get(i["symbol"], i.get("label") or i["symbol"]))}</span>'
                  f'<span class="cv">{i["last"]:,.0f}</span>'
                  f'<span class="cc {c}"><span aria-hidden="true">{a}</span>{i["chg_pct"]:+.2f}%</span></div>')
    for m in q.get("macro", []):
        v = (f'{m["last"]:.2f}%' if m["symbol"] == "^TNX" else
             f'{m["last"]:,.4f}' if m["symbol"] == "EURUSD=X" else
             f'${m["last"]:,.0f}' if m["symbol"] == "BTC-USD" else f'{m["last"]:,.2f}')
        if m["symbol"] == "^TNX" and m.get("prev_close"):
            bp = (m["last"] - m["prev_close"]) * 100
            c = cls_of(bp, 0.05); delta = f"{bp:+.0f} bp"
        else:
            c = cls_of(m.get("chg_pct")); delta = f'{m["chg_pct"]:+.2f}%'
        a = "▲" if c == "up" else ("▼" if c == "down" else "▬")
        pctl_str = None
        if m["symbol"] == "^VIX":
            pctl_str = _pctile_str(m["last"], "vix")
        elif m["symbol"] == "^TNX":
            pctl_str = _pctile_str(m["last"], "tnx")
        # percentiles are shown in the VIX panel (daily closes); the header chip stays a plain number
        pctl_tag = ""
        chips += (f'<div class="chip"><span class="cl">{esc(m["label"])}</span>'
                  f'<span class="cv">{v}{pctl_tag}</span>'
                  f'<span class="cc {c}"><span aria-hidden="true">{a}</span>{delta}</span></div>')
    return f'<div class="macro">{chips}</div>' if chips else ""

# ------------------------------------------------------------------ VIX panel
VIX_ZONES = [  # (upper bound, key, label, what the "buy >30 / trim <15" rule says)
    (15, "calm", "Calm", "below 15 — the zone where the rule trims"),
    (20, "normal", "Normal", "15–20 — the rule does nothing"),
    (30, "elev", "Elevated", "20–30 — the rule does nothing"),
    (40, "fear", "Fear", "above 30 — the zone where the rule buys"),
    (1e9, "panic", "Panic", "above 40 — historically the strongest buy zone"),
]

def _vix_zone(v):
    return next(z for z in VIX_ZONES if v < z[0])

def _vix_episodes(closes, thr=30, gap=5):
    """Runs of closes above thr; runs separated by <= gap sessions count as one episode."""
    eps, last_i = [], None
    for i, (_, c) in enumerate(closes):
        if c > thr:
            if last_i is not None and i - last_i <= gap: eps[-1][1] = i
            else: eps.append([i, i])
            last_i = i
    return eps

def _close_on_or_before(closes, day):
    prev = None
    for d, c in closes or []:
        if d > day: break
        prev = c
    return prev

def _vix_chart(closes, w=1000, h=200):
    """Line + zone bands in a stretchable SVG; axis labels and the last-point dot are HTML
    positioned in %, so they don't get squashed when the chart is narrow (phone)."""
    vals = [c for _, c in closes]
    lo, hi = 0.0, max(45.0, max(vals) * 1.08)
    n = len(vals)
    X = lambda i: i * w / (n - 1)
    Y = lambda v: h - (v - lo) / (hi - lo) * h
    pct_x = lambda i: i / (n - 1) * 100
    pct_y = lambda v: (1 - (v - lo) / (hi - lo)) * 100
    g, ylab, xlab = [], [], []
    g.append(f'<rect x="0" y="0" width="{w}" height="{Y(30):.1f}" class="vz-buy"/>')
    g.append(f'<rect x="0" y="{Y(15):.1f}" width="{w}" height="{h-Y(15):.1f}" class="vz-trim"/>')
    for t in (10, 15, 20, 30, 40):
        if t < hi:
            g.append(f'<line x1="0" x2="{w}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" '
                     f'class="{"vg-key" if t in (15, 30) else "vg"}"/>')
            ylab.append(f'<span style="top:{pct_y(t):.2f}%">{t}</span>')
    seen = set()
    for i, (d, _) in enumerate(closes):
        ym = d[:7]
        if ym in seen: continue
        seen.add(ym)
        m = int(d[5:7])
        if m in (1, 4, 7, 10) and i > 0:
            lab = datetime.date(int(d[:4]), m, 1).strftime("%b %y")
            # Jan/Jul only on phones (class "minor" is hidden there)
            xlab.append(f'<span class="{"" if m in (1, 7) else "minor"}" style="left:{pct_x(i):.2f}%">{lab}</span>')
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
    g.append(f'<polyline points="{pts}" class="vl"/>')
    return ('<div class="vchartw"><div class="vyl" aria-hidden="true">' + "".join(ylab) + '</div>'
            '<div class="vplot">'
            f'<svg class="vchart" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" '
            'aria-label="VIX daily closes, last two years, with the 15 and 30 levels marked">'
            + "".join(g) + '</svg>'
            f'<i class="vdot" style="left:100%;top:{pct_y(vals[-1]):.2f}%"></i>'
            '<div class="vxl" aria-hidden="true">' + "".join(xlab) + '</div></div></div>')

def sec_vix(q):
    vix = next((m for m in (q or {}).get("macro", []) if m["symbol"] == "^VIX"), None)
    if not vix:
        return unavailable("The VIX could not be retrieved from Yahoo Finance.")
    closes = vix.get("closes") or []
    v = vix["last"]
    _, zkey, zlab, zrule = _vix_zone(v)
    c = cls_of(vix.get("chg_pct"))
    a = "▲" if c == "up" else ("▼" if c == "down" else "▬")
    # percentile vs the last 252 daily closes (one trading year), not the 3x/week snapshots
    yr = [x for _, x in closes[-253:-1]]
    pctl = _ordinal(round(sum(1 for x in yr if x < v) / len(yr) * 100)) if len(yr) >= 100 else None
    head = (f'<div class="vhead"><div class="vbig mono">{v:.2f}</div>'
            f'<div class="vmeta"><span class="vzone vz-{zkey}">{zlab}</span>'
            f'<span class="chg {c}"><span class="arw" aria-hidden="true">{a}</span>{vix["chg_pct"]:+.2f}% today</span>'
            + (f'<span class="muted">{esc(pctl)} percentile of the past year</span>' if pctl else "")
            + f'<div class="vrule">{esc(zrule)}.</div></div></div>')
    if len(closes) < 30:
        return head + '<p class="note">Not enough VIX history yet for the chart.</p>'

    eps = _vix_episodes(closes)
    days30 = sum(1 for _, x in closes if x > 30)
    span_from = datetime.date.fromisoformat(closes[0][0]).strftime("%b %Y")
    stats = [f'<b>{days30}</b> closes above 30 since {span_from} '
             f'(<b>{len(eps)}</b> separate episode{"s" if len(eps) != 1 else ""})',
             f'2-year range <b>{min(x for _, x in closes):.1f}</b>–<b>{max(x for _, x in closes):.1f}</b>']

    since = ""
    if eps:
        s0, s1 = eps[-1]
        peak_i = max(range(s0, s1 + 1), key=lambda i: closes[i][1])
        sig_day, sig_v = closes[s1]      # last close above 30 in the latest episode
        peak_day, peak_v = closes[peak_i]
        rows = []
        spx = next((i for i in q.get("indices", []) if i["symbol"] == "^GSPC"), None)
        def ret(rec):
            ref = _close_on_or_before(rec.get("closes"), sig_day)
            return (rec["last"] / ref - 1) * 100 if ref else None
        spx_r = ret(spx) if spx else None
        wl = [(w["requested"], ret(w)) for w in q.get("watchlist", [])]
        wl = [(t, r) for t, r in wl if r is not None]
        if wl:
            avg = sum(r for _, r in wl) / len(wl)
            ups = sum(1 for _, r in wl if r > 0)
            best = max(wl, key=lambda x: x[1]); worst = min(wl, key=lambda x: x[1])
            sessions = len(closes) - 1 - s1
            fmt_d = lambda d: datetime.date.fromisoformat(d).strftime("%-d %b %Y")
            since = (f'<div class="vsince"><div class="vsh">Since the last close above 30 — '
                     f'{fmt_d(sig_day)} ({sig_v:.2f})'
                     + (f', peak {peak_v:.2f} on {fmt_d(peak_day)}' if peak_day != sig_day else "")
                     + f' · {sessions} session{"s" if sessions != 1 else ""} ago</div>'
                     f'<div class="vgrid">'
                     + (f'<div><span class="vk">S&amp;P 500</span>{pct(spx_r)}</div>' if spx_r is not None else "")
                     + f'<div><span class="vk">Watchlist, equal weight</span>{pct(avg)}</div>'
                     f'<div><span class="vk">Names up</span><span class="mono"><b>{ups}</b> of {len(wl)}</span></div>'
                     f'<div><span class="vk">Best</span><b>{esc(best[0])}</b> {pct(best[1])}</div>'
                     f'<div><span class="vk">Worst</span><b>{esc(worst[0])}</b> {pct(worst[1])}</div>'
                     f'</div></div>')
    return (head + _vix_chart(closes)
            + '<div class="vlegend"><span><i class="sw sw-buy"></i>above 30: rule buys</span>'
              '<span><i class="sw sw-trim"></i>below 15: rule trims</span>'
              f'<span>{" · ".join(stats)}</span></div>'
            + since
            + '<p class="note">The rule tested here is “buy when the VIX is above 30, trim when it is below 15”. '
              'Closes above 30 cluster in a few episodes, so the history behind it is a handful of data points, '
              'and short-term returns after a signal say little about the 12-month returns the rule relies on.</p>')

LEGEND = ('<div class="legend"><span><span class="up" aria-hidden="true">▲</span> up</span>'
          '<span><span class="down" aria-hidden="true">▼</span> down</span>'
          '<span>★ = appears in Pelosi filings</span>'
          '<span>Direction is always shown by arrow and +/− as well as colour.</span></div>')

def sec_watch(q, pel):
    if not q or not q.get("watchlist"):
        return unavailable("No quote data could be retrieved from Yahoo Finance or Stooq.")
    pel_t = set()
    if pel and pel.get("ok"):
        pel_t = {(r.get("ticker") or "").upper() for r in pel.get("rows", [])}
    sig_rows, quiet_rows, nq = "", "", 0
    ranked = sorted(q["watchlist"],
                    key=lambda w: (-(abs(w["z"]) if w.get("z") is not None else -1),
                                   -abs(w.get("chg_pct") or 0)))
    for w in ranked:
        emph = "pop" if (unusual(w) or w.get("new_52w_high") or w.get("new_52w_low")) else ""
        in_pel = w["requested"].upper() in pel_t
        flags = setup_badges(w, in_pel)
        if w.get("verified") is False and not signal_tags(w):
            flags += '<span class="badge warn">verify</span>'
        st = setup_tags(w)
        row = (f'<tr class="{emph}" data-setup="{st}"><td class="tk"><span class="sym">{esc(w["requested"])}</span>'
               f'<span class="sub">{esc(w.get("name") or "")}{flags}</span></td>'
               f'<td class="n mono" data-label="Last">{fmt(w["last"], w.get("currency"))}</td>'
               f'<td class="n" data-label="Day">{pct(w.get("chg_pct"))}</td>'
               f'<td class="n x" data-label="5d">{pct(w.get("week_pct"), True, True)}</td>'
               f'<td class="n" data-label="1M">{pct(w.get("month_pct"), True, True)}</td>'
               f'<td class="n x" data-label="z">{zfmt(w)}</td>'
               f'<td class="n x" data-label="Vol">{rvfmt(w)}</td>'
               f'<td class="n spkc x" data-label="30d">{spark(w.get("spark"))}</td>'
               f'<td class="rbc" data-label="52-week">{rangebar(w)}</td></tr>')
        if st:
            sig_rows += row
        else:
            quiet_rows += row; nq += 1
    miss = "".join(f'<p class="note warn">⚠ <strong>{esc(e["symbol"])}</strong> did not resolve — no data returned.</p>'
                   for e in q.get("errors", []) if not e.get("label"))
    toolbar = ('<div class="wl-toolbar">'
               '<select class="wl-filter" aria-label="Filter the watchlist by signal" onchange="mmFilter(this.value)">'
               '<option value="">All names</option>'
               '<option value="unu">⚡ Unusual</option>'
               '<option value="outperf">▲ Beating S&amp;P</option>'
               '<option value="lag">▼ Trailing S&amp;P</option>'
               '<option value="str">∼ Stretched</option>'
               '<option value="nearhi">◆ Within 3% of 52w high</option>'
               '<option value="nearlo">◇ Within 3% of 52w low</option>'
               '</select>'
               '<select class="wl-mobile-sort" aria-label="Sort the watchlist" onchange="mmSort(this.value);this.selectedIndex=0">'
               '<option value="">Sort…</option>'
               '<option value="ticker:asc">Ticker A→Z</option>'
               '<option value="ticker:desc">Ticker Z→A</option>'
               '<option value="day:desc">Day, highest first</option>'
               '<option value="day:asc">Day, lowest first</option>'
               '<option value="1m:desc">1M, highest first</option>'
               '<option value="1m:asc">1M, lowest first</option>'
               '<option value="z:desc">z, highest first</option>'
               '<option value="z:asc">z, lowest first</option>'
               '</select>'
               '<button type="button" class="wl-toggle" aria-expanded="false" aria-controls="wl-table" '
               'onclick="mmToggleFull(this)">Show full table</button></div>')
    qgroup = ""
    if nq:
        qgroup = ('<tbody class="qhead" id="wl-qhead"><tr><td colspan="9"><button type="button" class="q-toggle" '
                  'aria-expanded="false" aria-controls="wl-quiet" onclick="mmToggleQuiet(this)">'
                  '<span class="car" aria-hidden="true">▸</span> '
                  f'{nq} name{"s" if nq != 1 else ""} with no signal today</button></td></tr></tbody>'
                  f'<tbody id="wl-quiet" hidden>{quiet_rows}</tbody>')
    table = ('<div class="tw" id="wl-table"><table><caption class="sr">Watchlist: last price, daily, monthly '
             'change and 52-week range; extra columns appear in the full table</caption>'
             '<thead><tr><th>Ticker</th><th class="n">Last</th>'
             '<th class="n">Day</th><th class="n x">5d</th><th class="n">1M</th>'
             '<th class="n x" title="today\'s move in units of this name\'s own 20-day volatility">z</th>'
             '<th class="n x" title="today\'s volume vs its 20-day average">vol</th>'
             '<th class="n x">30d</th><th>52-week</th></tr></thead>'
             f'<tbody id="wl-signal">{sig_rows}</tbody>{qgroup}</table></div>')
    howto = ('<details class="fold"><summary>How to read this table</summary>'
             '<p class="note"><strong>Sorted by how unusual today is for each name</strong>, not by raw %. '
             '<em>z</em> is today\'s move divided by that stock\'s own daily volatility over the prior 20 '
             'sessions (today excluded from the yardstick); <em>vol</em> is today\'s volume against its 20-day '
             'average. Rows with |z| ≥ 2σ or volume ≥ 2× are marked ⚡ unusual and highlighted. With fewer than '
             '21 bars or no variance, z shows n/a and the raw % is used instead. '
             '<strong>Beating / Trailing S&amp;P</strong> means the 5-day <em>and</em> 1-month returns are both at '
             'least 3 percentage points above / below the S&amp;P 500\'s. <strong>Within 3%</strong> of the 52-week '
             'high or low is the one definition of &ldquo;near high / near low&rdquo; used everywhere on this page. '
             'Names with none of these signals are folded into the group under the table. '
             'USAR is <strong>USA Rare Earth, Inc.</strong> (Nasdaq GM), '
             'not Universal Security Instruments (UUU). BRK.B is quoted as BRK-B.</p></details>')
    return LEGEND + toolbar + table + howto + miss

def pel_row(r, new=False):
    ty = r.get("type", "")
    c = "up" if ty.upper().startswith("BUY") else ("down" if "SELL" in ty.upper() else "flat")
    mark = "＋" if c == "up" else ("−" if c == "down" else "=")
    star = '<span class="badge wlb">on watchlist</span>' if (r.get("ticker") or "").upper() in WATCH_TICKERS else ""
    tag = '<span class="badge new">NEW</span>' if new else ""
    return (f'<tr class="{"pop" if new else ""}"><td class="mono nowrap">{esc(r["date"])}</td>'
            f'<td class="tk"><span class="sym">{esc(r.get("ticker") or "—")}{tag}</span>'
            f'<span class="sub">{esc(r.get("asset", ""))[:58]}'
            f'{" · " + esc(r["class_label"]) if r.get("class_label") else ""}{star}</span></td>'
            f'<td><span class="pill {c}">{mark} {esc(ty)}</span></td>'
            f'<td class="n mono nowrap">{esc(r.get("amount"))}</td>'
            f'<td class="n mono muted nowrap">{esc(r.get("disclosed"))}</td></tr>')

def _pel_table(rs, cap, new=False):
    return (f'<div class="tw"><table><caption class="sr">{esc(cap)}</caption><thead><tr><th>Trade date</th>'
            '<th>Asset</th><th>Type</th><th class="n">Amount</th><th class="n">Filed</th></tr></thead><tbody>'
            + "".join(pel_row(r, new) for r in rs) + "</tbody></table></div>")

def sec_pelosi(p):
    if not p or not p.get("ok") or not p.get("rows"):
        return unavailable("The House disclosure feeds did not return any Pelosi transactions.")
    rows = p["rows"]
    warn = ""
    if p.get("unparsed_filings"):
        warn = ('<div class="stalebar">⚠ <strong>' + str(len(p["unparsed_filings"]))
                + ' filing(s) could not be parsed</strong><span>Listed in the Clerk index but no '
                  'transactions were read from the PDF, so this list may be incomplete.</span></div>')
    newk = set(p.get("new_keys") or [])
    fresh = [r for r in rows if _rkey(r) in newk]
    old = [r for r in rows if _rkey(r) not in newk]
    lag = ('<p class="note">Under the STOCK Act members may file up to 30–45 days after a trade, so these '
           'disclosures <strong>lag the actual transactions by weeks</strong>. Filings marked <em>SP</em> are '
           'the spouse\'s; <em>options</em> means contracts, not shares. Amounts are broad ranges.</p>')
    body, ovl = "", ""
    if fresh:
        ov = sorted({(r.get("ticker") or "").upper() for r in fresh} & WATCH_TICKERS)
        if ov:
            ovl = (f'<div class="callout"><strong>Watchlist overlap: {len(ov)} name{"s" if len(ov) != 1 else ""}</strong> '
                   f'in the new filings — {", ".join(esc(t) for t in ov)}.</div>')
        body = _pel_table(fresh, "New Pelosi disclosures since the last run", True)
    else:
        body = (f'<p class="quiet-note">No new filings since last run · {len(old)} earlier '
                f'disclosure{"s" if len(old) != 1 else ""}</p>')
    older = ""
    if old:
        older = ('<details class="fold"><summary>Earlier disclosures '
                 f'({len(old)})</summary>' + _pel_table(old, "Earlier Pelosi disclosures") + lag + '</details>')
    elif fresh:
        older = lag
    return warn + ovl + body + older

def sec_trump(t):
    if not t or not t.get("ok"):
        return unavailable("No reliable public data available for a current holdings breakdown.")
    prev = _load_prev()
    same_as_before = bool(prev) and prev.get("trump_annual") == [t.get("source_url"), t.get("annual_date")]
    txn = sec_trump_txn(t)
    if same_as_before:
        nxt = _next_trump_update(t.get("annual_date") or t.get("fetched_at"))
        annual = ('<p class="quiet-note">' + chr(9654) + ' Annual disclosure (Form 278e) unchanged since '
                  'last run ' + chr(8212) + ' <em class="muted">next update: ' + nxt + '</em></p>')
        return txn + annual
    return txn + _trump_full(t)

def sec_trump_txn(t):
    err = t.get("discovery_error")
    banner = ""
    if err:
        banner = ('<div class="stalebar">⚠ <strong>Could not check OGE for new 278-T transaction reports on this '
                  'run (OGE index unreachable) — the list below may be incomplete</strong>'
                  f'<span>Technical detail: {esc(str(err)[:160])}</span></div>')
    reps = t.get("transaction_reports")
    if reps is None:
        return banner
    since = [x for x in reps if x.get("after_annual")] or reps[:2]
    if not since:
        if err:
            return banner + '<p class="quiet-note">No earlier 278-T report list is available to show.</p>'
        return '<p class="quiet-note">No 278-T transaction reports filed in the last 12 months.</p>'
    newu = set(t.get("new_reports") or [])
    def rng(x): return f'${x["lo"]:,} – ${x["hi"]:,}'
    def cov(x):
        if not x["ok"]:
            return f'<span class="muted">not read — {esc(x.get("error") or "unreadable")}</span>'
        c = x.get("coverage", 0)
        return (f'{len(x["rows"]):,} read' + (f' of ~{x["declared"]:,}' if x.get("declared") else "")
                + (' <span class="badge">partial</span>' if c < 0.8 else ""))
    trs = "".join(
        f'<tr class="{"pop" if x["url"] in newu else ""}"><td class="mono nowrap">{esc(x["filed"])}'
        + ('<span class="badge new">NEW</span>' if x["url"] in newu else "")
        + f'</td><td><a href="{esc(x["url"])}" rel="noopener">{esc(x["name"].replace("%20", " ").replace("%2C", ","))[:44]}</a></td>'
        f'<td class="n mono">{x.get("buys", 0) if x["ok"] else "—"}</td><td class="n mono">{x.get("sells", 0) if x["ok"] else "—"}</td>'
        f'<td class="n mono nowrap">{rng(x) if x["ok"] else "—"}</td>'
        f'<td class="nowrap">{cov(x)}</td></tr>' for x in since)
    rows = [dict(r, filed=x["filed"]) for x in since if x["ok"] for r in x["rows"]]
    hits = {}
    for r in rows:
        tk = watch_hit(r["description"])
        if tk: hits.setdefault(tk, []).append(r)
    ovl = ""
    if hits:
        ovl = ('<div class="callout"><strong>Watchlist names traded:</strong> ' + " · ".join(
            f'<b>{tk}</b> ' + ", ".join(sorted({("buy" if r["type"] == "BUY" else "sell" if r["type"].startswith("SELL") else "exch") for r in rs}))
            + f' ({len(rs)})' for tk, rs in sorted(hits.items())) + '</div>')
    big = sorted((r for r in rows if r["hi"]), key=lambda r: (-r["lo"], r["description"]))[:15]
    def trow(r):
        c = "up" if r["type"] == "BUY" else ("down" if r["type"].startswith("SELL") else "flat")
        mark = "＋" if c == "up" else ("−" if c == "down" else "=")
        star = '<span class="badge wlb">on watchlist</span>' if watch_hit(r["description"]) else ""
        return (f'<tr><td class="mono nowrap">{esc(r["date"] or "—")}</td>'
                f'<td class="tk"><span class="sym cap">{esc(nice(r["description"][:60]))}{star}</span></td>'
                f'<td><span class="pill {c}">{mark} {esc(r["type"])}</span></td>'
                f'<td class="n mono nowrap">{esc(r["amount"])}</td><td class="n mono muted nowrap">{esc(r["filed"])}</td></tr>')
    inner = ('<div class="callout light"><strong>Periodic transaction reports (278-T) — actual purchases and sales</strong>, '
             'filed since the last annual report. Mostly municipal bonds and managed-account equity trades. '
             'They are scanned PDFs read by OCR, so counts are approximate and a few lines are missed.</div>'
             + ovl +
             '<div class="tw"><table><caption class="sr">Trump 278-T transaction reports</caption><thead><tr><th>Posted</th><th>Report</th><th class="n">Buys</th>'
             '<th class="n">Sells</th><th class="n">Sum of ranges</th><th>Lines</th></tr></thead>'
             f'<tbody>{trs}</tbody></table></div>'
             + ('<details class="fold"><summary>Largest transactions in these reports '
                f'({len(big)})</summary><div class="tw"><table><caption class="sr">Largest Trump 278-T transactions</caption><thead><tr><th>Trade date</th><th>Asset</th>'
                '<th>Type</th><th class="n">Amount</th><th class="n">Posted</th></tr></thead><tbody>'
                + "".join(trow(r) for r in big) + '</tbody></table></div></details>' if big else ""))
    if newu or err:
        return banner + inner
    return (f'<p class="quiet-note">No new 278-T reports since last run · {len(since)} on file</p>'
            f'<details class="fold"><summary>278-T reports on file ({len(since)})</summary>{inner}</details>')

def _next_trump_update(fetched_at_str):
    try:
        dt = datetime.datetime.fromisoformat(fetched_at_str)
        return f"May {dt.year + 1}"
    except:
        return "next year"

def _trump_full(t):
    top = t["top_holdings"][:10]
    ov = []
    for h in top:
        d = h["description"].upper()
        for tk, nm in (("NVDA", "NVIDIA"), ("AVGO", "BROADCOM"), ("GOOGL", "ALPHABET"),
                       ("AMZN", "AMAZON"), ("IBM", "IBM"), ("LLY", "LILLY"), ("TXN", "TEXAS INSTRUMENT"),
                       ("INTC", "INTEL"), ("MU", "MICRON"), ("UBER", "UBER")):
            if nm in d and tk not in ov: ov.append(tk)
    ovl = (f'<div class="callout"><strong>Watchlist overlap:</strong> {", ".join(ov)}.</div>') if ov else ""
    rows = "".join(
        f'<tr><td class="tk"><span class="sym cap">{esc(nice(h["description"][:56]))}'
        + ('<span class="badge wlb">on watchlist</span>' if any(
            n in h["description"].upper() for n in ("NVIDIA", "BROADCOM", "ALPHABET", "AMAZON",
                                                    "IBM", "LILLY", "TEXAS INSTRUMENT", "INTEL",
                                                    "MICRON", "UBER")) else "")
        + f'</span></td><td class="n mono">${h["lo"]:,} \u2013 ${h["hi"]:,}</td></tr>' for h in top)
    return ('<div class="callout light"><strong>Annual asset disclosure \u2014 not live trades.</strong> '
            'OGE Form 278e reports assets in broad value ranges for the report year; it is not a record of '
            'purchases or sales and does not reflect current market value. It changes once a year.</div>'
            + ovl +
            '<details class="fold" open><summary>Top 10 reported holdings by value range</summary>'
            '<div class="tw"><table><caption class="sr">Top reported holdings by value range</caption><thead><tr><th>Asset</th><th class="n">Reported range</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            f'<p class="note">Parsed from the certified PDF: {t["line_items_parsed"]:,} asset line items, '
            f'{t["unique_assets"]:,} distinct assets. Ranges for an asset held in several accounts are summed, '
            f'so totals are sums of range endpoints, not valuations. {esc(t["source"])}.</p></details>')

def _save_macro_snapshot(q):
    """Append current VIX/TNX to rolling 1-year history."""
    if not q or not q.get("macro"): return
    macro = {m["symbol"]: m for m in q["macro"]}
    now = datetime.datetime.now(datetime.timezone.utc)
    history_path = os.path.join(ROOT, "data", "macro_history.json")
    try:
        history = json.load(open(history_path))
    except:
        history = []
    entry = {"ts": now.isoformat()}
    if "^VIX" in macro: entry["vix"] = macro["^VIX"]["last"]
    if "^TNX" in macro: entry["tnx"] = macro["^TNX"]["last"]
    history.append(entry)
    cutoff = (now - datetime.timedelta(days=365)).isoformat()
    history = [e for e in history if e.get("ts", "") >= cutoff]
    json.dump(history, open(history_path, "w"))

def _pctile_str(val, series_key):
    """Return percentile string like '92nd pctl' for val vs rolling history."""
    history_path = os.path.join(ROOT, "data", "macro_history.json")
    try:
        history = json.load(open(history_path))
    except:
        return None
    vals = sorted(e[series_key] for e in history if series_key in e and e[series_key] is not None)
    if len(vals) < 3 or val is None: return None
    n = len(vals)
    # percentile of val in vals (interpolated)
    pos = sum(1 for v in vals if v < val) + 0.5 * sum(1 for v in vals if v == val)
    p = pos / n * 100
    return _ordinal(round(p))

def _ordinal(k):
    suffix = "th" if 10 <= k % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suffix}"

SORT_JS = r"""<script>
(function(){
  function cellVal(c){
    var sy = c.querySelector && c.querySelector('.sym');
    var s = ((sy || c).textContent || '').trim();
    if (!s || s === 'n/a' || s === '—') return null;
    var num = function(x){ var v = parseFloat(x.replace(/[^0-9.\-]/g, '')); return isNaN(v) ? null : v; };
    if (/^[$€¥]/.test(s)) return num(s);
    if (s.indexOf('σ') > 0 || s.indexOf('×') > 0 || s.indexOf('%') > 0) return num(s);
    return s.toLowerCase();
  }
  document.querySelectorAll('.tw table').forEach(function(tb){
    var heads = tb.querySelectorAll('thead th');
    [].forEach.call(heads, function(th, i){
      var label = th.textContent.trim().toLowerCase();
      if (!/^(ticker|last|day|5d|1m|z|vol)$/.test(label)) return;
      var btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = th.textContent.trim();
      btn.title = 'Sort by ' + label;
      th.textContent = ''; th.appendChild(btn);
      th.setAttribute('aria-sort', 'none'); th.setAttribute('data-col', label);
      th.sortBy = function(dir){
        [].forEach.call(tb.tBodies, function(body){
          if (body.classList.contains('qhead')) return;
          var rows = [].slice.call(body.rows);
          rows.sort(function(a, c){
            var va = cellVal(a.cells[i]), vc = cellVal(c.cells[i]);
            if (va === null && vc === null) return 0;
            if (va === null) return 1;
            if (vc === null) return -1;
            var r = (typeof va === 'number' && typeof vc === 'number') ? va - vc : String(va).localeCompare(String(vc));
            return dir === 'asc' ? r : -r;
          });
          var frag = document.createDocumentFragment();
          rows.forEach(function(r){ frag.appendChild(r); });
          body.appendChild(frag);
        });
        [].forEach.call(heads, function(x){ if (x.hasAttribute('aria-sort')) x.setAttribute('aria-sort', 'none'); });
        th.setAttribute('aria-sort', dir === 'asc' ? 'ascending' : 'descending');
      };
      btn.addEventListener('click', function(){
        th.sortBy(th.getAttribute('aria-sort') === 'ascending' ? 'desc' : 'asc');
      });
    });
  });
  window.mmSort = function(v){
    var p = (v || '').split(':'); if (p.length < 2) return;
    var th = document.querySelector('#wl-table th[data-col="' + p[0] + '"]');
    if (th && th.sortBy) th.sortBy(p[1]);
  };
  window.mmFilter = function(f){
    var q = document.getElementById('wl-quiet'), h = document.getElementById('wl-qhead');
    [].forEach.call(document.querySelectorAll('#wl-table tr[data-setup]'), function(r){
      var tags = ' ' + r.getAttribute('data-setup') + ' ';
      r.style.display = (!f || tags.indexOf(' ' + f + ' ') >= 0) ? '' : 'none';
    });
    if (h) h.style.display = f ? 'none' : '';
    if (q && f) q.hidden = false;
    else if (q && !f) { var b = h && h.querySelector('button'); q.hidden = !(b && b.getAttribute('aria-expanded') === 'true'); }
  };
  window.mmToggleFull = function(b){
    var on = document.getElementById('wl-table').classList.toggle('full');
    b.setAttribute('aria-expanded', on ? 'true' : 'false');
    b.textContent = on ? 'Hide full table' : 'Show full table';
  };
  window.mmToggleQuiet = function(b){
    var open = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
    document.getElementById('wl-quiet').hidden = !open;
  };
})();
</script>"""

# ------------------------------------------------------------------ page
def main():
    q, p, tr = load("quotes.json"), load("pelosi.json"), load("trump.json")
    _CTX["spx"] = next((i for i in (q or {}).get("indices", []) if i.get("symbol") == "^GSPC"), None)
    now = datetime.datetime.now(TZ)
    stamp = now.strftime("%A %d %B %Y, %H:%M %Z (UTC%z)")
    mkt = ""
    if q and q.get("indices"):
        a = q["indices"][0].get("as_of")
        if a:
            dt = datetime.datetime.fromisoformat(a).astimezone(ZoneInfo("America/New_York"))
            mkt = f"US market data as of {dt.strftime('%d %b %Y, %H:%M %Z')}"
    if STATUS:
        okn = [k for k, v in STATUS.items() if v.get("ok")]
        badn = [k for k, v in STATUS.items() if not v.get("ok")]
        runline = ("Automatic refresh — refreshed: " + (", ".join(okn) or "none")
                   + ("; not refreshed: " + ", ".join(badn) if badn else ""))
    else:
        runline = "Built manually."
    src = lambda ok, s: f'<span class="src">{"●" if ok else "○"} {esc(s)}</span>'

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Market Monitor</title>
<style>
:root{{--bg:#f5f6f8;--card:#fff;--ink:#0f1419;--mut:#5c6470;--line:#e4e7eb;
--up:#0a7d5a;--upbg:#e8f5f0;--down:#b3261e;--downbg:#fceceb;--accent:#141d28;--star:#7a4bd6;}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,
"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 20px}}
header.top{{background:var(--accent);color:#fff;padding:24px 0 20px}}
h1{{margin:0 0 7px;font-size:21px;font-weight:650;letter-spacing:-.01em}}
.updated{{display:inline-flex;align-items:center;gap:8px;background:rgba(255,255,255,.13);
border:1px solid rgba(255,255,255,.18);border-radius:999px;padding:5px 13px;font-size:13px;font-weight:600}}
.updated .dot{{width:7px;height:7px;border-radius:50%;background:#5ee0a8}}
.sub-h{{color:#a9b6c4;font-size:12.5px;margin-top:7px}}
.macro{{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}}
.chip{{display:flex;align-items:baseline;gap:7px;background:rgba(255,255,255,.07);
border:1px solid rgba(255,255,255,.13);border-radius:8px;padding:7px 11px}}
.chip .cl{{font-size:12px;color:#a9b6c4;text-transform:uppercase;letter-spacing:.05em;font-weight:650}}
.chip .cv{{font-size:14px;font-weight:650;font-variant-numeric:tabular-nums}}
.chip .cc{{font-size:12px;font-weight:650;font-variant-numeric:tabular-nums}}
.chip .cc.up{{color:#5ee0a8}} .chip .cc.down{{color:#ff9d94}} .chip .cc.flat{{color:#a9b6c4}}
main{{padding:22px 0 60px}}
.hero{{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--accent);
border-radius:12px;padding:16px 20px 6px;margin-bottom:20px;box-shadow:0 1px 3px rgba(15,20,25,.06)}}
.hero-h{{font-size:12px;text-transform:uppercase;letter-spacing:.08em;font-weight:700;margin:0 0 10px}}
.hero-h span{{color:var(--mut);font-weight:600;text-transform:none;letter-spacing:0;font-size:12.5px}}
.bullets{{list-style:none;margin:0;padding:0}}
.bullets li{{display:flex;flex-wrap:wrap;gap:4px 12px;padding:9px 0 9px 16px;border-top:1px solid #f0f2f4;
position:relative;font-size:14px}}
.bullets li:first-child{{border-top:none}}
.bullets li:before{{content:"";position:absolute;left:0;top:15px;width:6px;height:6px;border-radius:50%;background:var(--mut)}}
.b-up:before{{background:var(--up)!important}} .b-down:before{{background:var(--down)!important}}
.b-flag:before,.b-near:before{{background:#c98a00!important}}
.b-new:before{{background:var(--star)!important}}
.b-regimeriskon:before{{background:var(--up)!important}}
.b-regimeriskoff:before{{background:var(--down)!important}}
.b-warn:before{{background:#c98a00!important}}
.bl{{font-weight:650;min-width:150px}} .bd{{color:#39424d;flex:1;min-width:220px}}
.bd b{{font-weight:650;color:var(--ink)}}
section{{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-bottom:18px;
overflow:hidden;box-shadow:0 1px 2px rgba(15,20,25,.04)}}
.hd{{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between;
padding:14px 20px;border-bottom:1px solid var(--line)}}
.hd h2{{margin:0;font-size:15px;font-weight:650}}
.hd h2 .n{{color:var(--mut);font-weight:600;margin-right:8px}}
.src{{font-size:12px;color:var(--mut)}}
.tw{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th{{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);
font-weight:700;padding:9px 18px;background:#fafbfc;border-bottom:1px solid var(--line);white-space:nowrap}}
td{{padding:9px 18px;border-bottom:1px solid #f2f4f6;vertical-align:middle}}
tr:last-child td{{border-bottom:none}}
td.n,th.n{{text-align:right;white-space:nowrap}} .nowrap{{white-space:nowrap}}
tr.pop td{{background:#fffdf5;font-weight:700}}
tr.pop td:first-child{{box-shadow:inset 4px 0 0 #e0b445}}
.tk .sym{{display:block;font-weight:650}} .tk .sym.cap{{font-weight:600}}
.tk .sub{{display:block;font-size:12px;color:var(--mut);margin-top:1px}}
.mono{{font-variant-numeric:tabular-nums}}
.chg{{display:inline-flex;align-items:center;gap:4px;font-weight:650;font-variant-numeric:tabular-nums}}
.chg.sm{{font-weight:500;font-size:13px}} .chg .arw{{font-size:12px}}
.up{{color:var(--up)}} .down{{color:var(--down)}} .flat{{color:var(--mut)}}
.spkc{{width:96px;padding-right:8px}} .spk{{display:block;margin-left:auto}}
.rbc{{width:150px}}
.rb{{display:block;min-width:120px}} .rbt{{position:relative;height:5px;border-radius:3px;
background:linear-gradient(90deg,#e7eaee,#d6dbe1)}}
.rb i{{position:absolute;top:-3px;width:3px;height:11px;border-radius:2px;background:var(--accent);
transform:translateX(-1.5px)}}
.rb.edge i{{background:#c98a00;width:4px}}
.rbl{{display:block;font-size:12px;color:var(--mut);margin-top:3px;font-variant-numeric:tabular-nums}}
.rbl em{{font-style:normal}}
.badge{{display:inline-block;margin-left:6px;border-radius:4px;padding:1px 6px;font-size:12px;font-weight:700;
vertical-align:1px}}
.badge.hi{{background:var(--upbg);color:var(--up)}} .badge.lo{{background:var(--downbg);color:var(--down)}}
.badge.pel{{background:#f2ecfd;color:#5b34b0}} .badge.wlb{{background:#eef0f3;color:#39424d}} .badge.warn{{background:#fff2d6;color:#8a5a00}}
.badge.new{{background:var(--star);color:#fff}}
.badge.trend-up{{background:#e8f5f0;color:#0a7d5a}}
.badge.trend-dn{{background:#fceceb;color:#b3261e}}
.badge.stretch{{background:#fff2d6;color:#8a5a00;border:1px solid #efd9ab}}
.vpanel{{padding:16px 20px 4px}}
.vhead{{display:flex;flex-wrap:wrap;align-items:center;gap:6px 18px;margin-bottom:12px}}
.vbig{{font-size:40px;font-weight:700;letter-spacing:-.02em;line-height:1}}
.vmeta{{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;font-size:13px}}
.vmeta .muted{{color:var(--mut)}}
.vrule{{flex-basis:100%;color:#39424d;font-size:13.5px}}
.vzone{{border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;letter-spacing:.02em}}
.vz-calm{{background:#e9eef6;color:#2f4b75}} .vz-normal{{background:#eef0f3;color:#4a525d}}
.vz-elev{{background:#fff2d6;color:#8a5a00}} .vz-fear{{background:var(--downbg);color:var(--down)}}
.vz-panic{{background:var(--down);color:#fff}}
.vchartw{{display:flex;gap:6px;margin-bottom:24px}}
.vyl{{position:relative;width:20px;flex:none}}
.vyl span,.vxl span{{position:absolute;font-size:12px;color:var(--mut);font-variant-numeric:tabular-nums;line-height:1}}
.vyl span{{right:0;transform:translateY(-50%)}}
.vplot{{position:relative;flex:1;min-width:0}}
.vxl span{{top:calc(100% + 6px);transform:translateX(-50%);white-space:nowrap}}
.vchart{{display:block;width:100%;height:200px}}
.vdot{{position:absolute;width:8px;height:8px;margin:-4px 0 0 -4px;border-radius:50%;background:var(--accent)}}
@media (max-width:600px){{.vxl .minor{{display:none}} .vchart{{height:170px}} .vbig{{font-size:34px}}}}
.vchart .vz-buy{{fill:#b3261e;opacity:.07}} .vchart .vz-trim{{fill:#2f4b75;opacity:.07}}
.vchart .vg{{stroke:#e4e7eb;stroke-width:1;vector-effect:non-scaling-stroke}}
.vchart .vg-key{{stroke:#9aa3ad;stroke-width:1;stroke-dasharray:4 4;vector-effect:non-scaling-stroke}}
.vchart .vl{{fill:none;stroke:var(--accent);stroke-width:1.6;stroke-linejoin:round;vector-effect:non-scaling-stroke}}
.vlegend{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12px;color:var(--mut);margin:6px 0 4px}}
.vlegend b{{color:var(--ink)}}
.sw{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}}
.vpanel .note{{margin:12px -20px 0}}
.sw-buy{{background:rgba(179,38,30,.18)}} .sw-trim{{background:rgba(47,75,117,.18)}}
.vsince{{border-top:1px solid var(--line);margin-top:12px;padding-top:12px}}
.vsh{{font-size:13px;font-weight:650;margin-bottom:8px}}
.vgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px 16px;font-size:14px}}
.vgrid .vk{{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mut);font-weight:650}}
.wl-toolbar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 18px;border-bottom:1px solid var(--line);background:#fafbfc}}
.wl-toolbar select{{padding:4px 8px;border:1px solid var(--line);border-radius:6px;font:13px -apple-system,sans-serif;color:var(--ink);background:#fff;cursor:pointer}}
.wl-mobile-sort{{display:none}}
@media(max-width:640px){{.wl-mobile-sort{{display:block}}.wl-filter{{flex:1}}}}
.delta-strip{{background:#f0f2f5;border-radius:8px;padding:10px 14px;margin:10px 0 14px;font-size:13.5px}}.delta-strip h3{{margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut)}}.delta-strip ul{{list-style:none;margin:0;padding:0}}.delta-strip li{{display:flex;flex-wrap:wrap;gap:2px 8px;align-items:baseline;padding:2px 0}}.delta-strip .bl{{white-space:nowrap;color:var(--mut);font-size:12px;flex-shrink:0}}.delta-strip .bd{{color:var(--ink);min-width:0;flex:1 1 200px}}.wl-toggle{{margin-left:auto;padding:5px 12px;background:#fff;border:1px solid var(--line);border-radius:6px;font:13px -apple-system,sans-serif;color:var(--ink);cursor:pointer}}.wl-toggle:hover{{background:#f0f2f5;color:var(--ink)}}
.badge.unu{{background:#fdf0d9;color:#8a5a00;border:1px solid #efd9ab}}
.zs{{font-variant-numeric:tabular-nums;font-weight:650;font-size:13px}}
.zs.unu{{color:#8a5a00}} .zs.faint{{color:var(--mut);font-weight:500}}
.rtag{{display:inline-block;border-radius:4px;padding:0 6px;font-size:12px;font-weight:700;
text-transform:uppercase;letter-spacing:.03em}}
.rtag.hi{{background:var(--upbg);color:var(--up)}}
.rtag.lo{{background:var(--downbg);color:var(--down)}}
.rtag.mid{{background:#eef0f3;color:var(--mut)}}
.mini{{font-size:12px;color:var(--mut);font-variant-numeric:tabular-nums}}
.b-unu:before{{background:#c98a00!important}}
.pill{{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:650;border:1px solid}}
.pill.up{{background:var(--upbg);border-color:#bfe3d4;color:var(--up)}}
.pill.down{{background:var(--downbg);border-color:#f2ccc9;color:var(--down)}}
.pill.flat{{background:#f1f3f5;border-color:var(--line);color:var(--mut)}}
.muted{{color:var(--mut)}} .sm{{font-size:12px}}
.note{{margin:0;padding:11px 18px;font-size:12px;color:var(--mut);background:#fafbfc;border-top:1px solid var(--line)}}
.note.warn{{color:#8a5a00;background:#fff8ea}}
.quiet-note{{margin:0;padding:14px 18px;font-size:13px;color:var(--mut)}}
.callout{{margin:0;padding:11px 18px;background:#f6f4fd;border-bottom:1px solid var(--line);font-size:12.5px;color:#3a3350}}
.callout.light{{background:#f4f7fb;color:#31414f}}
.fold{{border-top:1px solid var(--line)}}
.fold summary{{cursor:pointer;padding:11px 18px;font-size:12.5px;font-weight:650;color:var(--mut);
background:#fafbfc;list-style:none;user-select:none}}
.fold summary::-webkit-details-marker{{display:none}}
.fold summary:before{{content:"▸ ";font-size:12px}}
.fold[open] summary:before{{content:"▾ "}}
.stalebar{{display:flex;flex-direction:column;gap:2px;padding:10px 18px;background:#fff8ea;
border-bottom:1px solid #f0e0bd;color:#7a5200;font-size:12.5px}} .stalebar span{{color:#8a6a2f}}
.unavail{{padding:24px 18px;display:flex;flex-direction:column;gap:4px;color:var(--mut);
background:repeating-linear-gradient(45deg,#fbfcfd,#fbfcfd 10px,#f7f8fa 10px,#f7f8fa 20px)}}
.unavail strong{{color:#8a5a00}}
.legend{{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin:0;padding:10px 18px 0}}
footer{{text-align:center;color:var(--mut);font-size:12px;padding:6px 0 0;line-height:1.7}}
.regime-bar{{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:6px 0 4px;font-size:14px;border-bottom:1px solid var(--line);margin-bottom:6px}}
.regime-bar strong{{font-weight:700;text-transform:capitalize;white-space:nowrap}}
.regime-bar .regime-why{{color:var(--mut);font-size:12.5px}}
.regime-dot{{width:8px;height:8px;border-radius:50%;display:inline-block;flex-shrink:0}}
.quiet-hero{{padding:6px 0 14px;font-size:13px;color:var(--mut)}}
th button{{font:inherit;color:inherit;text-transform:inherit;letter-spacing:inherit;background:none;border:0;padding:0;margin:0;cursor:pointer;text-align:inherit}}
th button:hover{{color:var(--ink)}}
th[aria-sort=ascending] button:after{{content:" \u25b2";font-size:12px}}
th[aria-sort=descending] button:after{{content:" \u25bc";font-size:12px}}
:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
th button:focus-visible,.fold summary:focus-visible,.q-toggle:focus-visible{{outline-offset:-2px}}
.sr{{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}}
[hidden]{{display:none!important}}
.tw:not(.full) .x{{display:none!important}}
.q-toggle{{display:block;width:100%;text-align:left;background:none;border:0;padding:4px 0;font:650 13px -apple-system,sans-serif;color:var(--mut);cursor:pointer}}
.q-toggle .car{{display:inline-block;transition:transform .15s}} .q-toggle[aria-expanded=true] .car{{transform:rotate(90deg)}}
tbody.qhead td{{background:#fafbfc;border-top:1px solid var(--line)}}
@media(max-width:780px){{th,td{{padding-left:10px;padding-right:8px;font-size:13px}}
.bl{{min-width:100%;font-size:13px}}
.bullets li{{font-size:13px;padding:7px 0 7px 14px}}
.macro{{gap:5px}}
.chip{{padding:5px 9px;font-size:12px}}
.rbc{{width:80px}}
.spkc{{width:72px;padding-right:4px}}
.spk{{width:72px!important;height:18px!important}}}}
@media(max-width:500px){{.wrap{{padding:0 12px}}
.chip .cv{{font-size:13px}}
td{{padding:7px 6px;font-size:12px}}
.rbc{{width:60px}}}}
@media(max-width:640px){{
section .tw table,.tw thead,.tw tbody,.tw th,.tw td,.tw tr{{display:block}}
.tw thead{{display:none!important}}
.tw tr{{margin-bottom:10px;border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--card);box-shadow:0 1px 2px rgba(15,20,25,.04)}}
.tw td{{display:flex;justify-content:space-between;align-items:center;padding:5px 0;border:none;font-size:13px;text-align:left!important}}
.tw td:before{{content:attr(data-label);font-weight:600;color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;margin-right:8px}}
.tw td.n{{justify-content:space-between}}
.tk .sym{{white-space:nowrap}}
.spk{{width:62px!important;height:16px!important}}
.rbc{{width:auto!important;flex:1;min-width:0;padding:4px 0!important;flex-direction:column;align-items:stretch!important}}
.rb{{min-width:0;width:100%}}
.tk .sub{{white-space:normal!important;max-width:none!important}}
.tw td.tk{{display:block;padding-bottom:8px}} .tw td.tk:before{{content:none}}
.tw td.tk .sym{{font-size:15px}}}}
</style></head><body>
<header class="top"><div class="wrap">
<h1>Market Monitor</h1>
<div class="updated"><span class="dot"></span>Last updated: {esc(stamp)}</div>
<div class="sub-h">{esc(mkt)}</div>
<div class="sched-h"><span aria-hidden="true">▶</span> Auto-refresh: Mon · Wed · Fri — 22:30 {now.strftime("%Z")}</div>
{macro_strip(q)}
</div></header>
<main><div class="wrap">
{build_today(q, p, tr)}
{build_delta(q, p, _load_prev(), tr)}

<section><div class="hd"><h2><span class="n" aria-hidden="true">1</span>VIX — fear gauge</h2>{src(bool(q and q.get('macro')),'Yahoo Finance (^VIX)')}</div>
{stale_banner("quotes","market")}<div class="vpanel">{sec_vix(q)}</div></section>

<section><div class="hd"><h2><span class="n" aria-hidden="true">2</span>Watchlist</h2>{src(bool(q and q.get('watchlist')),'Yahoo Finance')}</div>
{stale_banner("quotes","market")}{sec_watch(q, p)}</section>

<section><div class="hd"><h2><span class="n" aria-hidden="true">3</span>Congress trading — Nancy Pelosi</h2>{src(bool(p and p.get('ok')),'House Clerk PTR filings')}</div>
{stale_banner("pelosi","House disclosure")}{sec_pelosi(p)}</section>

<section><div class="hd"><h2><span class="n" aria-hidden="true">4</span>Trump — annual disclosure</h2>{src(bool(tr and tr.get('ok')),'OGE Form 278e')}</div>
{stale_banner("trump","OGE 278e")}{sec_trump(tr)}</section>

<footer>{esc(runline)}<br>Informational only — not investment advice.</footer>
{SORT_JS}
</div></main></body></html>"""
    try:
        save_prev_state(q, p, tr)
    except Exception as e:
        print(f"prev_state save failed: {e}", file=sys.stderr)
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    open(OUT_HTML, "w").write(page)
    print("wrote", OUT_HTML, len(page), "bytes")

main()
