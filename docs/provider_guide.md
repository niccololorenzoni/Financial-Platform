# Provider guide: how to add a data source

A **provider** is the only piece of code that talks to an external data source
(Yahoo Finance, Bloomberg, a file, a database of the bank...). The rest of the
platform never knows which source is active: it receives the data in a **common
format** and works the same way with any of them.

Today the platform has two providers:

| Name | File | Data |
|---|---|---|
| `yahoo` | `src/providers/yahoo.py` | real data from Yahoo Finance (library yfinance) |
| `mock` | `src/providers/mock.py` | simulated data, no internet: tests and demos |

Adding a third one means **writing one file**. No other file of the platform changes.

---

## 1. How the platform uses a provider

```mermaid
flowchart LR
    ENV[".env<br/>PROVIDER=yahoo"] --> REG["providers/__init__.py<br/>get_provider()"]
    REG -->|"imports providers/yahoo.py<br/>by its name"| P["Provider()"]
    P --> SVC["DataService<br/>(src/data/service.py)"]
    SVC -->|"saves, with the source name"| DB[("platform.db")]
    DB --> PAGES["pages, analytics"]
```

- The active provider is chosen in **`.env`** (`PROVIDER=yahoo`). Nothing is written
  in the code.
- `get_provider()` imports the file `src/providers/<name>.py` **from its name** and
  creates its class `Provider`. This is why a new file is found without registering it.
- Only the `DataService` calls the provider, and only to **update** the database
  (after the login, or with `manage.py update`). Pages read from the database.
- Every row saved records the provider's `name` as its **source** (columns `source`
  of the tables and `update_log`).

This is the *adapter* pattern: every provider adapts its source to the same interface.

---

## 2. The contract (`src/providers/base.py`)

Every provider is a class that extends `DataProvider`.

### Mandatory methods

| Method | Returns |
|---|---|
| `get_prices(symbol, start=None, end=None)` | `DataFrame`: index `Date` (daily, **no time zone, no time of day**), columns `Open, High, Low, Close, Volume`. `start` included, `end` **excluded**, as strings `YYYY-MM-DD`. Empty DataFrame with those columns if there is no data |
| `get_dividends(symbol)` | `DataFrame`: index `Date` (ex-dividend date), column `Dividend` (amount per share). Can be empty |
| `get_fundamentals(symbol)` | `dict` with the keys `name, currency, market_cap, pe, eps, pb, dividend_yield`; `None` for every value the source does not have |

### Optional methods (override only if the source offers them)

| Method | Default | Override when |
|---|---|---|
| `get_prices_many(symbols, start, end)` | one `get_prices` per symbol | the source can download many symbols in one request (Yahoo does): the refresh becomes much faster |
| `get_universe(market_code)` | empty list | the source can list the securities of a market |
| `get_option_chain(symbol)` | raises `NotSupported` | the source has option chains |
| `get_futures_curve(symbol)` | raises `NotSupported` | the source has futures curves |

`capabilities` (a set, e.g. `{"option_chain"}`) declares the optional features;
the pages can ask `provider.supports("option_chain")` and show "not available" instead
of failing.

### Rules of the common data model
1. **Prices adjusted for dividends and splits**, if the source offers them (the returns
   of the platform include the dividends). The refresh checks the last 14 days and
   downloads again a series that the source has re-adjusted.
2. **Dates without time zone** (`index.tz_localize(None).normalize()`): markets of
   different continents must align by date.
3. **Units of the source are kept** (e.g. pence for London, `GBp`): the currency is in
   the instrument data. Do not convert inside the provider.
4. **Errors**: a provider may raise exceptions (network down, unknown symbol). The
   `DataService` catches them, writes `error` in `update_log` and goes on with the next
   instrument: one bad symbol never stops an update and never reaches the user.

---

## 3. Step by step: a new provider

The example adds a provider called `bloomberg`. The same steps work for any source.

### Step 1: create the file `src/providers/bloomberg.py`

