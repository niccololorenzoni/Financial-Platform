"""The login rules: password, one-time code, lock after errors, sessions.

Login:  check_credentials()  ->  check_otp()  ->  create_session()
Every function returns None when the answer is "no", without saying why: the reason
(wrong password, unknown or locked user...) must not reach the page.
"""
import hashlib
import secrets
import time
from typing import Optional

from src.auth import otp, store
from src.auth.passwords import check_password, hash_password, validate_password

ROLES = ("user", "admin")
MAX_ATTEMPTS = 5                  # wrong passwords or codes before the lock
LOCK_SECONDS = 15 * 60
PENDING_SECONDS = 5 * 60          # time to type the code after the password
SESSION_SECONDS = 8 * 60 * 60

# checked when the user does not exist, so that the answer takes the same time
_FAKE_HASH = hash_password(secrets.token_urlsafe(16))


def now() -> int:
    return int(time.time())


def _can_try(user: Optional[dict]) -> bool:
    return bool(user) and bool(user["is_active"]) and user["locked_until"] <= now()


def _add_failure(user: dict) -> None:
    store.add_failure(user["id"], MAX_ATTEMPTS, now() + LOCK_SECONDS)


# ------------------------------------------------------------------ login
def check_credentials(username: str, password: str) -> Optional[dict]:
    """First step: the user if username and password are right."""
    user = store.get_user(username.strip())
    password_ok = check_password(password, user["password_hash"] if user else _FAKE_HASH)
    if not _can_try(user):
        return None
    if not password_ok:
        _add_failure(user)
        return None
    return user        # the errors are reset only after the code, see check_otp()


def check_otp(user_id: int, code: str) -> Optional[dict]:
    """Second step: the user if the code is right and was never used."""
    user = store.get_user_by_id(user_id)
    if not _can_try(user):
        return None
    step = otp.matching_step(user["totp_secret"], code.replace(" ", ""), now())
    if step is None or not store.use_totp_step(user_id, step):
        _add_failure(user)
        return None
    store.record_login(user_id, now())
    return user


def pending_expired(password_ok_at: int) -> bool:
    """True if too much time has passed between the password and the code."""
    return now() - password_ok_at > PENDING_SECONDS


# --------------------------------------------------------------- sessions
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:
    """New session: the token goes in the cookie, only its hash in the database."""
    token = secrets.token_urlsafe(32)
    store.add_session(_hash_token(token), user_id, now(), now() + SESSION_SECONDS)
    return token


def session_user(token: Optional[str]) -> Optional[dict]:
    """User of a session, None if it is missing, expired or closed."""
    return store.get_session_user(_hash_token(token), now()) if token else None


def end_session(token: Optional[str]) -> None:
    if token:
        store.delete_session(_hash_token(token))


# ---------------------------------------------------- administration (manage.py)
def _existing_user(username: str) -> dict:
    user = store.get_user(username.strip())
    if user is None:
        raise ValueError(f"User not found: {username}")
    return user


def create_user(username: str, password: str, role: str = "user",
                secret: Optional[str] = None) -> str:
    """Create a user and return the OTP secret to put in the QR code."""
    username = username.strip()
    if not username:
        raise ValueError("The username is empty.")
    if role not in ROLES:
        raise ValueError(f"The role must be one of {ROLES}.")
    secret = secret or otp.new_secret()
    otp.validate_secret(secret)
    if not store.add_user(username, hash_password(password), secret, role, now()):
        raise ValueError(f"The user already exists: {username}")
    return secret


# --------------------------------------- first start of the desktop application (setup)
def check_new_account(username: str, password: str, repeated: str) -> None:
    """Raise ValueError (with a message for the user) if the account cannot be created."""
    if not username.strip():
        raise ValueError("The username is empty.")
    if password != repeated:
        raise ValueError("The two passwords are different.")
    validate_password(password)


def create_first_user(username: str, password: str, secret: str, code: str) -> Optional[dict]:
    """Create the first user (admin) ONLY if the code proves that the app was set up.

    The account is created after a correct code: a user who closes the window before
    scanning the QR code is never locked out of an account without a working OTP.
    """
    step = otp.matching_step(secret, code.replace(" ", ""), now())
    if step is None:
        return None
    create_user(username, password, "admin", secret)
    user = store.get_user(username.strip())
    store.use_totp_step(user["id"], step)       # this code cannot be used again
    store.record_login(user["id"], now())
    return user


def reset_otp(username: str) -> str:
    """New OTP secret; the open sessions of the user are closed."""
    user = _existing_user(username)
    secret = otp.new_secret()
    store.set_totp_secret(user["id"], secret)
    store.delete_user_sessions(user["id"])
    return secret


def unlock(username: str) -> None:
    store.unlock(_existing_user(username)["id"])
