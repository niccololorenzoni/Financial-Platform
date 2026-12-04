"""
Tests for src/analytics/performance.py, using the fake data of tests/fake_data.py.
Run it with F5 in Spyder.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.returns import simple_returns, annualized_return
from src.analytics.risk import (
    volatility, downside_deviation, beta, tracking_error, max_drawdown,
)
from src.analytics.performance import (
    sharpe_ratio, sortino_ratio, treynor_ratio, information_ratio,
    calmar_ratio, capm_regression,
)
from tests.fake_data import fake_prices, STOCKS

PRICES = fake_prices()
RETURNS = simple_returns(PRICES)
BENCH = RETURNS["BENCH"]
STOCK_RETURNS = RETURNS[list(STOCKS)]          # stocks only, without the benchmark


def test_sharpe_formula_and_rf():
    r = RETURNS["BBB"]
    assert np.isclose(sharpe_ratio(r), annualized_return(r) / volatility(r))
    assert sharpe_ratio(r, rf=0.03) < sharpe_ratio(r)        # higher rf -> lower Sharpe


def test_sortino_formula():
    r = RETURNS["CCC"]
    assert np.isclose(sortino_ratio(r), annualized_return(r) / downside_deviation(r))


def test_treynor_formula():
    r = RETURNS["AAA"]
    expected = (annualized_return(r) - 0.02) / beta(r, BENCH)
    assert np.isclose(treynor_ratio(r, BENCH, rf=0.02), expected)


def test_information_ratio_formula():
    r = RETURNS["BBB"]
    expected = (annualized_return(r) - annualized_return(BENCH)) / tracking_error(r, BENCH)
    assert np.isclose(information_ratio(r, BENCH), expected)


def test_calmar_formula():
    p = PRICES["BBB"]
    expected = annualized_return(simple_returns(p)) / abs(max_drawdown(p))
    assert np.isclose(calmar_ratio(p), expected)


def test_capm_beta_matches_risk_beta_and_truth():
    capm = capm_regression(STOCK_RETURNS, BENCH)
    assert np.allclose(capm["beta"], beta(STOCK_RETURNS, BENCH))   # same beta, two methods
    for ticker, params in STOCKS.items():
        assert abs(capm.loc[ticker, "beta"] - params["beta"]) < 0.1, ticker


def test_capm_alpha_not_significant():
    # the fake stocks were simulated with NO alpha: it should not look significant
    capm = capm_regression(STOCK_RETURNS, BENCH)
    assert (capm["alpha_pvalue"] > 0.05).all()


def test_capm_benchmark_vs_itself():
    capm = capm_regression(BENCH, BENCH)
    assert np.isclose(capm["beta"], 1.0) and np.isclose(capm["r_squared"], 1.0)



def test_rf_series_not_supported_yet():
    rf_series = pd.Series(0.03, index=RETURNS.index)
    try:
        sharpe_ratio(RETURNS["AAA"], rf=rf_series)
        raise AssertionError("a Series rf should raise TypeError (not supported yet)")
    except TypeError as error:
        assert "_check_rf" in str(error)          # the message says where to extend


if __name__ == "__main__":
    pd.set_option("display.width", 150)        # show all columns when printing
    pd.set_option("display.max_columns", None)
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.\n")

    summary = pd.DataFrame({
        "sharpe": sharpe_ratio(STOCK_RETURNS),
        "sortino": sortino_ratio(STOCK_RETURNS),
        "treynor": treynor_ratio(STOCK_RETURNS, BENCH),
        "info ratio": information_ratio(STOCK_RETURNS, BENCH),
        "calmar": calmar_ratio(PRICES[list(STOCKS)]),
    })
    print(summary.round(3))
    print("\nCAPM regression:")
    print(capm_regression(STOCK_RETURNS, BENCH).round(3))
