# Architecture

FARSIGHT is a multi-market financial data platform delivered in two forms that share
**one code base**: a web dashboard (Dash, for the cloud) and a desktop application
(the same dashboard in a PySide6 window, packaged as `farsight.exe`).

This document explains how the software is organised, why, and how to extend it.
Related documents: [provider guide](provider_guide.md) · [authentication](authentication.md) ·
[desktop app and executable](desktop.md) · [data limitations](data_limitations.md) ·
[user guide](user_guide.md) · [analytics](../src/analytics/README.md).

---

## 1. The architecture in one picture

```mermaid
flowchart TB
    subgraph ENTRY["Entry points"]
        WEB["main.py<br/>web app (cloud)"]
        DESK["desktop.py<br/>PySide6 window → farsight.exe"]
        CLI["manage.py<br/>admin commands"]
    end

    subgraph UI["Presentation — src/ui, src/modules"]
        APP["ui/app.py<br/>layout, routing, login protection"]
        HOME["ui/home.py<br/>home + menu"]
        MODS["modules/<br/>equity · fixed_income · commodities · generic<br/>(one page per asset class)"]
        COMP["ui/components.py · ui/theme.py<br/>shared visual pieces"]
    end

    subgraph AUTH["Security — src/auth"]
        LOGIN["web.py · service.py<br/>password (bcrypt) + one-time code (TOTP)"]
        USERS[("users.db<br/>users, sessions")]
    end

    subgraph CORE["Logic"]
        ANA["analytics/<br/>pure functions: returns, risk,<br/>performance, statistics, dividends..."]
        EXP["export.py<br/>CSV tables"]
    end

    subgraph DATA["Data — src/data"]
        SVC["service.py — DataService<br/>reads the DB, updates it through a provider"]
        REF["refresh.py<br/>background update after the login"]
        REPO["repository.py<br/>all the SQL"]
        DB[("platform.db<br/>SQLite: markets, prices,<br/>dividends, fundamentals, log")]
    end

    subgraph PROV["Providers — src/providers"]
        BASE["base.py — DataProvider<br/>(the contract)"]
        YAHOO["yahoo.py"]
        MOCK["mock.py"]
        NEXT["bloomberg.py ...<br/>(future)"]
    end

    EXT(("Yahoo Finance<br/>(internet)"))

    WEB --> APP
    DESK --> WEB
    CLI --> SVC
    APP --> HOME & MODS
    APP -. protected by .-> LOGIN
    LOGIN --> USERS
    HOME & MODS --> COMP
    HOME & MODS --> ANA
    MODS --> EXP
    HOME & MODS -->|read| SVC
    HOME -->|starts| REF
    REF --> SVC
    SVC --> REPO --> DB
    SVC -->|update only| BASE
    BASE --- YAHOO & MOCK & NEXT
    YAHOO --> EXT
```

**Reading the picture from the top**: a request enters through an entry point, the Dash
app checks the login, a page (module) reads the data through the `DataService`, computes
the numbers with `analytics` and draws them with the shared components. Data are always
read from the database; the provider is used only to **update** the database.

---

## 2. Layers and responsibilities

| Layer | Folder | Its only job | May use |
|---|---|---|---|
| Entry points | `main.py`, `desktop.py`, `manage.py` | wire the pieces together and start | everything below |
| Presentation | `src/ui/`, `src/modules/` | layout, navigation, charts, tables | data service, analytics, export, components |
| Security | `src/auth/` | login, one-time codes, sessions | its own `users.db` |
| Analytics | `src/analytics/` | financial calculations | pandas, numpy, scipy only |
| Export | `src/export.py` | tables for the CSV downloads | analytics |
| Data | `src/data/` | store, read and update the data | repository, providers |
| Providers | `src/providers/` | download from one external source | the external library (e.g. yfinance) |
| Settings | `src/config.py`, `.env`, `seed/` | every setting outside the code | — |

### Dependency rules

