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

# Addition: four signals and a register

Approved by Francesco on 2026-12-26. Same constraints: free, prices already downloaded, short page, research not advice.

1. **Signals that line up** (right after the market tiles). Names from both regions and the watchlist, deduplicated, that in the same week: rose, are "unusual", beat their benchmark, close above the 200-day average, and are within 5% of the 52-week high. Max 5, biggest gap in z first, one compact line each. Empty state: "No stock met all the conditions this week."
2. **Breadth**, one sentence in each region: share of companies that rose this week, and share above their 200-day average with the same figure 4 weeks earlier. Nothing more.
3. **Lasting strength**, a short list in each region (5 US, 3 Europe): highest return from 52 weeks ago to 4 weeks ago (the latest month is left out on purpose), only names still above their 200-day average with full history. Line: company, that return, this week's %.
4. **Sectors over time**: the weekly bars stay; add the gap to the S&P 500 over 4 and 13 weeks as two number columns.
5. **Register** (`data/signals.json`, near the end of the page).
   - Logged each week by type: lines up, best, worst, lasting strength. Fields: week, type, region, symbol, company.
   - The same symbol and type is not logged again within 4 weeks, so one stock cannot fill the table. Running the same week twice adds nothing. A region that did not update logs nothing.
   - Result: price change from the close of the signal week to the close 4, 13 and 26 weeks later, minus the region's index (S&P 500 or STOXX 600) over the same dates. Both ends come from the same fresh split-adjusted download, never from a stored old price. Once computed, a result is frozen.
   - Names that leave an index are still followed: the fetch includes every symbol with an open result. One with no price at the due date is kept and counted as "no price", never dropped silently.
   - Page: one row per type, with number logged and, per horizon, average gap and share that beat the index, only from 20 results up; below that "too early (n of 20)". State the date of the first possible result.
   - No back-filled history: today's index members were not all members then, so past results would look too good. The register starts with the week of 24 Dec 2026.
   - Text beside it: past results do not predict the next ones; dividends and trading costs are not included.

Correction, 2026-12-26: gaps to a sector count dividends on both sides (S&P 500 total return for the sector table), because all US sector funds pay on the same day each quarter and seemed to lag that week. Headline moves stay plain price.
