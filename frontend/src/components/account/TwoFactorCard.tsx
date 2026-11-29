import { useState, type FormEvent } from "react";
import { Loader2, ShieldCheck } from "lucide-react";
import { useAuth, type User } from "../../auth/AuthContext";
import { Field } from "../ui/Field";
import { api, ApiError } from "../../lib/api";

type Stage =
  | { name: "idle" }
  | { name: "setup"; secret: string; uri: string }
  | { name: "codes"; codes: string[] };

function groups(secret: string): string {
  return secret.match(/.{1,4}/g)?.join(" ") ?? secret;
}

export function TwoFactorCard() {
  const { user, updateUser } = useAuth();
  const [stage, setStage] = useState<Stage>({ name: "idle" });
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  async function refreshUser() {
    const s = await api<{ user: User }>("/api/auth/me");
    updateUser(s.user);
  }

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : fallback);
    } finally {
      setBusy(false);
    }
  }

  const start = () => run(async () => {
    const s = await api<{ secret: string; otpauth_uri: string }>("/api/auth/totp/setup", { method: "POST" });
    setCode("");
    setStage({ name: "setup", secret: s.secret, uri: s.otpauth_uri });
  }, "Could not start the setup. Try again.");

  const enable = (e: FormEvent) => {
    e.preventDefault();
    return run(async () => {
      const s = await api<{ recovery_codes: string[] }>("/api/auth/totp/enable", { method: "POST", body: { code } });
      setCode("");
      setStage({ name: "codes", codes: s.recovery_codes });
      await refreshUser();
    }, "Could not turn on two-factor sign-in. Try again.");
  };

  const disable = (e: FormEvent) => {
    e.preventDefault();
    return run(async () => {
      await api("/api/auth/totp/disable", { method: "POST", body: { password, code } });
      setCode("");
      setPassword("");
      await refreshUser();
    }, "Could not turn off two-factor sign-in. Try again.");
  };

  async function copyCodes(codes: string[]) {
    try {
      await navigator.clipboard.writeText(codes.join("\n"));
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  const enabled = user?.totp_enabled ?? false;

  return (
    <div className="surface mt-6 w-full max-w-md rounded-2xl p-6">
      <h2 className="flex items-center gap-2 font-semibold">
        <ShieldCheck className="h-4 w-4 text-accent" aria-hidden />Two-factor sign-in
      </h2>

      {stage.name === "codes" && (
        <div className="mt-3">
          <p className="text-sm text-dim">
            Two-factor sign-in is on. Save these recovery codes somewhere safe. Each works once if you lose your phone.
            They are not shown again.
          </p>
          <ul className="num mt-4 grid grid-cols-2 gap-2 text-sm" aria-label="Recovery codes">
            {stage.codes.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn btn-ghost" onClick={() => void copyCodes(stage.codes)}>{copied ? "Copied" : "Copy codes"}</button>
            <button className="btn btn-primary" onClick={() => { setStage({ name: "idle" }); setCopied(false); }}>I have saved them</button>
          </div>
        </div>
      )}

      {stage.name === "setup" && (
        <form className="mt-3" onSubmit={(e) => void enable(e)}>
          <p className="text-sm text-dim">
            In an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password and others), add an account
            with this key, then type the 6-digit code it shows.
          </p>
          <p className="num mt-3 select-all break-all rounded-xl border border-line p-3 text-sm" aria-label="Setup key">{groups(stage.secret)}</p>
          <p className="mt-2 text-xs text-dim">
            On a phone with an authenticator app installed you can <a className="underline" href={stage.uri}>open it directly</a>.
          </p>
          <Field className="mt-4" label="6-digit code" inputMode="numeric" autoComplete="one-time-code" required
            value={code} onChange={(e) => setCode(e.target.value)} />
          {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
          <div className="mt-4 flex gap-2">
            <button className="btn btn-primary" disabled={busy || code.trim().length < 6}>
              {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}Turn on
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => { setStage({ name: "idle" }); setError(null); }}>Cancel</button>
          </div>
        </form>
      )}

      {stage.name === "idle" && !enabled && (
        <div className="mt-3">
          <p className="text-sm text-dim">
            Ask for a code from an authenticator app on your phone, in addition to your password, every time you sign in.
          </p>
          {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
          <button className="btn btn-ghost mt-4" disabled={busy} onClick={() => void start()}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}Set up two-factor sign-in
          </button>
        </div>
      )}

      {stage.name === "idle" && enabled && (
        <form className="mt-3" onSubmit={(e) => void disable(e)}>
          <p role="status" className="text-sm text-accent">Two-factor sign-in is on.</p>
          <p className="mt-2 text-sm text-dim">To turn it off, enter your password and a current code (or a recovery code).</p>
          <Field className="mt-4" label="Password" type="password" autoComplete="current-password" required
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <Field className="mt-4" label="Code" autoComplete="one-time-code" required
            value={code} onChange={(e) => setCode(e.target.value)} />
          {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
          <button className="btn btn-ghost mt-4" disabled={busy || !password || !code}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}Turn off two-factor sign-in
          </button>
        </form>
      )}
    </div>
  );
}
