import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Loader2, Upload } from "lucide-react";
import { useAuth, type User } from "../auth/AuthContext";
import { TwoFactorCard } from "../components/account/TwoFactorCard";
import { Field } from "../components/ui/Field";
import { api, ApiError, downloadFile, setCsrfToken } from "../lib/api";
import { MIN_PASSWORD_LENGTH } from "../lib/password";

export default function Account() {
  const { user, updateUser } = useAuth();
  const navigate = useNavigate();
  const forced = user?.must_change_password ?? false;
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [backingUp, setBackingUp] = useState(false);
  const [backupError, setBackupError] = useState<string | null>(null);

  const fileInput = useRef<HTMLInputElement>(null);
  const [replace, setReplace] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState<string | null>(null);
  const [restoreDone, setRestoreDone] = useState<string | null>(null);

  async function restore(file: File) {
    setRestoreError(null);
    setRestoreDone(null);
    let backup: unknown;
    try {
      backup = JSON.parse(await file.text());
    } catch {
      setRestoreError("That file is not a valid backup (it could not be read as JSON).");
      return;
    }
    if (replace && !window.confirm("This deletes all your current loans, borrowers, watchlists and practice accounts, then restores the backup. Continue?")) {
      return;
    }
    setRestoring(true);
    try {
      const res = await api<{ restored: Record<string, number> }>("/api/backup/restore", { method: "POST", body: { replace, backup } });
      const r = res.restored;
      setRestoreDone(`Restored ${r.borrowers ?? 0} borrowers, ${r.loans ?? 0} loans, ${r.loan_payments ?? 0} payments, ${r.watchlists ?? 0} watchlists and ${r.paper_accounts ?? 0} practice accounts.`);
      setReplace(false);
    } catch (err) {
      setRestoreError(err instanceof ApiError ? err.message : "Could not restore the backup. Nothing was changed.");
    } finally {
      setRestoring(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function backup() {
    setBackingUp(true);
    setBackupError(null);
    try {
      await downloadFile("/api/backup/export.json", `xvortex-backup-${new Date().toISOString().slice(0, 10)}.json`);
    } catch (err) {
      setBackupError(err instanceof ApiError ? err.message : "Could not create the backup. Try again.");
    } finally {
      setBackingUp(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setDone(false);
    if (next !== repeat) {
      setError("The new password and its repeat do not match.");
      return;
    }
    setBusy(true);
    try {
      // The server replaces every session, this one included, and returns the new CSRF token.
      const s = await api<{ csrf_token: string; user: User }>("/api/auth/password", {
        method: "POST",
        body: { current_password: current, new_password: next },
      });
      setCsrfToken(s.csrf_token);
      updateUser(s.user);
      setCurrent("");
      setNext("");
      setRepeat("");
      setDone(true);
      if (forced) navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change the password. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h1 className="text-2xl font-semibold">Account</h1>
      <p className="mt-1 text-sm text-dim">{user?.display_name} · {user?.email}</p>
      {forced && (
        <p role="alert" className="mt-4 max-w-md rounded-xl border border-line p-4 text-sm">
          Your password was set by an administrator. Choose your own password below to continue.
        </p>
      )}

      <form onSubmit={(e) => void submit(e)} className="surface mt-6 w-full max-w-md rounded-2xl p-6">
        <h2 className="font-semibold">Change password</h2>
        <p className="mt-1 text-sm text-dim">You stay signed in here. Every other device is signed out.</p>
        <Field className="mt-5" label="Current password" type="password" autoComplete="current-password" required
          value={current} onChange={(e) => setCurrent(e.target.value)} />
        <Field className="mt-4" label="New password" type="password" autoComplete="new-password" required
          minLength={MIN_PASSWORD_LENGTH} hint={`At least ${MIN_PASSWORD_LENGTH} characters.`}
          value={next} onChange={(e) => setNext(e.target.value)} />
        <Field className="mt-4" label="Repeat new password" type="password" autoComplete="new-password" required
          value={repeat} onChange={(e) => setRepeat(e.target.value)} />
        {error && <p role="alert" className="mt-4 text-sm text-danger">{error}</p>}
        {done && <p role="status" className="mt-4 text-sm text-accent">Password changed. Other devices were signed out.</p>}
        <button className="btn btn-primary mt-6 w-full" disabled={busy || !current || !next || !repeat}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
          {busy ? "Saving" : "Change password"}
        </button>
      </form>

      <TwoFactorCard />

      <div className="surface mt-6 w-full max-w-md rounded-2xl p-6">
        <h2 className="font-semibold">Back up your data</h2>
        <p className="mt-1 text-sm text-dim">
          Saves a file with all your borrowers, loans, payments, watchlists and practice accounts. It never contains
          your password. Keep it somewhere private: it holds your loan details.
        </p>
        {backupError && <p role="alert" className="mt-4 text-sm text-danger">{backupError}</p>}
        <button className="btn btn-ghost mt-4" disabled={backingUp} onClick={() => void backup()}>
          {backingUp ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Download className="h-4 w-4" aria-hidden />}
          {backingUp ? "Preparing" : "Download backup"}
        </button>
      </div>

      <div className="surface mt-6 w-full max-w-md rounded-2xl p-6">
        <h2 className="font-semibold">Restore from a backup</h2>
        <p className="mt-1 text-sm text-dim">
          Choose a backup file made here. It is added to this account with new ids. If you already have data, tick the
          box below to replace it. A file with any problem changes nothing.
        </p>
        <label className="mt-4 flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
          <span>Replace my current data (deletes it first)</span>
        </label>
        {restoreError && <p role="alert" className="mt-4 text-sm text-danger">{restoreError}</p>}
        {restoreDone && <p role="status" className="mt-4 text-sm text-accent">{restoreDone}</p>}
        <input ref={fileInput} type="file" accept="application/json,.json" className="sr-only" aria-label="Backup file"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) void restore(f); }} />
        <button className="btn btn-ghost mt-4" disabled={restoring} onClick={() => fileInput.current?.click()}>
          {restoring ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Upload className="h-4 w-4" aria-hidden />}
          {restoring ? "Restoring" : "Choose backup file"}
        </button>
      </div>
    </section>
  );
}
