"""Mock provider: simulated data, no internet needed.

Used for development, tests and demos, and to show that the platform works with
more than one data source (section 5 of the assignment). The data are random but
always the same for a symbol (the random generator is seeded with the symbol).
"""
import hashlib

import numpy as np
import pandas as pd

from src.providers.base import DataProvider


def _rng(symbol):
    """Random generator with a fixed seed for each symbol."""
    seed = int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed)


class MockProvider(DataProvider):
    name = "mock"
    capabilities = {"option_chain", "futures_curve"}

    def get_prices(self, symbol, start=None, end=None):
        rng = _rng(symbol)
        dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=1300)
        close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(dates))))
        data = pd.DataFrame({
            "Open": close * (1 + rng.normal(0, 0.002, len(dates))),
            "High": close * 1.01,
            "Low": close * 0.99,
            "Close": close,
            "Volume": rng.integers(500_000, 5_000_000, len(dates)).astype(float),
        }, index=dates)
        data.index.name = "Date"
        if start is not None:
            data = data[data.index >= pd.Timestamp(start)]
        if end is not None:
            data = data[data.index <= pd.Timestamp(end)]
        return data

    def get_dividends(self, symbol):
        prices = self.get_prices(symbol)
        quarterly = prices["Close"].iloc[::63]          # about every 3 months
        return pd.DataFrame({"Dividend": (quarterly * 0.005).round(3)})

    def get_fundamentals(self, symbol):
        rng = _rng(symbol)
        return {
            "name": f"Mock {symbol}", "currency": "USD",
            "market_cap": float(rng.integers(1, 500)) * 1e9,
            "pe": float(round(rng.uniform(8, 35), 1)),
            "eps": float(round(rng.uniform(1, 12), 2)),
            "pb": float(round(rng.uniform(0.8, 8), 2)),
            "dividend_yield": float(round(rng.uniform(0, 4), 2)),
        }

    def get_universe(self, market_code):
        return [(f"{market_code}-{i}", f"Mock Company {i}") for i in range(1, 6)]

    def get_option_chain(self, symbol):
        rng = _rng(symbol)
        strikes = np.arange(80, 121, 5)
        def side():
            return pd.DataFrame({
                "strike": strikes,
                "lastPrice": rng.uniform(0.5, 20, len(strikes)).round(2),
                "bid": rng.uniform(0.4, 19, len(strikes)).round(2),
                "ask": rng.uniform(0.6, 21, len(strikes)).round(2),
                "volume": rng.integers(0, 5000, len(strikes)),
                "openInterest": rng.integers(0, 20000, len(strikes)),
                "impliedVolatility": rng.uniform(0.15, 0.5, len(strikes)).round(3),
            })
        expiry = (pd.Timestamp.today() + pd.Timedelta(days=30)).date()
        return {"expiry": expiry, "calls": side(), "puts": side()}

    def get_futures_curve(self, symbol):
        maturities = pd.date_range(pd.Timestamp.today().normalize(), periods=6, freq="MS")
        price = 100 * (1 + 0.01 * np.arange(6))         # rising curve = contango
        return pd.DataFrame({"Price": price}, index=maturities)


Provider = MockProvider    # the registry (providers/__init__.py) looks for this name