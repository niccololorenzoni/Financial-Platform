# financial-platform

Python for Developers – Final Project (MFE, Università Cattolica del Sacro Cuore).

A multi-market **Financial Data Analysis Platform**, delivered as:
- a **cloud web dashboard** (Dash), started with `main.py`;
- a **standalone desktop application** (.exe), started with `desktop.py` and packaged with PyInstaller.

Both share the same core: data providers, database, analytics and interface.

## Project structure

```
financial-platform/
├── README.md               # start here: setup, run, documentation links
├── main.py                 # start web app
├── desktop.py              # start desktop app (same app in a window)
├── manage.py               # admin commands: init-db, update, create-user, ...
├── app.spec                # PyInstaller configuration (builds dist/farsight.exe)
├── pyproject.toml          # project metadata and dependencies
├── requirements.txt        # Python libraries (python -m pip install -r requirements.txt)
├── requirements-lock.txt   # exact versions used for the delivered build
├── .env.example            # template for secrets (copy to .env)
├── assets/                 # CSS / JS / images for the dashboard
├── data/                   # platform.db: the populated market database
├── seed/                   # markets.csv, securities.csv (configuration data)
├── docs/                   # architecture, provider guide, user guide (md + PDF), ...
├── scripts/                # build_exe.ps1 (tests + DB check + build), db_smoke.py
├── tests/                  # automated tests
└── src/
    ├── config.py           # the only settings file
    ├── export.py           # tables for the CSV downloads
    ├── auth/               # login: passwords, OTP, sessions
    ├── providers/          # data providers (contract + Yahoo + mock)
    ├── data/               # database, repository, service, refresh (cache/updates)
    ├── analytics/          # pure financial calculations
    ├── ui/                 # Dash interface
    └── modules/            # one file per asset class
```

Every file starts with a short description of its role: read it before writing code there.

**Documentation:** [User guide (PDF)](docs/user_guide.pdf) ·
[User guide](docs/user_guide.md) ·
[Architecture](docs/architecture.md) ·
[Provider guide](docs/provider_guide.md) ·
[Desktop app and executable](docs/desktop.md) ·
[Authentication](docs/authentication.md) ·
[Commodities and Fixed Income pages](docs/commodities_fixed_income.md).

## Architecture rules

1. **One job per module**: providers download, data stores, analytics computes, ui shows.
2. **Dependencies go one way only**: `ui/modules -> data.service -> repository/providers`.
   `analytics` is pure (pandas in, results out). Lower layers never import higher ones.
3. **The interface never talks to a provider and never writes to the DB**: it reads through
   `data/service.py` (`service.*`, or `service.repo` for read-only queries).
4. **Providers are interchangeable**: everything provider-specific stays in its connector.
5. **Configuration outside the code**: markets/securities in `seed/`, settings in `.env`.

## Setup

As in the course, use a virtual environment of the project:
```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```
Then copy `.env.example` to `.env` and fill in the values. Start the web app with
`python main.py`, the desktop app with `python desktop.py` (build: [docs/desktop.md](docs/desktop.md)).

After the login the data are updated in the background: prices of every instrument (one bulk
download, closed days only), then dividends and fundamentals. The pages open at once on the
database; the home page shows the progress. `AUTO_REFRESH=false` in `.env` switches it off.
See `src/data/refresh.py`.

The application needs a login. Create your user once: `python manage.py create-user --username NAME`
(see [Authentication](docs/authentication.md)). For development only, `AUTH_ENABLED=false` in `.env`
switches the login off: **remove it before the demo and the delivery**.

## Team workflow

- Daily cycle: **pull -> work -> commit -> push**.
- Commit messages in English, short and descriptive (e.g. `Add Yahoo provider`), one logical change per commit.
- **Never commit secrets**: real values go only in `.env` (ignored by Git).
