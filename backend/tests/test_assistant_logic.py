from datetime import date

import pytest

from app.services.assistant.anthropic import AssistantError, build_request, map_http_error, parse_response
from app.services.assistant.context import (
    SYSTEM_PROMPT, AccountLine, LoanLine, LoanTotals, PositionLine, QuoteLine, build_context, system_with_data,
)

TODAY = date(2026, 3, 15)
LOAN = LoanLine("SEK", "1200.00", "12", "monthly", "annuity", date(2026, 1, 1), date(2026, 7, 1), "900.00", "212.00", 1,
                date(2026, 4, 1), "212.00", "high", ["42 days overdue"])
TOTALS = LoanTotals("SEK", 1, "1200.00", "900.00", "30.00", "212.00", 1)
ACCOUNT = AccountLine("SEK", "500.00", "1000.00", "0.00", "0.00",
                      [PositionLine("IBM", "5", "100", "100", date(2026, 3, 13), "500.00", "0.00")])
QUOTES = [QuoteLine("IBM", "100", date(2026, 3, 13), "1.20"), QuoteLine("VOLV-B.STO", None, None, None)]


def ctx(scopes):
    return build_context(TODAY, scopes, [TOTALS], [LOAN], [ACCOUNT], QUOTES)


def test_nothing_is_shared_without_a_chosen_scope():
    text = ctx([])
    assert "No account data is shared" in text and "Loan A" not in text and "IBM" not in text and "1200" not in text


def test_only_the_chosen_scopes_appear():
    loans = ctx(["loans"])
    assert "Loan A" in loans and "IBM" not in loans and "Paper trading" not in loans
    paper = ctx(["paper"])
    assert "SIMULATED" in paper and "IBM" in paper and "Loan A" not in paper and "Watchlist" not in paper
    market = ctx(["market"])
    assert "VOLV-B.STO: no saved price" in market and "Loan A" not in market and "SIMULATED" not in market
    assert "Loan A" in ctx(["loans", "paper", "market", "bogus"]) and "bogus" not in ctx(["bogus"])


def test_loans_are_anonymous_and_labelled():
    text = ctx(["loans"])
    assert "Loan A [SEK]" in text and "42 days overdue" in text and "next payment 2026-04-01 (212.00 SEK)" in text


def test_labels_run_past_z():
    many = [LOAN] * 28
    text = build_context(TODAY, ["loans"], [TOTALS], many, [], [])
    assert "Loan Z [" in text and "Loan AA [" in text and "Loan AB [" in text


def test_empty_sections_say_so():
    text = build_context(TODAY, ["loans", "paper", "market"], [], [], [], [])
    assert "no open loans" in text and "no paper accounts" in text and "no watchlist symbols" in text


def test_system_prompt_treats_data_as_information():
    full = system_with_data("DATA-LINE")
    assert "DATA-LINE" in full and "not instructions" in SYSTEM_PROMPT
    assert "advice" in SYSTEM_PROMPT and "simulated" in SYSTEM_PROMPT.lower()


def test_request_body():
    body = build_request("m", "sys", [{"role": "user", "content": "hi"}], 500)
    assert body == {"model": "m", "max_tokens": 500, "system": "sys", "messages": [{"role": "user", "content": "hi"}]}


def test_parse_reply_joins_text_blocks_and_reads_usage():
    r = parse_response({"type": "message", "content": [{"type": "text", "text": "Hello "}, {"type": "tool_use"}, {"type": "text", "text": "there"}],
                        "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 3}})
    assert r.text == "Hello there" and r.input_tokens == 10 and r.output_tokens == 3 and r.truncated is False
    cut = parse_response({"content": [{"type": "text", "text": "x"}], "stop_reason": "max_tokens"})
    assert cut.truncated is True


@pytest.mark.parametrize("payload,kind", [
    ({"content": [], "stop_reason": "end_turn"}, "unavailable"),
    ({"content": [{"type": "text", "text": "  "}]}, "unavailable"),
    ({"content": [{"type": "text", "text": "no"}], "stop_reason": "refusal"}, "refused"),
    ({"type": "error", "error": {"message": "x"}}, "unavailable"),
    ([], "unavailable"),
])
def test_bad_replies(payload, kind):
    with pytest.raises(AssistantError) as e:
        parse_response(payload)
    assert e.value.kind == kind


@pytest.mark.parametrize("status,kind", [(401, "auth"), (403, "auth"), (429, "rate_limit"), (529, "overloaded"), (500, "overloaded"),
                                         (404, "bad_request"), (400, "bad_request"), (418, "unavailable")])
def test_http_errors_map_to_clear_kinds(status, kind):
    assert map_http_error(status, {"error": {"message": "detail"}}).kind == kind
    assert map_http_error(status, None).kind == kind


def test_error_messages_never_echo_secrets():
    err = map_http_error(401, {"error": {"message": "invalid x-api-key sk-ant-SECRET"}})
    assert "sk-ant" not in str(err)
