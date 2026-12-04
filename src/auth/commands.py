"""User commands of manage.py. Passwords and OTP secrets are never printed."""
import getpass
import os
import re
import secrets
from pathlib import Path

from dotenv import set_key

from src.auth import otp, service, store
from src.config import BASE_DIR

ENV_FILE = BASE_DIR / ".env"
DEMO_USERNAME = "demo"


def _save_qr(username: str, secret: str) -> Path:
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", username)
    path = store.users_db_path().parent / f"qr_{safe_name}.png"
    otp.save_qr(username, secret, path)
    return path


def create_user(username: str, role: str) -> None:
    """Ask the password twice (hidden) and create the user."""
    password = getpass.getpass("Password (at least 12 characters): ")
    if getpass.getpass("Repeat the password: ") != password:
        raise ValueError("The two passwords are different.")
    secret = service.create_user(username, password, role)
    print(f"User created: {username} ({role})")
    print(f"Scan this QR code, then delete it: {_save_qr(username, secret)}")


def reset_otp(username: str) -> None:
    secret = service.reset_otp(username)
    print(f"New OTP for {username}: the old codes no longer work.")
    print(f"Scan this QR code, then delete it: {_save_qr(username, secret)}")


def unlock(username: str) -> None:
    service.unlock(username)
    print(f"User unlocked: {username}")


def _value_from_env(key: str, new_value: str) -> str:
    """Value of .env; if it is missing, new_value is written there."""
    value = os.environ.get(key)
    if not value:
        value = new_value
        set_key(str(ENV_FILE), key, value)
    return value


def create_demo() -> None:
    """Demo user: the same password and OTP on every PC that has the same .env."""
    if store.get_user(DEMO_USERNAME):
        raise ValueError("The demo user already exists.")
    password = _value_from_env("DEMO_PASSWORD", secrets.token_urlsafe(16))
    secret = _value_from_env("DEMO_OTP_SECRET", otp.new_secret())
    service.create_user(DEMO_USERNAME, password, "user", secret)
    print(f"User created: {DEMO_USERNAME}")
    print(f"Password and OTP secret: {ENV_FILE}")
    print(f"QR code: {_save_qr(DEMO_USERNAME, secret)}")
