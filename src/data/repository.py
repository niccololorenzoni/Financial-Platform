"""Data access layer: the only module that runs SQL."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from .database import get_connection, init_db

log = logging.getLogger(__name__)

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close", "volume"]
_TABLES = {"exchange", "instrument", "price", "dividend", "fundamental",
           "term_structure", "update_log", "users"}

# Accepts both our names and the yfinance "info" names.
_FUNDAMENTAL_FIELDS = {
    "market_cap": ("market_cap", "marketCap"),
    "pe": ("pe", "pe_ratio", "trailingPE"),
    "eps": ("eps", "trailingEps"),
    "pb": ("pb", "priceToBook"),
    "dividend_yield": ("dividend_yield", "dividendYield"),
    "beta": ("beta",),
}

# SQL condition that leaves out the benchmark indices: instruments of type 'index' whose
# symbol is the benchmark_symbol of at least one market. Other indices (e.g. ^VIX) stay.
_NOT_BENCHMARK = (
    "NOT (COALESCE(i.instrument_type, 'stock') = 'index' AND UPPER(i.symbol) IN "
    "(SELECT UPPER(benchmark_symbol) FROM exchange WHERE benchmark_symbol IS NOT NULL))"
)

_INSTRUMENT_SELECT = (
    "SELECT i.*, e.code AS exchange_code, e.name AS exchange_name "
    "FROM instrument i JOIN exchange e ON e.id = i.exchange_id"
)


# ----------------------------------------------------------------- helpers
def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _to_float(value: Any) -> Optional[float]:
    """Convert to float; NaN/inf/garbage become None (NULL in the DB)."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _parse_dates(series: pd.Series) -> pd.Series:
    """Parse dates and drop the timezone (keeps the local calendar day)."""
    try:
        dates = pd.to_datetime(series, errors="coerce")
        tz = dates.dt.tz
    except (ValueError, TypeError, AttributeError):
        dates = pd.to_datetime(series, errors="coerce", utc=True)
        tz = dates.dt.tz
    if tz is not None:
        dates = dates.dt.tz_localize(None)
    return dates


def _prepare_frame(data: Any, columns: list[str],
                   aliases: Optional[dict[str, str]] = None) -> pd.DataFrame:
    """Normalise any provider DataFrame/Series to: 'date' (str) + columns."""
    empty = pd.DataFrame(columns=["date"] + columns)
    if data is None:
        return empty
    if isinstance(data, pd.Series):
        data = data.to_frame(name=str(data.name or columns[0]))
    if not isinstance(data, pd.DataFrame) or data.empty:
        return empty

    df = data.copy()
    index_name = str(df.index.name).lower() if df.index.name else ""
    if isinstance(df.index, pd.DatetimeIndex) or index_name in ("date", "datetime", "ex_date"):
        df = df.reset_index()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    renames = {"datetime": "date", "ex_date": "date", "timestamp": "date", "index": "date"}
    if aliases:
        renames.update(aliases)
    df = df.rename(columns={k: v for k, v in renames.items()
                            if k in df.columns and v not in df.columns})
    if "date" not in df.columns:
        return empty

    df["date"] = _parse_dates(df["date"]).dt.strftime("%Y-%m-%d")
    df = df.dropna(subset=["date"]).drop_duplicates(subset="date", keep="last")
    for col in columns:
        if col not in df.columns:
            df[col] = None
    return df[["date"] + columns]


