from datetime import date
from decimal import Decimal as D

from app.services.analytics.cashflow import Flow, build_cash_flow, month_keys
from app.services.analytics.csvutil import BOM, safe_cell, to_csv

TODAY = date(2026, 3, 15)


def test_month_keys_cross_year_boundaries():
    keys = month_keys(TODAY, 11, 11)
    assert keys[0] == "2025-04" and keys[11] == "2026-03" and keys[-1] == "2027-02" and len(keys) == 23
    assert month_keys(date(2026, 1, 31), 1, 1) == ["2025-12", "2026-01", "2026-02"]
    assert month_keys(date(2026, 12, 1), 0, 1) == ["2026-12", "2027-01"]


def test_received_lands_in_its_month_and_old_payments_are_counted_separately():
    flows = [Flow("SEK", date(2026, 3, 1), D("100")), Flow("SEK", date(2026, 3, 30), D("50")),
             Flow("SEK", date(2025, 4, 2), D("10")), Flow("SEK", date(2025, 3, 31), D("7"))]
    cf = build_cash_flow(flows, [], TODAY)[0]
    by = {m.month: m for m in cf.months}
    assert by["2026-03"].received == D("150") and by["2025-04"].received == D("10") and cf.received_before == D("7")


def test_expected_overdue_current_month_and_later_are_split():
    expected = [
        Flow("SEK", date(2026, 3, 1), D("40")),    # earlier this month, unpaid: overdue
        Flow("SEK", date(2026, 3, 15), D("5")),    # due today: not overdue yet
        Flow("SEK", date(2026, 3, 20), D("20")),
        Flow("SEK", date(2026, 5, 1), D("30")),
        Flow("SEK", date(2027, 2, 28), D("1")),    # last month of the window
        Flow("SEK", date(2027, 3, 1), D("9")),     # after the window
    ]
    cf = build_cash_flow([], expected, TODAY)[0]
    by = {m.month: m for m in cf.months}
    assert cf.overdue == D("40") and cf.later == D("9")
    assert by["2026-03"].expected == D("25") and by["2026-05"].expected == D("30") and by["2027-02"].expected == D("1")


def test_currencies_are_never_mixed():
    out = build_cash_flow([Flow("SEK", date(2026, 3, 1), D("1")), Flow("USD", date(2026, 3, 1), D("2"))],
                          [Flow("USD", date(2026, 4, 1), D("3"))], TODAY)
    assert [c.currency for c in out] == ["SEK", "USD"]
    sek, usd = out
    assert sum(m.received for m in sek.months) == D("1") and sum(m.expected for m in sek.months) == D("0")
    assert sum(m.received for m in usd.months) == D("2") and sum(m.expected for m in usd.months) == D("3")


def test_empty_input_gives_no_currencies():
    assert build_cash_flow([], [], TODAY) == []


def test_csv_neutralises_formulas_in_text_but_not_numbers():
    for bad in ("=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tx"):
        assert safe_cell(bad).startswith("'")
    assert safe_cell("Anna") == "Anna" and safe_cell("a=b") == "a=b"
    assert safe_cell(D("-5.00")) == "-5.00" and safe_cell(-3) == "-3" and safe_cell(None) == ""
    assert safe_cell(date(2026, 1, 2)) == "2026-01-02"


def test_csv_output_shape():
    text = to_csv(["Name", "Amount"], [["=HYPERLINK(\"x\")", D("1.50")], ["Åsa, Öst", D("-2")]])
    assert text.startswith(BOM)
    lines = text[1:].split("\r\n")
    assert lines[0] == "Name,Amount"
    assert lines[1] == "\"'=HYPERLINK(\"\"x\"\")\",1.50"
    assert lines[2] == "\"Åsa, Öst\",-2"
