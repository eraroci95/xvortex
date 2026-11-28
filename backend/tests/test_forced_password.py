"""A password chosen by an administrator must be replaced before anything else works (needs the full dependency set)."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from tests.helpers import PASSWORD, login, login_csrf  # noqa: E402

TEMP = "temporary password from admin"
CHOSEN = "my own brand new password"
MESSAGE = "You must choose a new password"


def _user_id(client, email):
    return next(u["id"] for u in client.get("/api/admin/users").json() if u["email"] == email)


def _admin_resets(client, email="user@example.com"):
    headers = login_csrf(client)
    r = client.post(f"/api/admin/users/{_user_id(client, email)}/password", json={"new_password": TEMP}, headers=headers)
    assert r.status_code == 204
    client.cookies.clear()


def test_reset_password_must_be_replaced_before_anything_else(client):
    _admin_resets(client)
    signed_in = login(client, "user@example.com", TEMP)
    assert signed_in.status_code == 200 and signed_in.json()["user"]["must_change_password"] is True
    headers = {"X-CSRF-Token": signed_in.json()["csrf_token"]}

    me = client.get("/api/auth/me")  # still readable: the app needs it to know what to show
    assert me.status_code == 200 and me.json()["user"]["must_change_password"] is True
    for path in ("/api/loans?view=all", "/api/borrowers", "/api/dashboard/summary", "/api/backup/export.json"):
        r = client.get(path)
        assert r.status_code == 403 and MESSAGE in r.json()["detail"], path
    assert client.post("/api/borrowers", json={"name": "x"}, headers=headers).status_code == 403
    assert client.get("/api/admin/users").status_code == 403

    changed = client.post("/api/auth/password", json={"current_password": TEMP, "new_password": CHOSEN}, headers=headers)
    assert changed.status_code == 200 and changed.json()["user"]["must_change_password"] is False
    assert client.get("/api/auth/me").json()["user"]["must_change_password"] is False
    assert client.get("/api/borrowers").status_code == 200  # everything works again


def test_the_flag_is_not_cleared_by_signing_in_again(client):
    _admin_resets(client)
    login(client, "user@example.com", TEMP)
    client.cookies.clear()
    again = login(client, "user@example.com", TEMP)
    assert again.json()["user"]["must_change_password"] is True
    assert client.get("/api/borrowers").status_code == 403


def test_a_pending_person_can_still_sign_out(client):
    _admin_resets(client)
    headers = {"X-CSRF-Token": login(client, "user@example.com", TEMP).json()["csrf_token"]}
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_the_temporary_password_cannot_be_kept(client):
    _admin_resets(client)
    headers = {"X-CSRF-Token": login(client, "user@example.com", TEMP).json()["csrf_token"]}
    same = client.post("/api/auth/password", json={"current_password": TEMP, "new_password": TEMP}, headers=headers)
    assert same.status_code == 400
    assert client.get("/api/borrowers").status_code == 403  # still pending


def test_new_accounts_start_with_a_temporary_password(client):
    headers = login_csrf(client)
    body = {"email": "fresh@example.com", "display_name": "Fresh", "password": TEMP}
    created = client.post("/api/admin/users", json=body, headers=headers)
    assert created.status_code == 201 and created.json()["must_change_password"] is True
    client.cookies.clear()
    assert login(client, "fresh@example.com", TEMP).json()["user"]["must_change_password"] is True


def test_normal_accounts_and_own_password_changes_are_not_forced(client):
    assert login(client).json()["user"]["must_change_password"] is False
    headers = login_csrf(client)
    r = client.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": CHOSEN}, headers=headers)
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is False
    assert client.get("/api/borrowers").status_code == 200
