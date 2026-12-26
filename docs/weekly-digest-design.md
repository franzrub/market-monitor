# Weekly digest: design

Approved by Francesco on 2026-12-26 from the mock-up in `../market-monitor-mockup/`, with one addition: European companies.

## Why
The page showed daily moves of 19 names. He wants to understand the market once a week and find companies worth researching. Success: the week is clear in under a minute. It is a research shortlist, never buy or sell advice.

## What the page shows
1. Header: week dates and two or three factual sentences computed from the data.
2. Market: S&P 500, Nasdaq, STOXX Europe 600, FTSE MIB, VIX.
3. United States: 5 best and 5 worst of the S&P 500 by week %.
4. Europe: 3 best and 3 worst of the European list, same row format.
5. Watchlist: unusual names as rows, the rest folded.
6. Sectors: US sectors against the S&P 500.
7. Politicians: new disclosures only, one line each; a failed search is stated as failed.
8. Folded method note.

Each region has its own pattern line (3+ names of one industry among its 10 biggest rises or falls), its own "N of M moved in an unusual way", and "also unusual, smaller moves" (max 5 US, max 3 Europe).

## Rules
- Week: last close of the previous ISO week to last close of the latest completed one, per market. Split-adjusted.
- "Unusual": gap to benchmark at least 1.5x the standard deviation of its prior 52 weekly gaps (min 26 weeks), or average daily volume at least 2x the prior 20 weeks. It is a label, not a filter: rankings are plain week %.
- US benchmark: sector ETF. European benchmark: the matching STOXX Europe 600 sector ETF if Yahoo has reliable data for it, otherwise ^STOXX.
- European moves are in local currency; the page says so. London prices in pence do not affect percentages.
- One row per company (share classes and double listings removed).
- Moves above 25% are checked for a split or bad bar; an unexplained one is flagged on the page, not hidden.
- No automatic causes. Each shown stock has a "Recent news" link to its Yahoo Finance page. The mock-up's causes were hand-researched and are not carried over.

## European list
Static file `data/universe_europe.csv` (symbol, company, country, sector, industry), from the main national indices: FTSE 100, DAX, CAC 40, FTSE MIB, IBEX 35, AEX, SMI. Every symbol verified on Yahoo. Rebuilt by hand with a script, not weekly. The page states the list's date.

## Refresh
- Saturday 06:00 UTC, plus manual.
- A region is accepted if at least 90% of its names have a full week of data; otherwise the last good data stays and the page says so with its date.
- The page is still published when a source fails, then the job ends red so GitHub emails the owner.
- Free only: no API keys. Polite fetching with backoff; a block is reported, never worked around.

## Approaches considered
- Extend the current page: keeps the daily blocks that are the noise. Rejected.
- **Chosen:** new page builder and one new price fetcher; keep refresh.py's last-good logic, the Pelosi and Trump fetchers, and publishing.
- AI-written causes: useful, but needs a paid key. Deferred.

## Not included
Accounts, alerts, portfolio tracking, trade suggestions, daily data.
