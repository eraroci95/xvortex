"""Two-factor sign-in end to end (needs the full dependency set)."""
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from sqlalchemy import select  # noqa: E402

from app.models import AuditLog, User  # noqa: E402
from app.services import totp  # noqa: E402
from tests.helpers import PASSWORD, login, login_csrf  # noqa: E402


def _code(secret, offset=0):
    return totp.code_for(secret, totp.current_step(time.time()) + offset)


def _turn_on(client, email="admin@example.com"):
    """Sets two-factor up for a signed-in user and returns (secret, recovery_codes, csrf headers)."""
    headers = login_csrf(client, email)
    secret = client.post("/api/auth/totp/setup", headers=headers).json()["secret"]
    r = client.post("/api/auth/totp/enable", json={"code": _code(secret)}, headers=headers)
    assert r.status_code == 200, r.text
    return secret, r.json()["recovery_codes"], headers


def _stored_step(client, email="admin@example.com"):
    with client.Session() as s:
        return s.scalar(select(User).where(User.email == email)).totp_last_step


def _forget_last_step(client, email="admin@example.com"):
    """Tests sign in several times within one 30-second window; clear the replay guard between attempts."""
    with client.Session() as s:
        s.scalar(select(User).where(User.email == email)).totp_last_step = None
        s.commit()


def test_setup_then_enable_turns_it_on_and_hands_out_recovery_codes(client):
    headers = login_csrf(client)
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is False
    setup = client.post("/api/auth/totp/setup", headers=headers).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/") and setup["secret"] in setup["otpauth_uri"]
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is False  # not on until confirmed

    wrong = client.post("/api/auth/totp/enable", json={"code": "000000"}, headers=headers)
    assert wrong.status_code == 400
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is False

    ok = client.post("/api/auth/totp/enable", json={"code": _code(setup["secret"])}, headers=headers)
    assert ok.status_code == 200 and len(ok.json()["recovery_codes"]) == 8
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is True
    assert client.post("/api/auth/totp/setup", headers=headers).status_code == 409
    assert client.post("/api/auth/totp/enable", json={"code": _code(setup["secret"])}, headers=headers).status_code == 409


def test_enable_needs_setup_first_and_guessing_is_limited(client):
    headers = login_csrf(client)
    assert client.post("/api/auth/totp/enable", json={"code": "123456"}, headers=headers).status_code == 400
    client.post("/api/auth/totp/setup", headers=headers)
    statuses = [client.post("/api/auth/totp/enable", json={"code": "000000"}, headers=headers).status_code for _ in range(6)]
    assert statuses[:5] == [400] * 5 and statuses[5] == 429


def test_password_alone_is_not_enough_once_two_factor_is_on(client):
    secret, _, _ = _turn_on(client)
    client.cookies.clear()
    _forget_last_step(client)

    first = login(client)
    assert first.status_code == 200 and first.json()["totp_required"] is True
    assert first.json()["user"] is None and first.json()["csrf_token"] is None
    assert client.get("/api/auth/me").status_code == 401  # no session was created

    wrong = client.post("/api/auth/login", json={"email": "admin@example.com", "password": PASSWORD, "code": "000000"})
    assert wrong.status_code == 401 and client.get("/api/auth/me").status_code == 401

    good = client.post("/api/auth/login", json={"email": "admin@example.com", "password": PASSWORD, "code": _code(secret)})
    assert good.status_code == 200 and good.json()["user"]["totp_enabled"] is True and good.json()["csrf_token"]
    assert client.get("/api/auth/me").status_code == 200


def test_a_wrong_password_never_reveals_whether_two_factor_is_on(client):
    _turn_on(client)
    client.cookies.clear()
    bad = login(client, password="not the password!!")
    assert bad.status_code == 401 and "code" not in bad.json().get("detail", "").lower()


def test_a_code_works_only_once(client):
    secret, _, _ = _turn_on(client)  # enabling used up the code for this step
    used = _stored_step(client)
    client.cookies.clear()
    body = {"email": "admin@example.com", "password": PASSWORD}
    assert client.post("/api/auth/login", json={**body, "code": totp.code_for(secret, used)}).status_code == 401  # replay
    nxt = totp.code_for(secret, used + 1)  # the next 30-second step is still inside the accepted window
    assert client.post("/api/auth/login", json={**body, "code": nxt}).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/login", json={**body, "code": nxt}).status_code == 401  # and not again


def test_recovery_codes_work_once_each(client):
    _, recovery, _ = _turn_on(client)
    client.cookies.clear()
    body = {"email": "admin@example.com", "password": PASSWORD}
    spaced = recovery[0].upper().replace("-", " ")  # case and separators do not matter
    assert client.post("/api/auth/login", json={**body, "code": spaced}).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/login", json={**body, "code": recovery[0]}).status_code == 401
    assert client.post("/api/auth/login", json={**body, "code": recovery[1]}).status_code == 200


def test_turning_it_off_needs_password_and_a_code(client):
    secret, recovery, headers = _turn_on(client)
    url = "/api/auth/totp/disable"
    assert client.post(url, json={"password": "wrong password!!", "code": recovery[0]}, headers=headers).status_code == 400
    assert client.post(url, json={"password": PASSWORD, "code": "000000"}, headers=headers).status_code == 400
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is True  # still on, and still signed in (400, not 401)

    assert client.post(url, json={"password": PASSWORD, "code": recovery[0]}, headers=headers).status_code == 204
    assert client.get("/api/auth/me").json()["user"]["totp_enabled"] is False
    client.cookies.clear()
    assert login(client).json()["user"]["email"] == "admin@example.com"  # password alone works again
    assert client.post(url, json={"password": PASSWORD, "code": "123456"}, headers=login_csrf(client)).status_code == 409


def test_two_factor_changes_are_audited_without_secrets(client):
    secret, recovery, headers = _turn_on(client)
    client.post("/api/auth/totp/disable", json={"password": PASSWORD, "code": recovery[0]}, headers=headers)
    with client.Session() as s:
        actions = [a.action for a in s.scalars(select(AuditLog).order_by(AuditLog.id))]
        assert {"totp_setup_started", "totp_enabled", "totp_disabled"} <= set(actions)
        dumped = " ".join(f"{a.details}" for a in s.scalars(select(AuditLog)))
        assert secret not in dumped and recovery[0] not in dumped


def test_each_user_has_their_own_two_factor(client):
    _turn_on(client)  # administrator
    client.cookies.clear()
    other = login(client, "user@example.com")
    assert other.status_code == 200 and other.json()["user"]["totp_enabled"] is False
