import sqlite3
from types import SimpleNamespace

import pyotp
import pytest

from src.auth import commands, otp, passwords, service, store

PASSWORD = "correct horse battery"


@pytest.fixture()
def clock(tmp_path, monkeypatch):
    """Temporary users.db, fast hashes and a clock moved by the tests."""
    clock = SimpleNamespace(now=1_800_000_000)
    monkeypatch.setattr(store, "users_db_path", lambda: tmp_path / "users.db")
    monkeypatch.setattr(service, "now", lambda: clock.now)
    monkeypatch.setattr(passwords, "ROUNDS", 4)
    return clock


@pytest.fixture()
def secret(clock):
    return service.create_user("Dario", PASSWORD)


def code_at(secret, seconds):
    return pyotp.TOTP(secret).at(seconds)


def wrong_code(secret, now):
    valid = {code_at(secret, now + delta) for delta in (-30, 0, 30)}
    return next(c for c in ("000000", "111111", "222222", "333333") if c not in valid)


def user():
    return store.get_user("dario")


# -------------------------------------------------------------- passwords
def test_password_is_stored_only_as_a_bcrypt_hash(secret):
    saved = user()["password_hash"]
    assert saved.startswith("$2b$") and PASSWORD not in saved
    assert service._FAKE_HASH.startswith("$2b$12$")        # real cost outside the tests


def test_password_rules():
    for bad in ("short", "x" * 73, "è" * 40):              # 40 letters but 80 bytes
        with pytest.raises(ValueError):
            passwords.hash_password(bad)
    assert passwords.check_password("x" * 100, service._FAKE_HASH) is False


# ------------------------------------------------------------- first step
def test_right_and_wrong_password(secret):
    assert service.check_credentials(" dario ", PASSWORD)["username"] == "Dario"
    assert service.check_credentials("Dario", "wrong password") is None
    assert user()["failed_attempts"] == 1


def test_unknown_user_does_the_same_work(clock, monkeypatch):
    checked = []
    monkeypatch.setattr(service, "check_password", lambda p, h: checked.append(h) or False)
    assert service.check_credentials("nobody", PASSWORD) is None
    assert checked == [service._FAKE_HASH]


def test_inactive_user_cannot_enter(clock, secret):
    with store.connect() as conn:
        conn.execute("UPDATE users SET is_active = 0")
    assert service.check_credentials("dario", PASSWORD) is None
    assert service.check_otp(user()["id"], code_at(secret, clock.now)) is None


# ------------------------------------------------------------ second step
def test_right_otp(clock, secret):
    assert service.check_otp(user()["id"], code_at(secret, clock.now))["username"] == "Dario"
    assert user()["totp_confirmed_at"] == clock.now == user()["last_login_at"]


def test_wrong_otp(clock, secret):
    for bad in (wrong_code(secret, clock.now), "", "abc", "12345", "1234567", "١٢٣٤٥٦"):
        store.unlock(user()["id"])
        assert service.check_otp(user()["id"], bad) is None
    assert service.check_otp(999, "123456") is None        # unknown user


def test_otp_accepts_only_the_neighbour_codes(clock, secret):
    for delta, accepted in ((-30, True), (0, True), (30, True), (-90, False), (90, False)):
        step = otp.matching_step(secret, code_at(secret, clock.now + delta), clock.now)
        assert (step is not None) is accepted


def test_otp_cannot_be_used_twice(clock, secret):
    code = code_at(secret, clock.now)
    assert service.check_otp(user()["id"], code)
    assert service.check_otp(user()["id"], code) is None
    assert service.check_otp(user()["id"], code_at(secret, clock.now - 30)) is None   # older
    clock.now += 30
    assert service.check_otp(user()["id"], code_at(secret, clock.now))


def test_pending_login_expires(clock):
    start = clock.now
    clock.now += service.PENDING_SECONDS
    assert service.pending_expired(start) is False
    clock.now += 1
    assert service.pending_expired(start) is True


# ------------------------------------------------------------------- lock
def test_lock_after_five_errors_and_end_of_the_lock(clock, secret):
    for _ in range(5):
        assert service.check_credentials("dario", "wrong password") is None
    assert service.check_credentials("dario", PASSWORD) is None       # right but locked
    assert service.check_otp(user()["id"], code_at(secret, clock.now)) is None
    clock.now += service.LOCK_SECONDS - 1
    assert service.check_credentials("dario", PASSWORD) is None
    clock.now += 1
    assert service.check_credentials("dario", PASSWORD)


def test_password_and_otp_errors_add_up(clock, secret):
    for _ in range(3):
        service.check_credentials("dario", "wrong password")
    for _ in range(2):
        service.check_otp(user()["id"], wrong_code(secret, clock.now))
    assert service.check_credentials("dario", PASSWORD) is None


def test_right_password_does_not_reset_the_errors(clock, secret):
    for _ in range(4):
        service.check_otp(user()["id"], wrong_code(secret, clock.now))
        assert service.check_credentials("dario", PASSWORD)
    service.check_otp(user()["id"], wrong_code(secret, clock.now))
    assert service.check_credentials("dario", PASSWORD) is None       # fifth error: locked


