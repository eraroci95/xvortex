from datetime import datetime, timezone
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.analytics import loans_report
from app.api.assistant_schemas import AssistantStatus, ChatIn, ChatOut, ContextIn, ContextOut
from app.api.deps import PRIVATE, client_ip, current_user
from app.api.market import _out as watchlists_out
from app.api.paper import _account_out
from app.core.config import get_settings
from app.core.ratelimit import SlidingWindowLimiter
from app.db import get_db
from app.models import PaperAccount, User, Watchlist
from app.services.assistant import anthropic as provider
from app.services.assistant.context import (
    AccountLine, LoanLine, LoanTotals, PositionLine, QuoteLine, build_context, system_with_data,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/api/assistant", tags=["assistant"], dependencies=PRIVATE)

# Never 401: the app treats any 401 as an expired session and signs the user out.
STATUS_FOR = {"not_configured": 503, "auth": 502, "rate_limit": 429, "overloaded": 503, "bad_request": 502, "refused": 422, "unavailable": 502}


@lru_cache
def _limiter() -> SlidingWindowLimiter:
    return SlidingWindowLimiter(max_events=get_settings().assistant_messages_per_hour, window_seconds=3600)


def reset_limiter() -> None:
    _limiter.cache_clear()


def _gather(db: Session, user: User, scopes: list[str]) -> str:
    today = datetime.now(timezone.utc).date()
    totals: list[LoanTotals] = []
    loans: list[LoanLine] = []
    accounts: list[AccountLine] = []
    quotes: list[QuoteLine] = []
    if "loans" in scopes:
        for c in loans_report(user=user, db=db).currencies:
            t = c.totals
            totals.append(LoanTotals(c.currency, t.active_loans, str(t.total_lent), str(t.outstanding_principal),
                                     str(t.remaining_interest), str(t.overdue_amount), t.overdue_loans))
            for l in c.loans:
                loans.append(LoanLine(
                    c.currency, str(l.principal), str(l.annual_interest_rate.normalize()), l.repayment_frequency,
                    l.amortization_method, l.start_date, l.maturity_date, str(l.outstanding_principal), str(l.overdue_amount),
                    l.overdue_installments, l.next_due_date, str(l.next_due_amount) if l.next_due_amount is not None else None,
                    l.risk.level if l.risk else None, list(l.risk.triggers) if l.risk else [],
                ))
    if "paper" in scopes:
        for a in db.scalars(select(PaperAccount).where(PaperAccount.user_id == user.id).order_by(PaperAccount.created_at, PaperAccount.id)):
            out = _account_out(db, a)
            accounts.append(AccountLine(
                out.currency, str(out.cash_balance), str(out.equity) if out.equity is not None else None,
                str(out.unrealized_pnl) if out.unrealized_pnl is not None else None, str(out.realized_pnl),
                [PositionLine(p.symbol, str(p.quantity.normalize()), str(p.avg_entry_price.normalize()),
                              str(p.last_close) if p.last_close is not None else None, p.price_date,
                              str(p.market_value) if p.market_value is not None else None,
                              str(p.unrealized_pnl) if p.unrealized_pnl is not None else None) for p in out.positions],
            ))
    if "market" in scopes:
        lists = list(db.scalars(select(Watchlist).where(Watchlist.user_id == user.id).order_by(func.lower(Watchlist.name))))
        seen = {}
        for w in watchlists_out(db, lists):
            for i in w.instruments:
                seen.setdefault(i.symbol, QuoteLine(
                    i.symbol, str(i.last_close) if i.last_close is not None else None, i.as_of,
                    str(i.change_pct) if i.change_pct is not None else None,
                ))
        quotes = sorted(seen.values(), key=lambda q: q.symbol)
    return build_context(today, scopes, totals, loans, accounts, quotes)


@router.get("/status", response_model=AssistantStatus)
def status():
    s = get_settings()
    return AssistantStatus(enabled=bool(s.anthropic_api_key), model=s.assistant_model, messages_per_hour=s.assistant_messages_per_hour)


@router.post("/context", response_model=ContextOut)
def preview_context(body: ContextIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Exactly the data text that would be sent for these categories, so you can read it before asking."""
    return ContextOut(text=_gather(db, user, body.scopes))


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise HTTPException(503, "The assistant is turned off: no ANTHROPIC_API_KEY is configured.")
    limiter = _limiter()
    if not limiter.try_record(str(user.id)):
        raise HTTPException(429, f"Message limit reached ({settings.assistant_messages_per_hour} per hour). Try again in {limiter.retry_after(str(user.id)) // 60 + 1} minutes.")

    system = system_with_data(_gather(db, user, body.scopes))
    db.rollback()  # release the database connection while waiting for the AI provider
    request_body = provider.build_request(
        settings.assistant_model, system, [{"role": m.role, "content": m.content} for m in body.messages],
        settings.assistant_max_output_tokens,
    )
    try:
        reply = provider.send(settings.anthropic_api_key, request_body)
    except provider.AssistantError as exc:
        record_audit(db, "assistant_failed", user_id=user.id, ip=client_ip(request), entity_type="assistant",
                     details={"kind": exc.kind, "scopes": body.scopes})
        db.commit()
        raise HTTPException(STATUS_FOR.get(exc.kind, 502), str(exc))
    record_audit(db, "assistant_message", user_id=user.id, ip=client_ip(request), entity_type="assistant",
                 details={"scopes": body.scopes, "model": settings.assistant_model,
                          "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens})
    db.commit()
    return ChatOut(reply=reply.text, truncated=reply.truncated, scopes=body.scopes, model=settings.assistant_model)
