"""Analytics reports and CSV exports (needs the full dependency set)."""
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from tests.helpers import login_csrf  # noqa: E402

START = date.today() - timedelta(days=100)
MATURITY = START + timedelta(days=180)


def _loan(client, h, borrower="Anna", currency="SEK", principal="1200.00"):
    bid = client.post("/api/borrowers", json={"name": borrower}, headers=h).json()["id"]
    body = {
        "borrower_id": bid, "principal": principal, "annual_interest_rate": "12", "currency": currency,
        "start_date": START.isoformat(), "maturity_date": MATURITY.isoformat(),
        "repayment_frequency": "monthly", "amortization_method": "equal_principal",
    }
    r = client.post("/api/loans", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_everything_needs_sign_in(client):
    for path in ("/api/analytics/loans", "/api/analytics/cashflow", "/api/analytics/export/loans.csv",
                 "/api/analytics/export/payments.csv", "/api/analytics/export/positions.csv"):
        assert client.get(path).status_code == 401


def test_loans_report_groups_by_currency(client):
    h = login_csrf(client)
    _loan(client, h, "Anna", "SEK")
    _loan(client, h, "Bo", "USD", "500.00")
    rep = client.get("/api/analytics/loans").json()
    assert [c["currency"] for c in rep["currencies"]] == ["SEK", "USD"]
    sek = rep["currencies"][0]
    assert sek["totals"]["active_loans"] == 1 and D(sek["totals"]["total_lent"]) == D("1200.00")
    assert D(sek["totals"]["overdue_amount"]) > 0 and sek["totals"]["risk_high"] == 1
    assert [l["borrower_name"] for l in sek["loans"]] == ["Anna"]


def test_cashflow_shows_received_expected_and_overdue(client):
    h = login_csrf(client)
    lid = _loan(client, h)
    client.post(f"/api/loans/{lid}/payments", json={"paid_on": date.today().isoformat(), "amount": "212.00"}, headers=h)
    rep = client.get("/api/analytics/cashflow").json()
    sek = rep["currencies"][0]
    assert len(sek["months"]) == 23
    this_month = date.today().strftime("%Y-%m")
    assert D(next(m for m in sek["months"] if m["month"] == this_month)["received"]) == D("212.00")
    assert D(sek["overdue"]) > 0
    total_owed = sum(D(m["expected"]) for m in sek["months"]) + D(sek["overdue"]) + D(sek["later"])
    all_total = D(client.get(f"/api/loans/{lid}").json()["total_paid"])
    assert all_total == D("212.00") and total_owed > 0


def test_csv_exports_have_headers_and_neutralise_formulas(client):
    h = login_csrf(client)
    lid = _loan(client, h, borrower="=HYPERLINK(\"http://evil\")")
    client.post(f"/api/loans/{lid}/payments", json={"paid_on": START.isoformat(), "amount": "10", "note": "+cmd"}, headers=h)
    r = client.get("/api/analytics/export/loans.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and ".csv" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("Borrower,Currency,Principal")
    assert "'=HYPERLINK" in text and "\n=HYPERLINK" not in text and ',=HYPERLINK' not in text
    pay = client.get("/api/analytics/export/payments.csv").content.decode("utf-8-sig")
    assert "'+cmd" in pay and ",10.00," in pay
    sched = client.get(f"/api/analytics/export/schedule.csv?loan_id={lid}").content.decode("utf-8-sig")
    assert len(sched.strip().splitlines()) == 7  # header + 6 installments
    assert client.get("/api/analytics/export/positions.csv").status_code == 200


def test_exports_only_contain_your_own_data(client):
    admin = login_csrf(client)
    lid = _loan(client, admin, "Secret Borrower")
    other = login_csrf(client, "user@example.com")  # noqa: F841
    assert "Secret Borrower" not in client.get("/api/analytics/export/loans.csv").content.decode("utf-8-sig")
    assert "Secret Borrower" not in client.get("/api/analytics/export/payments.csv").content.decode("utf-8-sig")
    assert client.get(f"/api/analytics/export/schedule.csv?loan_id={lid}").status_code == 404
    assert client.get("/api/analytics/loans").json()["currencies"] == []
