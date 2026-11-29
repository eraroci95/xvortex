import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { Field } from "../components/ui/Field";
import { Vortex, VortexMark } from "../components/ui/Vortex";
import { ApiError } from "../lib/api";

export default function Login() {
  const { user, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needCode, setNeedCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={(location.state as { from?: string } | null)?.from ?? "/"} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await login(email, password, needCode ? code : undefined);
      if (res.totpRequired) setNeedCode(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-full lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      {/* The vortex is the one loud thing in the app, so it gets a whole panel to itself. */}
      <section className="hidden flex-col justify-between border-r border-line/15 bg-panel p-12 lg:flex">
        <div className="flex items-center gap-3">
          <VortexMark size={28} />
          <p className="text-lg font-semibold tracking-tight">XVORTEX</p>
        </div>
        <div className="flex justify-center py-8"><Vortex size={380} /></div>
        <p className="max-w-sm text-lg leading-snug text-dim">Your loans, markets and simulated portfolio in one private workspace.</p>
      </section>

      <section className="flex items-center justify-center px-6 py-10">
        <form onSubmit={onSubmit} className="w-full max-w-sm" noValidate>
          <div className="mb-10 flex items-center gap-3 lg:hidden">
            <VortexMark size={32} />
            <p className="text-lg font-semibold tracking-tight">XVORTEX</p>
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">Sign in</h1>
          <p className="mt-2 text-sm text-dim">Accounts are created by the administrator.</p>
          <Field className="mt-8" label="Email" type="email" autoComplete="username" required readOnly={needCode}
            value={email} onChange={(e) => setEmail(e.target.value)} />
          <Field className="mt-4" label="Password" type="password" autoComplete="current-password" required readOnly={needCode}
            value={password} onChange={(e) => setPassword(e.target.value)} />
          {needCode && (
            <Field className="mt-4" label="Authentication code" autoComplete="one-time-code" required autoFocus
              hint="The 6-digit code from your authenticator app, or one of your recovery codes."
              value={code} onChange={(e) => setCode(e.target.value)} />
          )}
          {error && <p role="alert" className="mt-4 text-sm text-danger">{error}</p>}
          <button className="btn btn-primary mt-8 w-full" disabled={busy || !email || !password || (needCode && !code)}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
            {busy ? "Signing in" : needCode ? "Verify and sign in" : "Sign in"}
          </button>
          {needCode && (
            <button type="button" className="btn btn-ghost mt-3 w-full" onClick={() => { setNeedCode(false); setCode(""); setError(null); }}>
              Back
            </button>
          )}
        </form>
      </section>
    </main>
  );
}
