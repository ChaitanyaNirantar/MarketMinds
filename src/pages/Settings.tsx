import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, Card, Field, PageHeader } from '../components/ui';
import { useApp } from '../store/AppStore';

type Status = { error?: string; busy?: boolean };

// Each form keeps its own error so one failure never shows in the global error bar twice.
function useAction() {
  const [status, setStatus] = useState<Status>({});
  const run = async (fn: () => Promise<void>) => {
    setStatus({ busy: true });
    try {
      await fn();
      setStatus({});
      return true;
    } catch (err) {
      setStatus({ error: err instanceof Error ? err.message : 'Something went wrong. Try again.' });
      return false;
    }
  };
  return [status, run] as const;
}

export default function Settings() {
  const { email, changeEmail, changePassword, deleteAccount, notify } = useApp();
  const navigate = useNavigate();

  const [newEmail, setNewEmail] = useState('');
  const [emailPassword, setEmailPassword] = useState('');
  const [emailStatus, runEmail] = useAction();

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [passwordStatus, runPassword] = useAction();
  const mismatch = confirm && next !== confirm ? 'The new passwords do not match.' : '';

  const [deletePassword, setDeletePassword] = useState('');
  const [typed, setTyped] = useState('');
  const [deleteStatus, runDelete] = useAction();

  const submitEmail = async (e: FormEvent) => {
    e.preventDefault();
    if (await runEmail(() => changeEmail(newEmail, emailPassword))) {
      setNewEmail(''); setEmailPassword('');
      notify('Email updated. Use it the next time you log in.');
    }
  };
  const submitPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (mismatch) return;
    if (await runPassword(() => changePassword(current, next))) {
      setCurrent(''); setNext(''); setConfirm('');
      notify('Password changed. Other devices have been signed out.');
    }
  };
  const submitDelete = async (e: FormEvent) => {
    e.preventDefault();
    if (await runDelete(() => deleteAccount(deletePassword))) navigate('/login', { replace: true });
  };

  return <>
    <PageHeader title="Account settings" subtitle={`Signed in as ${email || 'your account'}`} />
    <div className="grid max-w-2xl gap-5">
      <Card title="Email" subtitle="This is the address you log in with." className="p-5">
        <form onSubmit={submitEmail} className="grid gap-4">
          <Field label="New email" required>
            <input className="input" type="email" autoComplete="email" required value={newEmail} onChange={(e) => setNewEmail(e.target.value)} />
          </Field>
          <Field label="Current password" required>
            <input className="input" type="password" autoComplete="current-password" required value={emailPassword} onChange={(e) => setEmailPassword(e.target.value)} />
          </Field>
          {emailStatus.error && <p role="alert" className="text-sm text-rose-700">{emailStatus.error}</p>}
          <div><Button variant="primary" type="submit" disabled={emailStatus.busy}>{emailStatus.busy ? 'Saving…' : 'Update email'}</Button></div>
        </form>
      </Card>

      <Card title="Password" subtitle="At least 8 characters, not a common password and not all numbers." className="p-5">
        <form onSubmit={submitPassword} className="grid gap-4">
          <Field label="Current password" required>
            <input className="input" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
          <Field label="New password" required>
            <input className="input" type="password" autoComplete="new-password" required minLength={8} value={next} onChange={(e) => setNext(e.target.value)} />
          </Field>
          <Field label="Confirm new password" required error={mismatch}>
            <input className="input" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          {passwordStatus.error && <p role="alert" className="text-sm text-rose-700">{passwordStatus.error}</p>}
          <div><Button variant="primary" type="submit" disabled={passwordStatus.busy || !!mismatch}>{passwordStatus.busy ? 'Saving…' : 'Change password'}</Button></div>
        </form>
      </Card>

      <Card title="Delete account" subtitle="Permanently removes your business, documents, campaigns, posts, results and any connected Instagram account. This cannot be undone." className="border-rose-200 p-5">
        <form onSubmit={submitDelete} className="grid gap-4">
          <Field label='Type "DELETE" to confirm' required>
            <input className="input" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </Field>
          <Field label="Current password" required>
            <input className="input" type="password" autoComplete="current-password" required value={deletePassword} onChange={(e) => setDeletePassword(e.target.value)} />
          </Field>
          {deleteStatus.error && <p role="alert" className="text-sm text-rose-700">{deleteStatus.error}</p>}
          <div><Button variant="danger" type="submit" disabled={deleteStatus.busy || typed !== 'DELETE' || !deletePassword}>{deleteStatus.busy ? 'Deleting…' : 'Delete my account'}</Button></div>
        </form>
      </Card>
    </div>
  </>;
}
