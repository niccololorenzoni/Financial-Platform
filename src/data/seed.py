"""Populate exchanges and instruments (built-in defaults + optional CSV files)."""
from __future__ import annotations

import csv
import io
import logging
import sys
from pathlib import Path
from typing import Optional

from .repository import Repository

log = logging.getLogger(__name__)

# (code, name, asset_class, region, country, currency)
DEFAULT_EXCHANGES = [
    ("NYSE", "New York Stock Exchange", "equity", "USA", "US", "USD"),
    ("NYSEAM", "NYSE American", "equity", "USA", "US", "USD"),
    ("ARCA", "NYSE Arca", "equity", "USA", "US", "USD"),
    ("NASDAQ", "NASDAQ", "equity", "USA", "US", "USD"),
    ("CBOEBZX", "Cboe BZX", "equity", "USA", "US", "USD"),
    ("EURONEXT", "Euronext", "equity", "Europe", "FR", "EUR"),
    ("LSE", "London Stock Exchange", "equity", "Europe", "GB", "GBP"),
    ("XETRA", "Deutsche Boerse (Xetra)", "equity", "Europe", "DE", "EUR"),
    ("BIT", "Borsa Italiana", "equity", "Europe", "IT", "EUR"),
    ("TSE", "Tokyo Stock Exchange", "equity", "Asia", "JP", "JPY"),
    ("HKEX", "Hong Kong Exchange", "equity", "Asia", "HK", "HKD"),
    ("SSE", "Shanghai Stock Exchange", "equity", "Asia", "CN", "CNY"),
    ("EQ_OTHER", "Other equity markets", "equity", "Other", None, None),
    ("UST", "US Treasury", "fixed_income", "USA", "US", "USD"),
    ("EUGOV", "European Government Bonds", "fixed_income", "Europe", None, "EUR"),
    ("CORP", "Corporate Bonds", "fixed_income", "Global", None, None),
    ("CME", "CME Group", "derivatives", "USA", "US", "USD"),
    ("CBOT", "Chicago Board of Trade", "derivatives", "USA", "US", "USD"),
    ("EUREX", "Eurex", "derivatives", "Europe", "DE", "EUR"),
    ("CBOE_OPT", "Cboe Options", "derivatives", "USA", "US", "USD"),
    ("NYMEX", "NYMEX", "commodities", "USA", "US", "USD"),
    ("COMEX", "COMEX", "commodities", "USA", "US", "USD"),
    ("LME", "London Metal Exchange", "commodities", "Europe", "GB", "USD"),
    ("ICE_FUT", "ICE Futures", "commodities", "Global", None, "USD"),
    ("AGRI", "Agricultural commodities", "commodities", "USA", "US", "USD"),
    ("FX_MAJOR", "FX Major pairs", "fx", "Global", None, None),
    ("FX_MINOR", "FX Minor pairs", "fx", "Global", None, None),
    ("FX_EM", "FX Emerging markets", "fx", "Global", None, None),
]

