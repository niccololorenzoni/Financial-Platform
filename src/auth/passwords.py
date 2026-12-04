"""Password hashing with bcrypt: the password itself is never stored."""
import bcrypt

MIN_LENGTH = 12   # characters
MAX_BYTES = 72    # bcrypt ignores what comes after: longer passwords are refused
ROUNDS = 12       # cost of the hash: higher = slower to guess


def validate_password(password: str) -> None:
    """Raise ValueError if the password cannot be accepted."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"The password must have at least {MIN_LENGTH} characters.")
    if len(password.encode()) > MAX_BYTES:
        raise ValueError(f"The password must not exceed {MAX_BYTES} bytes.")


def hash_password(password: str) -> str:
    """Hash of a valid password, with a random salt inside."""
    validate_password(password)
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(ROUNDS)).decode()


def check_password(password: str, password_hash: str) -> bool:
    """True if the password matches the hash."""
    if len(password.encode()) > MAX_BYTES:
        return False
    return bcrypt.checkpw(password.encode(), password_hash.encode())
