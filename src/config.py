"""The single settings file of the platform: change the behaviour here.

It also loads the .env file (secrets and local settings, never committed) into the
environment, so it must be imported before any value of .env is read. Every module
of src/ imports it directly or through src.data, so this always happens first.
"""
import os
from pathlib import Path

APP_NAME = "FARSIGHT"

BASE_DIR = Path(__file__).resolve().parent.parent   # project folder (src/config.py -> ..)
ASSETS_DIR = BASE_DIR / "assets"                    # style.css, logo: Dash serves this folder

# Load .env BEFORE reading any setting below (values already set in the terminal win).
# python-dotenv is optional: without it only the real environment variables are used.
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

# Active data provider = name of a file in src/providers/ ("yahoo", "mock", ...).
# To change source without touching the code: PROVIDER=mock in .env (or in the terminal).
PROVIDER = os.environ.get("PROVIDER", "yahoo")

# the database is used as cache: the provider is asked again only after this time
DATA_MAX_AGE_HOURS = 12

# after the login, update the database in the background (prices, dividends, fundamentals;
# src/data/refresh.py). AUTO_REFRESH=false in .env switches it off (e.g. offline demo).
AUTO_REFRESH = os.environ.get("AUTO_REFRESH", "true").strip().lower() != "false"

# asset classes, in the order of the menu: code used in the database -> label
ASSET_CLASSES = {
    "equity": "Equity",
    "fixed_income": "Fixed Income",
    "derivatives": "Derivatives",
    "commodities": "Commodities",
    "fx": "Foreign Exchange",
}

# label -> number of calendar days
PERIODS = {"6 months": 180, "1 year": 365, "3 years": 3 * 365, "5 years": 5 * 365}
# label -> code of the frequency of the chart
FREQUENCIES = {"Daily": "D", "Weekly": "W", "Monthly": "M"}

TRADING_DAYS = 252   # used to annualise volatility and returns
RISK_FREE = 0.02     # annual risk-free rate used in the Sharpe ratio

# ---------------------------------------------------------------- home page
# Main benchmarks shown on the home page, by asset class: (label, symbol in the DB, kind).
# kind "price": up = green. kind "yield" (interest rates): up = red (bond prices fall),
# and the change is shown in basis points. To change the home, edit this list.
HOME_BENCHMARKS = {
    "equity": [("S&P 500", "^GSPC", "price"), ("Nasdaq Composite", "^IXIC", "price"),
               ("FTSE MIB", "FTSEMIB.MI", "price"), ("DAX", "^GDAXI", "price"),
               ("CAC 40", "^FCHI", "price"), ("FTSE 100", "^FTSE", "price"),
               ("Nikkei 225", "^N225", "price"), ("Hang Seng", "^HSI", "price")],
    "fixed_income": [("US Treasury 13W", "^IRX", "yield"), ("US Treasury 5Y", "^FVX", "yield"),
                     ("US Treasury 10Y", "^TNX", "yield"), ("US Treasury 30Y", "^TYX", "yield")],
    "derivatives": [("VIX", "^VIX", "price"), ("E-mini S&P 500", "ES=F", "price")],
    "commodities": [("Gold", "GC=F", "price"), ("Silver", "SI=F", "price"),
                    ("WTI Crude Oil", "CL=F", "price"), ("Brent Crude Oil", "BZ=F", "price"),
                    ("Copper", "HG=F", "price"), ("Natural Gas", "NG=F", "price"),
                    ("Wheat", "ZW=F", "price")],
    "fx": [("EUR/USD", "EURUSD=X", "price"), ("GBP/USD", "GBPUSD=X", "price"),
           ("USD/JPY", "USDJPY=X", "price"), ("EUR/GBP", "EURGBP=X", "price")],
}
# period buttons of the home: label -> horizon of src/analytics/periods.py
HOME_PERIODS = {"1D": "1 day", "1M": "1 month", "6M": "6 months", "YTD": "YTD", "1Y": "1 year"}