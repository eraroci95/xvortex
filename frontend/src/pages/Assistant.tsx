import { useEffect, useRef, useState, type FormEvent } from "react";
import { Loader2, Send } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { AssistantScope, AssistantStatus, ChatMessage, ChatReply } from "../lib/types";
import { useApi } from "../lib/useApi";

const SCOPES: { id: AssistantScope; label: string; hint: string }[] = [
  { id: "loans", label: "Loans", hint: "Open loans as Loan A, B, C: amounts, dates, overdue and risk flags. No names or notes." },
  { id: "paper", label: "Paper trading", hint: "Simulated accounts: cash, positions, saved prices and profit/loss." },
  { id: "market", label: "Market", hint: "Watchlist symbols with their last saved end-of-day close." },
];

interface Turn extends ChatMessage { scopes?: AssistantScope[]; truncated?: boolean }

export default function Assistant() {
  const { data: status, error: statusError } = useApi<AssistantStatus>("/api/assistant/status");
  const [scopes, setScopes] = useState<AssistantScope[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [turns, busy]);
  // The preview shows what a question would send, so it goes stale as soon as the choice changes.
  useEffect(() => setPreview(null), [scopes]);

  const toggle = (id: AssistantScope) => setScopes((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  async function showPreview() {
    setPreviewBusy(true);
    setError(null);
    try {
      setPreview((await api<{ text: string }>("/api/assistant/context", { method: "POST", body: { scopes } })).text);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load the preview.");
    } finally {
      setPreviewBusy(false);
    }
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    const next: Turn[] = [...turns, { role: "user", content: text, scopes }];
    setTurns(next);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const res = await api<ChatReply>("/api/assistant/chat", {
        method: "POST",
        body: { messages: next.map(({ role, content }) => ({ role, content })), scopes },
      });
      setTurns([...next, { role: "assistant", content: res.reply, truncated: res.truncated }]);
    } catch (err) {
      setTurns(turns);        // the question was not answered, so take it back out of the conversation
      setInput(text);
      setError(err instanceof ApiError ? err.message : "The assistant could not answer. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h1 className="text-2xl font-semibold">Assistant</h1>
      <p className="mt-1 text-sm text-dim">
        Ask for plain-language explanations of your own numbers. It cannot change anything in the app, and it is not financial advice.
      </p>

      {statusError && <p role="alert" className="mt-4 text-sm text-danger">{statusError}</p>}
      {status && !status.enabled && (
        <div className="surface mt-6 rounded-2xl p-6 text-sm">
          <p className="font-medium">The assistant is turned off.</p>
          <p className="mt-2 text-dim">
            It uses the Anthropic API with your own key. Add <code>ANTHROPIC_API_KEY=...</code> to <code>backend\.env</code> and restart the backend
            to turn it on. Nothing is sent anywhere until you do.
          </p>
        </div>
      )}

      {status?.enabled && (
        <>
          <fieldset className="surface mt-6 rounded-2xl p-5">
            <legend className="px-1 text-sm font-semibold">What may it see for your next question?</legend>
            <p className="mt-1 text-xs text-dim">Nothing is shared unless you tick it. This is sent to Anthropic with each question you ask, and is not saved by this app.</p>
            <div className="mt-3 space-y-2">
              {SCOPES.map((s) => (
                <label key={s.id} className="flex items-start gap-2 text-sm">
                  <input type="checkbox" className="mt-1" checked={scopes.includes(s.id)} onChange={() => toggle(s.id)} />
                  <span><span className="font-medium">{s.label}</span><span className="block text-xs text-dim">{s.hint}</span></span>
                </label>
              ))}
            </div>
            <div className="mt-4">
              <button type="button" className="btn btn-ghost" disabled={previewBusy} onClick={() => void showPreview()}>
                {previewBusy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}Show exactly what will be sent
              </button>
            </div>
            {preview !== null && <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap rounded-xl border border-line/15 p-3 text-xs">{preview}</pre>}
          </fieldset>

          <div className="surface mt-6 rounded-2xl p-5">
            <div aria-live="polite" className="max-h-[28rem] space-y-4 overflow-y-auto pr-1">
              {turns.length === 0 && <p className="text-sm text-dim">Try: “Why is one of my loans flagged?” or “What does RSI mean on my watchlist?” Tick the matching categories first.</p>}
              {turns.map((t, i) => (
                <div key={i} className={t.role === "user" ? "text-right" : ""}>
                  <p className="text-xs text-dim">
                    {t.role === "user" ? `You${t.scopes && t.scopes.length ? ` · shared: ${t.scopes.join(", ")}` : " · no data shared"}` : "Assistant"}
                  </p>
                  {/* Plain text only: a reply is never interpreted as HTML. */}
                  <p className={`mt-1 inline-block max-w-[85%] whitespace-pre-wrap rounded-xl border px-3 py-2 text-left text-sm ${t.role === "user" ? "border-accent/30" : "border-line/20"}`}>{t.content}</p>
                  {t.truncated && <p className="text-xs text-sand">This answer was cut off at the length limit.</p>}
                </div>
              ))}
              {busy && <p className="text-sm text-dim" role="status"><Loader2 className="mr-1 inline h-4 w-4 animate-spin" aria-hidden />Thinking…</p>}
              <div ref={endRef} />
            </div>
            {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
            <form onSubmit={(e) => void send(e)} className="mt-4 flex gap-2">
              <label htmlFor="ask" className="sr-only">Your question</label>
              <textarea id="ask" className="field min-h-12 flex-1" rows={2} maxLength={4000} value={input} placeholder="Ask about your numbers…"
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} />
              <button className="btn btn-primary self-end" disabled={busy || !input.trim()}><Send className="h-4 w-4" aria-hidden />Send</button>
            </form>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-dim">
              <span>Not saved: closing or reloading this page clears the conversation. Model: {status.model}. Limit: {status.messages_per_hour} questions an hour. It can be wrong; check important numbers on the other pages.</span>
              {turns.length > 0 && <button className="btn btn-ghost" onClick={() => { setTurns([]); setError(null); }}>New conversation</button>}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
