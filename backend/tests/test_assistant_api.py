"""Assistant endpoints with the AI provider replaced by a stub (needs the full dependency set)."""
from datetime import date, timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("argon2")

from sqlalchemy import select  # noqa: E402

from app.api import assistant as assistant_api  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.models import AuditLog  # noqa: E402
from app.services.assistant.anthropic import AssistantError, Reply  # noqa: E402
from tests.helpers import login_csrf  # noqa: E402

START = date.today() - timedelta(days=100)
CHAT = {"messages": [{"role": "user", "content": "Explain my loans"}]}


@pytest.fixture()
def ai(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-test-key", raising=False)
    monkeypatch.setattr(settings, "assistant_messages_per_hour", 3, raising=False)
    assistant_api.reset_limiter()
    sent = []

    def fake(api_key, body, timeout=45.0):
        sent.append((api_key, body))
        if isinstance(fake.result, Exception):
            raise fake.result
        return fake.result
    fake.result, fake.sent = Reply("Here is what it shows.", 12, 5, False), sent
    monkeypatch.setattr(assistant_api.provider, "send", fake)
    yield fake
    assistant_api.reset_limiter()


def _loan(client, h):
    bid = client.post("/api/borrowers", json={"name": "Secret Name AB", "notes": "private note"}, headers=h).json()["id"]
    body = {"borrower_id": bid, "principal": "1200.00", "annual_interest_rate": "12", "currency": "SEK",
            "start_date": START.isoformat(), "maturity_date": (START + timedelta(days=180)).isoformat(),
            "notes": "do not share this"}
    assert client.post("/api/loans", json=body, headers=h).status_code == 201


def test_needs_sign_in_and_csrf(client, ai):
    assert client.get("/api/assistant/status").status_code == 401
    assert client.post("/api/assistant/chat", json=CHAT).status_code == 401
    login_csrf(client)
    assert client.post("/api/assistant/chat", json=CHAT).status_code == 403  # no CSRF header


def test_off_without_a_key(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None, raising=False)
    h = login_csrf(client)
    assert client.get("/api/assistant/status").json()["enabled"] is False
    assert client.post("/api/assistant/chat", json=CHAT, headers=h).status_code == 503


def test_chat_sends_only_chosen_data_and_never_names_or_notes(client, ai):
    h = login_csrf(client)
    _loan(client, h)
    r = client.post("/api/assistant/chat", json={**CHAT, "scopes": []}, headers=h)
    assert r.status_code == 200 and r.json()["reply"] == "Here is what it shows."
    key, body = ai.sent[-1]
    assert key == "sk-test-key" and "Loan A" not in body["system"] and "1200" not in body["system"]
    client.post("/api/assistant/chat", json={**CHAT, "scopes": ["loans"]}, headers=h)
    system = ai.sent[-1][1]["system"]
    assert "Loan A [SEK]" in system and "1200.00" in system
    assert "Secret Name" not in system and "private note" not in system and "do not share" not in system
    assert "SIMULATED" not in system  # paper scope was not chosen
    assert body["messages"] == [{"role": "user", "content": "Explain my loans"}] and body["max_tokens"] >= 100


def test_context_preview_matches_what_is_sent(client, ai):
    h = login_csrf(client)
    _loan(client, h)
    shown = client.post("/api/assistant/context", json={"scopes": ["loans"]}, headers=h).json()["text"]
    client.post("/api/assistant/chat", json={**CHAT, "scopes": ["loans"]}, headers=h)
    assert shown in ai.sent[-1][1]["system"] and "Secret Name" not in shown


def test_data_is_only_your_own(client, ai):
    admin = login_csrf(client)
    _loan(client, admin)
    other = login_csrf(client, "user@example.com")
    text = client.post("/api/assistant/context", json={"scopes": ["loans", "paper", "market"]}, headers=other).json()["text"]
    assert "Loan A" not in text and "no open loans" in text


def test_hourly_limit(client, ai):
    h = login_csrf(client)
    for _ in range(3):
        assert client.post("/api/assistant/chat", json=CHAT, headers=h).status_code == 200
    r = client.post("/api/assistant/chat", json=CHAT, headers=h)
    assert r.status_code == 429 and len(ai.sent) == 3


@pytest.mark.parametrize("kind,status", [("auth", 502), ("rate_limit", 429), ("overloaded", 503), ("refused", 422)])
def test_provider_errors_never_become_401(client, ai, kind, status):
    h = login_csrf(client)
    ai.result = AssistantError(kind, "something")
    r = client.post("/api/assistant/chat", json=CHAT, headers=h)
    assert r.status_code == status and r.status_code != 401


def test_audit_records_usage_but_not_content(client, ai):
    h = login_csrf(client)
    client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "my secret question"}], "scopes": ["loans"]}, headers=h)
    with client.Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "assistant_message")).one()
        assert row.details["scopes"] == ["loans"] and row.details["input_tokens"] == 12
        assert "secret question" not in str(row.details) and "Here is what" not in str(row.details)


def test_bad_conversation_shape_is_rejected(client, ai):
    h = login_csrf(client)
    bad = {"messages": [{"role": "assistant", "content": "hi"}]}
    assert client.post("/api/assistant/chat", json=bad, headers=h).status_code == 422
    assert ai.sent == []
