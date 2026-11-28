import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import PRIVATE, client_ip, current_user
from app.api.loan_schemas import LoanSummaryOut
from app.api.loans import _names, _owned
from app.api.paper import _account_out
from app.db import get_db
from app.models import Loan, LoanPayment, PaperAccount, User
from app.services.analytics.cashflow import Flow, build_cash_flow
from app.services.analytics.csvutil import to_csv
from app.services.audit import record_audit
from app.services.dashboard import loan_snapshots
from app.services.loan_data import figures_for, installment_out, load_facts, summary_out
from app.services.loans.portfolio import summarize_loans
from app.services.loans.views import assess_all

router = APIRouter(prefix="/api/analytics", tags=["analytics"], dependencies=PRIVATE)

ZERO = Decimal("0.00")


class TotalsOut(BaseModel):
    active_loans: int
    overdue_loans: int
    total_lent: Decimal
    outstanding_principal: Decimal
    remaining_interest: Decimal
    overdue_amount: Decimal
    unapplied_payments: Decimal
    risk_low: int
    risk_medium: int
    risk_high: int


class CurrencyLoansOut(BaseModel):
    currency: str
    totals: TotalsOut
    loans: list[LoanSummaryOut]


class LoansReport(BaseModel):
    generated_at: datetime
    currencies: list[CurrencyLoansOut]


class MonthOut(BaseModel):
    month: str
    received: Decimal
    expected: Decimal


class CashFlowOut(BaseModel):
    currency: str
    months: list[MonthOut]
    overdue: Decimal
    later: Decimal
    received_before: Decimal


class CashFlowReport(BaseModel):
    generated_at: datetime
    today: str
    currencies: list[CashFlowOut]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _all_loans(db: Session, user: User) -> list[Loan]:
    return list(db.scalars(select(Loan).where(Loan.user_id == user.id).order_by(Loan.start_date.desc(), Loan.id)))


