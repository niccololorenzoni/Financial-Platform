"""
Tests for src/analytics/risk.py, using the fake data of tests/fake_data.py.

The fake data were simulated with KNOWN parameters (volatility, beta),
so we can check that the functions find values close to the true ones.
Run it with F5 in Spyder.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.returns import simple_returns
from src.analytics.risk import (
    volatility, rolling_volatility, downside_deviation, drawdown, max_drawdown,
    value_at_risk, expected_shortfall, METHODS,
    beta, tracking_error,
)
from tests.fake_data import fake_prices, true_volatility, STOCKS

PRICES = fake_prices()
RETURNS = simple_returns(PRICES)
BENCH = RETURNS["BENCH"]


def test_volatility_close_to_true():
    vol = volatility(RETURNS)
    for ticker in RETURNS.columns:
        assert abs(vol[ticker] - true_volatility(ticker)) < 0.02, ticker


def test_rolling_volatility_last_window():
    roll = rolling_volatility(RETURNS["AAA"], window=21)
    expected = RETURNS["AAA"].iloc[-21:].std() * np.sqrt(252)
    assert np.isclose(roll.iloc[-1], expected)
    assert len(roll) == len(RETURNS) - 20


def test_downside_deviation_manual():
    r = RETURNS["CCC"]
    expected = np.sqrt((r.clip(upper=0) ** 2).mean()) * np.sqrt(252)
    assert np.isclose(downside_deviation(r), expected)


def test_historical_var_is_the_quantile():
    var = value_at_risk(RETURNS, 0.95, "historical")
    assert np.allclose(var, -RETURNS.quantile(0.05))


def test_es_at_least_var_all_methods():
    for method in METHODS:
        var = value_at_risk(RETURNS, 0.95, method)
        es = expected_shortfall(RETURNS, 0.95, method)
        assert (es >= var).all(), method


def test_var_grows_with_confidence():
    assert (value_at_risk(RETURNS, 0.99) > value_at_risk(RETURNS, 0.95)).all()


def test_methods_agree_on_normal_data():
    # the fake data ARE normal, so the three methods must give similar VaRs
    hist = value_at_risk(RETURNS, 0.95, "historical")
    for method in ("normal", "t"):
        assert np.allclose(value_at_risk(RETURNS, 0.95, method), hist, rtol=0.15), method


def test_unknown_method_raises():
    try:
        value_at_risk(RETURNS["AAA"], 0.95, "magic")
        raise AssertionError("an unknown method should raise ValueError")
    except ValueError:
        pass


def test_max_drawdown_simple_case():
    prices = pd.Series([100, 120, 90, 130, 65])
    # worst loss: from the peak of 130 down to 65 -> -50%
    assert np.isclose(max_drawdown(prices), -0.5)
    assert (drawdown(prices) <= 0).all()


def test_beta_close_to_true():
    b = beta(RETURNS, BENCH)
    assert np.isclose(b["BENCH"], 1.0)                 # market vs itself
    for ticker, params in STOCKS.items():
        assert abs(b[ticker] - params["beta"]) < 0.1, ticker


def test_tracking_error():
    te = tracking_error(RETURNS, BENCH)
    assert np.isclose(te["BENCH"], 0.0)                # benchmark vs itself
    assert te["CCC"] > te["BBB"]                        # aggressive stock deviates more


if __name__ == "__main__":
    pd.set_option("display.width", 150)        # show all columns when printing
    pd.set_option("display.max_columns", None)
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.\n")

    summary = pd.DataFrame({
        "volatility": volatility(RETURNS),
        "true vol": [true_volatility(t) for t in RETURNS.columns],
        "beta": beta(RETURNS, BENCH),
        "true beta": [1.0] + [STOCKS[t]["beta"] for t in STOCKS],
        "VaR 95% (1d)": value_at_risk(RETURNS, 0.95),
        "ES 95% (1d)": expected_shortfall(RETURNS, 0.95),
        "max drawdown": max_drawdown(PRICES),
    })
    print(summary.round(3))
