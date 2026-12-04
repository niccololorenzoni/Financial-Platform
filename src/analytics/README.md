# analytics/

Financial calculations of the platform: periods, returns, risk, risk-adjusted performance,
statistics, dividends, comparisons, market overviews, yields and seasonality. Used by the web dashboard, the desktop app and the CSV export.

## Rules (read before using or adding functions)

1. **Pure functions**: they receive pandas data and return results. They never download data,
   never read the database, never draw charts, never print.
   The pages get data from `data/service.py` and pass it to these functions.
2. **Decimals everywhere**: `0.05` means 5%. Converting to % is a job of the interface:
   `pct(x)` in `ui/components.py` for text, `tickformat=".1%"` on Plotly axes,
   `* 100` in `export.py` for the CSV columns ending in `_pct`.
3. **One security or many**: functions accept a `Series` (one security, index = dates)
   or a `DataFrame` (one column per security) and return one result per security.
   Exceptions are stated in the docstring (e.g. `summary_stats` takes one Series).
4. **Benchmark** = always a `Series` (e.g. the market index).
5. **Returns** = simple returns, as produced by `simple_returns()`, unless stated otherwise.
6. **Prices ≤ 0 or missing** are treated as missing: no errors, no infinite values.
7. **Frequency codes** (`freq`): `"D"`, `"W"`, `"M"`, `"Q"`, `"Y"` (see `PERIODS_PER_YEAR`;
   the trading days per year come from `config.TRADING_DAYS`).
8. **Risk-free rate** (`rf`): an annual rate as a number, e.g. `config.RISK_FREE`.
9. **Periods are measured up to the last date in the data, not today.**

## Files

| File | Question it answers |
|---|---|
| `periods.py` | Which dates? (period buttons, date ranges, horizons, slicing) |
| `returns.py` | How much did it return? |
| `risk.py` | How much risk is there? |
| `performance.py` | How much return per unit of risk? |
| `stats.py` | Key numbers of a security / a market, and correlations |
| `dividends.py` | How much and how often does it pay dividends? |
| `compare.py` | How does a security compare with others? (base 100, beta, correlation) |
| `overview.py` | Key numbers of every security of a market, and market vs market |
| `rates.py` | How did a yield move? (changes in basis points, yield curve) |
| `seasonality.py` | Does a price tend to move in some months of the year? |
| `_helpers.py` | Internal tools shared by the files above (not for the pages) |

Planned: `futures.py` (term structure, contango / backwardation, roll yield; the data are
already in the `term_structure` table of the database), `portfolio.py`.

Dependencies between the files go one way: `periods` ← `returns` ← `risk` ← `performance` / `stats`.
All of them may read `src/config.py`; none of them imports from `ui`, `modules` or `data`.

---

## periods.py

| Name | What it is |
|---|---|
| `PRESETS` | labels of the period buttons: `config.PERIODS` + `"YTD"` |
| `HORIZONS`, `PERFORMANCE_HORIZONS` | horizons of the performance table: 1 day, 1 week, 1 month, 3 months, the presets of `config.PERIODS`, YTD |
| `clamp_range(start, end, first, last)` | makes a date range chosen by the user valid (missing dates, swapped dates, dates outside the data) |
| `period_bounds(preset, last_date, first_date)` | `(start, end)` of a preset button |
| `horizon_start(last_date, horizon)` | date where a horizon starts |
| `slice_dates(prices, start, end)` | prices of a period, starting from the **base price** (last date on or before `start`) |
| `slice_period(prices, horizon)` | last part of a series for a horizon |
| `has_full_history(prices, horizon)` | `True` if the series covers the whole horizon |

Why the base price: YTD starts on 1 January (a holiday), so its base is the close of
31 December, as in every market report. The selected period, the performance table
and the statistics all use this same rule.

## returns.py

| Function | Input | Output |
|---|---|---|
| `pick_price(data)` | daily table (open/high/low/close/adj_close/volume) | price series: `adj_close` if it has values, else `close` |
| `prefer_adjusted(adj_close, close)` | two wide tables (date × symbol) | for every symbol `adj_close` if available, else `close` |
| `simple_returns(prices)` | prices | `P_t / P_(t-1) - 1` (first date dropped) |
| `log_returns(prices)` | prices | `ln(P_t / P_(t-1))` (first date dropped) |
| `total_return(prices)` | prices | last valid / first valid price − 1 |
| `absolute_change(prices)` | prices / rates | last − first value (for interest rates: × 100 = basis points) |
| `rebased_return(prices)` | prices | `P_t / P_0 - 1` at every date, starts at 0 (cumulative-return charts) |
| `cumulative_returns(returns)` | returns | same idea, starting from returns |
| `annualized_return(returns, freq="D")` | returns | average yearly **compounded** return |
| `mean_return(returns, freq="D", annualize=False)` | returns | **arithmetic** average return |
| `median_return(returns)` | returns | median return |
| `annual_to_period_rate(annual_rate, freq="D")` | annual rate | equivalent rate per period |
| `resample_prices(prices, freq)` | daily prices | last price of each week/month/... |
| `resample_ohlcv(data, freq)` | daily bars | weekly/monthly bars (open first, high max, low min, close last, volume sum) |
| `period_performance(prices, horizons=PERFORMANCE_HORIZONS)` | prices | return for every horizon (NaN if history too short) |