def test_complete_login_resets_the_errors_and_unlock_works(clock, secret):
    service.check_credentials("dario", "wrong password")
    service.check_otp(user()["id"], code_at(secret, clock.now))
    assert user()["failed_attempts"] == 0
    for _ in range(5):
        service.check_credentials("dario", "wrong password")
    service.unlock("dario")
    assert service.check_credentials("dario", PASSWORD)


# --------------------------------------------------------------- sessions
def test_session_expires(clock, secret):
    token = service.create_session(user()["id"])
    clock.now += service.SESSION_SECONDS - 1
    assert service.session_user(token)["username"] == "Dario"
    clock.now += 1
    assert service.session_user(token) is None


def test_logout_closes_only_that_session(secret):
    first, second = (service.create_session(user()["id"]) for _ in range(2))
    service.end_session(first)
    assert service.session_user(first) is None and service.session_user(second)
    for invalid in (None, "", "made up"):
        assert service.session_user(invalid) is None
        service.end_session(invalid)                                  # no error


def test_session_token_is_not_stored(secret):
    token = service.create_session(user()["id"])
    with store.connect() as conn:
        saved = conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert saved != token and len(saved) == 64


def test_deactivating_a_user_closes_the_sessions(secret):
    token = service.create_session(user()["id"])
    with store.connect() as conn:
        conn.execute("UPDATE users SET is_active = 0")
    assert service.session_user(token) is None


# --------------------------------------------------------- administration
def test_create_user_checks(secret):
    for args in (("dario", PASSWORD), ("", PASSWORD), ("new", "short"), ("new", PASSWORD, "boss")):
        with pytest.raises(ValueError):
            service.create_user(*args)
    service.create_user("boss", PASSWORD, "admin")
    assert store.get_user("boss")["role"] == "admin" and user()["role"] == "user"


def test_reset_otp_changes_the_secret_and_closes_the_sessions(clock, secret):
    token = service.create_session(user()["id"])
    service.check_otp(user()["id"], code_at(secret, clock.now))
    new = service.reset_otp("dario")
    assert new != secret and user()["totp_confirmed_at"] is None
    assert service.session_user(token) is None
    assert service.check_otp(user()["id"], code_at(new, clock.now))
    with pytest.raises(ValueError):
        service.reset_otp("nobody")


def test_qr_code(tmp_path, secret):
    otp.save_qr("Dario", secret, tmp_path / "qr.png")
    assert (tmp_path / "qr.png").read_bytes().startswith(b"\x89PNG")
    assert secret in otp.otp_uri("Dario", secret)


def test_users_db_contains_only_the_auth_tables(clock, secret):
    path = store.users_db_path()
    conn = sqlite3.connect(path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    conn.close()
    assert tables == {"users", "sessions"}
    assert path.stat().st_size < 1_000_000       # not a copy of the market database


# --------------------------------------------------------------- commands
@pytest.fixture()
def env(tmp_path, clock, monkeypatch):
    """Empty .env in a temporary folder."""
    monkeypatch.setattr(commands, "ENV_FILE", tmp_path / ".env")
    for key in ("DEMO_PASSWORD", "DEMO_OTP_SECRET"):
        monkeypatch.delenv(key, raising=False)
    return tmp_path / ".env"


def read_env(path):
    lines = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    return {key: value.strip("'") for key, value in lines}


def test_create_demo_writes_env_and_prints_no_secret(env, clock, capsys):
    env.write_text("OTHER=1\n")
    commands.create_demo()
    values = read_env(env)
    output = capsys.readouterr().out
    assert values["OTHER"] == "1" and len(values["DEMO_PASSWORD"]) >= 20
    assert values["DEMO_PASSWORD"] not in output and values["DEMO_OTP_SECRET"] not in output
    assert service.check_credentials("demo", values["DEMO_PASSWORD"])["role"] == "user"
    assert service.check_otp(store.get_user("demo")["id"],
                             code_at(values["DEMO_OTP_SECRET"], clock.now))
    with pytest.raises(ValueError):
        commands.create_demo()


def test_create_demo_uses_the_values_of_env(env, clock, monkeypatch):
    secret = otp.new_secret()
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("DEMO_OTP_SECRET", secret)
    commands.create_demo()
    assert not env.exists()
    assert store.get_user("demo")["totp_secret"] == secret
    assert service.check_credentials("demo", PASSWORD)


def test_create_user_command(env, monkeypatch, capsys):
    answers = iter([PASSWORD, "different pass", PASSWORD, PASSWORD])
    monkeypatch.setattr(commands.getpass, "getpass", lambda _prompt: next(answers))
    with pytest.raises(ValueError):
        commands.create_user("../boss", "admin")
    commands.create_user("../boss", "admin")
    saved = store.get_user("../boss")
    output = capsys.readouterr().out
    assert saved["role"] == "admin"
    assert PASSWORD not in output and saved["totp_secret"] not in output
    assert (env.parent / "qr____boss.png").exists()          # safe file name


def test_invalid_otp_secret_is_refused(clock):
    for bad in ("short", "not base32 !!!!!!!!"):
        with pytest.raises(ValueError):
            service.create_user("x", PASSWORD, "user", bad)
