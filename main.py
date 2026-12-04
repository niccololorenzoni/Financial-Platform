"""Entry point of the WEB application (cloud dashboard).

Run with:  py main.py   (then open http://127.0.0.1:8050)
This file only wires the pieces together: database -> data service -> Dash app.
All the logic lives in src/. The desktop launcher (desktop.py) builds the same app.
"""
import os

from src.config import DATA_MAX_AGE_HOURS        # first import: it also loads .env
from src.data import DataService, Repository, seed_all
from src.providers import get_provider
from src.ui.app import create_app

# APP_DEBUG=true in .env: automatic reload when the code changes (development only)
DEBUG = os.environ.get("APP_DEBUG", "false").lower() == "true"

repository = Repository()      # opens the SQLite database (tables created if missing)
seed_all(repository)           # markets and securities of seed/*.csv (only what is missing)
# the pages read from the database; the provider only updates it, in the background,
# after the login (src/data/refresh.py, started by the home page)
service = DataService(repository, get_provider(), max_age_hours=DATA_MAX_AGE_HOURS)
app = create_app(service)
server = app.server            # the Flask server, for a production web server (cloud)

if __name__ == "__main__":
    app.run(debug=DEBUG)
