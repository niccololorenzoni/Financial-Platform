"""Data refresh after the login: bulk prices with the adjustment check, phases, cache."""
import pandas as pd
import pytest

from src.data import refresh
from src.data.repository import Repository
from src.data.service import DataService
from src.providers.base import DataProvider

DAYS = pd.bdate_range("2026-11-02", "2026-11-20")          # stored in the database
NEW = pd.bdate_range("2026-11-23", "2026-11-25")           # appear at the source later


def frame(dates, closes):
    data = pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes,
                         "Volume": 1000.0}, index=pd.DatetimeIndex(dates, name="Date"))
    return data


class FakeProvider(DataProvider):
    """Serves the series of `self.series` ({symbol: DataFrame}); counts the calls."""
    name = "fake"

    def __init__(self, series):
        self.series, self.single_calls = series, []

    def get_prices(self, symbol, start=None, end=None):
        self.single_calls.append(symbol)
        data = self.series[symbol]
        if start:
            data = data[data.index >= pd.Timestamp(start)]
        if end:                                             # exclusive, as Yahoo
            data = data[data.index < pd.Timestamp(end)]
        return data

    def get_dividends(self, symbol):
        return pd.DataFrame(columns=["Dividend"])

    def get_fundamentals(self, symbol):
        return {}


@pytest.fixture()
def repo(tmp_path):
    repo = Repository(tmp_path / "test.db")
    repo.upsert_exchange("NYSE", "New York", "equity")
    for symbol in ("AAA", "BBB"):
        instrument_id = repo.upsert_instrument(symbol, "NYSE", symbol)
        repo.upsert_prices(instrument_id, frame(DAYS, [100.0] * len(DAYS)), "fake")
    return repo


def stored_closes(repo, symbol):
    return repo.get_prices(repo.get_instrument(symbol)["id"])["close"]


def test_unchanged_history_only_adds_the_new_days(repo):
    same = frame(DAYS.append(NEW), [100.0] * len(DAYS) + [101.0, 102.0, 103.0])
    provider = FakeProvider({"AAA": same, "BBB": same})
    service = DataService(repo, provider)
    counts = service.refresh_prices(repo.get_instruments(), last_day="2026-11-25")
    assert counts == {"updated": 2, "rebuilt": 0, "errors": 0}
    assert stored_closes(repo, "AAA").iloc[-1] == 103.0
    assert provider.single_calls == ["AAA", "BBB"]          # only the default bulk loop


def test_readjusted_history_is_downloaded_again(repo):
    # AAA paid a dividend: the source now shows every past close 2% lower
    adjusted = frame(DAYS.append(NEW), [98.0] * len(DAYS) + [99.0, 99.5, 100.0])
    same = frame(DAYS.append(NEW), [100.0] * (len(DAYS) + 3))
    service = DataService(repo, FakeProvider({"AAA": adjusted, "BBB": same}))
    counts = service.refresh_prices(repo.get_instruments(), last_day="2026-11-25")
    assert counts["rebuilt"] == 1
    closes = stored_closes(repo, "AAA")
    assert closes.iloc[0] == 98.0 and closes.iloc[-1] == 100.0   # whole series on the new basis
    assert (stored_closes(repo, "BBB") == 100.0).all()


def test_open_day_is_never_saved_and_fresh_data_are_skipped(repo):
    series = frame(DAYS.append(NEW), [100.0] * (len(DAYS) + 3))
    service = DataService(repo, FakeProvider({"AAA": series, "BBB": series}))
    service.refresh_prices(repo.get_instruments(), last_day="2026-11-24")
    assert stored_closes(repo, "AAA").index.max() == pd.Timestamp("2026-11-24")
    again = service.refresh_prices(repo.get_instruments(), last_day="2026-11-25")
    assert again == {"updated": 0, "rebuilt": 0, "errors": 0}     # cache: updated just now


@pytest.mark.parametrize("now, expected", [
    ("2026-11-27 15:00", "2026-11-26"),     # markets still open today
    ("2026-11-27 22:45", "2026-11-27"),     # New York closed, Tokyo not open yet
    ("2026-11-28 00:30", "2026-11-27"),
])
def test_last_closed_day(now, expected):
    assert refresh.last_closed_day(pd.Timestamp(now, tz="Europe/Rome")) == expected


# ------------------------------------------------------------- background thread
class FakeService:
    """Answers like the DataService, without database and provider."""

    def __init__(self, provider_name="yahoo", price_counts=None):
        self.provider = type("P", (), {"name": provider_name})()
        self.price_counts = price_counts or {"updated": 3, "rebuilt": 1, "errors": 0}
        self.income_calls = 0
        self.repo = type("R", (), {"get_instruments": lambda _self, **kw: [{"id": 1}, {"id": 2}]})()

    def refresh_prices(self, instruments, last_day, on_progress=None):
        return self.price_counts

    @staticmethod
    def _has_income(instrument):
        return True

    def update_dividends(self, instrument):
        self.income_calls += 1
        return 1, False

    def update_fundamentals(self, instrument):
        return 1, False


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(refresh, "_last_start", 0.0)
    refresh._set(state="idle", phase="", done=0, total=0, updated=0, rebuilt=0, errors=0,
                 finished_at=None, message="")


def test_refresh_runs_both_phases_once():
    service = FakeService()
    refresh.maybe_start(service).join(timeout=5)
    state = refresh.status()
    assert state["state"] == "done" and state["rebuilt"] == 1 and service.income_calls == 2
    assert refresh.maybe_start(service) is None              # started just now: not again


def test_refresh_stops_when_offline():
    service = FakeService(price_counts={"updated": 0, "rebuilt": 0, "errors": 5})
    refresh.maybe_start(service).join(timeout=5)
    assert refresh.status()["state"] == "offline" and service.income_calls == 0


@pytest.mark.parametrize("enabled, provider", [(False, "yahoo"), (True, "mock")])
def test_refresh_off_when_disabled_or_with_simulated_data(enabled, provider):
    assert refresh.maybe_start(FakeService(provider), enabled) is None
    assert refresh.status()["state"] == "off"
