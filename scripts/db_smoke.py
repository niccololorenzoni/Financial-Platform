"""Smoke test of the data layer, independent of the user interface.

Prints which database file is used and how many markets, securities and prices it holds.
Works both from source (python scripts/db_smoke.py) and as a PyInstaller executable.
"""
import sys
from pathlib import Path

# when run from source, make the project root importable (src.data...)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data import Repository, get_db_path  # noqa: E402
from src.data.database import bundled_db_path  # noqa: E402


def main() -> int:
    """Print the database path and the main row counts. Returns the process exit code."""
    try:
        repo = Repository()  # runs init_db(): in the .exe copies the bundled DB on first run
        print(f"frozen      : {getattr(sys, 'frozen', False)}")
        print(f"bundled db  : {bundled_db_path()}")
        print(f"database    : {get_db_path()}")
        for table in ("exchange", "instrument", "price"):
            print(f"{table:12}: {repo.count_rows(table)}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
