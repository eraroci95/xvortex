"""Monthly cash-flow buckets per currency. Pure functions; amounts in different currencies are never added.

received: payments actually recorded, grouped by the month they were received.
expected: what is still owed on unpaid installments, grouped by due month. Unpaid installments already past due
are reported separately as overdue (not placed in a past month), and anything beyond the window as later.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Flow:
    currency: str
    day: date
    amount: Decimal


@dataclass
class MonthRow:
    month: str  # YYYY-MM
    received: Decimal = ZERO
    expected: Decimal = ZERO


@dataclass
class CashFlow:
    currency: str
    months: list[MonthRow] = field(default_factory=list)
    overdue: Decimal = ZERO
    later: Decimal = ZERO  # expected after the window
    received_before: Decimal = ZERO  # received before the window


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def month_keys(today: date, back: int, forward: int) -> list[str]:
    """From `back` months before the current month to `forward` months after it, inclusive."""
    base = today.year * 12 + (today.month - 1)
    return [f"{(base + k) // 12:04d}-{(base + k) % 12 + 1:02d}" for k in range(-back, forward + 1)]


def build_cash_flow(received: list[Flow], expected: list[Flow], today: date, back: int = 11, forward: int = 11) -> list[CashFlow]:
    keys = month_keys(today, back, forward)
    first, last = keys[0], keys[-1]
    result: dict[str, CashFlow] = {}

    def of(currency: str) -> CashFlow:
        if currency not in result:
            result[currency] = CashFlow(currency, [MonthRow(k) for k in keys])
        return result[currency]

    index = {k: i for i, k in enumerate(keys)}
    for f in received:
        cf, k = of(f.currency), month_key(f.day)
        if k < first:
            cf.received_before += f.amount
        elif k in index:
            cf.months[index[k]].received += f.amount
        # a payment dated after the window cannot exist (payments are not allowed in the future)
    for f in expected:
        cf = of(f.currency)
        if f.day < today:
            cf.overdue += f.amount
            continue
        k = month_key(f.day)
        if k > last:
            cf.later += f.amount
        else:
            cf.months[index[k]].expected += f.amount
    return sorted(result.values(), key=lambda c: c.currency)