```python
"""Bloomberg connector: only this file knows Bloomberg (its symbols, fields, session)."""
import pandas as pd

from src.providers.base import DataProvider, PRICE_COLUMNS, FUNDAMENTAL_FIELDS

# The database stores one symbol per instrument (the Yahoo one, column provider_symbol).
# A source with different symbols translates them HERE, so nothing else has to change.
SYMBOLS = {
    "ENI.MI": "ENI IM Equity",
    "^GSPC": "SPX Index",
    "CL=F": "CL1 Comdty",
}


class BloombergProvider(DataProvider):
    name = "bloomberg"                     # saved in the database as the source
    capabilities = set()

    def _symbol(self, symbol):
        return SYMBOLS.get(symbol, symbol)

    def get_prices(self, symbol, start=None, end=None):
        raw = ...  # call the source here, e.g. a historical data request for self._symbol(symbol)
        if raw is None or len(raw) == 0:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        data = pd.DataFrame(raw).rename(columns={
            "PX_OPEN": "Open", "PX_HIGH": "High", "PX_LOW": "Low",
            "PX_LAST": "Close", "PX_VOLUME": "Volume"})
        data.index = pd.to_datetime(data.index).tz_localize(None).normalize()
        data.index.name = "Date"
        return data[PRICE_COLUMNS]

    def get_dividends(self, symbol):
        return pd.DataFrame(columns=["Dividend"])      # until the source is connected

    def get_fundamentals(self, symbol):
        return {field: None for field in FUNDAMENTAL_FIELDS}


Provider = BloombergProvider               # the common name used by get_provider()
```

The last line is required: `get_provider()` always looks for a class called `Provider`.

### Step 2: add its libraries
If the source needs a library, add it to `requirements.txt` (and to `pyproject.toml`).
Import it **only inside the provider file**: if it is missing, only this provider fails,
with a clear message (`No module named ...`), and the other providers keep working.

### Step 3: credentials, if any
API keys and passwords go in `.env` (never committed), read with `os.environ.get(...)`
inside the provider. Add the name of the variable, without the value, to `.env.example`.

### Step 4: activate it
In `.env`:
```
PROVIDER=bloomberg
```
Then update the database:
```
python manage.py update --asset-class equity
python manage.py status
```

### Step 5: test it
A quick check from the terminal:
```
python -c "from src.providers import get_provider; p = get_provider('bloomberg'); print(p.get_prices('ENI.MI', '2026-11-02', '2026-11-21').tail())"
```
And a test in `tests/`, on a temporary database (see `tests/test_refresh.py`, which uses
a fake provider in the same way):
```python
from src.data.repository import Repository
from src.data.service import DataService
from src.providers import get_provider

def test_bloomberg_fills_the_database(tmp_path):
    repo = Repository(tmp_path / "test.db")
    repo.upsert_exchange("BIT", "Borsa Italiana", "equity")
    repo.upsert_instrument("ENI.MI", "BIT", "Eni")
    service = DataService(repo, get_provider("bloomberg"))
    service.refresh_prices(repo.get_instruments())
    assert not repo.get_prices(repo.get_instrument("ENI.MI")["id"]).empty
```

### Checklist
- [ ] the file is `src/providers/<name>.py` and ends with `Provider = <Class>`
- [ ] `name` is set (it becomes the source in the database)
- [ ] prices: columns `Open, High, Low, Close, Volume`, index `Date` without time zone
- [ ] no data → empty DataFrame with the right columns (not `None`)
- [ ] symbols of the source translated inside the file
- [ ] libraries in `requirements.txt`, secrets in `.env`
- [ ] `PROVIDER=<name>` in `.env`, then `manage.py update`

---

## 4. What does NOT change when you add a provider

| Part | Why it does not change |
|---|---|
| `providers/__init__.py` | it finds the file from its name |
| database and its tables | the common data model is the same |
| `DataService`, refresh, cache | they only use the methods of the contract |
| analytics, pages, export | they read the database |
| desktop app, exe | `app.spec` includes every file of `src/providers/` automatically |

## 5. Switching provider for a demo
`PROVIDER=mock` in `.env` runs the platform with simulated data and no internet.
The automatic refresh after the login is **off** with the mock provider, so simulated
prices never enter the real database. With `manage.py update --provider mock` the mock
data can be written on purpose into a test database (`DB_PATH=data/test.db` in `.env`).