# (symbol, exchange_code, name, currency)  -> provider symbol = Yahoo symbol
# currency as quoted by the source: USX = US cents (per pound / bushel), like GBp = pence
DEFAULT_INSTRUMENTS = [
    ("AAPL", "NASDAQ", "Apple Inc.", "USD"), ("MSFT", "NASDAQ", "Microsoft Corp.", "USD"),
    ("JPM", "NYSE", "JPMorgan Chase", "USD"), ("KO", "NYSE", "Coca-Cola", "USD"),
    ("SPY", "ARCA", "SPDR S&P 500 ETF", "USD"),
    ("ENI.MI", "BIT", "Eni", "EUR"), ("ISP.MI", "BIT", "Intesa Sanpaolo", "EUR"),
    ("ENEL.MI", "BIT", "Enel", "EUR"), ("MC.PA", "EURONEXT", "LVMH", "EUR"),
    ("SHEL.L", "LSE", "Shell", "GBp"), ("SAP.DE", "XETRA", "SAP", "EUR"),
    ("7203.T", "TSE", "Toyota Motor", "JPY"), ("0700.HK", "HKEX", "Tencent", "HKD"),
    ("600519.SS", "SSE", "Kweichow Moutai", "CNY"),
    ("^IRX", "UST", "US Treasury 13-week yield", "USD"),
    ("^FVX", "UST", "US Treasury 5-year yield", "USD"),
    ("^TNX", "UST", "US Treasury 10-year yield", "USD"),
    ("^TYX", "UST", "US Treasury 30-year yield", "USD"),
    ("ES=F", "CME", "E-mini S&P 500 future", "USD"), ("ZC=F", "CBOT", "Corn future", "USX"),
    ("^VIX", "CBOE_OPT", "CBOE Volatility Index", "USD"),
    ("^VIX9D", "CBOE_OPT", "CBOE S&P 500 9-Day Volatility Index", "USD"),
    ("^VIX3M", "CBOE_OPT", "CBOE S&P 500 3-Month Volatility Index", "USD"),
    ("^VVIX", "CBOE_OPT", "CBOE VIX of VIX Index", "USD"),
    ("^SKEW", "CBOE_OPT", "CBOE SKEW Index", "USD"),
    ("CL=F", "NYMEX", "Crude Oil WTI", "USD"), ("NG=F", "NYMEX", "Natural Gas", "USD"),
    ("GC=F", "COMEX", "Gold", "USD"), ("SI=F", "COMEX", "Silver", "USD"),
    ("HG=F", "COMEX", "Copper", "USD"), ("BZ=F", "ICE_FUT", "Brent Crude", "USD"),
    ("ZW=F", "AGRI", "Wheat", "USX"), ("ZS=F", "AGRI", "Soybeans", "USX"),
    ("EURUSD=X", "FX_MAJOR", "EUR/USD", None), ("GBPUSD=X", "FX_MAJOR", "GBP/USD", None),
    ("USDJPY=X", "FX_MAJOR", "USD/JPY", None), ("USDCHF=X", "FX_MAJOR", "USD/CHF", None),
    ("AUDUSD=X", "FX_MAJOR", "AUD/USD", None), ("USDCAD=X", "FX_MAJOR", "USD/CAD", None),
    ("EURGBP=X", "FX_MINOR", "EUR/GBP", None), ("EURJPY=X", "FX_MINOR", "EUR/JPY", None),
    ("EURCHF=X", "FX_MINOR", "EUR/CHF", None),
    ("USDTRY=X", "FX_EM", "USD/TRY", None), ("USDBRL=X", "FX_EM", "USD/BRL", None),
    ("USDMXN=X", "FX_EM", "USD/MXN", None), ("USDZAR=X", "FX_EM", "USD/ZAR", None),
    ("USDINR=X", "FX_EM", "USD/INR", None),
]

# Market indices used as benchmarks: (symbol, exchange_code, name, currency)
DEFAULT_INDICES = [
    ("^GSPC", "NYSE", "S&P 500", "USD"), ("^IXIC", "NASDAQ", "NASDAQ Composite", "USD"),
    ("FTSEMIB.MI", "BIT", "FTSE MIB", "EUR"), ("^FCHI", "EURONEXT", "CAC 40", "EUR"),
    ("^FTSE", "LSE", "FTSE 100", "GBP"), ("^GDAXI", "XETRA", "DAX", "EUR"),
    ("^N225", "TSE", "Nikkei 225", "JPY"), ("^HSI", "HKEX", "Hang Seng", "HKD"),
    ("000001.SS", "SSE", "SSE Composite", "CNY"),
]

# exchange_code -> benchmark index symbol (US-listed ETFs and other markets use the S&P 500)
DEFAULT_BENCHMARKS = {
    "NYSE": "^GSPC", "NASDAQ": "^IXIC", "BIT": "FTSEMIB.MI", "EURONEXT": "^FCHI",
    "LSE": "^FTSE", "XETRA": "^GDAXI", "TSE": "^N225", "HKEX": "^HSI", "SSE": "000001.SS",
    "NYSEAM": "^GSPC", "ARCA": "^GSPC", "CBOEBZX": "^GSPC", "EQ_OTHER": "^GSPC",
}

INSTRUMENT_TYPES = ("stock", "etf", "index", "future", "fx", "rate")

_ASSET_ALIASES = {
    "equities": "equity", "stock": "equity", "stocks": "equity", "shares": "equity",
    "etf": "equity", "future": "derivatives", "option": "derivatives",
    "fixed income": "fixed_income", "fixedincome": "fixed_income", "bond": "fixed_income",
    "bonds": "fixed_income", "rates": "fixed_income",
    "derivative": "derivatives", "futures": "derivatives", "options": "derivatives",
    "commodity": "commodities", "forex": "fx", "currency": "fx", "currencies": "fx",
}


