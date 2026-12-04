"""Common interface of all the data providers (Yahoo, Bloomberg, mock...).

The rest of the application never talks to a provider directly: it uses the
DataService, which uses a provider through this interface. To add a new source
it is enough to write a new file in this folder with a class that extends
DataProvider (see yahoo.py and mock.py) and to set PROVIDER=<file name> in .env.
Step-by-step guide: docs/provider_guide.md.

Common data model (what every provider must return):
  prices        DataFrame, index = Date, columns = PRICE_COLUMNS
  dividends     DataFrame, index = Date, column  = Dividend
  fundamentals  dict with the keys of FUNDAMENTAL_FIELDS (None if not available)
"""

from abc import ABC, abstractmethod

PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
FUNDAMENTAL_FIELDS = ["name", "currency", "market_cap", "pe", "eps", "pb",
                      "dividend_yield"]


class NotSupported(Exception):
    """The provider does not offer this (optional) feature.

    The page can catch it and show "not available" instead of crashing.
    """


class DataProvider(ABC):
    name = "base"            # saved in the database as source of the data
    capabilities = set()     # optional features offered, e.g. {"option_chain"}

    def supports(self, feature):
        """True if the provider offers the optional feature."""
        return feature in self.capabilities

    # ---------- mandatory: every provider must implement these ----------
    @abstractmethod
    def get_prices(self, symbol, start=None, end=None):
        """Daily prices: DataFrame, index Date, columns PRICE_COLUMNS."""

    @abstractmethod
    def get_dividends(self, symbol):
        """Dividends: DataFrame, index Date, column Dividend (can be empty)."""

    @abstractmethod
    def get_fundamentals(self, symbol):
        """Dict with the keys of FUNDAMENTAL_FIELDS (None when not available)."""

    # ---------- optional: override only if the source has the data ----------
    def get_prices_many(self, symbols, start=None, end=None):
        """Prices of several symbols: {symbol: DataFrame like get_prices}.

        Default: one get_prices call per symbol. A provider with a faster bulk
        download (Yahoo) overrides it. A symbol that fails is simply missing.
        """
        result = {}
        for symbol in symbols:
            try:
                result[symbol] = self.get_prices(symbol, start, end)
            except Exception:  # noqa: BLE001  (one bad symbol must not stop the others)
                pass
        return result

    def get_universe(self, market_code):
        """List of (symbol, name) of the securities of a market (default: none)."""
        return []

    def get_option_chain(self, symbol):
        """Dict {"expiry": date, "calls": DataFrame, "puts": DataFrame}."""
        raise NotSupported(f"{self.name}: option chains not available")

    def get_futures_curve(self, symbol):
        """DataFrame: index = maturity, column Price (one row per maturity)."""
        raise NotSupported(f"{self.name}: futures curve not available")