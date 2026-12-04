# Commodities and Fixed Income pages

This document explains how the **Commodities** and **Fixed Income** pages work, why they
are built this way, and how to run, test and extend them.

---

## 1. Overview

Both pages follow the same structure. Every number on the page follows the period
selected at the top.

```
Period row      presets 6 months / 1 year / 3 years / 5 years / YTD + custom dates
                + market CSV buttons (same selector and button as the equity page)
Market overview everything about the market, before any security is chosen
Market stats    section 2.4 of the brief (see below)
Detail view     one security chosen from a menu (+ CSV of that security)
```

### Commodities (`cm-` ids)

| Section | What it shows | Why |
|---|---|---|
| Market overview | Table of all the commodities: last price, 1M, YTD and period return, volatility, sorted best to worst. Base-100 chart of all of them and correlation heatmap of daily returns. | Lets you see the whole market at a glance and compare commodities with very different prices (base 100). |
| Market statistics | KPIs (mean and median return, standard deviation of returns, best, worst, mean volatility), a 1M/3M/6M/1Y performance table across the commodities, and a comparison with the other commodity markets. | Section 2.4 of the brief, the same statistics as the equity "Whole market" view. |
| Detail view | Key numbers, price chart with 20/50-day moving averages, risk (drawdown and rolling volatility), seasonality. | Analysis of one commodity future. |
| Comparison | "Security vs benchmark": both returns, excess return, correlation, beta, tracking error, base-100 chart. | Compare one commodity with another one or with an index. |

### Fixed Income (`fi-` ids)

A fixed income market contains two kinds of securities (see the design choices in section 3):

- **Yields** (`^IRX`, `^FVX`, `^TNX`, `^TYX`): interest rate levels in %.
- **Bond ETFs** (e.g. `TLT`, `LQD`): prices, analysed like any other price.

| Section | What it shows |
|---|---|
| Yield curve | The latest yield of each maturity, the 10Y - 3M spread and the curve shape (normal or inverted). Shown only with at least 3 maturities. |
| Yields table | Current level, the date of that level, and the change in **basis points** over 1 month and over the period. Sorted by maturity (3M, 5Y, 10Y, 30Y). |
| Bond ETF table | Last price, period return, volatility and dividend yield, sorted best to worst. |
| Market statistics | **Two separate groups**: yields (changes in bp) and bond ETFs (% returns). Each group has KPIs, a 1M-1Y table and a comparison with the other fixed income markets. |
| Detail view | For a yield: level, changes in bp, period low and high, and the level chart. For a bond ETF: the same price view as commodities, plus its income (dividend yield, last distribution, trailing 12-month yield). |

---

## 2. Files and how they connect

```
modules (UI: layout + callbacks)
   │  read data ONLY through the DataService (auto_update=False = database only)
   ▼
src/data/service.py  ──►  database
   │
   ▼  pandas Series / DataFrames
src/analytics/*  (pure functions: data in, numbers out, no Dash code)
   │
   ▼
src/export.py  (CSV tables built from the same numbers the page shows)
```

There are **no calculations in the UI**. The modules only read data, call analytics,
and format the results with `pct()`, `fmt()` and the bp formatter. The page and its CSV
always use the same function, so they show the same numbers.

### Modules (`src/modules/`)

The platform finds a page automatically when its file defines a `MODULE`
(`id = "commodities"` or `"fixed_income"`).

**`commodities.py`** (rewritten from a stub)
- `layout`: builds the page (period row, overview, statistics, detail view, comparison).
- `overview_numbers`: the overview table for the period, used by the page and the CSV.
- `overview_content`: the overview table, base-100 chart and correlation heatmap.
- `seasonality_content`: the average return of each calendar month, over the whole history.
- `register_callbacks`: registers the period, overview, price view, statistics, comparison and CSV callbacks.

**`fixed_income.py`** (rewritten from a stub)
- `yield_content`: key numbers and chart of a yield, with changes in bp.
- `income_content`: dividend yield and distributions of a bond ETF.
- `curve_content`: the yield curve, the 10Y-3M spread and the curve shape.
- `yield_numbers` / `etf_numbers`: the yields table and the bond ETF table (page and CSV).
- `yield_stats_content`: the yield statistics, all in bp.
- `bp`, `bp_size`, `level`, `maturity_years`: small formatting and sorting helpers.

**`_price_view.py`** (new, shared by both pages)
- `period_selector` / `register_period_callbacks`: the equity period row (buttons only set the dates of the picker).
- `split_controls`: the period row, plus the security bar with its CSV button.
- `read_prices` / `read_market_prices`: read from the database only.
- `price_kpis`, `price_chart`, `risk_chart`: key numbers, price with moving averages, drawdown and volatility.
- `detail_frame` / `register_detail_download`: the CSV of the selected security (bp for a yield, % for a price).
- `stats_blocks`, `price_stats_content`, `horizons_table`, `markets_table`, `distribution_chart`: the market statistics block.
- `best_first`, `between`, `download_button`: small helpers.