def _seed_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "seed"  # bundled by PyInstaller (see app.spec datas)
    return Path(__file__).resolve().parents[2] / "seed"


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = path.read_text(encoding="latin-1")
        first = text.splitlines()[0] if text.strip() else ""
        delimiter = ";" if first.count(";") > first.count(",") else ","
        return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    except Exception as exc:  # noqa: BLE001
        log.warning("Cannot read %s: %s", path, exc)
        return []


def _pick(row: dict, *keys: str) -> Optional[str]:
    """First non-empty value among possible column names (case-insensitive)."""
    lowered = {str(k).strip().lower(): v for k, v in row.items() if k}
    for key in keys:
        value = lowered.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def _asset_class(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    v = value.strip().lower().replace("-", " ").replace("_", " ")
    v = _ASSET_ALIASES.get(v, v).replace(" ", "_")
    return v if v in ("equity", "fixed_income", "derivatives", "commodities", "fx") else None


def _default_type(symbol: str, exchange_code: str, asset_class: str) -> str:
    """Instrument type of a built-in default, deduced from its market and Yahoo symbol."""
    if exchange_code == "UST":
        return "rate"           # Treasury yields (^IRX, ^TNX...)
    if asset_class == "fx":
        return "fx"
    if symbol.endswith("=F"):
        return "future"
    if symbol.startswith("^"):
        return "index"          # e.g. ^VIX
    if symbol == "SPY":
        return "etf"
    return "stock"


def _instrument_type(value: Optional[str], symbol: str = "") -> Optional[str]:
    """Normalise a CSV security_type to an instrument_type (None if not recognised).

    "bond" is a bond ETF (a price), unless the symbol starts with "^": then it is a yield.
    """
    if not value:
        return None
    v = value.strip().lower()
    if v in ("bond", "bonds"):
        return "rate" if symbol.startswith("^") else "etf"
    v = {"equity": "stock", "share": "stock", "futures": "future", "commodity": "future",
         "indices": "index", "currency": "fx", "forex": "fx", "yield": "rate"}.get(v, v)
    return v if v in INSTRUMENT_TYPES else None


def _same(row: dict, wanted: dict) -> bool:
    """True if writing `wanted` would not change `row` (None = keep the current value)."""
    return all(value is None or row.get(column) == value for column, value in wanted.items())


def _seed_exchange(repo: Repository, code: str, name: str, asset_class: str,
                   region: Optional[str] = None, country: Optional[str] = None,
                   currency: Optional[str] = None, benchmark: Optional[str] = None) -> None:
    """Upsert a market, but write NOTHING if the row is already identical.

    main.py runs the seed at every start: an upsert of identical values would still change
    the database file (internal counters of SQLite) and git would show it as modified.
    """
    row = repo.get_exchange(code)
    if row and _same(row, {"code": code.strip().upper(), "name": name, "asset_class": asset_class,
                           "region": region, "country": country, "currency": currency,
                           "benchmark_symbol": benchmark}):
        return
    repo.upsert_exchange(code, name, asset_class, region, country, currency, benchmark)


def _seed_instrument(repo: Repository, symbol: str, exchange_code: str, name: Optional[str],
                     asset_class: Optional[str], currency: Optional[str],
                     sector: Optional[str] = None, isin: Optional[str] = None,
                     provider_symbol: Optional[str] = None,
                     instrument_type: Optional[str] = None) -> Optional[int]:
    """Upsert a security, but write NOTHING if the row is already identical (see above)."""
    exchange = repo.get_exchange(exchange_code)
    row = repo.get_instrument(symbol.strip(), exchange["code"]) if exchange else None
    if row and _same(row, {"symbol": symbol.strip(), "name": name,
                           "asset_class": asset_class or exchange["asset_class"],
                           "currency": currency, "sector": sector, "isin": isin,
                           "provider_symbol": provider_symbol,
                           "instrument_type": instrument_type, "is_active": 1}):
        return int(row["id"])
    return repo.upsert_instrument(symbol, exchange_code, name, asset_class, currency, sector,
                                  isin, provider_symbol, instrument_type)


def seed_defaults(repo: Repository) -> tuple[int, int]:
    n_ex = n_inst = 0
    asset_classes: dict[str, str] = {}
    for code, name, ac, region, country, cur in DEFAULT_EXCHANGES:
        _seed_exchange(repo, code, name, ac, region, country, cur, DEFAULT_BENCHMARKS.get(code))
        asset_classes[code] = ac
        n_ex += 1
    for symbol, ex_code, name, cur in DEFAULT_INSTRUMENTS:
        kind = _default_type(symbol, ex_code, asset_classes.get(ex_code, ""))
        if _seed_instrument(repo, symbol, ex_code, name, None, cur, provider_symbol=symbol,
                            instrument_type=kind):
            n_inst += 1
    for symbol, ex_code, name, cur in DEFAULT_INDICES:
        if _seed_instrument(repo, symbol, ex_code, name, None, cur, provider_symbol=symbol,
                            instrument_type="index"):
            n_inst += 1
    return n_ex, n_inst


def seed_from_csv(repo: Repository, seed_dir: Optional[Path] = None) -> tuple[int, int]:
    """Load seed/markets.csv and seed/securities.csv. Bad rows are skipped, never fatal."""
    folder = Path(seed_dir) if seed_dir else _seed_dir()
    n_ex = n_inst = 0

    for row in _read_csv(folder / "markets.csv"):
        try:
            name = _pick(row, "name", "market", "exchange_name", "market_name")
            code = _pick(row, "code", "market_id", "exchange_code", "mic", "market_code", "id",
                         "exchange") \
                or (name or "").upper().replace(" ", "_")
            if not code:
                continue
            _seed_exchange(
                repo, code, name or code,
                _asset_class(_pick(row, "asset_class", "assetclass", "class")) or "equity",
                _pick(row, "region"), _pick(row, "country"), _pick(row, "currency"),
                _pick(row, "benchmark", "benchmark_symbol"))
            n_ex += 1
        except Exception as exc:  # noqa: BLE001
            log.warning("Skipped market row %s: %s", row, exc)

    for row in _read_csv(folder / "securities.csv"):
        try:
            # team format: security_id, name, market_id, security_type, currency,
            # yahoo_symbol, mock_symbol (one <provider>_symbol column per provider)
            symbol = _pick(row, "symbol", "ticker", "security_id", "code", "yahoo_symbol")
            ex_value = _pick(row, "exchange_code", "market_id", "exchange", "market", "mic",
                             "market_code")
            if symbol and symbol.isdigit():  # numeric surrogate id: the ticker is more useful
                symbol = _pick(row, "yahoo_symbol", "provider_symbol") or symbol
            if not symbol:
                continue
            exchange = repo.get_exchange(ex_value) if ex_value else None
            asset_class = _asset_class(_pick(row, "asset_class", "assetclass", "class"))
            if asset_class is None and exchange is None:
                # known market: its asset class wins (an "etf" of LME is a commodity)
                asset_class = _asset_class(_pick(row, "security_type", "type"))
            if exchange is None:  # unknown market: create it instead of losing the security
                code = ex_value or "EQ_OTHER"
                repo.upsert_exchange(code, code, asset_class or "equity")
                ex_value = code
            if _seed_instrument(
                    repo, symbol, exchange["code"] if exchange else ex_value,
                    _pick(row, "name", "company", "description"), asset_class,
                    _pick(row, "currency"), _pick(row, "sector"), _pick(row, "isin"),
                    _pick(row, "provider_symbol", "yahoo_symbol", "yf_symbol", "yahoo") or symbol,
                    _instrument_type(_pick(row, "instrument_type", "security_type", "type"),
                                     symbol)):
                n_inst += 1
        except Exception as exc:  # noqa: BLE001
            log.warning("Skipped security row %s: %s", row, exc)
    return n_ex, n_inst


def seed_all(repo: Optional[Repository] = None, seed_dir: Optional[Path] = None) -> dict:
    repo = repo or Repository()
    d_ex, d_inst = seed_defaults(repo)
    c_ex, c_inst = seed_from_csv(repo, seed_dir)
    return {"exchanges": repo.count_rows("exchange"), "instruments": repo.count_rows("instrument"),
            "defaults": (d_ex, d_inst), "from_csv": (c_ex, c_inst)}