"""Authentication: username + password, then a one-time code (OTP).

    passwords.py   hashing of the passwords (bcrypt)
    otp.py         one-time codes (TOTP) and their QR code
    store.py       users.db: the only file that runs SQL for users and sessions
    service.py     the login rules (attempts, lock, sessions)
    commands.py    the user commands of manage.py
    web.py         login pages (Flask) and protection of the application

Nothing here depends on Dash, so the web and the desktop application share it.
"""
from src.auth.web import init_auth

__all__ = ["init_auth"]
