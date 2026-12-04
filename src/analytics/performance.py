"""
Risk-adjusted performance: HOW MUCH return per unit of risk.

Each ratio combines a return measure (from returns.py) with a risk measure
(from risk.py): nothing is computed twice.
    - Sharpe       return over total risk (volatility)
    - Sortino      return over downside risk (downside deviation)
    - Treynor      return over systematic risk (beta)
    - Information  extra return vs benchmark over tracking error
    - Calmar       return over the worst loss (max drawdown)
    - CAPM regression: alpha, beta and their statistical significance

All functions are PURE and work with a Series (one security) or a DataFrame
(one column per security). The benchmark is always a Series.

Risk-free rate (rf): an ANNUAL rate as a number (e.g. 0.03 for 3%), default 0.
Where it comes from (typed by the user, or read from the DB by the service)
is decided by the caller, never here. Every function passes rf through
_check_rf(): that is the ONLY place to change to support new kinds of rf
(e.g. a time series of rates from the DB).
"""

from numbers import Real

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats    # named like this to avoid confusion with our stats.py

from src.analytics.returns import (
    PERIODS_PER_YEAR, annualized_return, simple_returns, annual_to_period_rate,
)
from src.analytics.risk import (
    volatility, downside_deviation, max_drawdown, beta, tracking_error,
)


def _check_rf(rf):
    """
    Single entry point for the risk-free rate. Today it accepts an annual rate
    as a number. To support a time series of rates in the future (e.g. T-bill
    yields from the DB), extend THIS function: the ratios below need no change.
    """
    if isinstance(rf, Real) and not isinstance(rf, bool):
        return float(rf)
    raise TypeError(
        "rf must be an annual rate as a number (e.g. 0.03). "
        "A time-varying rf (e.g. a Series from the DB) is not supported yet: "
        "extend _check_rf() in performance.py to add it."
    )


def sharpe_ratio(returns, rf=0.0, freq="D"):
    """Sharpe ratio:  (annualized return - rf) / annualized volatility"""
    rf = _check_rf(rf)
    return (annualized_return(returns, freq) - rf) / volatility(returns, freq)


def sortino_ratio(returns, rf=0.0, freq="D"):
    """Sortino ratio:  (annualized return - rf) / downside deviation below rf"""
    rf = _check_rf(rf)
    return (annualized_return(returns, freq) - rf) / downside_deviation(returns, rf, freq)


def treynor_ratio(returns, benchmark, rf=0.0, freq="D"):
    """Treynor ratio:  (annualized return - rf) / beta vs the benchmark"""
    rf = _check_rf(rf)
    return (annualized_return(returns, freq) - rf) / beta(returns, benchmark)


def information_ratio(returns, benchmark, freq="D"):
    """
    Information ratio:
        (annualized return - benchmark annualized return) / tracking error
    How much extra return vs the benchmark, per unit of deviation from it.
    """
    excess = annualized_return(returns, freq) - annualized_return(benchmark, freq)
    return excess / tracking_error(returns, benchmark, freq)


def calmar_ratio(prices, freq="D"):
    """
    Calmar ratio:  annualized return / |max drawdown|

    Takes PRICES (not returns), because the drawdown is measured on prices.
    """
    returns = simple_returns(prices)
    return annualized_return(returns, freq) / abs(max_drawdown(prices))


def capm_regression(returns, benchmark, rf=0.0, freq="D"):
    """
    CAPM regression of excess returns on the benchmark's excess returns:

        (r - rf) = alpha + beta * (r_benchmark - rf) + error

    Returns, for each security:
        alpha          annualized alpha (Jensen's alpha): return not explained by the market
        beta           sensitivity to the market
        alpha_tstat    t-statistic of alpha (|t| > 2 -> roughly significant at 5%)
        alpha_pvalue   p-value of alpha
        beta_tstat     t-statistic of beta
        r_squared      share of the security's risk explained by the market (0 to 1)
        observations   number of dates used
    """
    periods = PERIODS_PER_YEAR[freq]
    rf_per_period = annual_to_period_rate(_check_rf(rf), freq)

    def one_regression(r):
        both = pd.concat([r, benchmark], axis=1).dropna()    # dates where both exist
        y = both.iloc[:, 0] - rf_per_period                    # security excess return
        x = both.iloc[:, 1] - rf_per_period                    # market excess return
        fit = scipy_stats.linregress(x, y)                           # ordinary least squares

        n = len(both)
        with np.errstate(divide="ignore", invalid="ignore"):   # perfect fit -> stderr 0
            alpha_t = fit.intercept / fit.intercept_stderr
            beta_t = fit.slope / fit.stderr
        alpha_p = 2 * scipy_stats.t.sf(abs(alpha_t), df=n - 2)       # two-sided p-value
        return pd.Series({
            "alpha": fit.intercept * periods,
            "beta": fit.slope,
            "alpha_tstat": alpha_t,
            "alpha_pvalue": alpha_p,
            "beta_tstat": beta_t,
            "r_squared": fit.rvalue ** 2,
            "observations": n,
        })

    if isinstance(returns, pd.Series):
        return one_regression(returns)
    # one row per security
    return pd.DataFrame({col: one_regression(returns[col]) for col in returns.columns}).T