Weekly / monthly returns = combine two functions: `simple_returns(resample_prices(prices, "M"))`.

## risk.py

| Function | Input | Output |
|---|---|---|
| `volatility(returns, freq="D")` | returns | annualized volatility |
| `rolling_volatility(returns, window=21, freq="D")` | returns | annualized volatility on a moving window (21 ≈ 1M, 63 ≈ 3M, 252 ≈ 1Y) |
| `downside_deviation(returns, mar=0.0, freq="D")` | returns | annualized volatility of returns below `mar` |
| `drawdown(prices)` | **prices** | loss from the previous peak at each date |
| `max_drawdown(prices)` | **prices** | worst drawdown (negative number) |
| `value_at_risk(returns, confidence=0.95, method="historical")` | returns | VaR over one period, as a **positive** loss |
| `expected_shortfall(returns, confidence=0.95, method="historical")` | returns | average loss beyond the VaR |
| `beta(returns, benchmark)` | returns, benchmark | beta |
| `tracking_error(returns, benchmark, freq="D")` | returns, benchmark | annualized volatility of the difference vs the benchmark |

VaR / ES `method`: `"historical"`, `"normal"`, `"t"` (Student's t, fatter tails).

## performance.py

| Function | Formula |
|---|---|
| `sharpe_ratio(returns, rf=0.0, freq="D")` | (annualized return − rf) / volatility |
| `sortino_ratio(returns, rf=0.0, freq="D")` | (annualized return − rf) / downside deviation |
| `treynor_ratio(returns, benchmark, rf=0.0, freq="D")` | (annualized return − rf) / beta |
| `information_ratio(returns, benchmark, freq="D")` | (annualized return − benchmark annualized return) / tracking error |
| `calmar_ratio(prices, freq="D")` | annualized return / \|max drawdown\| — takes **prices** |
| `capm_regression(returns, benchmark, rf=0.0, freq="D")` | `alpha` (annualized), `beta`, `alpha_tstat`, `alpha_pvalue`, `beta_tstat`, `r_squared`, `observations` |

`rf` must be a number today. To accept a time series of rates (e.g. from the DB),
extend `_check_rf()` in `performance.py`: the ratios need no change.

## stats.py

| Function | Input | Output |
|---|---|---|
| `summary_stats(prices)` | **one** price Series | dict: first, last, total_return, volatility, high/low with dates, observations |
| `market_stats(prices)` | wide table of a market | `(table, summary)`: one row per security + mean/median/std of returns, best, worst, share of positive returns, mean volatility |
| `distribution_summary(values)` | any values | percentiles 5/25/50/75/95 (the histogram itself is drawn by Plotly) |
| `correlation(returns, benchmark)` | returns, second series | correlation |
| `rolling_correlation(returns, benchmark, window=63)` | returns, second series | correlation on a moving window |
| `correlation_matrix(returns)` | returns (DataFrame) | correlations between all securities |

Different frequencies (e.g. daily prices vs monthly inflation): bring both to the same
frequency with `resample_prices()` first.

## dividends.py

Input: a Series of amounts per share (the `amount` column of `service.get_dividends`).
`as_of`: pass the **last date of the prices** in the database.

| Function | Output |
|---|---|
| `trailing_dividends(dividends, as_of)` | dividends of the last 12 months |
| `payment_frequency(dividends, as_of)` | `(payments in 12 months, "quarterly"/...)` |
| `trailing_yield(dividends, price, as_of)` | trailing dividends / price |
| `annual_dividends(dividends)` | total per calendar year (the current year is usually incomplete) |
| `dividend_growth(dividends)` | growth of the yearly total |
| `dividend_summary(dividends, price, as_of)` | dict with all the numbers above, used by the Equity page |

---

## Example: how a page uses analytics

```python
from src.analytics import periods, returns, risk, performance
from src.config import RISK_FREE
from src.ui.components import pct, fmt

prices = returns.pick_price(service.get_prices("ENI.MI", "BIT"))   # from data/service.py
window = periods.slice_period(prices, "1 year")                     # period chosen by the user
daily = returns.simple_returns(window)

kpis = {
    "Return": pct(returns.total_return(window)),
    "Volatility": pct(risk.volatility(daily)),
    "Sharpe": fmt(performance.sharpe_ratio(daily, RISK_FREE)),
    "Max drawdown": pct(risk.max_drawdown(window)),
}
table = returns.period_performance(prices)        # 1 day ... 5 years, YTD
```

## Tests

One test file per module in `tests/` (`test_periods.py`, `test_returns.py`, `test_risks.py`,
`test_performance.py`, `test_stats.py`, `test_dividends.py`, `test_export.py`).
Many use simulated data from `tests/fake_data.py`, generated with **known** parameters
(volatility, beta), so the tests check that the functions find the true values.

- One file: open it in Spyder and press **F5**.
- Everything: `py -m pytest` from the project folder.

**Run the tests before every commit that touches analytics.**

## Adding a new function

1. Put it in the file that matches the question it answers (table "Files" above).
2. Keep it pure, return decimals, and make it work with a Series and a DataFrame
   (`_helpers.by_column` / `_helpers.per_security` help).
3. Reuse existing functions instead of rewriting a calculation.
4. Write a docstring (what it does, input, output) and at least one test.
5. Add it to this README.