1. **Dependencies go one way only**: entry points → presentation → data → providers.
   A lower layer never imports a higher one (the data layer knows nothing about Dash;
   a provider knows nothing about the database).
2. **Analytics are pure functions**: pandas in, numbers out. No database, no provider,
   no Dash. They are tested in isolation and reused by every page, by the CSV export and
   by the desktop app. They return **decimals** (0.05 = 5%); only the interface formats
   them as percentages.
3. **The interface never talks to a provider and never writes to the database**: it reads
   through the `DataService` (`service.get_prices(...)`, or `service.repo` for read-only
   queries).
4. **Everything specific to a data source stays in its provider file** (symbols, field
   names, time zones): changing source never touches the rest of the code.
5. **Security is a separate module with its own database**: `src/auth` protects the app
   from the outside (a check before every request), and the market data never contain
   user data.

---

## 3. How a request flows

### Opening a market page

```mermaid
sequenceDiagram
    actor U as User
    participant A as ui/app.py
    participant L as auth (before every request)
    participant M as modules/equity.py
    participant S as DataService
    participant R as Repository → platform.db
    participant X as analytics

    U->>A: /market/BIT
    A->>L: valid session?
    L-->>A: yes (otherwise → /login)
    A->>M: layout(exchange, service)
    M->>S: prices of the market
    S->>R: one SQL query
    R-->>M: DataFrame (date × security)
    M->>X: returns, volatility, statistics
    X-->>M: numbers (decimals)
    M-->>U: page: charts, tables, CSV button
```

The page **never waits for the internet**: it shows what is in the database.

### Updating the data (after the login)

```mermaid
sequenceDiagram
    actor U as User
    participant H as ui/home.py
    participant F as data/refresh.py (background thread)
    participant S as DataService
    participant P as Provider (Yahoo)
    participant R as platform.db

    U->>H: opens the home after the login
    H->>F: maybe_start(), skipped if running or run in the last 30 min
    H-->>U: home at once, with the stored data
    F->>S: phase 1: refresh_prices(all instruments, last closed day)
    S->>P: ONE bulk download (last 14 stored days + new days)
    P-->>S: prices
    S->>R: new days, or the whole series if the source re-adjusted it
    F->>S: phase 2: dividends + fundamentals (4 at a time)
    S->>P: requests
    S->>R: save + update_log
    H-->>U: progress line, tiles redrawn with the new data
```

---

## 4. Data layer

### Why the app reads only from the database
External sources are slow, limited (rate limits) and sometimes offline. Reading always
from a local SQLite database makes every page fast and the app usable without internet;
the provider only feeds the database. The database is the **cache** of the platform.

### Database structure (`platform.db`)

```mermaid
erDiagram
    exchange ||--o{ instrument : lists
    instrument ||--o{ price : has
    instrument ||--o{ dividend : pays
    instrument ||--o{ fundamental : has
    instrument ||--o{ term_structure : "futures curve"
    instrument ||--o{ update_log : "update history"

    exchange {
        int id PK
        text code UK "BIT, NYSE, LME..."
        text asset_class "equity, fixed_income, derivatives, commodities, fx"
        text region
        text currency
        text benchmark_symbol "index of the market"
    }
    instrument {
        int id PK
        int exchange_id FK
        text symbol
        text provider_symbol "symbol at the source"
        text instrument_type "stock, etf, index, future, fx, rate"
        int is_active
    }
    price {
        int instrument_id PK
        text date PK
        real open
        real high
        real low
        real close
        real volume
        text source
        text updated_at
    }
    dividend {
        int instrument_id PK
        text ex_date PK
        real amount
        text source
    }
    fundamental {
        int instrument_id PK
        text as_of_date PK
        real market_cap
        real pe
        real eps
        real pb
        real dividend_yield
    }
    term_structure {
        int instrument_id PK
        text obs_date PK
        text contract PK
        text expiry
        real price
    }
    update_log {
        int id PK
        int instrument_id FK
        text data_type "prices, dividends, fundamentals"
        text status "ok, empty, error"
        int rows_written
        text source
        text finished_at
    }
```

