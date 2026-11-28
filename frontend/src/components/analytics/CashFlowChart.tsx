import { useState } from "react";
import { formatMoney } from "../../lib/format";
import type { CashFlowCurrency } from "../../lib/types";

const W = 720;
const H = 240;
const PAD = { l: 64, r: 8, t: 10, b: 36 };

const monthLabel = (m: string) => {
  const [y, mo] = m.split("-").map(Number);
  return new Intl.DateTimeFormat(undefined, { month: "short", year: "2-digit", timeZone: "UTC" }).format(new Date(Date.UTC(y, mo - 1, 1)));
};

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  return Math.ceil(v / p) * p;
}

export function CashFlowChart({ data, currentMonth }: { data: CashFlowCurrency; currentMonth: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const cur = data.currency;
  const rows = data.months.map((m) => ({ month: m.month, received: Number(m.received), expected: Number(m.expected) }));
  const max = niceMax(Math.max(...rows.map((r) => Math.max(r.received, r.expected))));
  const slot = (W - PAD.l - PAD.r) / rows.length;
  const bar = Math.min(12, slot * 0.38);
  const y = (v: number) => PAD.t + (1 - v / max) * (H - PAD.t - PAD.b);
  const base = y(0);
  const ticks = [0, max / 2, max];
  const shown = hover ?? rows.findIndex((r) => r.month === currentMonth);
  const focus = rows[shown >= 0 ? shown : 0];

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ul className="flex flex-wrap gap-4 text-xs" aria-label="Legend">
          <li className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: "rgb(var(--chart-1))" }} />Received</li>
          <li className="flex items-center gap-1.5">
            <svg width="12" height="12" aria-hidden><rect x="0.75" y="0.75" width="10.5" height="10.5" rx="2" fill="none" stroke="rgb(var(--chart-3))" strokeWidth="1.5" strokeDasharray="3 2" /></svg>
            Still owed, by due month
          </li>
        </ul>
        <button className="btn btn-ghost print:hidden" onClick={() => setAsTable((t) => !t)}>{asTable ? "Show chart" : "Show as table"}</button>
      </div>

      {asTable ? (
        <div className="mt-3 max-h-80 overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-panel text-xs uppercase tracking-wide text-dim">
              <tr><th className="py-1 pr-3">Month</th><th className="pr-3 text-right">Received</th><th className="text-right">Still owed</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.month} className="border-t border-line/15 num">
                  <td className="py-1 pr-3">{monthLabel(r.month)}</td>
                  <td className="pr-3 text-right">{r.received ? formatMoney(r.received, cur) : "—"}</td>
                  <td className="text-right">{r.expected ? formatMoney(r.expected, cur) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <p className="num mt-2 text-sm">
            {monthLabel(focus.month)} · received {formatMoney(focus.received, cur)} · still owed {formatMoney(focus.expected, cur)}
          </p>
          <svg viewBox={`0 0 ${W} ${H}`} className="mt-1 w-full" role="img"
            aria-label={`Monthly cash flow in ${cur}: payments received and amounts still owed`} onPointerLeave={() => setHover(null)}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="rgb(var(--line) / 0.12)" />
                <text x={PAD.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="rgb(var(--dim))">{formatMoney(t, cur).replace(/\s/g, " ")}</text>
              </g>
            ))}
            {rows.map((r, i) => {
              const x0 = PAD.l + i * slot + slot / 2;
              return (
                <g key={r.month}>
                  {hover === i && <rect x={PAD.l + i * slot} y={PAD.t} width={slot} height={H - PAD.t - PAD.b} fill="rgb(var(--line) / 0.08)" />}
                  {r.received > 0 && <rect x={x0 - bar - 1} y={y(r.received)} width={bar} height={base - y(r.received)} rx={3} fill="rgb(var(--chart-1))" />}
                  {r.expected > 0 && (
                    <rect x={x0 + 1} y={y(r.expected)} width={bar} height={base - y(r.expected)} rx={3}
                      fill="rgb(var(--chart-3) / 0.25)" stroke="rgb(var(--chart-3))" strokeWidth={1.5} strokeDasharray="3 2" />
                  )}
                  {(i % 3 === 0 || r.month === currentMonth) && (
                    <text x={x0} y={H - 18} textAnchor="middle" fontSize="10" fill="rgb(var(--dim))" fontWeight={r.month === currentMonth ? 700 : 400}>{monthLabel(r.month)}</text>
                  )}
                  <rect x={PAD.l + i * slot} y={PAD.t} width={slot} height={H - PAD.t - PAD.b} fill="transparent" onPointerEnter={() => setHover(i)} />
                </g>
              );
            })}
          </svg>
        </>
      )}

      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
        <div><dt className="text-dim">Overdue now</dt><dd className={`num ${Number(data.overdue) > 0 ? "text-danger" : ""}`}>{formatMoney(data.overdue, cur)}</dd></div>
        <div><dt className="text-dim">Still owed after this window</dt><dd className="num">{formatMoney(data.later, cur)}</dd></div>
        <div><dt className="text-dim">Received before this window</dt><dd className="num">{formatMoney(data.received_before, cur)}</dd></div>
      </dl>
    </div>
  );
}