**`_compare.py`** (new, shared with equity)
- `compare_layout` / `register_compare_callbacks`: the comparison section. `benchmark_only=True` builds only "Security vs benchmark" (used by commodities); the default builds both parts (used by equity).
- `default_benchmark`: FTSE MIB for Borsa Italiana, otherwise the S&P 500, otherwise the first instrument.

**`equity.py`** (small additions only)
- Adds the comparison section (`compare_layout("eq", ...)`) at the end of the security details.
- In "Whole market" mode, shows the market's benchmark index (KPIs and price chart) above the market statistics.

### Analytics (`src/analytics/`, pure functions)

**`compare.py`** (new)
- `align_prices`: puts several series on the same dates.
- `rebase`: rebases prices to 100.
- `correlation`: correlation of daily returns.
- `beta`: beta of a security against a benchmark.
- `tracking_error`: annualised tracking error, in %.
- `summary_table`: return, volatility, max drawdown and Sharpe ratio for each security.

**`seasonality.py`** (new)
- `monthly_returns`: the return of each calendar month.
- `seasonality`: the average return of each month (Jan-Dec).
- `years_per_month`: how many years each average is based on.

**`rates.py`** (new, everything about yields)
- `is_yield`: the "^" rule.
- `yield_change_bp`: the change of a yield in bp, over the whole series or over the last N days.
- `curve_snapshot`: the latest point of each maturity, for the yield curve.
- `spread_bp`: the spread between two yields, in bp.
- `yield_table`: for each yield, its current level, its 1M/3M/6M/1Y and period changes in bp, and its volatility in bp.
- `yield_stats`: market statistics for the yields, in bp.
- `yield_markets_summary`: the bp statistics of each market, for the market comparison.
- `change_from_start_bp`, `daily_change_bp`: daily series used by the CSV.

**`overview.py`** (new)
- `market_overview`: for each security, its last price, 1M/3M/6M/1Y/YTD and period returns, and its volatility.
- `horizon_summary`: the mean, median, best and worst of each horizon across the securities.
- `markets_summary`: the `stats.market_stats` summary of each market, for the comparison table.

**`returns.py`** (changed)
- `moving_average`: added.

The existing `stats.market_stats` is reused for the statistics of commodities and bond ETFs.

### `src/export.py` (CSV)

The existing `security_frame` is reused for the CSV of a commodity or bond ETF. New functions:
- `overview_frame`: the overview table, with returns as `_pct` columns.
- `yields_frame`: the yields table, with changes as `_bp` columns.
- `yield_frame`: the daily data of one yield, as a level plus bp changes.

The CSV format is the same as equity's: `;` as separator, `,` as decimal mark, ready for
Excel with Italian settings.

### `seed/securities.csv`

Added rows:
- **Commodities**: platinum, palladium, heating oil and gasoline on NYMEX; coffee, sugar,
  cocoa and cotton on ICE (`security_type = commodity`).
- **Bond ETFs**: SHY, IEF and TLT on UST; LQD and HYG on CORP; EUNH.DE on EUGOV
  (`security_type = bond`).

The four Treasury yields are part of the built-in default list in `src/data/seed.py`.

---

## 3. Design choices

- **Yields in basis points, never percentage returns.** A yield is a *level*, not a
  price. Going from 4.00% to 4.50% is **+50 bp** (1 bp = 0.01 percentage point), not
  "+12.5%". Every yield number (KPIs, tables, statistics, CSV) is a level in % or a
  change in bp.
- **"^" symbols are yields, every other symbol is a bond ETF.** This one rule
  (`rates.is_yield`) needs no new database column, and it matches the Yahoo symbols.
- **A maturity table for the curve.** `YIELD_MATURITIES` in `fixed_income.py` maps each
  symbol to a label and a number of years (`^IRX` → 3M / 0.25, `^TNX` → 10Y / 10). The
  years place the points on the curve and sort the yields table.
- **Distribution chart only above 15 securities.** Commodity and fixed income markets have
  2-6 securities, too few for a meaningful histogram. The chart is hidden there; the KPIs
  and the sorted tables give the information. Above 15 securities a histogram is drawn,
  as on the equity page.
- **Seasonality only for commodities.** Natural gas, crops and heating oil have real
  seasonal patterns. Seasonality uses the whole history (more years make better
  averages) and needs at least 12 months of data.
