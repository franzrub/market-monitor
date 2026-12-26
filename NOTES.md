# Market Monitor: build notes

A weekly page: what moved last week in the US and Europe, to pick companies worth researching.
Spec: `docs/weekly-digest-design.md`. Not advice.

## Layout
- `scripts/fetch_weekly.py` -> `data/weekly.json` (metrics only, no price history)
- `scripts/fetch_pelosi.py` -> `data/pelosi.json` (House PTR transactions)
- `scripts/fetch_trump.py`  -> `data/trump.json` (OGE 278e and 278-T)
- `scripts/build.py`        -> `app/index.html` (self-contained, no scripts)
- `scripts/refresh.py`      -> runs all of the above; the only entry point
- `scripts/make_universe_europe.py` -> `data/universe_europe.csv` and `data/universe_us.csv`.
  Run by hand when index members change; the page shows the list's date.
- `data/watchlist.csv`: the watchlist, in one place only (`oge_name` matches Trump filings)
- Tests: `python3 -m unittest discover -s tests` (no network)

## Weekly run
`.github/workflows/refresh.yml`: Saturdays 06:00 UTC and manual. Commits `data/*.json` to `main`,
publishes `index.html` to `gh-pages`, then fails the run if any source failed (GitHub emails the owner).
A manual run without publishing: Actions -> refresh -> Run workflow, untick "deploy".

- The week reported is the latest completed one: the current week counts only from Saturday (UTC).
- A region (US, Europe, watchlist) needs 90% of names with a full week, otherwise its last good data
  stays and the page says so. Sources older than 8 days are flagged.
- The GitHub cache of PDFs is dropped after 7 unused days, so do not rely on it: 278-T reports already
  read are reused from `data/trump.json`, and only new or badly read ones are downloaded and OCR'd.

## Source findings
- Yahoo chart API works without a key but fingerprints the client: Python `urllib` gets HTTP 429, so
  all Yahoo calls go through `curl -A "Mozilla/5.0"`, with a pause between symbols and backoff.
  Six blocked answers in a row stop the run; never work around a block.
- Yahoo's search API gives the sector and industry used for European companies.
- European sector benchmarks: the iShares STOXX Europe 600 sector funds (`EXV*.DE`, `EXH*.DE`,
  `EXI5.DE`), falling back to `^STOXX`. They are priced in euros.
- House Stock Watcher is offline (403); the fetcher uses the House Clerk's PTR index and PDFs. Every
  listed filing must yield at least one row, otherwise the source fails rather than saying "nothing new".
- OGE: the index API is read from OGE's own search page (it moved from v2 to v3). Some 278-Ts are
  image-only and need tesseract (installed in the Action).
- Local runs need `pypdf` (`requirements.txt`).
