#!/usr/bin/env python3
"""One weekly refresh cycle, safely.

Rules:
  * every fetcher runs into a SCRATCH copy of data/; a source is only promoted to
    data/ if its output validates. A failed source keeps the last good file.
  * the weekly figures fall back per region: one with under 90% coverage keeps its
    last good data while the rest of the file is updated.
  * the page is only replaced if the build succeeds, so app/index.html is never
    left broken/half-written; the previous good page stays served.
  * data/signals.json (the register of past signals) is written here only, atomically, after the
    weekly file is promoted; a damaged register is left as it is and reported.
  * writes data/run_status.json + logs/runs.log and prints a one-line summary.
"""
import json, os, shutil, subprocess, sys, datetime, tempfile
from zoneinfo import ZoneInfo
import register

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA, APP, LOGS = (os.path.join(ROOT, d) for d in ("data", "app", "logs"))
TZ = ZoneInfo("Europe/Rome")
STALE_AFTER_H = 8 * 24      # a section older than this is flagged stale on the page
MIN_COVERAGE = 0.9          # share of a region's names that need a full week of data
MIN_WATCH = 0.5             # lower for the short watchlist: a holiday on one exchange is not a failure

SOURCES = [
    ("weekly", "fetch_weekly.py", "weekly.json", 2400,
     lambda d: bool(d.get("regions"))),
    ("pelosi", "fetch_pelosi.py", "pelosi.json", 420,
     lambda d: bool(d.get("ok")) and bool(d.get("rows"))),
    ("trump",  "fetch_trump.py",  "trump.json",  1500,
     lambda d: bool(d.get("ok")) and bool(d.get("top_holdings"))),
]

def r_key(r):
    return "|".join(str(r.get(k) or (r.get("asset", "") if k == "ticker" else "")) for k in ("date", "ticker", "type", "amount"))

def merge_weekly(new, old):
    """(data to promote, problems). A part below MIN_COVERAGE is replaced by the last good one."""
    old = old or {}
    good = lambda p, least=MIN_COVERAGE: bool(p) and p.get("coverage", 0) >= least
    if not any(good(p) for p in new["regions"].values()):
        raise ValueError("no region reached 90% coverage")
    problems = list(new.get("errors", []))
    def pick(label, fresh, last, least=MIN_COVERAGE):
        if good(fresh, least): return fresh
        problems.append(f"{label}: {fresh.get('coverage', 0):.0%} coverage, "
                        + ("kept the last good data" if last else "nothing older to show"))
        return {**last, "kept": True} if last else None
    regions = {k: pick(k, p, (old.get("regions") or {}).get(k)) for k, p in new["regions"].items()}
    watch = pick("watchlist", new["watchlist"], old.get("watchlist"), MIN_WATCH)
    market = {k: {**v, "kept": True} for k, v in (old.get("market") or {}).items()}
    market.update(new["market"])
    return {**new, "regions": regions, "watchlist": watch, "market": market}, problems

def run_one(name, script, out, timeout, validate):
    """Run a fetcher in a scratch dir; promote its output only if it validates."""
    scratch = tempfile.mkdtemp(prefix=f"refresh-{name}-")
    scratch_data = os.path.join(scratch, "data")
    os.makedirs(scratch_data, exist_ok=True)
    # the trump fetcher reuses a cached PDF; link it so we don't redownload 8 MB
    cache_src = os.path.join(DATA, "cache")
    if os.path.isdir(cache_src):
        shutil.copytree(cache_src, os.path.join(scratch_data, "cache"))
    # the trump fetcher also reuses reports it has already read, from the previous file
    if name == "trump" and os.path.exists(os.path.join(DATA, out)):
        shutil.copyfile(os.path.join(DATA, out), os.path.join(scratch_data, out))
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script)],
                           capture_output=True, timeout=timeout,
                           env={**os.environ, "MARKET_DASH_ROOT": scratch})
        if r.returncode != 0:
            return False, f"exit {r.returncode}: {r.stderr.decode()[-160:].strip()}"
        path = os.path.join(scratch_data, out)
        d = json.load(open(path))
        if not validate(d):
            return False, "output failed validation (empty or incomplete)"
        problems = []
        if name == "weekly":
            try:
                old = json.load(open(os.path.join(DATA, out)))
            except Exception:
                old = None
            d, problems = merge_weekly(d, old)
            json.dump(d, open(path, "w"), indent=0, ensure_ascii=False)
        # promote atomically, and keep any refreshed cache
        tmp = os.path.join(DATA, out + ".new")
        shutil.copyfile(path, tmp)
        os.replace(tmp, os.path.join(DATA, out))
        # the register changes only now, after a promoted weekly file; a part that kept old data logs nothing
        if name == "weekly":
            try:
                register.update(os.path.join(DATA, "signals.json"), d)
            except Exception as e:
                problems.append(f"register not updated: {type(e).__name__}: {e}")
        sc = os.path.join(scratch_data, "cache")
        if os.path.isdir(sc):
            shutil.copytree(sc, cache_src, dirs_exist_ok=True)
        return (False, "; ".join(problems)) if problems else (True, "ok")
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

