"""Yahoo Finance connector (library yfinance): the real data provider.

Only this file knows Yahoo: its symbols (e.g. ENI.MI), its field names and its time
zones. Everything is translated into the common data model described in base.py,
so the rest of the platform never depends on Yahoo.
"""
import pandas as pd
import yfinance as yf

from src.providers.base import DataProvider, PRICE_COLUMNS, FUNDAMENTAL_FIELDS


class YahooProvider(DataProvider):
    name = "yahoo"                  # saved in the database as the source of the data
    capabilities = {"option_chain"}

    def get_prices(self, symbol, start=None, end=None):
        ticker = yf.Ticker(symbol)
        if start is None and end is None:
            data = ticker.history(period="5y")
        else:
            data = ticker.history(start=start, end=end)
        if data.empty:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        # remove time zone and time of day, so exchanges can be aligned by date
        data.index = data.index.tz_localize(None).normalize()
        data.index.name = "Date"
        return data[PRICE_COLUMNS]

    def get_prices_many(self, symbols, start=None, end=None):
        """Bulk download: many symbols in ONE call, downloaded in parallel by yfinance.

        Much faster than one get_prices per symbol (the time is in the number of
        requests, not in the amount of data). Same adjusted prices as get_prices.
        """
        symbols = list(symbols)
        if not symbols:
            return {}
        data = yf.download(symbols, start=start, end=end, group_by="ticker",
                           auto_adjust=True, threads=True, progress=False)
        result = {}
        for symbol in symbols:
            if isinstance(data.columns, pd.MultiIndex):     # one block of columns per symbol
                if symbol not in data.columns.get_level_values(0):
                    continue
                frame = data[symbol]
            else:
                frame = data
            frame = frame[PRICE_COLUMNS].dropna(how="all")
            if frame.empty:
                continue
            index = pd.DatetimeIndex(frame.index)
            if index.tz is not None:
                index = index.tz_localize(None)
            frame.index = index.normalize()
            frame.index.name = "Date"
            result[symbol] = frame
        return result

    def get_dividends(self, symbol):
        series = yf.Ticker(symbol).dividends
        if series.empty:
            return pd.DataFrame(columns=["Dividend"])
        series.index = series.index.tz_localize(None).normalize()
        series.index.name = "Date"
        return series.to_frame("Dividend")

    def get_fundamentals(self, symbol):
        try:
            info = yf.Ticker(symbol).info
        except Exception:
            info = {}
        # left: common model - right: Yahoo field
        mapping = {
            "name": info.get("longName") or info.get("shortName"),
            "currency": info.get("currency"),
            "market_cap": info.get("marketCap"),
            "pe": info.get("trailingPE"),
            "eps": info.get("trailingEps"),
            "pb": info.get("priceToBook"),
            "dividend_yield": info.get("dividendYield"),
        }
        return {field: mapping[field] for field in FUNDAMENTAL_FIELDS}

    def get_option_chain(self, symbol):
        ticker = yf.Ticker(symbol)
        expiries = ticker.options
        if not expiries:
            return {"expiry": None, "calls": pd.DataFrame(), "puts": pd.DataFrame()}
        chain = ticker.option_chain(expiries[0])
        return {"expiry": expiries[0], "calls": chain.calls, "puts": chain.puts}


Provider = YahooProvider    # the registry (providers/__init__.py) looks for this name