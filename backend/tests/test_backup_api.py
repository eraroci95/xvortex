"""Backup export (needs the full dependency set)."""
import json
from datetime import date, timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from tests.helpers import login_csrf  # noqa: E402


def _seed(client, h, borrower="Anna"):
    bid = client.post("/api/borrowers", json={"name": borrower, "notes": "private note"}, headers=h).json()["id"]
    start = date.today() - timedelta(days=40)
    body = {
        "borrower_id": bid, "principal": "1200.50", "annual_interest_rate": "12", "currency": "SEK",
        "start_date": start.isoformat(), "maturity_date": (start + timedelta(days=180)).isoformat(),
        "repayment_frequency": "monthly", "amortization_method": "equal_principal",
    }
    lid = client.post("/api/loans", json=body, headers=h).json()["id"]
    r = client.post(f"/api/loans/{lid}/payments", json={"paid_on": date.today().isoformat(), "amount": "100.25"}, headers=h)
    assert r.status_code == 201, r.text
    client.post("/api/paper/accounts", json={"name": "Practice", "currency": "SEK"}, headers=h)
    return lid


def test_backup_needs_sign_in(client):
    assert client.get("/api/backup/export.json").status_code == 401


def test_backup_contains_own_data_as_a_download(client):
    h = login_csrf(client)
    lid = _seed(client, h)
    r = client.get("/api/backup/export.json")
    assert r.status_code == 200
    assert 'attachment; filename="xvortex-backup-' in r.headers["content-disposition"]
    data = json.loads(r.text)
    assert data["format"] == "xvortex-backup" and data["version"] == 1
    assert data["counts"]["borrowers"] == 1 and data["counts"]["loans"] == 1 and data["counts"]["loan_payments"] == 1
    assert data["counts"]["paper_accounts"] == 1 and data["counts"]["loan_schedule"] > 0
    assert data["tables"]["loans"][0]["id"] == lid
    assert data["tables"]["loans"][0]["principal"] == "1200.50"  # money is text, no precision lost
    assert data["tables"]["loan_payments"][0]["amount"] == "100.25"
    assert data["tables"]["borrowers"][0]["notes"] == "private note"


def test_backup_never_contains_credentials_or_other_users_data(client):
    admin = login_csrf(client)
    _seed(client, admin, "Secret Borrower")
    login_csrf(client, "user@example.com")
    r = client.get("/api/backup/export.json")
    assert "Secret Borrower" not in r.text
    assert json.loads(r.text)["counts"]["loans"] == 0
    login_csrf(client)
    own = client.get("/api/backup/export.json").text
    for forbidden in ("password", "argon2", "csrf", "session"):
        assert forbidden not in own.lower()


def test_backup_is_audited_without_content(client):
    from sqlalchemy import select

    from app.models import AuditLog
    h = login_csrf(client)
    _seed(client, h, "Audited Name")
    assert client.get("/api/backup/export.json").status_code == 200
    with client.Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "backup_created")).one()
        assert row.details["loans"] == 1 and "Audited Name" not in json.dumps(row.details)
