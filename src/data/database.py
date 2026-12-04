"""SQLite connection helpers. The DB path also works inside a PyInstaller build."""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from src.config import BASE_DIR   # importing config also loads .env (DB_PATH, DATABASE_URL)

from .models import MIGRATION_COLUMNS, SCHEMA_SQL

log = logging.getLogger(__name__)


def get_db_path() -> Path:
    """Return the DB file path (env DB_PATH / DATABASE_URL, else a default)."""
    frozen = getattr(sys, "frozen", False)
    # In the .exe the code folder is read-only/temporary: use a user folder.
    base = Path.home() / ".financial_platform" if frozen else BASE_DIR

    raw = os.getenv("DB_PATH")
    if not raw:
        url = os.getenv("DATABASE_URL", "")
        if url.startswith("sqlite:///"):
            raw = url[len("sqlite:///"):]

    if raw:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = base / path
    else:
        path = base / "data" / "platform.db"

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Open a connection; commit on success, rollback on error, always close."""
    path = Path(db_path) if db_path else get_db_path()
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def bundled_db_path() -> Optional[Path]:
    """Path of the database shipped inside the PyInstaller package, or None in development."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if not getattr(sys, "frozen", False) or bundle_dir is None:
        return None
    return Path(bundle_dir) / "data" / "platform.db"


def install_bundled_db(path: Path) -> bool:
    """Executable only: copy the bundled database to `path` if the user has no database yet.

    Returns True if the user must start from an EMPTY database (frozen, no user DB and no
    bundled DB, or copy failed), so the caller seeds the defaults. In development, or when
    the user database already exists, nothing happens and False is returned.
    """
    source = bundled_db_path()
    if source is None or path.exists():
        return False
    if not source.is_file():
        log.warning("Bundled database not found (%s): starting from an empty one", source)
        return True
    temp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, temp)
        temp.replace(path)  # rename at the end: never leave a half-copied database
        log.info("Database installed from the package: %s", path)
        return False
    except OSError as exc:
        log.warning("Cannot copy the bundled database to %s: %s", path, exc)
        temp.unlink(missing_ok=True)
        return True


def init_db(db_path: Optional[Path] = None) -> Path:
    """Create all tables if missing (safe to call many times).

    In the executable the first run copies the bundled, already populated database.
    """
    path = Path(db_path) if db_path else get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)  # also for explicit paths
    needs_seed = install_bundled_db(path)
    with get_connection(path) as conn:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.Error:
            pass
        conn.executescript(SCHEMA_SQL)
        _add_missing_columns(conn)
    if needs_seed:
        # imported here to avoid a circular import (seed -> repository -> database);
        # Repository() calls init_db() again, but the file now exists: no recursion.
        from .repository import Repository
        from .seed import seed_defaults

        try:
            seed_defaults(Repository(path))
        except Exception as exc:  # noqa: BLE001  (an empty DB is still usable)
            log.warning("Seeding the empty database failed: %s", exc)
    return path


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    """Upgrade an old database: add the columns of MIGRATION_COLUMNS that do not exist yet.

    ALTER TABLE ADD COLUMN keeps all existing rows (new column = its DEFAULT or NULL).
    A failure is logged and never stops the application.
    """
    for table, column, definition in MIGRATION_COLUMNS:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column in existing:
            continue
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            log.info("Database upgraded: added %s.%s", table, column)
        except sqlite3.Error as exc:
            log.warning("Cannot add column %s.%s: %s", table, column, exc)

MAIN_TABLES = ("exchange", "instrument", "price", "dividend", "fundamental", "users")


def finalize_db(db_path: Optional[Path] = None) -> dict:
    """Prepare the database file for distribution (e.g. before building the .exe).

    Folds the WAL journal into the main file, checks integrity, compacts it (VACUUM),
    updates the query statistics (ANALYZE) and
    returns a summary: path, size_mb, integrity, counts (rows of MAIN_TABLES),
    price_min_date, price_max_date, instruments_without_prices, error, ok.
    Never raises: a missing or broken database is reported in "error" (ok = False).
    The database is never created here.
    """
    path = Path(db_path) if db_path else get_db_path()
    result: dict = {"path": str(path), "size_mb": None, "integrity": None, "counts": {},
                    "price_min_date": None, "price_max_date": None,
                    "instruments_without_prices": None, "error": None, "ok": False}
    if not path.is_file():
        result["error"] = "database file not found"
        return result
    try:
        # autocommit mode: VACUUM cannot run inside a transaction
        conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            result["integrity"] = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            conn.execute("VACUUM")
            conn.execute("ANALYZE")      # statistics that help SQLite choose fast query plans
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # VACUUM writes to the WAL too
            for table in MAIN_TABLES:  # fixed names, not user input
                result["counts"][table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            result["price_min_date"], result["price_max_date"] = conn.execute(
                "SELECT MIN(date), MAX(date) FROM price").fetchone()
            result["instruments_without_prices"] = conn.execute(
                """SELECT COUNT(*) FROM instrument i
                   WHERE NOT EXISTS (SELECT 1 FROM price p WHERE p.instrument_id = i.id)"""
            ).fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as exc:  # e.g. empty file without tables, corrupted file
        result["error"] = str(exc)
    result["size_mb"] = round(path.stat().st_size / 1_048_576, 2)
    result["ok"] = (result["error"] is None and result["integrity"] == "ok"
                    and result["counts"].get("price", 0) > 0)
    return result
