"""Login pages (plain Flask) and protection of the whole application.

init_auth(server) is called once, with the Flask server of the Dash app:
    /login   username + password
    /otp     one-time code
    /logout  closes the session on the server
    /setup   desktop application only, first start: creates the first account
Everything else (pages, callbacks, layout, data) needs a complete session.
"""
import hmac
import logging
import os
import secrets
import sys
import time
from functools import wraps
from typing import Callable

from flask import (Blueprint, Flask, Response, abort, g, redirect, render_template, request,
                   session)

# imported as totp: this file also has a page function called otp() (the /otp page)
from src.auth import otp as totp, service, store
from src.config import APP_NAME

log = logging.getLogger(__name__)
auth = Blueprint("auth", __name__, template_folder="templates", static_folder="static",
                 static_url_path="/auth/static")

PUBLIC_PAGES = ("/login", "/otp", "/logout", "/setup")
PUBLIC_FILES = ("/assets/", "/auth/static/")    # style, logo: no data
MIN_KEY_LENGTH = 32

# one message for every reason: it must not reveal which usernames exist
LOGIN_ERROR = "Invalid credentials, or account temporarily locked."
OTP_ERROR = "Invalid code, or account temporarily locked. A code can be used only once."
EXPIRED = "The page has expired. Please try again."
SETUP_CODE_ERROR = "Wrong code: check the time of the phone and try again."

# first start of the desktop app: accounts waiting for their first code, kept ONLY in the
# memory of this process (never in a cookie). Key = random token stored in the session.
_pending_setups: dict = {}


# --------------------------------------------------------------- settings
def auth_enabled() -> bool:
    """Only AUTH_ENABLED=false switches the login off, and never in the executable."""
    value = os.environ.get("AUTH_ENABLED", "true").strip().lower()
    return value != "false" or getattr(sys, "frozen", False)


def secret_key() -> str:
    """Key that signs the cookies: SECRET_KEY, or a local file created at the first start."""
    key = os.environ.get("SECRET_KEY", "")
    if len(key) >= MIN_KEY_LENGTH:              # too short (e.g. "change-me"): ignored
        return key
    path = store.users_db_path().parent / "secret.key"
    try:
        with open(path, "x", encoding="utf-8") as file:
            file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8")


def init_auth(server: Flask) -> None:
    """Protect every page of the Flask server."""
    if not auth_enabled():
        log.warning("AUTH_ENABLED=false: the login is OFF. Use it only for development.")
        return
    server.secret_key = secret_key()
    server.config.update(
        SESSION_COOKIE_NAME="farsight_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",  # HTTPS
    )
    server.register_blueprint(auth)
    server.before_request(require_login)
    server.after_request(add_logout_button)
    server.after_request(add_headers)


# ------------------------------------------------------------- protection
def _is_public() -> bool:
    return request.path in PUBLIC_PAGES or request.path.startswith(PUBLIC_FILES)


def setup_allowed() -> bool:
    """True only in the executable and only while no account exists (first start).

    Never on the web: there the first visitor could take the first account.
    """
    return getattr(sys, "frozen", False) and store.count_users() == 0


def require_login():
    """Runs before EVERY request: without a session, nothing but the login is visible."""
    g.user = service.session_user(session.get("token"))
    if g.user or _is_public():
        return None
    if request.path.startswith("/_"):           # Dash callbacks and layout
        return Response("Login required", status=401)
    return redirect("/setup" if setup_allowed() else "/login")


def require_role(role: str) -> Callable:
    """Decorator of a Flask page: only users with this role can open it."""
    def decorator(page: Callable) -> Callable:
        @wraps(page)
        def wrapper(*args, **kwargs):
            if not g.user or g.user["role"] != role:
                abort(403)
            return page(*args, **kwargs)
        return wrapper
    return decorator


def add_logout_button(response: Response) -> Response:
    """Add the logout button to the pages of the dashboard (home.py is not changed)."""
    user = g.get("user")
    if user and not _is_public() and response.mimetype == "text/html" \
            and response.status_code == 200:
        button = render_template("logout.html", username=user["username"], csrf=csrf_token())
        response.set_data(response.get_data(as_text=True).replace("</body>", button + "</body>"))
    return response