- **Bond ETF dividends in the database.** `manage.py update --asset-class fixed_income`
  downloads dividends and fundamentals of the bond ETFs too (yields, "^" symbols,
  excluded). They are already in the shared database.
- **Comparison only where it adds something.** Commodities keep "Security vs
  benchmark"; the overview already compares all the commodities. Fixed Income has no
  comparison section, because yields are compared in the yield curve.

---

## 4. Known limits

- **Term structure not shown yet, no historical roll yield.** Yahoo Finance also gives the
  individual contract months (e.g. `CLF27.NYM`). The table `term_structure` holds 6
  contracts each for `CL=F`, `NG=F`, `GC=F` and `ZC=F`, but no page reads it yet. Only
  contracts alive on 2026-11-20 are stored, so the full curve is correct on that date
  only and the historical roll yield cannot be computed (see `data_limitations.md`).
- **LME is covered by proxies.** `COPA.L`, `NICK.L` and `ALUM.L` are ETCs listed in London
  that track Bloomberg futures indices: they are not LME prices.
- **Few securities per market.** Commodity and fixed income markets have 2-6 securities,
  so the statistics rest on few values. Only UST has yields, so the yield market
  comparison has one row.
- **Mock data gives meaningless yields.** The mock provider makes a random walk around
  100 for every symbol, so yields come out around 50-170% and bp changes in the thousands.
  The calculations and formatting are correct; use Yahoo data to present real numbers.
- **Dividend yield units** come from the provider: Yahoo gives % (e.g. 3.61).

---

## 5. How to run and test

```
py manage.py init-db                                      # create the tables
py manage.py seed                                         # load markets and securities
py manage.py update --asset-class commodities             # download prices (Yahoo)
py manage.py update --asset-class fixed_income
py manage.py status                                       # rows in each table
py main.py                                                # http://127.0.0.1:8050
```

To test offline with mock data, use a separate database so the real one is not touched:

```
DB_PATH=/tmp/test.db py manage.py seed
DB_PATH=/tmp/test.db py manage.py update --provider mock --asset-class commodities
DB_PATH=/tmp/test.db py manage.py update --provider mock --asset-class fixed_income
DB_PATH=/tmp/test.db PROVIDER=mock PORT=8077 py main.py   # PORT: avoid another running app
```

### Manual test checklist

1. **Period row (NYMEX):** click YTD, then 5 years, then choose custom dates. The
   overview, statistics and detail view all update. Reversed dates are swapped.
2. **Commodities overview:** the table is sorted best to worst, with gains in green and
   losses in red. The base-100 chart and the heatmap are shown; with fewer than 20
   common days a short message replaces them.
3. **Market statistics:** 7 KPIs, the 1M-1Y table, and the comparison table with the
   current market marked "this market". No histogram (fewer than 16 securities).
4. **Detail view:** pick a commodity. Check the KPIs, the moving averages, the risk
   charts, the seasonality bars and the benchmark comparison.
5. **UST:** the yield curve with the 10Y-3M spread, the yields table in maturity order,
   the bond ETF table, and two statistics groups (bp and %).
6. **A yield in the detail view (e.g. ^TNX):** the changes are in bp, and the risk and
   income sections are hidden.
7. **A bond ETF (e.g. TLT):** the price view plus the Income section.
8. **CSV:** "Download CSV" (commodities), "Yields CSV" and "Bond ETFs CSV" next to the
   dates, plus the security CSV next to the security menu. Open the files in Excel and
   compare a few numbers with the page.
9. **Missing data:** a market or security without prices shows a short message, never an
   error or an empty block.
10. **Equity is unchanged:** both comparison sections and the "Whole market" benchmark
    block still work.

---

## 6. How to extend

- **Add a commodity:** add one row to `seed/securities.csv` with
  `security_type = commodity`, an existing commodities `market_id` (NYMEX, COMEX,
  ICE_FUT, AGRI, LME) and the Yahoo symbol. Then run `manage.py seed` and
  `manage.py update --asset-class commodities`. No code changes are needed.
- **Add a yield maturity:** add the symbol, starting with "^", to the securities with
  `security_type = bond` on a fixed income market. Then add it to `YIELD_MATURITIES` in
  `fixed_income.py` with its label and years, e.g. `"^XYZ": ("2Y", 2)`, using the
  provider's real symbol. A yield missing from the table is still listed, but it is not
  placed on the curve and goes last in the yields table.
- **Add a page for a new asset class:** create `src/modules/<asset_class>.py` with
  `layout(exchange, service)`, `register_callbacks(app, service)` and
  `MODULE = Module(id="<asset_class>", ...)`. Use a unique id prefix, put the calculations
  in `src/analytics/`, and reuse `_price_view.py` (period row, price view, statistics,
  CSV) and `_compare.py` where they fit.
