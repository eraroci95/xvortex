"""Builds a backup of everything one user owns.

Included: settings, borrowers, loans with schedules and payments, watchlists, paper accounts with orders,
positions and trades. Left out on purpose: password hash, sessions, audit log, notifications and the shared price
cache (none of those are the user's data, or they can be recreated). Money is written as text so no precision is lost.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models import (
    Borrower, Loan, LoanPayment, LoanRepaymentSchedule, PaperAccount, PaperOrder, PaperPosition, PaperTrade, User,
    UserSettings, Watchlist, WatchlistInstrument,
)

FORMAT = "xvortex-backup"
VERSION = 1


def _value(v: Any) -> Any:
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def _row(obj: Any) -> dict[str, Any]:
    return {a.key: _value(getattr(obj, a.key)) for a in inspect(obj).mapper.column_attrs}


def _rows(db: Session, model: Any, *where: Any) -> list[dict[str, Any]]:
    return [_row(o) for o in db.scalars(select(model).where(*where).order_by(model.id))]


def build_backup(db: Session, user: User, now: datetime) -> dict[str, Any]:
    loans = select(Loan.id).where(Loan.user_id == user.id)
    lists = select(Watchlist.id).where(Watchlist.user_id == user.id)
    accounts = select(PaperAccount.id).where(PaperAccount.user_id == user.id)
    settings = db.get(UserSettings, user.id)
    tables = {
        "borrowers": _rows(db, Borrower, Borrower.user_id == user.id),
        "loans": _rows(db, Loan, Loan.user_id == user.id),
        "loan_schedule": _rows(db, LoanRepaymentSchedule, LoanRepaymentSchedule.loan_id.in_(loans)),
        "loan_payments": _rows(db, LoanPayment, LoanPayment.loan_id.in_(loans)),
        "watchlists": _rows(db, Watchlist, Watchlist.user_id == user.id),
        "watchlist_instruments": _rows(db, WatchlistInstrument, WatchlistInstrument.watchlist_id.in_(lists)),
        "paper_accounts": _rows(db, PaperAccount, PaperAccount.user_id == user.id),
        "paper_orders": _rows(db, PaperOrder, PaperOrder.account_id.in_(accounts)),
        "paper_positions": _rows(db, PaperPosition, PaperPosition.account_id.in_(accounts)),
        "paper_trades": _rows(db, PaperTrade, PaperTrade.account_id.in_(accounts)),
    }
    return {
        "format": FORMAT,
        "version": VERSION,
        "created_at": now.isoformat(),
        "owner": {"email": user.email, "display_name": user.display_name},
        "settings": _row(settings) if settings else None,
        "tables": tables,
        "counts": {name: len(rows) for name, rows in tables.items()},
    }
