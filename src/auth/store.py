"""users.db: users and sessions. The only file that runs SQL for the authentication.

A separate file, next to platform.db: a login never changes the market database,
and password hashes and OTP secrets never go on git (data/*.db* is ignored).

It uses get_connection() and not Repository / init_db(): in the executable init_db()
would copy the whole market database into users.db.
Times are seconds since 1970 (integers).
"""
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional
import sqlite3

from src.data.database import get_connection, get_db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY,
    username            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash       TEXT NOT NULL,
    totp_secret         TEXT NOT NULL,
    totp_confirmed_at   INTEGER,                    -- first correct code
    role                TEXT NOT NULL DEFAULT 'user',
    is_active           INTEGER NOT NULL DEFAULT 1,
    failed_attempts     INTEGER NOT NULL DEFAULT 0,
    locked_until        INTEGER NOT NULL DEFAULT 0,
    last_totp_step      INTEGER NOT NULL DEFAULT 0, -- a code cannot be used twice
    created_at          INTEGER NOT NULL,
    last_login_at       INTEGER,
    password_changed_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,                    -- the token itself is only in the cookie
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
"""


def users_db_path() -> Path:
    """users.db, in the folder of platform.db."""
    return get_db_path().parent / "users.db"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Connection to users.db, with the tables created if missing."""
    with get_connection(users_db_path()) as conn:
        conn.executescript(SCHEMA)
        yield conn


def _one(sql: str, params: tuple) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def _write(sql: str, params: tuple) -> int:
    """Run one write and return the number of rows changed."""
    with connect() as conn:
        return conn.execute(sql, params).rowcount


# ------------------------------------------------------------------ users
def count_users() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def get_user(username: str) -> Optional[dict]:
    return _one("SELECT * FROM users WHERE username = ?", (username,))


def get_user_by_id(user_id: int) -> Optional[dict]:
    return _one("SELECT * FROM users WHERE id = ?", (user_id,))


def add_user(username: str, password_hash: str, totp_secret: str, role: str, now: int) -> bool:
    """False if the username already exists."""
    return _write(
        """INSERT OR IGNORE INTO users
           (username, password_hash, totp_secret, role, created_at, password_changed_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (username, password_hash, totp_secret, role, now, now)) == 1


def add_failure(user_id: int, max_attempts: int, locked_until: int) -> None:
    """Count a wrong password or code; at max_attempts lock the user and start again from 0."""
    _write(
        """UPDATE users SET
               locked_until = CASE WHEN failed_attempts + 1 >= ? THEN ? ELSE locked_until END,
               failed_attempts = CASE WHEN failed_attempts + 1 >= ? THEN 0
                                      ELSE failed_attempts + 1 END
           WHERE id = ?""",
        (max_attempts, locked_until, max_attempts, user_id))


def use_totp_step(user_id: int, step: int) -> bool:
    """Mark a code as used. False if it (or a later one) was already used."""
    return _write("UPDATE users SET last_totp_step = ? WHERE id = ? AND last_totp_step < ?",
                  (step, user_id, step)) == 1


def record_login(user_id: int, now: int) -> None:
    _write(
        """UPDATE users SET failed_attempts = 0, last_login_at = ?,
               totp_confirmed_at = COALESCE(totp_confirmed_at, ?)
           WHERE id = ?""", (now, now, user_id))


def set_totp_secret(user_id: int, secret: str) -> None:
    _write("""UPDATE users SET totp_secret = ?, totp_confirmed_at = NULL, last_totp_step = 0
              WHERE id = ?""", (secret, user_id))


def unlock(user_id: int) -> None:
    _write("UPDATE users SET failed_attempts = 0, locked_until = 0 WHERE id = ?", (user_id,))


# --------------------------------------------------------------- sessions
def add_session(token_hash: str, user_id: int, now: int, expires_at: int) -> None:
    _write("DELETE FROM sessions WHERE expires_at <= ?", (now,))
    _write("INSERT INTO sessions VALUES (?, ?, ?, ?)", (token_hash, user_id, now, expires_at))


def get_session_user(token_hash: str, now: int) -> Optional[dict]:
    """Active user of a session that has not expired."""
    return _one(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1""",
        (token_hash, now))


def delete_session(token_hash: str) -> None:
    _write("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def delete_user_sessions(user_id: int) -> None:
    _write("DELETE FROM sessions WHERE user_id = ?", (user_id,))
