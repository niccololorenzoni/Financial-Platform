"""Data refresh after the login: brings the database up to the last closed day.

The first time a signed-in user opens the home page, maybe_start() launches the update
in a BACKGROUND thread: the pages open at once on the data of the database, which is
updated while the user works. The same code runs in the web and in the desktop app.

    phase 1, prices       all the instruments, ONE bulk download (DataService.refresh_prices):
                          incremental, with the check that re-downloads a whole series when
                          the source re-adjusted it (dividend or split);
    phase 2, income       dividends and fundamentals of stocks and bond ETFs, 4 at a time
                          (the slow requests of the source; it has no bulk version).

Update and cache (section 3 of the assignment):
    - only CLOSED days are saved (last_closed_day): never a candle still in progress;
    - cache: an instrument updated less than DATA_MAX_AGE_HOURS ago is skipped, and a new
      refresh starts at most every REFRESH_EVERY_MINUTES: opening the home again is free;
    - one refresh at a time (users who sign in together share it);
    - offline or blocked by the source: the phase stops, the app keeps the stored data;
    - never with the mock provider (simulated prices must not enter the real data).
"""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Optional

import pandas as pd

log = logging.getLogger(__name__)

PARALLEL_REQUESTS = 4         # dividends/fundamentals at the same time (more: risk of a block)
MAX_ERRORS_IN_A_ROW = 10      # then the source is probably blocking us: stop the phase
REFRESH_EVERY_MINUTES = 30    # at most one refresh in this period

# State shared with the pages. A lock protects it: the refresh runs in another thread.
_lock = threading.Lock()
_status = {"state": "idle", "phase": "", "done": 0, "total": 0, "updated": 0, "rebuilt": 0,
           "errors": 0, "finished_at": None, "message": ""}
_last_start = 0.0             # time.monotonic() of the last start


def status() -> dict:
    """Copy of the current state: idle | running | done | offline | off."""
    with _lock:
        return dict(_status)


def _set(**values) -> None:
    with _lock:
        _status.update(values)


def last_closed_day(now: Optional[pd.Timestamp] = None) -> str:
    """Last day closed on EVERY market of the platform (YYYY-MM-DD).

    New York, the last market to close, closes at 22:00 Italian time; Tokyo, the first
    to open, opens at 01:00. So after 22:30 today is closed everywhere, before it is not.
    """
    now = now if now is not None else pd.Timestamp.now(tz="Europe/Rome")
    day = now.normalize()
    if now.hour * 60 + now.minute < 22 * 60 + 30:
        day -= pd.Timedelta(days=1)
    return day.date().isoformat()


def _prices(service) -> bool:
    """Phase 1. Returns False when the source cannot be reached (offline)."""
    instruments = service.repo.get_instruments(include_indices=True)
    _set(phase="prices", done=0, total=len(instruments))
    counts = service.refresh_prices(instruments, last_closed_day(),
                                    on_progress=lambda done, total: _set(done=done, total=total))
    _set(updated=counts["updated"], rebuilt=counts["rebuilt"], errors=counts["errors"])
    tried = counts["updated"] + counts["errors"]
    return not (tried and counts["errors"] == tried)       # everything failed: offline


def _income(service) -> None:
    """Phase 2: dividends and fundamentals, PARALLEL_REQUESTS at a time."""
    instruments = [i for i in service.repo.get_instruments() if service._has_income(i)]
    _set(phase="income", done=0, total=len(instruments))
    errors_in_a_row = [0]                                  # a list: changed inside the threads

    def one(instrument):
        if errors_in_a_row[0] >= MAX_ERRORS_IN_A_ROW:      # blocked by the source: skip the rest
            return
        _, dividend_error = service.update_dividends(instrument)
        _, fundamental_error = service.update_fundamentals(instrument)
        with _lock:
            failed = dividend_error or fundamental_error
            errors_in_a_row[0] = errors_in_a_row[0] + 1 if failed else 0
            _status["errors"] += int(failed)
            _status["done"] += 1

    with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
        list(pool.map(one, instruments))


def _refresh(service) -> None:
    """Body of the background thread."""
    try:
        if not _prices(service):
            _set(state="offline", message="No connection: showing the data in the database.")
            return
        _income(service)
        _set(state="done", finished_at=datetime.now().strftime("%H:%M"))
    except Exception:  # noqa: BLE001  (a refresh must never break the app)
        log.exception("Data refresh failed")
        _set(state="offline", message="Update not completed: showing the data in the database.")
    log.info("Data refresh finished: %s", status())


def maybe_start(service, enabled: bool = True) -> Optional[threading.Thread]:
    """Start the refresh in the background, unless it is not needed. Returns at once.

    Not started when: disabled, mock provider, already running, or started less than
    REFRESH_EVERY_MINUTES ago (the cache of each instrument does the rest).
    """
    global _last_start
    provider = getattr(service, "provider", None)
    if not enabled or provider is None or getattr(provider, "name", "") == "mock":
        _set(state="off")
        return None
    with _lock:
        recent = _last_start and time.monotonic() - _last_start < REFRESH_EVERY_MINUTES * 60
        if _status["state"] == "running" or recent:
            return None
        _last_start = time.monotonic()
        _status.update(state="running", phase="prices", done=0, total=0, updated=0,
                       rebuilt=0, errors=0, message="")
    # daemon=True: closing the application never waits for the download to finish
    thread = threading.Thread(target=_refresh, args=(service,), name="data-refresh", daemon=True)
    thread.start()
    return thread
