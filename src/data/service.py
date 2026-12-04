"""Update/cache logic. The app reads from the DB; the provider is called only when data is stale."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

import numpy as np
import pandas as pd

from .repository import PRICE_COLUMNS, Repository, _now

log = logging.getLogger(__name__)

DEFAULT_HISTORY_YEARS = 10
# days already in the database that are downloaded again, to check that the source
# has not re-adjusted the history (dividend or split): see refresh_prices()
OVERLAP_DAYS = 14


class DataService:
    """Orchestrates provider -> DB. The provider is injected (a src.providers.base.DataProvider).

    Provider methods used (missing ones are skipped):
        name: str
        get_prices(symbol, start, end)  -> DataFrame, index Date, Open/High/Low/Close/Volume
                                           ("Adj Close" optional: stored as NULL if absent)
        get_dividends(symbol)           -> DataFrame, index Date, column Dividend (Series also ok)
        get_fundamentals(symbol)        -> dict (name, currency, market_cap, pe, eps, pb,
                                           dividend_yield); None values stay NULL in the DB
    """

    def __init__(self, repository: Optional[Repository] = None, provider: Any = None,
                 max_age_hours: float = 24) -> None:
        self.repo = repository or Repository()
        self.provider = provider
        self.max_age = timedelta(hours=max_age_hours)

    # ------------------------------------------------------------ helpers
    @property
    def _source(self) -> str:
        return str(getattr(self.provider, "name", type(self.provider).__name__)) \
            if self.provider is not None else ""

    def is_fresh(self, instrument_id: int, data_type: str) -> bool:
        last = self.repo.last_update(instrument_id, data_type)
        return last is not None and datetime.now(timezone.utc) - last < self.max_age

    @staticmethod
    def _provider_symbol(instrument: dict) -> str:
        return instrument.get("provider_symbol") or instrument["symbol"]

    def _run(self, instrument: dict, data_type: str, method: str,
             fetch: Callable[[], Any], save: Callable[[Any], int], force: bool) -> tuple[int, bool]:
        """Fetch + save one data type. Never raises. Returns (rows, had_error)."""
        if self.provider is None or not hasattr(self.provider, method):
            return 0, False
        if not force and self.is_fresh(instrument["id"], data_type):
            return 0, False
        started = _now()
        try:
            rows = save(fetch())
            status = "ok" if rows > 0 else "empty"
            self.repo.log_update(instrument["id"], data_type, status, rows, "", self._source, started)
            return rows, False
        except Exception as exc:  # noqa: BLE001  (provider/network errors must not crash the app)
            log.warning("Update %s/%s failed: %s", instrument.get("symbol"), data_type, exc)
            try:
                self.repo.log_update(instrument["id"], data_type, "error", 0, str(exc),
                                     self._source, started)
            except Exception:  # noqa: BLE001
                pass
            return 0, True

    # ------------------------------------------------------------ updates
    def update_prices(self, instrument: dict, start: Optional[str] = None,
                      end: Optional[str] = None, force: bool = False) -> tuple[int, bool]:
        last = self.repo.last_price_date(instrument["id"])
        default_start = (date.today() - timedelta(days=365 * DEFAULT_HISTORY_YEARS)).isoformat()
        start = start or last or default_start  # incremental update when we already have data
        symbol = self._provider_symbol(instrument)
        return self._run(
            instrument, "prices", "get_prices",
            lambda: self.provider.get_prices(symbol, start, end),
            lambda df: self.repo.upsert_prices(instrument["id"], df, self._source),
            force)

    # --------------------------------------------- bulk update (refresh after the login)
    def refresh_prices(self, instruments: list[dict], last_day: Optional[str] = None,
                       on_progress: Optional[Callable[[int, int], None]] = None) -> dict:
        """Update the prices of many instruments with ONE bulk download of the provider.

        Why the overlap: the prices of the source are ADJUSTED for dividends and splits.
        After a dividend the source recalculates the whole history on a new basis: adding
        only the new days would leave a false jump in the series. So the last OVERLAP_DAYS
        already stored are downloaded again and compared with the database:
            - equal     -> only the new days are added (the normal, fast case);
            - different -> the source re-adjusted the history: the whole series of that
                           instrument is downloaded again ("rebuilt"), so it stays coherent.
        Instruments without prices get their full history. Fresh instruments are skipped
        (cache). Only days up to `last_day` (YYYY-MM-DD) are saved: no candle still open.
        Returns counters {"updated", "rebuilt", "errors"}; it never raises.
        """
        counts = {"updated": 0, "rebuilt": 0, "errors": 0}
        if self.provider is None:
            return counts
        todo = [i for i in instruments if not self.is_fresh(i["id"], "prices")]
        last = {i["id"]: self.repo.last_price_date(i["id"]) for i in todo}
        # the provider's `end` is exclusive: the day after last_day
        stop = (pd.Timestamp(last_day) + pd.Timedelta(days=1)).date().isoformat() if last_day else None
        known = [i for i in todo if last[i["id"]]]
        downloaded = {}
        if known:
            start = (pd.Timestamp(min(last[i["id"]] for i in known))
                     - pd.Timedelta(days=OVERLAP_DAYS)).date().isoformat()
            try:
                downloaded = self.provider.get_prices_many(
                    [self._provider_symbol(i) for i in known], start, stop)
            except Exception as exc:  # noqa: BLE001  (offline: the single downloads will fail too)
                log.warning("Bulk price download failed: %s", exc)
        for n, instrument in enumerate(todo, 1):
            symbol = self._provider_symbol(instrument)
            first = self.repo.first_price_date(instrument["id"])
            full_start = first or (date.today() - timedelta(days=365 * DEFAULT_HISTORY_YEARS)).isoformat()
            state = {"rebuilt": False}

            def fetch(instrument=instrument, symbol=symbol, full_start=full_start, state=state):
                frame = downloaded.get(symbol)
                if frame is None or self._history_changed(instrument["id"], frame):
                    state["rebuilt"] = frame is not None   # missing from the bulk: simply download
                    frame = self.provider.get_prices(symbol, full_start, stop)
                if last_day is not None and not frame.empty:
                    frame = frame[frame.index <= pd.Timestamp(last_day)]
                return frame

            rows, error = self._run(instrument, "prices", "get_prices", fetch,
                                    lambda df, i=instrument: self.repo.upsert_prices(i["id"], df, self._source),
                                    force=True)
            counts["updated"] += int(rows > 0)
            counts["rebuilt"] += int(state["rebuilt"] and not error)
            counts["errors"] += int(error)
            if on_progress:
                on_progress(n, len(todo))
        return counts

    def _history_changed(self, instrument_id: int, frame: pd.DataFrame) -> bool:
        """True if the downloaded closes differ from the stored ones on the common days."""
        stored = self.repo.get_prices(instrument_id, frame.index.min(), frame.index.max())["close"]
        common = stored.index.intersection(frame.index)
        if common.empty:
            return False                     # nothing to compare: keep the incremental update
        new, old = frame.loc[common, "Close"].astype(float), stored.loc[common].astype(float)
        valid = new.notna() & old.notna()
        return not np.allclose(new[valid], old[valid], rtol=1e-4, atol=1e-8)

    def update_dividends(self, instrument: dict, force: bool = False) -> tuple[int, bool]:
        symbol = self._provider_symbol(instrument)
        return self._run(
            instrument, "dividends", "get_dividends",
            lambda: self.provider.get_dividends(symbol),
            lambda data: self.repo.upsert_dividends(instrument["id"], data, self._source),
            force)

    def update_fundamentals(self, instrument: dict, force: bool = False) -> tuple[int, bool]:
        symbol = self._provider_symbol(instrument)
        return self._run(
            instrument, "fundamentals", "get_fundamentals",
            lambda: self.provider.get_fundamentals(symbol),
            lambda data: self.repo.upsert_fundamentals(instrument["id"], data, self._source),
            force)

    @staticmethod
    def _has_income(instrument: dict) -> bool:
        """True if dividends and fundamentals exist: equities and bond ETFs.

        N/D for FX, rates (yields, "^" symbols), futures and market indices.
        """
        kind = instrument.get("instrument_type")
        if instrument.get("asset_class") == "fixed_income":
            return kind == "etf" and not instrument["symbol"].startswith("^")
        return instrument.get("asset_class") == "equity" and kind != "index"

    def update_instrument(self, instrument: dict, force: bool = False) -> dict:
        """Update everything that makes sense for the asset class."""
        result = {"prices": 0, "dividends": 0, "fundamentals": 0, "errors": 0}
        steps = [("prices", self.update_prices)]
        if self._has_income(instrument):
            steps += [("dividends", self.update_dividends),
                      ("fundamentals", self.update_fundamentals)]
        for key, fn in steps:
            rows, error = fn(instrument, force=force)
            result[key] = rows
            result["errors"] += int(error)
        return result

    def update_all(self, asset_class: Optional[str] = None, exchange_code: Optional[str] = None,
                   force: bool = False,
                   progress: Optional[Callable[[int, int, str], None]] = None) -> dict:
        """Update many instruments. Errors on one symbol never stop the others."""
        # benchmark indices are downloaded too (they are only hidden from market statistics)
        instruments = self.repo.get_instruments(exchange_code, asset_class, include_indices=True)
        total = {"instruments": len(instruments), "prices": 0, "dividends": 0,
                 "fundamentals": 0, "errors": 0}
        for i, inst in enumerate(instruments, 1):
            res = self.update_instrument(inst, force=force)
            for key in ("prices", "dividends", "fundamentals", "errors"):
                total[key] += res[key]
            if progress:
                progress(i, len(instruments), inst["symbol"])
        return total

    # -------------------------------------------- read API for analytics/UI
    def _resolve(self, symbol: str, exchange_code: Optional[str]) -> Optional[dict]:
        return self.repo.get_instrument(symbol, exchange_code)

    def get_prices(self, symbol: str, exchange_code: Optional[str] = None, start: Any = None,
                   end: Any = None, auto_update: bool = False) -> pd.DataFrame:
        inst = self._resolve(symbol, exchange_code)
        if inst is None:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        if auto_update:
            self.update_prices(inst)  # no-op if fresh or no provider; never raises
        return self.repo.get_prices(inst["id"], start, end)

    def get_market_prices(self, exchange_code: str, start: Any = None, end: Any = None,
                          field: str = "close") -> pd.DataFrame:
        """Wide DataFrame (date x symbol) of all the securities of a market,
        benchmark indices excluded.

        Read-only: served from the database, the provider is never called here
        (run `manage.py update` to refresh the data).
        """
        return self.repo.get_market_prices(exchange_code, start, end, field)

    def get_dividends(self, symbol: str, exchange_code: Optional[str] = None,
                      auto_update: bool = False) -> pd.DataFrame:
        inst = self._resolve(symbol, exchange_code)
        if inst is None:
            return pd.DataFrame(columns=["amount"])
        if auto_update:
            self.update_dividends(inst)
        return self.repo.get_dividends(inst["id"])

    def get_fundamentals(self, symbol: str, exchange_code: Optional[str] = None,
                         auto_update: bool = False) -> Optional[dict]:
        """Returns None when not available (the UI should show 'N/D')."""
        inst = self._resolve(symbol, exchange_code)
        if inst is None:
            return None
        if auto_update:
            self.update_fundamentals(inst)
        return self.repo.get_fundamentals(inst["id"])