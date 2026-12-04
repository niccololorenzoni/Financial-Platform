"""One-time codes (TOTP), as in Google / Microsoft Authenticator."""
import hmac
from pathlib import Path
from typing import Optional

import pyotp
import segno

from src.config import APP_NAME

STEP_SECONDS = 30   # a code changes every 30 seconds
DIGITS = 6


def new_secret() -> str:
    """Random secret shared with the authenticator app."""
    return pyotp.random_base32()


def validate_secret(secret: str) -> None:
    """Raise ValueError if the secret is not valid (base32, at least 16 characters)."""
    if len(secret) < 16:
        raise ValueError("The OTP secret is too short.")
    try:
        pyotp.TOTP(secret).now()
    except ValueError:
        raise ValueError("The OTP secret is not valid base32.") from None


def otp_uri(username: str, secret: str) -> str:
    """Address contained in the QR code."""
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=APP_NAME)


def save_qr(username: str, secret: str, path: Path) -> None:
    """Save the QR code as a PNG image (it contains the secret: keep it private)."""
    segno.make(otp_uri(username, secret)).save(str(path), scale=8)


def qr_data_uri(username: str, secret: str) -> str:
    """QR code as an inline SVG image for a web page: nothing is written to disk."""
    return segno.make(otp_uri(username, secret)).svg_data_uri(scale=6, border=2)


def matching_step(secret: str, code: str, now: int) -> Optional[int]:
    """Time step of a correct code, None if the code is wrong.

    The previous and the next code are accepted too, for small clock differences.
    """
    if len(code) != DIGITS or not code.isascii() or not code.isdigit():
        return None
    totp = pyotp.TOTP(secret)
    current = now // STEP_SECONDS
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):
            return step
    return None
