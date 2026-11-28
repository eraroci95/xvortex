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
    r = client.post("/api/paper/accounts", json={"name": "Practice", "starting_cash": "1000.00", "currency": "SEK"}, headers=h)
    assert r.status_code == 201, r.text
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


# ---- restore ----

def _backup(client):
    return json.loads(client.get("/api/backup/export.json").text)


def _restore(client, headers, backup, replace=False):
    return client.post("/api/backup/restore", json={"replace": replace, "backup": backup}, headers=headers)


def test_restore_needs_sign_in_and_csrf(client):
    assert client.post("/api/backup/restore", json={"backup": {}}).status_code == 401
    login_csrf(client)
    assert client.post("/api/backup/restore", json={"backup": {}}).status_code == 403  # no CSRF header


def test_restore_round_trip_into_another_account(client):
    admin = login_csrf(client)
    _seed(client, admin)
    backup = _backup(client)

    other = login_csrf(client, "user@example.com")
    assert client.get("/api/backup/status").json() == {"account_is_empty": True}
    r = _restore(client, other, backup)
    assert r.status_code == 200, r.text
    assert r.json()["restored"]["loans"] == 1 and r.json()["restored"]["loan_payments"] == 1

    loans = client.get("/api/loans?view=all").json()
    assert len(loans) == 1 and loans[0]["id"] != backup["tables"]["loans"][0]["id"]  # fresh ids
    again = _backup(client)
    assert again["counts"] == backup["counts"]
    assert again["tables"]["loans"][0]["principal"] == "1200.50"
    assert again["tables"]["loan_payments"][0]["amount"] == "100.25"
    assert client.get("/api/backup/status").json() == {"account_is_empty": False}

    login_csrf(client)  # the original owner's data is untouched
    assert len(client.get("/api/loans?view=all").json()) == 1


def test_restore_refuses_a_non_empty_account_unless_replacing(client):
    h = login_csrf(client)
    _seed(client, h)
    backup = _backup(client)
    r = _restore(client, h, backup)
    assert r.status_code == 409 and "Replace" in r.json()["detail"]
    assert len(client.get("/api/loans?view=all").json()) == 1

    assert _restore(client, h, backup, replace=True).status_code == 200
    assert len(client.get("/api/loans?view=all").json()) == 1  # replaced, not doubled
    assert len(client.get("/api/borrowers").json()) == 1


def test_replace_leaves_other_users_alone(client):
    admin = login_csrf(client)
    _seed(client, admin, "Admin's borrower")
    backup = _backup(client)
    other = login_csrf(client, "user@example.com")
    _seed(client, other, "Other's borrower")
    assert _restore(client, other, backup, replace=True).status_code == 200
    login_csrf(client)
    names = [b["name"] for b in client.get("/api/borrowers").json()]
    assert names == ["Admin's borrower"]


def test_bad_files_are_rejected_and_change_nothing(client):
    h = login_csrf(client)
    _seed(client, h)
    good = _backup(client)

    assert _restore(client, h, {"format": "something-else"}, replace=True).status_code == 400
    newer = {**good, "version": 99}
    assert _restore(client, h, newer, replace=True).status_code == 400
    orphan = json.loads(json.dumps(good))
    orphan["tables"]["loan_payments"][0]["loan_id"] = "00000000-0000-0000-0000-000000000000"
    r = _restore(client, h, orphan, replace=True)
    assert r.status_code == 400 and "not in the backup" in r.json()["detail"]
    wrong_type = json.loads(json.dumps(good))
    wrong_type["tables"]["loans"][0]["principal"] = "not a number"
    assert _restore(client, h, wrong_type, replace=True).status_code == 400

    # every rejected attempt rolled back, including the wipe that replace mode starts with
    assert len(client.get("/api/loans?view=all").json()) == 1
    assert len(client.get("/api/borrowers").json()) == 1


def test_file_cannot_claim_another_owner_or_reuse_ids(client):
    admin = login_csrf(client)
    _seed(client, admin)
    backup = _backup(client)
    other = login_csrf(client, "user@example.com")
    forged = json.loads(json.dumps(backup))
    forged["tables"]["borrowers"][0]["user_id"] = backup["tables"]["loans"][0]["user_id"]  # claims the admin
    assert _restore(client, other, forged).status_code == 200
    assert len(client.get("/api/loans?view=all").json()) == 1  # now owned by the signed-in user
    login_csrf(client)
    assert len(client.get("/api/loans?view=all").json()) == 1  # admin still has exactly their own one


def test_restore_is_audited_without_content(client):
    from sqlalchemy import select

    from app.models import AuditLog
    h = login_csrf(client)
    _seed(client, h, "Audited Name")
    backup = _backup(client)
    assert _restore(client, h, backup, replace=True).status_code == 200
    with client.Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "backup_restored")).one()
        assert row.details["replaced"] is True and row.details["loans"] == 1
        assert "Audited Name" not in json.dumps(row.details)
