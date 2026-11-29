import { Link } from "react-router-dom";
import { formatMoney } from "../../lib/format";
import type { DashboardSummary } from "../../lib/types";
import { Empty, Row, Unavailable, WidgetFrame } from "./WidgetFrame";

/** Share of the principal lent that has been repaid: (lent - outstanding) / lent, both straight from the totals. */
function RepaymentRing({ lent, outstanding }: { lent: string; outstanding: string }) {
  const total = Number(lent);
  const left = Number(outstanding);
  const repaid = total > 0 && Number.isFinite(left) ? Math.min(1, Math.max(0, (total - left) / total)) : 0;
  const percent = Math.round(repaid * 100);
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="relative h-24 w-24 shrink-0" role="img" aria-label={`${percent} percent of the principal repaid`}>
      <svg viewBox="0 0 88 88" className="h-full w-full -rotate-90" aria-hidden="true">
        <circle cx="44" cy="44" r={radius} fill="none" stroke="rgb(var(--line) / 0.2)" strokeWidth="6" />
        {repaid > 0 && (
          <circle cx="44" cy="44" r={radius} fill="none" stroke="rgb(var(--accent))" strokeWidth="6" strokeLinecap="round"
            strokeDasharray={`${circumference * repaid} ${circumference}`} />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="num text-lg font-medium leading-none">{percent}%</span>
        <span className="mt-1 text-[0.6875rem] leading-none text-dim">repaid</span>
      </div>
    </div>
  );
}

export function LoansWidget({ data }: { data: DashboardSummary }) {
  const { loans } = data;
  return (
    <WidgetFrame title="Loans" aside={<Link className="text-sm text-accent hover:underline" to="/loans">Open loans</Link>}>
      {loans.length === 0 ? (
        <Empty>No active loans yet. Add a borrower and a loan to see totals here.</Empty>
      ) : (
        <div className="space-y-6">
          {loans.map((t) => (
            <div key={t.currency}>
              <div className="flex items-center gap-5">
                <RepaymentRing lent={t.total_lent} outstanding={t.outstanding_principal} />
                <div className="min-w-0">
                  <p className="text-sm text-dim">Outstanding principal{loans.length > 1 ? ` (${t.currency})` : ""}</p>
                  <p className="num mt-1 break-words text-2xl font-medium tracking-tight sm:text-3xl">{formatMoney(t.outstanding_principal, t.currency)}</p>
                </div>
              </div>
              <dl className="mt-4 divide-y divide-line/15">
                <Row label="Remaining interest" value={formatMoney(t.remaining_interest, t.currency)} />
                <Row label="Total lent" value={formatMoney(t.total_lent, t.currency)} />
                <Row label="Active loans" value={t.active_loans} />
                <Row label="Overdue loans" value={t.overdue_loans} tone={t.overdue_loans > 0 ? "danger" : undefined} />
                {t.overdue_loans > 0 && (
                  <Row label="Amount overdue" value={formatMoney(t.overdue_amount, t.currency)} tone="danger" />
                )}
                {Number(t.unapplied_payments) > 0 && (
                  <Row label="Paid beyond schedule" value={formatMoney(t.unapplied_payments, t.currency)} />
                )}
              </dl>
            </div>
          ))}
          <Unavailable>
            Remaining interest follows each loan's original schedule. Early repayments reduce principal
            but do not recalculate the interest still to come.
          </Unavailable>
        </div>
      )}
    </WidgetFrame>
  );
}