# -------------------------------------------------------------- repository
class Repository:
    """All reads/writes of the platform database."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else None
        init_db(self.db_path)  # make sure tables exist: never crash on a fresh DB

    def _conn(self):
        return get_connection(self.db_path)

    # ---------------------------------------------------------- exchanges
    def upsert_exchange(self, code: str, name: str, asset_class: str,
                        region: Optional[str] = None, country: Optional[str] = None,
                        currency: Optional[str] = None,
                        benchmark_symbol: Optional[str] = None) -> int:
        code = code.strip().upper()
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO exchange
                       (code, name, asset_class, region, country, currency, benchmark_symbol)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(code) DO UPDATE SET
                       name = excluded.name,
                       asset_class = excluded.asset_class,
                       region = COALESCE(excluded.region, region),
                       country = COALESCE(excluded.country, country),
                       currency = COALESCE(excluded.currency, currency),
                       benchmark_symbol = COALESCE(excluded.benchmark_symbol, benchmark_symbol)""",
                (code, name, asset_class, region, country, currency, benchmark_symbol),
            )
            row = conn.execute("SELECT id FROM exchange WHERE code = ?", (code,)).fetchone()
        return int(row["id"])

    def get_exchange(self, code_or_name: str) -> Optional[dict]:
        key = (code_or_name or "").strip()
        if not key:
            return None
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM exchange WHERE UPPER(code) = UPPER(?) OR UPPER(name) = UPPER(?)",
                (key, key),
            ).fetchone()
        return dict(row) if row else None

    def get_exchanges(self, asset_class: Optional[str] = None) -> list[dict]:
        sql, params = "SELECT * FROM exchange", []
        if asset_class:
            sql += " WHERE asset_class = ?"
            params.append(asset_class)
        sql += " ORDER BY asset_class, region, name"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    # -------------------------------------------------------- instruments
    def upsert_instrument(self, symbol: str, exchange_code: str, name: Optional[str] = None,
                          asset_class: Optional[str] = None, currency: Optional[str] = None,
                          sector: Optional[str] = None, isin: Optional[str] = None,
                          provider_symbol: Optional[str] = None,
                          instrument_type: Optional[str] = None) -> Optional[int]:
        """Insert or update a security. instrument_type: stock | etf | index | future | fx | rate
        (None = keep the current value, 'stock' for a new row)."""
        exchange = self.get_exchange(exchange_code)
        if exchange is None:
            log.warning("Unknown exchange %r for symbol %r: skipped", exchange_code, symbol)
            return None
        symbol = symbol.strip()
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO instrument
                       (exchange_id, symbol, provider_symbol, isin, name, asset_class, currency,
                        sector, instrument_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, 'stock'))
                   ON CONFLICT(exchange_id, symbol) DO UPDATE SET
                       provider_symbol = COALESCE(excluded.provider_symbol, provider_symbol),
                       isin = COALESCE(excluded.isin, isin),
                       name = COALESCE(excluded.name, name),
                       asset_class = excluded.asset_class,
                       currency = COALESCE(excluded.currency, currency),
                       sector = COALESCE(excluded.sector, sector),
                       instrument_type = COALESCE(?, instrument_type),
                       is_active = 1""",
                (exchange["id"], symbol, provider_symbol, isin, name,
                 asset_class or exchange["asset_class"], currency, sector,
                 instrument_type, instrument_type),
            )
            row = conn.execute(
                "SELECT id FROM instrument WHERE exchange_id = ? AND symbol = ?",
                (exchange["id"], symbol),
            ).fetchone()
        return int(row["id"])

    def get_instrument(self, symbol: str, exchange_code: Optional[str] = None) -> Optional[dict]:
        sql, params = _INSTRUMENT_SELECT + " WHERE UPPER(i.symbol) = UPPER(?)", [symbol]
        if exchange_code:
            sql += " AND UPPER(e.code) = UPPER(?)"
            params.append(exchange_code)
        with self._conn() as conn:
            row = conn.execute(sql + " LIMIT 1", params).fetchone()
        return dict(row) if row else None

    def get_instrument_by_id(self, instrument_id: int) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute(_INSTRUMENT_SELECT + " WHERE i.id = ?", (instrument_id,)).fetchone()
        return dict(row) if row else None

    def get_instruments(self, exchange_code: Optional[str] = None,
                        asset_class: Optional[str] = None, active_only: bool = True,
                        include_indices: bool = False) -> list[dict]:
        """Securities of a market/asset class.

        Benchmark indices (type 'index' used as benchmark_symbol by at least one market) are
        excluded unless include_indices=True, so they never count as securities in market
        statistics. Other indices (e.g. ^VIX on CBOE_OPT) are always returned."""
        where, params = [], []
        if exchange_code:
            where.append("UPPER(e.code) = UPPER(?)")
            params.append(exchange_code)
        if asset_class:
            where.append("i.asset_class = ?")
            params.append(asset_class)
        if active_only:
            where.append("i.is_active = 1")
        if not include_indices:
            where.append(_NOT_BENCHMARK)
        sql = _INSTRUMENT_SELECT + (" WHERE " + " AND ".join(where) if where else "")
        sql += " ORDER BY e.code, i.symbol"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_benchmark(self, exchange_code: str) -> Optional[dict]:
        """The benchmark index of a market (instrument dict, like get_instrument), or None.

        The index can belong to another market (e.g. ARCA uses ^GSPC, stored under NYSE).
        """
        with self._conn() as conn:
            row = conn.execute(
                """SELECT i.*, e.code AS exchange_code, e.name AS exchange_name
                   FROM exchange x
                   JOIN instrument i ON UPPER(i.symbol) = UPPER(x.benchmark_symbol)
                   JOIN exchange e ON e.id = i.exchange_id
                   WHERE UPPER(x.code) = UPPER(?)
                   ORDER BY (i.instrument_type = 'index') DESC
                   LIMIT 1""", (exchange_code or "",)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------- prices
    def upsert_prices(self, instrument_id: int, data: Any, source: str = "") -> int:
        """Save OHLCV rows. Accepts yfinance-style DataFrames. Returns rows written."""
        df = _prepare_frame(data, PRICE_COLUMNS)
        if df.empty:
            return 0
        for col in PRICE_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["close"] = df["close"].fillna(df["adj_close"])
        df = df.dropna(subset=["close"])
        if df.empty:
            return 0
        now = _now()
        rows = [
            (instrument_id, r.date, *(_to_float(getattr(r, c)) for c in PRICE_COLUMNS), source, now)
            for r in df.itertuples(index=False)
        ]
        with self._conn() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO price
                   (instrument_id, date, open, high, low, close, adj_close, volume, source, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
        return len(rows)

    def get_prices(self, instrument_id: int, start: Any = None, end: Any = None) -> pd.DataFrame:
        """Return prices as DataFrame indexed by date (empty frame if no data)."""
        sql = "SELECT date, open, high, low, close, adj_close, volume FROM price WHERE instrument_id = ?"
        params: list = [instrument_id]
        if start:
            sql += " AND date >= ?"
            params.append(str(start)[:10])
        if end:
            sql += " AND date <= ?"
            params.append(str(end)[:10])
        sql += " ORDER BY date"
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        df = pd.DataFrame([tuple(r) for r in rows], columns=["date"] + PRICE_COLUMNS)
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date")

    def get_market_prices(self, exchange_code: str, start: Any = None, end: Any = None,
                          field: str = "close") -> pd.DataFrame:
        """Prices of all the securities of a market in ONE query (benchmark indices excluded).

        Returns a wide DataFrame: index = date (DatetimeIndex), one column per symbol,
        values = `field` (one of PRICE_COLUMNS). Missing values are NaN.
        Empty DataFrame if the market does not exist or has no data.
        """
        if field not in PRICE_COLUMNS:  # column names cannot be SQL parameters: whitelist
            raise ValueError(f"Unknown price field: {field!r} (use one of {PRICE_COLUMNS})")
        # Join order matters for speed: market -> its securities -> their prices.
        # CROSS JOIN tells SQLite to keep this order, so the prices are read through
        # the primary key (instrument_id, date) instead of scanning the whole table
        # (about 15x faster on the full database).
        sql = (f"SELECT p.date, i.symbol, p.{field} AS value "
               "FROM exchange e "
               "JOIN instrument i ON i.exchange_id = e.id "
               "CROSS JOIN price p ON p.instrument_id = i.id "
               f"WHERE UPPER(e.code) = UPPER(?) AND i.is_active = 1 AND {_NOT_BENCHMARK}")
        params: list = [exchange_code or ""]
        if start:
            sql += " AND p.date >= ?"
            params.append(str(start)[:10])
        if end:
            sql += " AND p.date <= ?"
            params.append(str(end)[:10])
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        if not rows:
            return pd.DataFrame()
        long = pd.DataFrame([tuple(r) for r in rows], columns=["date", "symbol", "value"])
        wide = long.pivot(index="date", columns="symbol", values="value")
        wide.index = pd.to_datetime(wide.index)
        wide.columns.name = None
        return wide.sort_index().astype(float)

    def first_price_date(self, instrument_id: int) -> Optional[str]:
        with self._conn() as conn:
            row = conn.execute("SELECT MIN(date) AS d FROM price WHERE instrument_id = ?",
                               (instrument_id,)).fetchone()
        return row["d"] if row and row["d"] else None

    def last_price_date(self, instrument_id: int) -> Optional[str]:
        with self._conn() as conn:
            row = conn.execute("SELECT MAX(date) AS d FROM price WHERE instrument_id = ?",
                               (instrument_id,)).fetchone()
        return row["d"] if row and row["d"] else None

    # ---------------------------------------------------------- dividends
    def upsert_dividends(self, instrument_id: int, data: Any, source: str = "") -> int:
        df = _prepare_frame(data, ["amount"],
                            aliases={"dividends": "amount", "dividend": "amount", "value": "amount"})
        if df.empty:
            return 0
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.dropna(subset=["amount"])
        now = _now()
        rows = [(instrument_id, r.date, _to_float(r.amount), source, now)
                for r in df.itertuples(index=False)]
        if not rows:
            return 0
        with self._conn() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO dividend
                   (instrument_id, ex_date, amount, source, updated_at)
                   VALUES (?, ?, ?, ?, ?)""", rows)
        return len(rows)

    def get_dividends(self, instrument_id: int, start: Any = None, end: Any = None) -> pd.DataFrame:
        sql = "SELECT ex_date, amount FROM dividend WHERE instrument_id = ?"
        params: list = [instrument_id]
        if start:
            sql += " AND ex_date >= ?"
            params.append(str(start)[:10])
        if end:
            sql += " AND ex_date <= ?"
            params.append(str(end)[:10])
        sql += " ORDER BY ex_date"
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        df = pd.DataFrame([tuple(r) for r in rows], columns=["ex_date", "amount"])
        df["ex_date"] = pd.to_datetime(df["ex_date"])
        return df.set_index("ex_date")

    # ------------------------------------------------------- fundamentals
    def upsert_fundamentals(self, instrument_id: int, data: Optional[dict],
                            source: str = "", as_of: Any = None) -> int:
        """Save a snapshot of indicators. Missing values stay NULL (shown as N/D in the UI)."""
        if not isinstance(data, dict):
            return 0
        values = {}
        for field, names in _FUNDAMENTAL_FIELDS.items():
            values[field] = next((_to_float(data[n]) for n in names
                                  if n in data and _to_float(data[n]) is not None), None)
        if all(v is None for v in values.values()):
            return 0
        as_of_date = str(as_of)[:10] if as_of else date.today().isoformat()
        with self._conn() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO fundamental
                   (instrument_id, as_of_date, market_cap, pe, eps, pb, dividend_yield, beta,
                    source, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (instrument_id, as_of_date, values["market_cap"], values["pe"], values["eps"],
                 values["pb"], values["dividend_yield"], values["beta"], source, _now()))
        return 1

    def get_fundamentals(self, instrument_id: int) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM fundamental WHERE instrument_id = ? ORDER BY as_of_date DESC LIMIT 1",
                (instrument_id,)).fetchone()
        return dict(row) if row else None

    # ----------------------------------------------------- term structure
    def upsert_term_structure(self, instrument_id: int, data: Any,
                              obs_date: Any = None, source: str = "") -> int:
        """data: DataFrame with columns contract, expiry, price."""
        if not isinstance(data, pd.DataFrame) or data.empty:
            return 0
        obs = str(obs_date)[:10] if obs_date else date.today().isoformat()
        df = data.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]
        if "contract" not in df.columns or "price" not in df.columns:
            return 0
        rows = []
        for r in df.to_dict("records"):
            price = _to_float(r.get("price"))
            if price is None:
                continue
            expiry = r.get("expiry")
            expiry = None if expiry is None or pd.isna(expiry) else str(expiry)[:10]
            rows.append((instrument_id, obs, str(r["contract"]), expiry, price, source))
        if not rows:
            return 0
        with self._conn() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO term_structure
                   (instrument_id, obs_date, contract, expiry, price, source)
                   VALUES (?, ?, ?, ?, ?, ?)""", rows)
        return len(rows)

    def get_term_structure(self, instrument_id: int, obs_date: Any = None) -> pd.DataFrame:
        """Latest curve by default (ordered by expiry)."""
        with self._conn() as conn:
            if obs_date is None:
                row = conn.execute("SELECT MAX(obs_date) AS d FROM term_structure "
                                   "WHERE instrument_id = ?", (instrument_id,)).fetchone()
                obs_date = row["d"] if row else None
            rows = []
            if obs_date:
                rows = conn.execute(
                    "SELECT contract, expiry, price FROM term_structure "
                    "WHERE instrument_id = ? AND obs_date = ? ORDER BY expiry, contract",
                    (instrument_id, str(obs_date)[:10])).fetchall()
        return pd.DataFrame([tuple(r) for r in rows], columns=["contract", "expiry", "price"])

    # -------------------------------------------------------- update log
    def log_update(self, instrument_id: int, data_type: str, status: str, rows_written: int = 0,
                   message: str = "", source: str = "", started_at: Optional[str] = None) -> None:
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO update_log
                   (instrument_id, data_type, status, rows_written, message, source,
                    started_at, finished_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (instrument_id, data_type, status, rows_written, message[:500], source,
                 started_at or _now(), _now()))

    def last_update(self, instrument_id: int, data_type: str) -> Optional[datetime]:
        """When the data was last refreshed successfully (UTC), or None."""
        with self._conn() as conn:
            row = conn.execute(
                """SELECT MAX(finished_at) AS t FROM update_log
                   WHERE instrument_id = ? AND data_type = ? AND status IN ('ok', 'empty')""",
                (instrument_id, data_type)).fetchone()
        if not row or not row["t"]:
            return None
        try:
            return datetime.strptime(row["t"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    # --------------------------------------------------------------- users
    def create_user(self, username: str, password_hash: str,
                    totp_secret: Optional[str] = None, role: str = "user") -> bool:
        """Returns False if the username already exists."""
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT OR IGNORE INTO users (username, password_hash, totp_secret, role, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (username.strip(), password_hash, totp_secret, role, _now()))
            return cur.rowcount > 0

    def get_user(self, username: str) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?",
                               (username.strip(),)).fetchone()
        return dict(row) if row else None

    def set_totp_secret(self, username: str, secret: str) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE users SET totp_secret = ? WHERE username = ?",
                         (secret, username.strip()))

    # --------------------------------------------------------------- misc
    def count_rows(self, table: str) -> int:
        if table not in _TABLES:
            raise ValueError(f"Unknown table: {table}")
        with self._conn() as conn:
            return int(conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])