| Table | Content (delivered database) |
|---|---|
| `exchange` | 28 markets: 13 equity, 3 fixed income, 4 derivatives, 5 commodities, 3 FX |
| `instrument` | 218 instruments (stocks, ETFs, indices, futures, FX pairs, yields) |
| `price` | 541,716 daily OHLCV rows, from November 2016 |
| `dividend` | 10,915 ex-dividend dates |
| `fundamental` | 162 snapshots (market cap, P/E, EPS, P/B, dividend yield) |
| `term_structure` | 36,766 futures prices by contract (WTI, gold, natural gas, corn) |
| `update_log` | one row per update: what, when, from which source, result |

Every data row records its **source** and **update time**; `update_log` records the status
of every update (section 3 of the assignment). The primary key `(instrument_id, date)` makes
every update an *upsert*: downloading the same day twice never duplicates it.

`users.db` (users and sessions) is a **separate file**, never committed to Git: the market
database can be shared without any credential inside it.

### Update and caching mechanisms
| Mechanism | Where | What it does |
|---|---|---|
| Read from the database | every page | pages never call the provider |
| Background refresh after the login | `data/refresh.py` | prices, then dividends and fundamentals; the app is usable meanwhile |
| Bulk download | `providers/yahoo.py` → `get_prices_many` | all prices in one request instead of 218 |
| Incremental update | `DataService.refresh_prices` | only the days after the last stored one |
| Adjustment check | `DataService.refresh_prices` | the last 14 stored days are compared with the source: if the source re-adjusted the history (dividend or split), the whole series is downloaded again (no false jump) |
| Closed days only | `refresh.last_closed_day` | after 22:30 Italian time (New York closed, Tokyo not open) today is saved, before it is not |
| Cache per instrument | `DATA_MAX_AGE_HOURS` (12 h) + `update_log` | an instrument updated recently is skipped |
| One refresh at a time | `refresh.maybe_start` | at most one every 30 minutes, shared by all users |
| Safe failure | `DataService._run` | a provider error is logged, never shown as a crash; offline → the stored data stay |
| Manual update | `manage.py update [--asset-class X] [--force]` | for the administrator |

---

## 5. Providers (interchangeable data sources)

Every provider implements the same contract, `DataProvider` in `src/providers/base.py`:
mandatory `get_prices`, `get_dividends`, `get_fundamentals`; optional `get_prices_many`
(bulk), `get_universe`, `get_option_chain`. All of them return the
same **common data model** (same columns, dates without time zone).

The active provider is chosen by **configuration**, not by code: `PROVIDER=yahoo` or
`PROVIDER=mock` in `.env`. `get_provider()` imports the file `src/providers/<name>.py` from
its name, so a new provider is a new file and nothing else changes. This is the *adapter*
pattern suggested in section 5 of the assignment.

Available: `yahoo` (real data, yfinance) and `mock` (simulated data, no internet: tests and
demos). How to add one: **[provider guide](provider_guide.md)**.

---

## 6. Pages (modules)

Each asset class has a page module in `src/modules/`, a file that defines `MODULE`:

```python
MODULE = Module(id="equity", title="Equity", layout=layout, register_callbacks=register_callbacks)
```

`discover_modules()` finds every file with a `MODULE`; the router chooses the module from
the **asset class of the market** (`/market/BIT` → equity). An asset class without its own
module uses `generic.py` (today: derivatives and FX). A new page = a new file, the routing
does not change.

| Module | Markets | Content |
|---|---|---|
| `equity.py` | 13 stock markets | prices, returns, risk, performance, fundamentals, dividends, benchmark, whole-market statistics |
| `fixed_income.py` | UST, EUGOV, CORP | yields in basis points, yield curve, bond ETFs |
| `commodities.py` | NYMEX, COMEX, LME, ICE, agricultural | market overview, correlations, seasonality, benchmark |
| `generic.py` | derivatives, FX | prices, key numbers, chart |