def add_headers(response: Response) -> Response:
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if response.mimetype in ("text/html", "application/json"):
        response.headers["Cache-Control"] = "no-store"    # nothing visible after the logout
    return response


# ------------------------------------------------------------------- CSRF
def csrf_token() -> str:
    """Token of the forms: another website cannot know it."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def csrf_is_valid() -> bool:
    expected, received = session.get("csrf", ""), request.form.get("csrf", "")
    return bool(expected) and hmac.compare_digest(expected.encode(), received.encode())


# ------------------------------------------------------------------ pages
def _page(template: str, error: str = "", status: int = 200):
    return render_template(template, app_name=APP_NAME, csrf=csrf_token(), error=error), status


@auth.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect("/")
    if setup_allowed():                         # first start of the desktop app
        return redirect("/setup")
    if request.method == "GET":
        return _page("login.html")
    if not csrf_is_valid():
        return _page("login.html", EXPIRED, 400)
    user = service.check_credentials(request.form.get("username", ""),
                                     request.form.get("password", ""))
    if user is None:
        return _page("login.html", LOGIN_ERROR, 401)
    session.clear()
    session["pending_id"], session["password_ok_at"] = user["id"], service.now()
    return redirect("/otp")


@auth.route("/otp", methods=["GET", "POST"])
def otp():
    if g.user:
        return redirect("/")
    if "pending_id" not in session or service.pending_expired(session["password_ok_at"]):
        session.clear()
        return redirect("/login")
    if request.method == "GET":
        return _page("otp.html")
    if not csrf_is_valid():
        return _page("otp.html", EXPIRED, 400)
    user = service.check_otp(session["pending_id"], request.form.get("code", ""))
    if user is None:
        return _page("otp.html", OTP_ERROR, 401)
    session.clear()
    session["token"] = service.create_session(user["id"])
    return redirect("/")


@auth.route("/logout", methods=["GET", "POST"])
def logout():
    if request.method == "GET":                 # a link cannot log out
        return redirect("/")
    if not csrf_is_valid():
        abort(400)
    service.end_session(session.get("token"))
    session.clear()
    return redirect("/login")


@auth.route("/setup", methods=["GET", "POST"])
def setup():
    """First start of the desktop app: step 1 username + password, step 2 QR code + code."""
    if g.user:
        return redirect("/")
    if not setup_allowed():
        return redirect("/login")
    if request.method == "GET":
        return _page("setup.html")
    if not csrf_is_valid():
        return _page("setup.html", EXPIRED, 400)
    if "code" in request.form:
        return _setup_confirm()
    return _setup_account()


def _setup_account():
    """Step 1: check username and password, then show the QR code of a new secret."""
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    try:
        service.check_new_account(username, password, request.form.get("repeat", ""))
    except ValueError as error:
        return _page("setup.html", str(error), 400)
    token, secret = secrets.token_urlsafe(16), totp.new_secret()
    _pending_setups.clear()                     # one account at a time
    _pending_setups[token] = {"username": username, "password": password, "secret": secret,
                              "expires": time.time() + 10 * 60}
    session["setup"] = token
    return _setup_qr(_pending_setups[token])


def _setup_qr(pending: dict, error: str = "", status: int = 200):
    return render_template("setup.html", app_name=APP_NAME, csrf=csrf_token(), error=error,
                           step=2, username=pending["username"], secret=pending["secret"],
                           qr=totp.qr_data_uri(pending["username"], pending["secret"])), status


def _setup_confirm():
    """Step 2: the first correct code creates the account and opens the session."""
    pending = _pending_setups.get(session.get("setup", ""))
    if pending is None or pending["expires"] < time.time():
        _pending_setups.clear()
        return _page("setup.html", EXPIRED, 400)
    user = service.create_first_user(pending["username"], pending["password"],
                                     pending["secret"], request.form.get("code", ""))
    if user is None:
        return _setup_qr(pending, SETUP_CODE_ERROR, 401)
    _pending_setups.clear()                     # the password leaves the memory
    session.clear()
    session["token"] = service.create_session(user["id"])
    return redirect("/")