def main():
    started = datetime.datetime.now(TZ)
    os.makedirs(LOGS, exist_ok=True)
    results = {}
    for name, script, out, timeout, validate in SOURCES:
        ok, detail = run_one(name, script, out, timeout, validate)
        # how old is the data we will actually render?
        age_h = None
        try:
            d = json.load(open(os.path.join(DATA, out)))
            f = datetime.datetime.fromisoformat(d["fetched_at"])
            age_h = (datetime.datetime.now(datetime.timezone.utc) - f).total_seconds() / 3600
        except Exception:
            pass
        results[name] = {"ok": ok, "detail": detail, "age_hours": age_h,
                         "stale": (age_h is None or age_h > STALE_AFTER_H)}

    # --- which Pelosi disclosures are new since the previous run? -------------
    seen_path = os.path.join(DATA, "pelosi_seen.json")
    try:
        pel = json.load(open(os.path.join(DATA, "pelosi.json")))
        try:
            seen = set(json.load(open(seen_path)))
        except Exception:
            seen = set()          # first ever run: nothing is "new", avoid a false alarm
            seen = {r_key(r) for r in pel.get("rows", [])}
        pel["new_keys"] = [r_key(r) for r in pel.get("rows", []) if r_key(r) not in seen]
        json.dump(pel, open(os.path.join(DATA, "pelosi.json"), "w"), indent=1)
        new_seen = sorted(seen | {r_key(r) for r in pel.get("rows", [])})
    except Exception:
        new_seen = None

    # --- which Trump 278-T reports are new since the previous run? -------------
    tseen_path = os.path.join(DATA, "trump_seen.json")
    try:
        tr = json.load(open(os.path.join(DATA, "trump.json")))
        urls = [x["url"] for x in tr.get("transaction_reports", [])]
        try:
            tseen = set(json.load(open(tseen_path)))
        except Exception:
            tseen = set(urls)     # first run: seed, don't flag the whole history as new
        tr["new_reports"] = [u for u in urls if u not in tseen]
        json.dump(tr, open(os.path.join(DATA, "trump.json"), "w"), indent=1)
        new_tseen = sorted(tseen | set(urls))
    except Exception:
        new_tseen = None

    # build into a scratch file, replace the live page only on success
    build_ok, build_err = True, ""
    try:
        tmp_html = os.path.join(APP, "index.html.new")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build.py")],
                           capture_output=True, timeout=180,
                           env={**os.environ, "BUILD_OUT": tmp_html,
                                "RUN_STATUS": json.dumps(results)})
        if r.returncode != 0 or not os.path.exists(tmp_html) or os.path.getsize(tmp_html) < 4000:
            build_ok, build_err = False, r.stderr.decode()[-200:].strip() or "page too small"
        else:
            os.replace(tmp_html, os.path.join(APP, "index.html"))
    except Exception as e:
        build_ok, build_err = False, f"{type(e).__name__}: {e}"

    if build_ok and new_seen is not None:
        json.dump(new_seen, open(seen_path, "w"))
    if build_ok and new_tseen is not None:
        json.dump(new_tseen, open(tseen_path, "w"))

    status = {"run_at": started.isoformat(), "run_at_human": started.strftime("%Y-%m-%d %H:%M %Z"),
              "sources": results, "build_ok": build_ok, "build_error": build_err,
              "any_failure": (not build_ok) or any(not v["ok"] for v in results.values())}
    json.dump(status, open(os.path.join(DATA, "run_status.json"), "w"), indent=1)

    ok_names = [n for n, v in results.items() if v["ok"]]
    bad = [f"{n} ({v['detail']})" for n, v in results.items() if not v["ok"]]
    line = (f"{started.strftime('%Y-%m-%d %H:%M %Z')} — ok: {', '.join(ok_names) or 'none'}"
            f"{' | FAILED: ' + '; '.join(bad) if bad else ''}"
            f"{'' if build_ok else ' | BUILD FAILED: ' + build_err}")
    with open(os.path.join(LOGS, "runs.log"), "a") as f:
        f.write(line + "\n")
    print(line)
    print(json.dumps(status))

if __name__ == "__main__": main()
