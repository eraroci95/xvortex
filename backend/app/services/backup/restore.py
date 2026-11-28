"""Restores a backup file made by build_backup into one user's account.

The file is treated as untrusted input:
- every row gets a brand-new id and the signed-in user as owner, whatever the file says (so a file can never touch
  another user's rows or collide with existing ids);
- only known columns are read, each checked for the right type;
- everything happens in one transaction: if anything is wrong, nothing is changed.
Settings are not restored (they are quick to set again, and a file must not be able to switch on data sharing).
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import Session

from app.models import (
    Borrower, Loan, LoanPayment, LoanRepaymentSchedule, PaperAccount, PaperOrder, PaperPosition, PaperTrade, User,
    Watchlist, WatchlistInstrument,
)

from .export import FORMAT, VERSION

MAX_ROWS_PER_TABLE = 50_000

# (table name in the file, model, {column: table it points to}, column holding the owner or None), parents first
PLAN: list[tuple[str, Any, dict[str, str], str | None]] = [
    ("borrowers", Borrower, {}, "user_id"),
    ("loans", Loan, {"borrower_id": "borrowers"}, "user_id"),
    ("loan_schedule", LoanRepaymentSchedule, {"loan_id": "loans"}, None),
    ("loan_payments", LoanPayment, {"loan_id": "loans"}, None),
    ("watchlists", Watchlist, {}, "user_id"),
    ("watchlist_instruments", WatchlistInstrument, {"watchlist_id": "watchlists"}, None),
    ("paper_accounts", PaperAccount, {}, "user_id"),
    ("paper_orders", PaperOrder, {"account_id": "paper_accounts"}, None),
    ("paper_positions", PaperPosition, {"account_id": "paper_accounts"}, None),
    ("paper_trades", PaperTrade, {"account_id": "paper_accounts", "order_id": "paper_orders"}, None),
]


class RestoreError(Exception):
    """A problem with the file or the account, worded for the person using the app. status is the HTTP status."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _coerce(column: Any, value: Any, where: str) -> Any:
    if value is None:
        if column.nullable:
            return None
        raise RestoreError(f"{where}: a required value is empty.")
    py = column.type.python_type
    try:
        if py is bool:
            if isinstance(value, bool):
                return value
        elif py is int:
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        elif py is Decimal:
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                number = Decimal(str(value))
                if number.is_finite():
                    return number
        elif py is datetime:
            if isinstance(value, str):
                moment = datetime.fromisoformat(value)
                return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
        elif py is date:
            if isinstance(value, str):
                return date.fromisoformat(value)
        elif py is str:
            if isinstance(value, str):
                return value
    except (ValueError, ArithmeticError):
        pass
    raise RestoreError(f"{where}: unexpected value for '{column.key}'.")


def _check_document(doc: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    if doc.get("format") != FORMAT:
        raise RestoreError("This is not an XVORTEX backup file.")
    version = doc.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise RestoreError("This backup file has no valid version.")
    if version > VERSION:
        raise RestoreError("This backup was made by a newer version of XVORTEX. Update the app first.")
    tables = doc.get("tables")
    if not isinstance(tables, dict):
        raise RestoreError("The backup file has no data section.")
    checked: dict[str, list[dict[str, Any]]] = {}
    for name, *_ in PLAN:
        rows = tables.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise RestoreError(f"The '{name}' section of the backup is malformed.")
        if len(rows) > MAX_ROWS_PER_TABLE:
            raise RestoreError(f"The '{name}' section of the backup is too large.")
        checked[name] = rows
    return checked


def account_is_empty(db: Session, user: User) -> bool:
    for model in (Borrower, Loan, Watchlist, PaperAccount):
        if db.scalar(select(func.count()).select_from(model).where(model.user_id == user.id)):
            return False
    return True


def _wipe(db: Session, user: User) -> None:
    loans = select(Loan.id).where(Loan.user_id == user.id)
    lists = select(Watchlist.id).where(Watchlist.user_id == user.id)
    accounts = select(PaperAccount.id).where(PaperAccount.user_id == user.id)
    for stmt in (
        delete(PaperTrade).where(PaperTrade.account_id.in_(accounts)),
        delete(PaperPosition).where(PaperPosition.account_id.in_(accounts)),
        delete(PaperOrder).where(PaperOrder.account_id.in_(accounts)),
        delete(PaperAccount).where(PaperAccount.user_id == user.id),
        delete(WatchlistInstrument).where(WatchlistInstrument.watchlist_id.in_(lists)),
        delete(Watchlist).where(Watchlist.user_id == user.id),
        delete(LoanPayment).where(LoanPayment.loan_id.in_(loans)),
        delete(LoanRepaymentSchedule).where(LoanRepaymentSchedule.loan_id.in_(loans)),
        delete(Loan).where(Loan.user_id == user.id),
        delete(Borrower).where(Borrower.user_id == user.id),
    ):
        db.execute(stmt.execution_options(synchronize_session=False))
    db.flush()


def restore_backup(db: Session, user: User, doc: dict[str, Any], replace: bool) -> dict[str, int]:
    """Adds the backup's data to the user's account. Caller commits on success and rolls back on any exception."""
    tables = _check_document(doc)
    if not account_is_empty(db, user):
        if not replace:
            raise RestoreError(
                "Your account already has data. Tick 'Replace my current data' to delete it and restore the backup.", 409)
        _wipe(db, user)
    new_ids: dict[str, dict[str, uuid.UUID]] = {}
    counts: dict[str, int] = {}
    for name, model, parents, owner in PLAN:
        ids: dict[str, uuid.UUID] = {}
        special = {"id", *parents, *([owner] if owner else [])}
        columns = {a.key: a.columns[0] for a in inspect(model).mapper.column_attrs}
        for n, row in enumerate(tables[name], start=1):
            where = f"{name} row {n}"
            old_id = row.get("id")
            if not isinstance(old_id, str) or old_id in ids:
                raise RestoreError(f"{where}: missing or repeated id.")
            values: dict[str, Any] = {"id": uuid.uuid4()}
            ids[old_id] = values["id"]
            if owner:
                values[owner] = user.id
            for column, parent in parents.items():
                old = row.get(column)
                if old is None and columns[column].nullable:
                    values[column] = None
                elif isinstance(old, str) and old in new_ids[parent]:
                    values[column] = new_ids[parent][old]
                else:
                    raise RestoreError(f"{where}: it refers to a {parent} entry that is not in the backup.")
            for key, column in columns.items():
                if key not in special and key in row:
                    values[key] = _coerce(column, row[key], where)
            db.add(model(**values))
        db.flush()
        new_ids[name] = ids
        counts[name] = len(ids)
    return counts
