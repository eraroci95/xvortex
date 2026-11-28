import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, Printer } from "lucide-react";
import { CashFlowChart } from "../components/analytics/CashFlowChart";
import { RiskBadge } from "../components/loans/labels";
import { ApiError, downloadFile } from "../lib/api";
import { formatDate, formatDateTime, formatMoney, isNegative } from "../lib/format";
import type { CashFlowReport, LoansReport, PaperAccount } from "../lib/types";
import { useApi } from "../lib/useApi";

const today = () => new Date().toISOString().slice(0, 10);

const EXPORTS = [
  { path: "/api/analytics/export/loans.csv", file: "loans", label: "Loans" },
  { path: "/api/analytics/export/payments.csv", file: "loan-payments", label: "Loan payments" },
  { path: "/api/analytics/export/positions.csv", file: "paper-positions", label: "Paper positions" },
] as const;

function Stat({ label, value, tone }: { label: string; value: string; tone?: "bad" }) {
  return (
    <div className="rounded-xl border border-line/15 p-3">
      <p className="text-xs uppercase tracking-wide text-dim">{label}</p>
      <p className={`mt-1 text-lg num ${tone === "bad" ? "text-danger" : ""}`}>{value}</p>
    </div>
  );
}

export default function Analytics() {
  const loans = useApi<LoansReport>("/api/analytics/loans");
  const flow = useApi<CashFlowReport>("/api/analytics/cashflow");
  const paper = useApi<PaperAccount[]>("/api/paper/accounts");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function download(path: string, file: string) {
    setBusy(file);
    setError(null);
    try {
      await downloadFile(path, `xvortex-${file}-${today()}.csv`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed. Try again.");
    } finally {
      setBusy(null);
    }
  }

  const generated = loans.data?.generated_at ?? flow.data?.generated_at;
  const currentMonth = (flow.data?.today ?? today()).slice(0, 7);
  const empty = loans.data && flow.data && paper.data && loans.data.currencies.length === 0 && flow.data.currencies.length === 0 && paper.data.length === 0;

  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Analytics</h1>
          <p className="mt-1 text-sm text-dim">
            Reports from your own loans, payments and simulated paper accounts{generated ? `, as of ${formatDateTime(generated)}` : ""}.
            Amounts in different currencies are never added together.
          </p>
        </div>
        <button className="btn btn-primary print:hidden" onClick={() => window.print()}>
          <Printer className="h-4 w-4" aria-hidden />Print or save as PDF
        </button>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 print:hidden">
        <span className="text-sm text-dim">Export CSV:</span>
        {EXPORTS.map((e) => (
          <button key={e.file} className="btn btn-ghost" disabled={busy !== null} onClick={() => void download(e.path, e.file)}>
            <Download className="h-4 w-4" aria-hidden />{e.label}
          </button>
        ))}
        <span className="text-xs text-dim">A single loan's schedule can be exported from its page.</span>
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      {(loans.error || flow.error || paper.error) && <p role="alert" className="mt-3 text-sm text-danger">{loans.error ?? flow.error ?? paper.error}</p>}
      {empty && <p className="glass mt-6 rounded-2xl p-6 text-sm text-dim">Nothing to report yet. Add loans in Loans or a practice account in Paper Trading.</p>}

      {loans.data?.currencies.map((c) => (
        <div key={c.currency} className="glass mt-6 rounded-2xl p-6">
          <h2 className="text-lg font-semibold">Loans in {c.currency}</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Lent (open loans)" value={formatMoney(c.totals.total_lent, c.currency)} />
            <Stat label="Principal outstanding" value={formatMoney(c.totals.outstanding_principal, c.currency)} />
            <Stat label="Interest still to come" value={formatMoney(c.totals.remaining_interest, c.currency)} />
            <Stat label="Overdue" value={formatMoney(c.totals.overdue_amount, c.currency)} tone={Number(c.totals.overdue_amount) > 0 ? "bad" : undefined} />
          </div>
          <p className="mt-3 text-sm text-dim">
            {c.totals.active_loans} open loan{c.totals.active_loans === 1 ? "" : "s"}, {c.totals.overdue_loans} overdue. Risk flags:{" "}
            {c.totals.risk_high} high, {c.totals.risk_medium} medium, {c.totals.risk_low} low. These are rule-based summaries of past
            payments, not predictions.
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-dim">
                <tr><th className="py-2 pr-3 font-medium">Borrower</th><th className="py-2 pr-3 text-right font-medium">Outstanding</th>
                  <th className="py-2 pr-3 text-right font-medium">Overdue</th><th className="py-2 pr-3 font-medium">Next payment</th>
                  <th className="py-2 font-medium">Risk</th></tr>
              </thead>
              <tbody>
                {c.loans.map((l) => (
                  <tr key={l.id} className="border-t border-line/15">
                    <td className="py-2 pr-3"><Link to={`/loans/${l.id}`} className="text-cyan hover:underline">{l.borrower_name}</Link></td>
                    <td className="py-2 pr-3 text-right num">{formatMoney(l.outstanding_principal, c.currency)}</td>
                    <td className={`py-2 pr-3 text-right num ${Number(l.overdue_amount) > 0 ? "text-danger" : ""}`}>{formatMoney(l.overdue_amount, c.currency)}</td>
                    <td className="py-2 pr-3">{l.next_due_date && l.next_due_amount ? <><span className="num">{formatMoney(l.next_due_amount, c.currency)}</span> <span className="text-dim">{formatDate(l.next_due_date, "UTC")}</span></> : "—"}</td>
                    <td className="py-2"><RiskBadge risk={l.risk} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      {flow.data?.currencies.map((c) => (
        <div key={c.currency} className="glass mt-6 rounded-2xl p-6">
          <h2 className="text-lg font-semibold">Cash flow in {c.currency}</h2>
          <p className="mt-1 text-sm text-dim">Payments received over the past 12 months, and what is still owed on open loans by due month over the next 12. Installments already past due are shown as overdue, not in a past month.</p>
          <div className="mt-4"><CashFlowChart data={c} currentMonth={currentMonth} /></div>
        </div>
      ))}

      {paper.data && paper.data.length > 0 && (
        <div className="glass mt-6 rounded-2xl p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Paper trading</h2>
            <span className="rounded-full border border-violet/40 px-2 py-0.5 text-xs text-violet">Simulated</span>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[34rem] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-dim">
                <tr><th className="py-2 pr-3 font-medium">Account</th><th className="py-2 pr-3 text-right font-medium">Cash</th>
                  <th className="py-2 pr-3 text-right font-medium">Total value</th><th className="py-2 pr-3 text-right font-medium">Unrealized</th>
                  <th className="py-2 text-right font-medium">Realized</th></tr>
              </thead>
              <tbody>
                {paper.data.map((a) => (
                  <tr key={a.id} className="border-t border-line/15">
                    <td className="py-2 pr-3">{a.name} <span className="text-dim">{a.currency}</span></td>
                    <td className="py-2 pr-3 text-right num">{formatMoney(a.cash_balance, a.currency)}</td>
                    <td className="py-2 pr-3 text-right num">{a.equity !== null ? formatMoney(a.equity, a.currency) : <span className="text-dim">needs prices</span>}</td>
                    <td className={`py-2 pr-3 text-right num ${a.unrealized_pnl && isNegative(a.unrealized_pnl) ? "text-danger" : ""}`}>{a.unrealized_pnl !== null ? formatMoney(a.unrealized_pnl, a.currency) : "—"}</td>
                    <td className={`py-2 text-right num ${isNegative(a.realized_pnl) ? "text-danger" : ""}`}>{formatMoney(a.realized_pnl, a.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-dim">Valued at the latest saved end-of-day closes. Practice money only; no real orders are placed.</p>
        </div>
      )}
    </section>
  );
}
