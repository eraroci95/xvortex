"""Security regression tests that cover every route automatically, so a new endpoint cannot be added unprotected."""
import re
import uuid

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from app.main import app  # noqa: E402
from tests.helpers import login  # noqa: E402

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
PUBLIC = {("POST", "/api/auth/login")}  # the only API route that works without a session


def _routes():
    """Every (method, path) the app exposes, read from its OpenAPI document so it does not depend on router internals."""
    for path, ops in app.openapi()["paths"].items():
        if path.startswith("/api"):
            for method in sorted(m.upper() for m in ops if m.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}):
                yield method, path


def _url(path: str) -> str:
    return re.sub(r"\{[^}]+\}", lambda m: "IBM" if "symbol" in m.group(0) else str(uuid.uuid4()), path)


def _call(client, method, path, headers=None):
    return client.request(method, _url(path), json={} if method in MUTATING else None, headers=headers)


def test_route_inventory_is_not_empty():
    assert len(list(_routes())) >= 40  # guards against the loop below silently checking nothing


def test_every_api_route_rejects_a_visitor_without_a_session(client):
    open_routes = [f"{m} {p} -> {_call(client, m, p).status_code}" for m, p in _routes()
                   if (m, p) not in PUBLIC and _call(client, m, p).status_code != 401]
    assert open_routes == []


def test_every_state_changing_route_needs_the_csrf_header(client):
    assert login(client).status_code == 200  # a real session, but no X-CSRF-Token header is sent below
    missing = [f"{m} {p} -> {_call(client, m, p).status_code}" for m, p in _routes()
               if m in MUTATING and (m, p) not in PUBLIC and _call(client, m, p).status_code != 403]
    assert missing == []


def test_a_wrong_csrf_token_is_rejected(client):
    assert login(client).status_code == 200
    r = client.post("/api/borrowers", json={"name": "x"}, headers={"X-CSRF-Token": "not-the-token"})
    assert r.status_code == 403


def test_admin_routes_refuse_regular_users(client):
    token = login(client, "user@example.com").json()["csrf_token"]
    h = {"X-CSRF-Token": token}
    for method, path in _routes():
        if path.startswith("/api/admin"):
            assert _call(client, method, path, h).status_code == 403, f"{method} {path}"


def test_security_headers_on_every_kind_of_response(client):
    for response in (client.get("/healthz"), client.get("/api/auth/me")):
        h = response.headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer" and "camera=()" in h["permissions-policy"]
        assert "default-src 'none'" in h["content-security-policy"]
    assert client.get("/api/auth/me").headers["cache-control"] == "no-store"


def test_session_cookie_is_httponly_and_samesite(client):
    r = login(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_responses_never_contain_password_hashes(client):
    login(client)
    body = client.get("/api/admin/users").text
    assert "argon2" not in body and "password_hash" not in body
