import re
import sys
from types import SimpleNamespace

import pyotp
import pytest
from dash import Dash, Input, Output, html
from flask import Flask

from src.auth import init_auth, passwords, service, store, web

PASSWORD = "correct horse battery"


@pytest.fixture()
def clock(tmp_path, monkeypatch):
    """Temporary users.db, fast hashes, a clock moved by the tests, no settings."""
    clock = SimpleNamespace(now=1_800_000_000)
    monkeypatch.setattr(store, "users_db_path", lambda: tmp_path / "users.db")
    monkeypatch.setattr(service, "now", lambda: clock.now)
    monkeypatch.setattr(passwords, "ROUNDS", 4)
    for key in ("AUTH_ENABLED", "SECRET_KEY", "COOKIE_SECURE"):
        monkeypatch.delenv(key, raising=False)
    return clock


@pytest.fixture()
def server(clock):
    """Small Dash app with one callback, protected as the real one."""
    app = Dash("test_app")
    init_auth(app.server)
    app.layout = html.Div([html.Div(id="in"), html.Div(id="out")])

    @app.callback(Output("out", "children"), Input("in", "children"))
    def secret_data(_value):
        return "SECRET DATA"

    @app.server.route("/admin-page")
    @web.require_role("admin")
    def admin_page():
        return "admin only"

    return app.server


@pytest.fixture()
def secret(clock):
    return service.create_user("dario", PASSWORD)


@pytest.fixture()
def client(server):
    return server.test_client()


CALLBACK = {"output": "out.children", "outputs": {"id": "out", "property": "children"},
            "inputs": [{"id": "in", "property": "children", "value": None}],
            "changedPropIds": []}


def csrf_of(page):
    return re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)


def send_password(client, username="dario", password=PASSWORD):
    data = {"csrf": csrf_of(client.get("/login")), "username": username, "password": password}
    return client.post("/login", data=data)


def send_code(client, code):
    return client.post("/otp", data={"csrf": csrf_of(client.get("/otp")), "code": code})


def sign_in(client, secret, clock):
    send_password(client)
    return send_code(client, pyotp.TOTP(secret).at(clock.now))


def logout(client):
    return client.post("/logout", data={"csrf": csrf_of(client.get("/"))})


# ------------------------------------------------------- without a session
@pytest.mark.parametrize("path", ["/", "/market/BIT", "/portfolio", "/anything", "/admin-page",
                                  "/login/", "//", "/assets", "/LOGIN"])
def test_pages_go_to_the_login(client, path):
    answer = client.get(path)
    assert answer.status_code == 302 and answer.headers["Location"] == "/login"


@pytest.mark.parametrize("path", ["/_dash-layout", "/_dash-dependencies", "/_reload-hash",
                                  "/_dash-component-suites/dash/deps/react.js"])
def test_dash_addresses_answer_401(client, path):
    assert client.get(path).status_code == 401


def test_callbacks_answer_401(client):
    answer = client.post("/_dash-update-component", json=CALLBACK)
    assert answer.status_code == 401 and b"SECRET" not in answer.data


def test_every_route_is_closed_except_the_public_ones(server):
    """No forgotten address: all the routes of the server are tried one by one."""
    for rule in server.url_map.iter_rules():
        path = re.sub(r"<[^>]+>", "x", rule.rule)
        if path in web.PUBLIC_PAGES or path.startswith(web.PUBLIC_FILES):
            continue
        for method in rule.methods - {"OPTIONS"}:
            assert server.test_client().open(path, method=method).status_code in (302, 401), path


def test_login_pages_are_open(client):
    page = client.get("/login").get_data(as_text=True)
    assert "Sign in" in page and "/assets/style.css" in page and "Logout" not in page
    assert client.get("/auth/static/auth.css").status_code == 200
    assert client.get("/otp").headers["Location"] == "/login"       # password first
    assert client.get("/logout").status_code == 302                 # not the Dash page


