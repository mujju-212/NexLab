'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Lock,
  KeyRound,
  Eye,
  EyeOff,
  CheckCircle2,
  Circle,
  ShieldCheck,
  AlertCircle,
  LogOut,
  Check,
  ArrowRight,
} from 'lucide-react';
import { authService } from '@/services/auth.service';
import { useAuthStore } from '@/store/auth-store';
import styles from './PasswordGate.module.css';

/**
 * Blocks the whole shell until the user replaces an admin-issued temp
 * password. Styled to match NexLab's light lavender/white auth system.
 */
export default function PasswordGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user, setUser, clearAuth } = useAuthStore();
  const needsChange = !!user?.must_change_password;

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNext, setShowNext] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { /* reactive via zustand */ }, [user]);

  if (!needsChange) return <>{children}</>;

  const rules = [
    { label: 'At least 8 characters', ok: next.length >= 8 },
    { label: 'One uppercase letter (A–Z)', ok: /[A-Z]/.test(next) },
    { label: 'One lowercase letter (a–z)', ok: /[a-z]/.test(next) },
    { label: 'One number (0–9)', ok: /\d/.test(next) },
  ];
  const allRulesOk = rules.every((r) => r.ok);
  const differsFromCurrent = !current || !next || next !== current;
  const matchesConfirm = confirm.length > 0 && next === confirm;
  const canSubmit = !busy && current.length > 0 && allRulesOk && differsFromCurrent && matchesConfirm;

  const initials = (user?.full_name || 'U')
    .split(' ')
    .filter(Boolean)
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const handleSignOut = async () => {
    await authService.logout();
    clearAuth();
    router.push('/login');
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!allRulesOk) {
      setError('Password must be at least 8 characters with uppercase, lowercase, and a number.');
      return;
    }
    if (next !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    if (next === current) {
      setError('New password must be different from your temporary password.');
      return;
    }
    setBusy(true);
    try {
      const data = await authService.changePassword(current, next);
      if (data.user) {
        setUser({ ...user!, ...data.user, must_change_password: false });
      }
    } catch (err: unknown) {
      const e2 = err as { response?: { data?: { error?: string } } };
      setError(e2?.response?.data?.error ?? 'Failed to change password. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={styles.stage}>
      <div className={styles.blob1} aria-hidden="true" />
      <div className={styles.blob2} aria-hidden="true" />

      <div className={styles.panel}>
        {/* Left NexLab context & onboarding progress rail */}
        <aside className={styles.sideRail}>
          <div className={styles.dotGrid} aria-hidden="true" />
          <div className={styles.railTop}>
            <div className={styles.brandRow}>
              <span className={styles.brandMark}>N</span>
              <span className={styles.brandName}>NexLab</span>
            </div>

            <div className={styles.accountCard}>
              <div className={styles.avatar}>{initials}</div>
              <div className={styles.accountMeta}>
                <p className={styles.accountName}>{user?.full_name || 'NexLab User'}</p>
                <p className={styles.accountEmail}>{user?.email}</p>
              </div>
            </div>

            <ol className={styles.steps}>
              <li className={`${styles.step} ${styles.stepDone}`}>
                <span className={`${styles.stepDot} ${styles.stepDotDone}`}>
                  <Check size={12} strokeWidth={3} />
                </span>
                <span>Sign in with temporary password</span>
              </li>
              <li className={`${styles.step} ${styles.stepActive}`}>
                <span className={`${styles.stepDot} ${styles.stepDotActive}`}>2</span>
                <span>Choose your permanent password</span>
              </li>
              <li className={styles.step}>
                <span className={`${styles.stepDot} ${styles.stepDotTodo}`}>3</span>
                <span>Enter your NexLab workspace</span>
              </li>
            </ol>
          </div>

          <div className={styles.railFooter}>
            <button type="button" className={styles.signOutBtn} onClick={handleSignOut}>
              <LogOut size={15} />
              <span>Sign out &amp; switch account</span>
            </button>
          </div>
        </aside>

        {/* Right Password Update Form */}
        <form onSubmit={submit} className={styles.formPane} noValidate>
          <div className={styles.mobileBrand}>
            <div className={styles.brandRow}>
              <span className={styles.brandMark}>N</span>
              <span className={styles.brandName}>NexLab</span>
            </div>
            <button
              type="button"
              onClick={handleSignOut}
              style={{
                background: 'none',
                border: 'none',
                color: '#645d78',
                fontSize: 13,
                fontWeight: 600,
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: 5,
              }}
            >
              <LogOut size={14} /> Sign out
            </button>
          </div>

          <h1 className={styles.heading}>Set your own password</h1>
          <p className={styles.subtitle}>
            Your administrator issued a temporary password for this account. Set a private password to continue.
          </p>

          <div className={styles.field}>
            <label htmlFor="pg-current" className={styles.label}>
              Temporary password <span className={styles.req}>*</span>
            </label>
            <div className={styles.inputWrap}>
              <span className={styles.inputIcon}><KeyRound size={16} /></span>
              <input
                id="pg-current"
                name="current_password"
                type={showCurrent ? 'text' : 'password'}
                autoComplete="current-password"
                value={current}
                onChange={(e) => setCurrent(e.target.value)}
                placeholder="Paste the temporary password"
                autoFocus
                required
                className={styles.input}
              />
              <button
                type="button"
                onClick={() => setShowCurrent((s) => !s)}
                aria-label={showCurrent ? 'Hide temporary password' : 'Show temporary password'}
                className={styles.eyeBtn}
              >
                {showCurrent ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <div className={styles.field}>
            <label htmlFor="pg-next" className={styles.label}>
              New password <span className={styles.req}>*</span>
            </label>
            <div className={styles.inputWrap}>
              <span className={styles.inputIcon}><Lock size={16} /></span>
              <input
                id="pg-next"
                name="new_password"
                type={showNext ? 'text' : 'password'}
                autoComplete="new-password"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                placeholder="Create a strong password"
                required
                className={styles.input}
              />
              <button
                type="button"
                onClick={() => setShowNext((s) => !s)}
                aria-label={showNext ? 'Hide new password' : 'Show new password'}
                className={styles.eyeBtn}
              >
                {showNext ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            <div className={styles.rulesBox}>
              {rules.map((r) => (
                <div key={r.label} className={`${styles.ruleItem} ${r.ok ? styles.ruleOk : ''}`}>
                  {r.ok ? <CheckCircle2 size={13} color="#16a34a" /> : <Circle size={13} color="#a1a1aa" />}
                  <span>{r.label}</span>
                </div>
              ))}
            </div>

            {current && next && next === current && (
              <p className={`${styles.inlineHint} ${styles.hintErr}`}>
                New password must be different from your temporary password.
              </p>
            )}
          </div>

          <div className={styles.field}>
            <label htmlFor="pg-confirm" className={styles.label}>
              Confirm new password <span className={styles.req}>*</span>
            </label>
            <div className={styles.inputWrap}>
              <span className={styles.inputIcon}><Lock size={16} /></span>
              <input
                id="pg-confirm"
                name="confirm_password"
                type={showConfirm ? 'text' : 'password'}
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Type it once more"
                required
                className={`${styles.input} ${
                  confirm.length > 0 ? (matchesConfirm ? styles.inputValid : styles.inputInvalid) : ''
                }`}
              />
              <button
                type="button"
                onClick={() => setShowConfirm((s) => !s)}
                aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                className={styles.eyeBtn}
              >
                {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            {confirm.length > 0 && (
              <p className={`${styles.inlineHint} ${matchesConfirm ? styles.hintOk : styles.hintErr}`}>
                {matchesConfirm ? '✓ Passwords match' : 'Passwords do not match'}
              </p>
            )}
          </div>

          {error && (
            <div role="alert" className={styles.errorBox}>
              <AlertCircle size={15} />
              <span>{error}</span>
            </div>
          )}

          <button type="submit" disabled={!canSubmit} className={styles.submitBtn}>
            <span>{busy ? 'Saving password…' : 'Save password & continue'}</span>
            {!busy && <ArrowRight size={16} />}
          </button>

          <div className={styles.trustFoot}>
            <ShieldCheck size={16} className={styles.trustFootIcon} />
            <span>Your new password is encrypted and immediately revokes older sessions.</span>
          </div>
        </form>
      </div>
    </div>
  );
}
