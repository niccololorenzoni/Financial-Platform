"""Authentication: username + password, then a one-time code (OTP).

    passwords.py   hashing of the passwords (bcrypt)
    otp.py         one-time codes (TOTP) and their QR code
    store.py       users.db: the only file that runs SQL for users and sessions
    service.py     the login rules (attempts, lock, sessions)
    commands.py    the user commands of manage.py
    web.py         login pages (Flask) and protection of the application

Nothing here depends on Dash, so the web and the desktop application share it.
"""
from src.auth.web import init_auth  # >> Importa init_auth da web.py, così app.py può scrivere "from src.auth import init_auth"; come dice la docstring, il pacchetto auth non dipende da Dash, quindi web e app desktop condividono lo stesso login.

__all__ = ["init_auth"]  # >> __all__ dice che il solo nome pubblico del pacchetto è init_auth: è l'unica cosa di cui il resto dell'app ha bisogno per proteggere le pagine.