Shared pieces: `_price_view.py` (price section), `_compare.py` (comparisons),
`_common.py` (selectors), `ui/components.py` (formatted numbers, tables), `ui/theme.py`
(one style for every chart).

---

## 7. Security (summary)

Login with **password + one-time code (TOTP, Google/Microsoft Authenticator)**. Passwords
hashed with bcrypt, codes usable once, account locked after 5 errors, sessions stored on the
server as hashes, CSRF protection, secure headers. The check runs **before every request**
(pages, Dash callbacks, data): nothing is visible without a complete login. Details:
[authentication](authentication.md).

---

## 8. Web and desktop: one code base

```mermaid
flowchart LR
    subgraph Cloud["Web (cloud)"]
        G["web server"] --> MW["main.py → Dash app"]
        MW --> DB1[("platform.db")]
    end
    subgraph PC["Desktop (farsight.exe)"]
        D["desktop.py<br/>PySide6 window"] -->|"127.0.0.1, free port"| MD["main.py → Dash app"]
        MD --> DB2[("~/.financial_platform/<br/>platform.db (copy)")]
    end
    Browser(("Browser")) --> G
```

The desktop app imports the same `main.py` and shows it in a window: the analytics, the
pages and the login are identical. Differences only where the platform requires them:
the database is copied to the user folder at the first start (files inside the exe are
read-only), and the **first account** is created on screen (there is no `manage.py` in the
exe). Build and behaviour: [desktop.md](desktop.md).

---

## 9. Configuration

| Where | What |
|---|---|
| `src/config.py` | the single settings file: provider, periods, frequencies, trading days, risk-free rate, home benchmarks, cache duration. It also loads `.env` |
| `.env` (never committed; template `.env.example`) | `PROVIDER`, `SECRET_KEY`, `DB_PATH`, `AUTO_REFRESH`, development switches (`AUTH_ENABLED`, `APP_DEBUG`) |
| `seed/` | markets and securities to add without touching the code |

---

## 10. Installation and run

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env                       (then fill in the values)
python manage.py create-user --username NAME (scan data/qr_NAME.png, then delete it)
python main.py                               web app on http://127.0.0.1:8050
python desktop.py                            desktop app
python -m pytest                             tests
pyinstaller app.spec                         dist/farsight.exe
```

Administration: `python manage.py --help` (update, status, data quality check, finalize).

---

## 11. How to extend the platform

| To add | Do | Touch nothing else |
|---|---|---|
| a data provider | new file `src/providers/<name>.py` with a class `Provider` ([guide](provider_guide.md)) | ✔ |
| a market or securities | rows in `seed/markets.csv` / `seed/securities.csv`, then `manage.py update` | ✔ |
| a page for an asset class | new file in `src/modules/` with `MODULE` | ✔ |
| a calculation | a pure function in `src/analytics/` (+ its test) | ✔ |
| a home benchmark | one line in `config.HOME_BENCHMARKS` | ✔ |

---

## 12. Main design choices

| Choice | Why | Price paid |
|---|---|---|
| **SQLite** database | one file, no server: works in the exe and offline; fast enough for ~0.5 M rows | one writer at a time (fine: one background refresh) |
| **Dash** for the interface | Python only, interactive Plotly charts, runs in the browser *and* in the desktop window | less freedom than a JavaScript front end |
| **Desktop = web app in a window** | one code base, identical behaviour | the exe contains a browser engine (larger file) |
| **Read from DB, update in background** | fast pages, works offline, respects the limits of the source | data as fresh as the last update (shown in the home) |
| **Adjusted prices + adjustment check** | returns include dividends; no false jumps | a re-adjusted series is downloaded again |
| **Pure analytics, decimals** | testable, reusable, no formatting mistakes | formatting only in the interface |
| **Separate `users.db`** | the market database is shareable without credentials | two files to manage |

## 13. Tests

`tests/`: analytics (returns, periods, risk, performance, statistics, dividends), export,
repository, data refresh, authentication and login pages. Run with `python -m pytest`.
