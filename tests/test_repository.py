import hashlib
import sqlite3

import pandas as pd
import pytest

from src.data import DataService, Repository, seed_all


@pytest.fixture()
def repo(tmp_path):
    return Repository(tmp_path / "test.db")


class FakeProvider:
    name = "fake"

    def __init__(self):
        self.calls = 0

    def get_prices(self, symbol, start, end):
        self.calls += 1
        idx = pd.date_range("2024-01-01", periods=5, freq="B", tz="America/New_York", name="Date")
        return pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": range(1, 6),
                             "Adj Close": range(1, 6), "Volume": 100}, index=idx)

    def get_dividends(self, symbol):
        return pd.Series([0.5], index=pd.to_datetime(["2024-02-01"]), name="Dividends")

    def get_fundamentals(self, symbol):
        return {"marketCap": 1e9, "trailingPE": 15.0}


class BrokenProvider:
    name = "broken"

    def get_prices(self, symbol, start, end):
        raise RuntimeError("network down")


def test_seed_creates_all_asset_classes(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)  # no CSV there: defaults only
    classes = {e["asset_class"] for e in repo.get_exchanges()}
    assert classes == {"equity", "fixed_income", "derivatives", "commodities", "fx"}
    assert repo.get_instrument("AAPL") is not None


def test_prices_roundtrip_and_nan_rows(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    inst = repo.get_instrument("AAPL")
    df = FakeProvider().get_prices("AAPL", None, None)
    df.iloc[2, df.columns.get_loc("Close")] = float("nan")
    df.iloc[2, df.columns.get_loc("Adj Close")] = float("nan")
    assert repo.upsert_prices(inst["id"], df, "fake") == 4
    out = repo.get_prices(inst["id"])
    assert len(out) == 4 and list(out.columns)[:4] == ["open", "high", "low", "close"]


def test_empty_and_unknown_never_crash(repo):
    assert repo.upsert_prices(1, None) == 0
    assert repo.upsert_prices(1, pd.DataFrame()) == 0
    assert repo.get_prices(999).empty
    assert DataService(repo).get_prices("NOPE").empty
    assert DataService(repo).get_fundamentals("NOPE") is None


def test_service_uses_cache(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    provider = FakeProvider()
    service = DataService(repo, provider)
    assert len(service.get_prices("AAPL", auto_update=True)) == 5
    service.get_prices("AAPL", auto_update=True)
    assert provider.calls == 1  # second call served from the DB


def test_provider_error_is_logged_not_raised(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    service = DataService(repo, BrokenProvider())
    assert service.get_prices("AAPL", auto_update=True).empty


def test_fx_has_no_fundamentals_calls(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    provider = FakeProvider()
    service = DataService(repo, provider)
    result = service.update_instrument(repo.get_instrument("EURUSD=X"))
    assert result["fundamentals"] == 0 and result["dividends"] == 0


def test_users(repo):
    assert repo.create_user("dario", "hash") is True
    assert repo.create_user("dario", "other") is False
    assert repo.get_user("dario")["password_hash"] == "hash"

# ------------------------------------------------- benchmarks and market prices
def _prices(closes):
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="B", name="Date")
    return pd.DataFrame({"Close": closes}, index=idx)


def test_benchmark_of_market(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    bench = repo.get_benchmark("BIT")
    assert bench["symbol"] == "FTSEMIB.MI" and bench["instrument_type"] == "index"
    assert repo.get_benchmark("ARCA")["symbol"] == "^GSPC"  # index stored under NYSE
    assert repo.get_benchmark("UST") is None                # no benchmark defined
    assert repo.get_benchmark("NOPE") is None


def test_indices_excluded_from_instruments(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    symbols = {i["symbol"] for i in repo.get_instruments("NASDAQ")}
    assert "AAPL" in symbols and "^IXIC" not in symbols
    all_symbols = {i["symbol"] for i in repo.get_instruments("NASDAQ", include_indices=True)}
    assert "^IXIC" in all_symbols
    # indices that are not a market benchmark stay visible (CBOE_OPT page)
    cboe = {i["symbol"] for i in repo.get_instruments("CBOE_OPT")}
    assert {"^VIX", "^VIX9D", "^VIX3M", "^VVIX", "^SKEW"} <= cboe
    assert repo.get_instrument("^VIX")["instrument_type"] == "index"
    # ^GSPC is the benchmark of NYSE (and of ARCA...): hidden from NYSE securities
    assert "^GSPC" not in {i["symbol"] for i in repo.get_instruments("NYSE")}
    assert repo.get_instrument("EURUSD=X")["instrument_type"] == "fx"
    assert repo.get_instrument("^TNX")["instrument_type"] == "rate"
    assert repo.get_instrument("CL=F")["instrument_type"] == "future"


def test_market_prices_wide_frame(repo):
    seed_all(repo, seed_dir=repo.db_path.parent)
    for symbol, closes in (("AAPL", [1.0, 2.0, 3.0]), ("MSFT", [10.0, 20.0]),
                           ("^IXIC", [100.0, 200.0, 300.0])):
        repo.upsert_prices(repo.get_instrument(symbol)["id"], _prices(closes), "test")
    wide = repo.get_market_prices("NASDAQ")
    assert list(wide.columns) == ["AAPL", "MSFT"]           # index excluded
    assert len(wide) == 3 and pd.isna(wide["MSFT"].iloc[2])  # missing value = NaN
    assert isinstance(wide.index, pd.DatetimeIndex)
    assert len(repo.get_market_prices("NASDAQ", start="2024-01-02")) == 2
    assert DataService(repo).get_market_prices("NASDAQ").equals(wide)
    assert repo.get_market_prices("NOPE").empty
    assert repo.get_market_prices("TSE").empty               # market without data
    repo.upsert_prices(repo.get_instrument("^VIX")["id"], _prices([15.0, 16.0]), "test")
    assert list(repo.get_market_prices("CBOE_OPT").columns) == ["^VIX"]  # not a benchmark
    with pytest.raises(ValueError):
        repo.get_market_prices("NASDAQ", field="close; DROP TABLE price")


def test_old_database_is_migrated(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE exchange (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL, asset_class TEXT NOT NULL, region TEXT, country TEXT,
            currency TEXT);
        CREATE TABLE instrument (id INTEGER PRIMARY KEY AUTOINCREMENT,
            exchange_id INTEGER NOT NULL REFERENCES exchange(id), symbol TEXT NOT NULL,
            provider_symbol TEXT, isin TEXT, name TEXT, asset_class TEXT NOT NULL,
            currency TEXT, sector TEXT, is_active INTEGER NOT NULL DEFAULT 1,
            UNIQUE (exchange_id, symbol));
        INSERT INTO exchange (code, name, asset_class) VALUES ('NASDAQ', 'NASDAQ', 'equity');
        INSERT INTO instrument (exchange_id, symbol, asset_class) VALUES (1, 'AAPL', 'equity');
    """)
    conn.commit()
    conn.close()

    repo = Repository(path)          # init_db() runs the migration
    Repository(path)                 # running it twice must be harmless
    inst = repo.get_instrument("AAPL")
    assert inst["instrument_type"] == "stock"                # old row kept, default applied
    assert repo.get_exchange("NASDAQ")["benchmark_symbol"] is None
    seed_all(repo, seed_dir=tmp_path)
    assert repo.get_benchmark("NASDAQ")["symbol"] == "^IXIC"


# ------------------------------------------------- database bundled in the executable
def _fake_frozen(monkeypatch, bundle_dir):
    import sys

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)


def test_frozen_copies_bundled_db_once(tmp_path, monkeypatch):
    source_repo = Repository(tmp_path / "bundle" / "data" / "platform.db")
    seed_all(source_repo, seed_dir=tmp_path)
    source_repo.create_user("bundled", "hash")
    _fake_frozen(monkeypatch, tmp_path / "bundle")

    user_db = tmp_path / "home" / "platform.db"
    repo = Repository(user_db)                       # first run: copy
    assert repo.get_user("bundled") is not None
    repo.create_user("local", "hash")
    assert Repository(user_db).get_user("local") is not None  # second run: no overwrite


def test_frozen_without_bundled_db_seeds_defaults(tmp_path, monkeypatch):
    _fake_frozen(monkeypatch, tmp_path / "empty_bundle")   # no data/platform.db inside
    repo = Repository(tmp_path / "home" / "platform.db")
    assert repo.count_rows("exchange") > 0 and repo.get_instrument("AAPL") is not None
    assert repo.count_rows("price") == 0


# ------------------------------------------------- finalize and data quality
def test_finalize_missing_empty_and_populated(tmp_path):
    from src.data import finalize_db

    missing = finalize_db(tmp_path / "nope.db")
    assert missing["ok"] is False and missing["error"] and not (tmp_path / "nope.db").exists()

    (tmp_path / "blank.db").write_bytes(b"")             # file without tables
    blank = finalize_db(tmp_path / "blank.db")
    assert blank["ok"] is False and blank["error"]

    repo = Repository(tmp_path / "pop.db")
    seed_all(repo, seed_dir=tmp_path)
    empty = finalize_db(repo.db_path)                    # tables but no prices
    assert empty["error"] is None and empty["integrity"] == "ok"
    assert empty["ok"] is False and empty["counts"]["price"] == 0

    repo.upsert_prices(repo.get_instrument("AAPL")["id"], _prices([1.0, 2.0, 3.0]), "test")
    done = finalize_db(repo.db_path)
    assert done["ok"] is True and done["counts"]["price"] == 3
    assert (done["price_min_date"], done["price_max_date"]) == ("2024-01-01", "2024-01-03")
    assert done["instruments_without_prices"] == done["counts"]["instrument"] - 1
    assert done["size_mb"] > 0
    assert repo.get_prices(repo.get_instrument("AAPL")["id"])["close"].tolist() == [1.0, 2.0, 3.0]


def test_data_quality_report(tmp_path):
    import sqlite3

    from src.data import check_data_quality

    assert check_data_quality(tmp_path / "nope.db")["error"]
    repo = Repository(tmp_path / "q.db")
    seed_all(repo, seed_dir=tmp_path)
    assert check_data_quality(repo.db_path)["max_date"] is None    # no prices: no crash

    idx = pd.bdate_range("2024-01-01", periods=30, name="Date")
    repo.upsert_prices(repo.get_instrument("AAPL")["id"],
                       pd.DataFrame({"Close": range(1, 31)}, index=idx), "test")
    repo.upsert_prices(repo.get_instrument("MSFT")["id"],
                       pd.DataFrame({"Close": [5.0] * 10}, index=idx[:10]), "test")  # stale
    repo.upsert_prices(repo.get_instrument("KO")["id"],
                       pd.DataFrame({"Close": [1.0, -1.0, 0.0]}, index=idx[-3:]), "test")
    with sqlite3.connect(repo.db_path) as conn:                    # NULL close written directly
        conn.execute("UPDATE price SET close = NULL WHERE date = ? AND instrument_id = ?",
                     (idx[-1].strftime("%Y-%m-%d"), repo.get_instrument("AAPL")["id"]))

    report = check_data_quality(repo.db_path, stale_days=7)
    assert report["error"] is None and report["max_date"] == idx[-1].strftime("%Y-%m-%d")
    missing = {r["symbol"] for r in report["missing_prices"]}
    assert "JPM" in missing and "AAPL" not in missing
    assert [r["symbol"] for r in report["stale"]] == ["MSFT"]
    assert {r["symbol"]: r["rows"] for r in report["bad_close"]} == {"AAPL": 1, "KO": 2}


# ------------------------------------------------- instrument types, units, bond ETFs
CSV_HEADER = "security_id,name,market_id,security_type,currency,yahoo_symbol,mock_symbol\n"


def _seed_csv(repo, tmp_path, rows):
    (tmp_path / "securities.csv").write_text(CSV_HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return seed_all(repo, seed_dir=tmp_path)


def test_seed_types_of_bonds_and_commodities(repo, tmp_path):
    _seed_csv(repo, tmp_path, ["TLT,Treasury ETF,UST,bond,USD,TLT,TLT",
                               "^XYZ,Some yield,UST,bond,USD,^XYZ,^XYZ",
                               "PL=F,Platinum,NYMEX,commodity,USD,PL=F,PL=F",
                               "KC=F,Coffee,ICE_FUT,commodity,USX,KC=F,KC=F"])
    kinds = {s: repo.get_instrument(s)["instrument_type"]
             for s in ("TLT", "^XYZ", "PL=F", "KC=F", "^TNX", "CL=F")}
    assert kinds == {"TLT": "etf", "^XYZ": "rate", "PL=F": "future", "KC=F": "future",
                     "^TNX": "rate", "CL=F": "future"}
    assert repo.get_instrument("TLT")["asset_class"] == "fixed_income"
    assert repo.get_instrument("PL=F")["asset_class"] == "commodities"


def test_bond_etf_gets_income_but_yields_and_futures_do_not(repo, tmp_path):
    _seed_csv(repo, tmp_path, ["TLT,Treasury ETF,UST,bond,USD,TLT,TLT"])
    service = DataService(repo, FakeProvider())
    etf = service.update_instrument(repo.get_instrument("TLT"))
    assert (etf["dividends"], etf["fundamentals"], etf["errors"]) == (1, 1, 0)
    for symbol in ("^TNX", "CL=F", "^GSPC", "EURUSD=X"):
        result = service.update_instrument(repo.get_instrument(symbol))
        assert result["prices"] > 0 and (result["dividends"], result["fundamentals"]) == (0, 0)
    stock = service.update_instrument(repo.get_instrument("AAPL"))
    assert (stock["dividends"], stock["fundamentals"]) == (1, 1)      # unchanged


def test_seed_again_keeps_currency_units_and_deactivated_rows(repo, tmp_path):
    rows = ["KC=F,Coffee,ICE_FUT,commodity,USX,KC=F,KC=F"]
    _seed_csv(repo, tmp_path, rows)
    repo.upsert_instrument("OLD", "NYSEAM", "Delisted", None, "USD")
    with sqlite3.connect(repo.db_path) as conn:
        conn.execute("UPDATE instrument SET is_active = 0 WHERE symbol = 'OLD'")
    conn.close()
    _seed_csv(repo, tmp_path, rows)                     # main.py does this at every start
    for symbol in ("KC=F", "ZC=F", "ZW=F", "ZS=F"):     # US cents per pound / bushel
        assert repo.get_instrument(symbol)["currency"] == "USX"
    assert repo.get_instrument("CC=F") is None and repo.get_instrument("HG=F")["currency"] == "USD"
    assert "OLD" not in {i["symbol"] for i in repo.get_instruments("NYSEAM")}


def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_seed_again_does_not_touch_the_database_file(tmp_path):
    path = tmp_path / "shared.db"
    seed_all(Repository(path))                          # the real seed files of the project
    before = _file_hash(path)
    for _ in range(2):                                  # every start of the app: main.py
        seed_all(Repository(path))
    assert _file_hash(path) == before


def test_seed_still_writes_what_changed(repo, tmp_path):
    seed_all(repo, seed_dir=tmp_path)
    repo.upsert_instrument("CL=F", "NYMEX", "Wrong name", None, "EUR", instrument_type="stock")
    repo.upsert_exchange("BIT", "Wrong", "equity", benchmark_symbol="^GSPC")
    with sqlite3.connect(repo.db_path) as conn:
        conn.execute("UPDATE instrument SET is_active = 0 WHERE symbol = 'GC=F'")
    conn.close()
    seed_all(repo, seed_dir=tmp_path)
    oil = repo.get_instrument("CL=F")
    assert (oil["name"], oil["currency"], oil["instrument_type"]) == ("Crude Oil WTI", "USD", "future")
    assert repo.get_exchange("BIT")["benchmark_symbol"] == "FTSEMIB.MI"
    assert repo.get_instrument("GC=F")["is_active"] == 1     # in the seed: active again


def test_seed_etf_takes_the_asset_class_of_its_market(repo, tmp_path):
    _seed_csv(repo, tmp_path, [
        'COPA.L,"Copper (ETC proxy, LSE)",LME,etf,USD,COPA.L,COPA.L',
        "IWM,Russell 2000 ETF,ARCA,etf,USD,IWM,IWM",
        '^STOXX50E,"EURO STOXX 50 (index, not a future)",EUREX,index,EUR,^STOXX50E,x'])
    copper, etf = repo.get_instrument("COPA.L"), repo.get_instrument("IWM")
    assert (copper["asset_class"], copper["instrument_type"]) == ("commodities", "etf")
    assert copper["name"] == "Copper (ETC proxy, LSE)"
    assert (etf["asset_class"], etf["instrument_type"]) == ("equity", "etf")
    assert [i["symbol"] for i in repo.get_instruments("EUREX")] == ["^STOXX50E"]
    result = DataService(repo, FakeProvider()).update_instrument(copper)
    assert (result["dividends"], result["fundamentals"]) == (0, 0)
