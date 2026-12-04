# Farsight – Multi-Asset Market Analytics Platform

A Python platform for analysing financial markets across **equity, fixed income, commodities, FX
and derivatives**. It is delivered both as a **web dashboard** (Dash) and as a **standalone desktop
application** (Windows .exe built with PyInstaller), on top of the same data layer, database and
analytics.

Built as the final project of the *Python for Developers* course, Second-Level MSc in Financial
Engineering for Portfolio & Risk Management, Università Cattolica del Sacro Cuore (Milan).

## Features

- **28 markets, 200+ instruments** across five asset classes, each with its own page:
  price history, cumulative and log returns, performance over fixed horizons and
  comparison with a benchmark.
- **Risk analytics**: volatility and rolling volatility, downside deviation, drawdown,
  Value at Risk and Expected Shortfall, beta and tracking error.
- **Risk-adjusted performance**: Sharpe, Sortino, Treynor, Information and Calmar ratios,
  CAPM regression (alpha, beta and their significance).
- **Market statistics**: correlation matrices and heatmaps, rolling correlation,
  return distributions, monthly seasonality.
- **Fixed income**: yield levels and changes in basis points for government and corporate
  curves, plus bond ETFs with their distributions.
- **Equity fundamentals and dividends**: P/E, EPS, P/B, market cap, trailing dividend yield,
  payment frequency and dividend growth.
- **CSV export** of every table shown on screen.
- **Secure access**: two-factor login (password + time-based one-time password).

## Architecture

```
            ┌───────────── Dash UI (web and desktop) ─────────────┐
            │   ui/ (layout, navigation)    modules/ (one page     │
            │                               per asset class)       │
            └──────────────────────┬──────────────────────────────┘
                                   │ reads only
                        data/service.py (DataService)
                     ┌─────────────┴──────────────┐
          data/repository.py                 providers/
          SQLite database                    base.py (common interface)
          (prices, dividends,                ├── yahoo.py (Yahoo Finance)
           fundamentals, cache)              └── mock.py  (synthetic data)

          analytics/  pure functions (pandas in, results out), used by every page
```

- **Provider-independent data layer**: every data source implements the same interface
  (`providers/base.py`). Switching between Yahoo Finance and the mock provider is one setting
  (`PROVIDER=` in `.env`); adding a new source means adding one file. See
  [docs/provider_guide.md](docs/provider_guide.md).
- **Database as cache**: market data are stored in SQLite and refreshed in the background
  after the login, so pages open immediately from the database.
- **Pure analytics**: calculations never download data, read the database or draw charts,
  so they are shared by the web app, the desktop app and the CSV export, and are unit tested.

More in [docs/architecture.md](docs/architecture.md).

## Getting started

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python manage.py create-user --username YOUR_NAME
python main.py                     # web dashboard
python desktop.py                  # desktop app (needs: pip install -e ".[desktop]")
```

The repository includes a populated database (`data/platform.db`), so the dashboard works
immediately. Run the tests with `python -m pytest`.

Documentation: [User guide](docs/user_guide.md) ([PDF](docs/user_guide.pdf)) ·
[Authentication](docs/authentication.md) ·
[Desktop app and executable](docs/desktop.md) ·
[Commodities and Fixed Income pages](docs/commodities_fixed_income.md) ·
[Data limitations](docs/data_limitations.md)

## Project structure

```
├── main.py / desktop.py    # start the web app / the desktop app
├── manage.py               # admin commands: init-db, update, create-user, ...
├── app.spec                # PyInstaller build of the desktop executable
├── seed/                   # markets and securities (configuration, not code)
├── data/                   # SQLite database
├── docs/                   # architecture, guides, user manual
├── tests/                  # automated tests
└── src/
    ├── providers/          # data sources behind one common interface
    ├── data/               # database, repository, data service, background refresh
    ├── analytics/          # financial calculations
    ├── ui/                 # Dash application and navigation
    ├── modules/            # one page per asset class
    └── auth/               # password + one-time-password login
```

## Team and my contribution

Group project of three students. I was responsible for the **data providers layer**
(common interface, Yahoo Finance and mock connectors), the **Dash user interface** and the
**asset-class modules** (equity, fixed income, commodities and the generic market page).

## Disclaimer

Educational project. Market data come from Yahoo Finance and may be incomplete or delayed;
nothing in this platform is investment advice.
