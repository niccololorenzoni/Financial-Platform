"""
Fake (simulated) market data to develop and test the analytics functions.

Prices are simulated with a one-factor model: every stock moves partly with
the market (beta) and partly on its own (idiosyncratic noise).
Because WE choose the parameters, we know the "true" values (volatility, beta)
and can check that the analytics functions compute them correctly.
"""

import numpy as np
import pandas as pd

TRADING_DAYS = 252  # trading days in one year

# Market (benchmark) parameters: annual expected return and annual volatility
MARKET_RETURN = 0.07
MARKET_VOL = 0.15

# Stock parameters: beta vs the market and annual idiosyncratic volatility
STOCKS = {
    "AAA": {"beta": 0.6, "idio_vol": 0.10},   # defensive stock
    "BBB": {"beta": 1.0, "idio_vol": 0.15},   # moves like the market
    "CCC": {"beta": 1.4, "idio_vol": 0.20},   # aggressive stock
}


def fake_prices(years=5, start="2021-01-04", seed=42):
    """
    Simulate daily prices for the benchmark and the stocks in STOCKS.

    Returns a DataFrame: index = business days (no timezone),
    one column per security ("BENCH", "AAA", ...), starting from a base of 100.
    """
    rng = np.random.default_rng(seed)        # random generator with fixed seed
    n_days = years * TRADING_DAYS
    dates = pd.bdate_range(start=start, periods=n_days)   # business days only

    # 1. Market daily returns: normal with the right daily mean and volatility
    market = rng.normal(
        loc=MARKET_RETURN / TRADING_DAYS,
        scale=MARKET_VOL / np.sqrt(TRADING_DAYS),
        size=n_days,
    )
    returns = {"BENCH": market}

    # 2. Stock daily returns = beta * market + own noise
    for ticker, p in STOCKS.items():
        noise = rng.normal(0, p["idio_vol"] / np.sqrt(TRADING_DAYS), size=n_days)
        returns[ticker] = p["beta"] * market + noise

    # 3. From returns to prices: start at 100 and compound
    returns = pd.DataFrame(returns, index=dates)
    prices = 100 * (1 + returns).cumprod()
    prices.index.name = "date"
    return prices


def true_volatility(ticker):
    """Theoretical annual volatility of a security (to check the analytics)."""
    if ticker == "BENCH":
        return MARKET_VOL
    p = STOCKS[ticker]
    return np.sqrt((p["beta"] * MARKET_VOL) ** 2 + p["idio_vol"] ** 2)


# Quick look when the file is run directly
if __name__ == "__main__":
    prices = fake_prices()
    print(prices.head())
    print(prices.tail())

    daily = prices.pct_change().dropna()
    print("\nVolatility: simulated vs true")
    for t in prices.columns:
        est = daily[t].std() * np.sqrt(TRADING_DAYS)
        print(f"{t}: {est:.1%}  (true {true_volatility(t):.1%})")