# -------------------------------------------------------------------- login
def test_complete_login(client, secret, clock):
    assert send_password(client).headers["Location"] == "/otp"
    assert client.get("/").status_code == 302                       # password is not enough
    assert client.post("/_dash-update-component", json=CALLBACK).status_code == 401
    assert send_code(client, pyotp.TOTP(secret).at(clock.now)).headers["Location"] == "/"
    page = client.get("/").get_data(as_text=True)
    assert 'action="/logout"' in page and "session.js" in page
    answer = client.post("/_dash-update-component", json=CALLBACK)
    assert answer.status_code == 200 and b"SECRET DATA" in answer.data
    for path in ("/login", "/otp"):
        assert client.get(path).headers["Location"] == "/"          # already inside


def test_same_answer_for_every_wrong_login(client, secret, clock):
    for _ in range(5):
        send_password(client, "locked", "x")
    service.create_user("locked", PASSWORD)
    for _ in range(5):
        send_password(client, "locked", "wrong password")
    answers = [send_password(client, "nobody"), send_password(client, "dario", "wrong password"),
               send_password(client, "locked", PASSWORD)]
    texts = {re.sub(r'value="[^"]+"', "", a.get_data(as_text=True)) for a in answers}
    assert {a.status_code for a in answers} == {401} and len(texts) == 1
    assert web.LOGIN_ERROR in texts.pop()


def test_wrong_code_and_reused_code(client, server, secret, clock):
    send_password(client)
    assert send_code(client, "abc").status_code == 401
    assert client.get("/").status_code == 302
    assert send_code(client, pyotp.TOTP(secret).at(clock.now)).status_code == 302
    other = server.test_client()
    assert sign_in(other, secret, clock).status_code == 401          # same code again


def test_otp_page_expires(client, secret, clock):
    send_password(client)
    clock.now += service.PENDING_SECONDS + 1
    assert client.get("/otp").headers["Location"] == "/login"


def test_session_expires(client, secret, clock):
    sign_in(client, secret, clock)
    clock.now += service.SESSION_SECONDS
    assert client.get("/").status_code == 302
    assert client.post("/_dash-update-component", json=CALLBACK).status_code == 401


def test_logout_cancels_a_stolen_cookie(client, server, secret, clock):
    sign_in(client, secret, clock)
    stolen = client.get_cookie("farsight_session").value
    assert logout(client).headers["Location"] == "/login"
    thief = server.test_client()
    thief.set_cookie("farsight_session", stolen)
    assert client.get("/").status_code == 302 and thief.get("/").status_code == 302


# ------------------------------------------------------------------ cookies
def test_csrf_is_required(client, secret, clock):
    assert client.post("/login", data={"username": "dario", "password": PASSWORD}).status_code == 400
    send_password(client)
    code = pyotp.TOTP(secret).at(clock.now)
    assert client.post("/otp", data={"code": code, "csrf": "wrong"}).status_code == 400
    assert send_code(client, code).status_code == 302
    assert client.post("/logout", data={"csrf": "è"}).status_code == 400
    assert client.get("/").status_code == 200                        # still inside
    assert client.get("/logout").headers["Location"] == "/"          # a link cannot log out
    assert client.get("/").status_code == 200


def test_cookie_and_headers(client, secret, clock):
    answer = send_password(client)
    cookie = answer.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" not in cookie
    assert answer.headers["X-Frame-Options"] == "DENY"
    assert client.get("/login").headers["Cache-Control"] == "no-store"