@router.get("/loans", response_model=LoansReport)
def loans_report(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Open (active, unarchived) loans, grouped by currency. Currencies are never added together."""
    today = _now().date()
    loans = [l for l in _all_loans(db, user) if l.status == "active" and l.archived_at is None]
    pairs = figures_for(load_facts(db, loans), today)
    risks = assess_all(pairs, today)
    names = _names(db, user)
    fig_by_id = {f.loan_id: fig for f, fig in pairs}
    totals = {t.currency: t for t in summarize_loans(loan_snapshots(db, user.id), today)}
    out = []
    for currency, t in totals.items():
        rows = [l for l in loans if l.currency == currency]
        levels = [risks[l.id].level for l in rows if l.id in risks]
        out.append(CurrencyLoansOut(
            currency=currency,
            totals=TotalsOut(
                active_loans=t.active_loans, overdue_loans=t.overdue_loans, total_lent=t.total_lent,
                outstanding_principal=t.outstanding_principal, remaining_interest=t.remaining_interest,
                overdue_amount=t.overdue_amount, unapplied_payments=t.unapplied_payments,
                risk_low=levels.count("low"), risk_medium=levels.count("medium"), risk_high=levels.count("high"),
            ),
            loans=[summary_out(l, names.get(l.borrower_id, ""), fig_by_id[l.id], risks.get(l.id)) for l in rows],
        ))
    return LoansReport(generated_at=_now(), currencies=out)


@router.get("/cashflow", response_model=CashFlowReport)
def cashflow_report(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Payments received by month (past 12 months) and what is still owed by due month (next 12)."""
    now = _now()
    today = now.date()
    rows = db.execute(
        select(LoanPayment.paid_on, LoanPayment.amount, Loan.currency)
        .join(Loan, Loan.id == LoanPayment.loan_id).where(Loan.user_id == user.id)
    ).all()
    received = [Flow(cur, d, amt) for d, amt, cur in rows]
    open_loans = [l for l in _all_loans(db, user) if l.status == "active" and l.archived_at is None]
    expected = []
    for facts, fig in figures_for(load_facts(db, open_loans), today):
        for a in fig.allocations:
            owed = a.principal_outstanding + a.interest_outstanding
            if owed > 0:
                expected.append(Flow(facts.currency, a.installment.due_date, owed))
    flows = build_cash_flow(received, expected, today)
    return CashFlowReport(
        generated_at=now, today=today.isoformat(),
        currencies=[CashFlowOut(
            currency=c.currency, months=[MonthOut(month=m.month, received=m.received, expected=m.expected) for m in c.months],
            overdue=c.overdue, later=c.later, received_before=c.received_before,
        ) for c in flows],
    )


def _csv(request: Request, db: Session, user: User, kind: str, name: str, header: list[str], rows: list[list]) -> Response:
    record_audit(db, "export_created", user_id=user.id, ip=client_ip(request), entity_type="export", entity_id=kind,
                 details={"rows": len(rows)})
    db.commit()
    filename = f"xvortex-{name}-{_now().date().isoformat()}.csv"
    return Response(
        to_csv(header, rows), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/loans.csv")
def export_loans(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = _now().date()
    loans = _all_loans(db, user)
    pairs = figures_for(load_facts(db, loans), today)
    risks = assess_all(pairs, today)
    names = _names(db, user)
    fig_by_id = {f.loan_id: fig for f, fig in pairs}
    rows = []
    for l in loans:
        fig = fig_by_id[l.id]
        nxt = fig.next_due
        rows.append([
            names.get(l.borrower_id, ""), l.currency, l.principal, l.annual_interest_rate, l.start_date, l.maturity_date,
            l.repayment_frequency, l.amortization_method, l.status, "yes" if l.archived_at else "no",
            fig.outstanding_principal, fig.remaining_interest, fig.overdue_amount, len(fig.overdue), fig.unapplied,
            nxt.installment.due_date if nxt else None, risks[l.id].level if l.id in risks else None,
        ])
    header = ["Borrower", "Currency", "Principal", "Interest rate % per year", "Start", "Maturity", "Frequency", "Method",
              "Status", "Archived", "Outstanding principal", "Remaining interest", "Overdue amount", "Overdue installments",
              "Paid beyond schedule", "Next due", "Risk"]
    return _csv(request, db, user, "loans", "loans", header, rows)


@router.get("/export/payments.csv")
def export_payments(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    names = _names(db, user)
    rows = db.execute(
        select(LoanPayment.paid_on, LoanPayment.amount, LoanPayment.note, Loan.currency, Loan.borrower_id)
        .join(Loan, Loan.id == LoanPayment.loan_id).where(Loan.user_id == user.id)
        .order_by(LoanPayment.paid_on, LoanPayment.created_at)
    ).all()
    data = [[paid_on, names.get(b, ""), cur, amount, note] for paid_on, amount, note, cur, b in rows]
    return _csv(request, db, user, "payments", "loan-payments", ["Date", "Borrower", "Currency", "Amount", "Note"], data)


@router.get("/export/schedule.csv")
def export_schedule(request: Request, loan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    loan = _owned(db, user, loan_id)
    today = _now().date()
    fig = figures_for(load_facts(db, [loan]), today)[0][1]
    rows = []
    for a in fig.allocations:
        r = installment_out(a, today)
        rows.append([r.number, r.due_date, r.principal, r.interest, r.total, r.paid_principal, r.paid_interest, r.outstanding, r.status])
    header = ["Installment", "Due", "Principal", "Interest", "Total", "Paid principal", "Paid interest", "Still owed", "Status"]
    borrower = _names(db, user).get(loan.borrower_id, "loan")
    slug = "".join(c if c.isalnum() else "-" for c in borrower.lower())[:30].strip("-") or "loan"
    return _csv(request, db, user, "schedule", f"schedule-{slug}", header, rows)


@router.get("/export/positions.csv")
def export_positions(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    accounts = db.scalars(select(PaperAccount).where(PaperAccount.user_id == user.id).order_by(PaperAccount.created_at, PaperAccount.id)).all()
    rows = []
    for a in accounts:
        out = _account_out(db, a)
        for p in out.positions:
            rows.append([a.name, a.currency, p.symbol, p.quantity, p.avg_entry_price, p.last_close, p.price_date,
                         p.market_value, p.unrealized_pnl, p.realized_pnl, "simulated"])
    header = ["Account", "Currency", "Symbol", "Quantity", "Average entry price", "Last close", "Price date",
              "Market value", "Unrealized profit/loss", "Realized profit/loss", "Note"]
    return _csv(request, db, user, "positions", "paper-positions", header, rows)

