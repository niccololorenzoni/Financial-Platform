"""Data quality report on the price table (read-only, no data is changed)."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from .database import get_db_path

# active instruments with their market code and last price date (NULL = no prices)
_LAST_DATES_SQL = """
    SELECT i.symbol, e.code AS exchange, MAX(p.date) AS last_date
    FROM instrument i
    JOIN exchange e ON e.id = i.exchange_id
    LEFT JOIN price p ON p.instrument_id = i.id
    WHERE i.is_active = 1
    GROUP BY i.id
    ORDER BY e.code, i.symbol
"""

# NaN values are stored as NULL by the repository, so "close IS NULL" covers them
_BAD_CLOSE_SQL = """
    SELECT i.symbol, e.code AS exchange, COUNT(*) AS rows
    FROM price p
    JOIN instrument i ON i.id = p.instrument_id
    JOIN exchange e ON e.id = i.exchange_id
    WHERE i.is_active = 1 AND (p.close IS NULL OR p.close <= 0)
    GROUP BY i.id
    ORDER BY e.code, i.symbol
"""


def check_data_quality(db_path: Optional[Path] = None, stale_days: int = 7) -> dict:
    """List data problems of the active instruments.

    Returns a dict with:
        path, max_date (latest price date in the whole database), stale_days,
        missing_prices: [{symbol, exchange}]             instruments without any price
        stale:          [{symbol, exchange, last_date}]  last price older than
                                                         max_date - stale_days
        bad_close:      [{symbol, exchange, rows}]       rows with close <= 0 or NULL/NaN
        error: message or None (missing/broken database; never raises)
    """
    path = Path(db_path) if db_path else get_db_path()
    result: dict = {"path": str(path), "max_date": None, "stale_days": stale_days,
                    "missing_prices": [], "stale": [], "bad_close": [], "error": None}
    if not path.is_file():
        result["error"] = "database file not found"
        return result
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            result["max_date"] = conn.execute("SELECT MAX(date) FROM price").fetchone()[0]
            threshold = None
            if result["max_date"]:
                threshold = conn.execute("SELECT date(?, ?)", (result["max_date"],
                                         f"-{int(stale_days)} days")).fetchone()[0]
            for row in conn.execute(_LAST_DATES_SQL):
                if row["last_date"] is None:
                    result["missing_prices"].append(
                        {"symbol": row["symbol"], "exchange": row["exchange"]})
                elif threshold and row["last_date"] < threshold:
                    result["stale"].append(dict(row))
            result["bad_close"] = [dict(row) for row in conn.execute(_BAD_CLOSE_SQL)]
        finally:
            conn.close()
    except sqlite3.Error as exc:
        result["error"] = str(exc)
    return result