def test_secure_cookie_with_https(clock, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    server = Flask("x")
    init_auth(server)
    assert server.config["SESSION_COOKIE_SECURE"] is True


def test_forged_cookie_is_refused(server, secret):
    attacker = Flask("attacker")
    attacker.secret_key = "change-me"
    signer = attacker.session_interface.get_signing_serializer(attacker)
    client = server.test_client()
    client.set_cookie("farsight_session", signer.dumps({"pending_id": 1, "password_ok_at": 9**10}))
    assert client.get("/otp").headers["Location"] == "/login"


# ----------------------------------------------------------------- settings
def test_secret_key(clock, monkeypatch):
    path = store.users_db_path().parent / "secret.key"
    monkeypatch.setenv("SECRET_KEY", "change-me")                    # too short: ignored
    key = web.secret_key()
    assert len(key) == 64 and path.read_text() == key == web.secret_key()
    monkeypatch.setenv("SECRET_KEY", "k" * 40)
    assert web.secret_key() == "k" * 40


@pytest.mark.parametrize("value, enabled", [("true", True), ("false", False), (" FALSE ", False),
                                            ("", True), ("0", True), ("flase", True)])
def test_auth_enabled(clock, monkeypatch, value, enabled):
    monkeypatch.setenv("AUTH_ENABLED", value)
    assert web.auth_enabled() is enabled
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert web.auth_enabled() is True                                # always on in the .exe


def test_login_can_be_switched_off(clock, monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "false")
    server = Flask("open")
    server.add_url_rule("/", view_func=lambda: "page")
    init_auth(server)
    assert server.test_client().get("/").data == b"page"


def test_require_role(client, server, secret, clock):
    sign_in(client, secret, clock)
    assert client.get("/admin-page").status_code == 403
    admin_secret = service.create_user("boss", PASSWORD, "admin")
    boss = server.test_client()
    send_password(boss, "boss")
    send_code(boss, pyotp.TOTP(admin_secret).at(clock.now))
    assert boss.get("/admin-page").status_code == 200


# ------------------------------------------- first start of the desktop app (setup)
@pytest.fixture()
def desktop(server, monkeypatch):
    """The same protected app, running as the executable (sys.frozen), with no account."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    return server.test_client()


def send_account(client, username="claudio", password=PASSWORD, repeat=PASSWORD):
    data = {"csrf": csrf_of(client.get("/setup")), "username": username,
            "password": password, "repeat": repeat}
    return client.post("/setup", data=data)


def secret_of(page):
    return re.search(r"<code>([A-Z2-7]+)</code>", page.get_data(as_text=True)).group(1)


def test_setup_is_never_open_on_the_web(client):
    assert client.get("/setup").headers["Location"] == "/login"


def test_first_start_goes_to_the_setup(desktop):
    assert desktop.get("/").headers["Location"] == "/setup"
    assert desktop.get("/login").headers["Location"] == "/setup"
    assert desktop.post("/_dash-update-component", json=CALLBACK).status_code == 401


def test_setup_creates_the_admin_with_a_working_code(desktop, clock):
    page = send_account(desktop)
    assert page.status_code == 200 and "data:image/svg+xml" in page.get_data(as_text=True)
    assert store.count_users() == 0                         # not before the first code
    code = pyotp.TOTP(secret_of(page)).at(clock.now)
    answer = desktop.post("/setup", data={"csrf": csrf_of(page), "code": code})
    assert answer.headers["Location"] == "/"
    assert desktop.post("/_dash-update-component", json=CALLBACK).status_code == 200
    assert store.get_user("claudio")["role"] == "admin"
    assert desktop.get("/setup").status_code == 302         # closed for ever


def test_setup_refuses_wrong_code_and_bad_passwords(desktop):
    page = send_account(desktop)
    answer = desktop.post("/setup", data={"csrf": csrf_of(page), "code": "000000"})
    assert answer.status_code == 401 and store.count_users() == 0
    assert send_account(desktop, repeat="another password!").status_code == 400
    assert send_account(desktop, password="short", repeat="short").status_code == 400


def test_setup_is_closed_once_an_account_exists(desktop, secret):
    assert desktop.get("/setup").headers["Location"] == "/login"
    assert desktop.get("/").headers["Location"] == "/login"
