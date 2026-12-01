'use client';

import { useEffect, useState } from 'react';
import { authService, type AuthUser } from '@/services/auth.service';
import { useAuthStore } from '@/store/auth-store';
import { CheckCircle2, Loader2, LockKeyhole, Save, UserRound } from 'lucide-react';

const card: React.CSSProperties = {
  background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 14,
  padding: 20, boxShadow: '0 1px 2px rgba(15, 23, 42, .04)',
};
const label: React.CSSProperties = {
  display: 'block', marginBottom: 5, color: '#334155', fontSize: 12, fontWeight: 700,
};
const input: React.CSSProperties = {
  width: '100%', minHeight: 38, border: '1px solid #cbd5e1', borderRadius: 9,
  padding: '8px 11px', color: '#0f172a', background: '#fff', font: 'inherit', fontSize: 13,
  boxSizing: 'border-box', outlineColor: '#7c3aed',
};
const primary: React.CSSProperties = {
  display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 7,
  border: 0, borderRadius: 9, background: '#7c3aed', color: '#fff',
  padding: '9px 15px', fontSize: 13, fontWeight: 600, cursor: 'pointer',
};

function apiError(error: unknown, fallback: string): string {
  const e = error as { response?: { data?: { error?: string } }; message?: string };
  return e?.response?.data?.error || e?.message || fallback;
}

export default function AccountProfileForm({
  roleLabel,
  emailHelperText,
}: {
  roleLabel: string;
  emailHelperText?: string;
}) {
  const resolvedEmailHelper =
    emailHelperText ??
    (/platform admin/i.test(roleLabel)
      ? 'Primary login email is managed at the system level.'
      : 'Contact your administrator to change your login email.');
  const storeUser = useAuthStore(s => s.user);
  const setUser = useAuthStore(s => s.setUser);
  const [profile, setProfile] = useState(() => ({
    full_name: storeUser?.full_name || '',
    phone: storeUser?.phone || '',
    bio: storeUser?.bio || '',
    location: storeUser?.location || '',
    timezone: storeUser?.timezone || '',
    language: storeUser?.language || '',
  }));
  const [loading, setLoading] = useState(!storeUser);
  const [saving, setSaving] = useState(false);
  const [profileNotice, setProfileNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [password, setPassword] = useState({ current: '', next: '', confirm: '' });
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordNotice, setPasswordNotice] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    authService.getMe().then((user: AuthUser) => {
      if (!active) return;
      setUser(user);
      setProfile({
        full_name: user.full_name || '', phone: user.phone || '', bio: user.bio || '',
        location: user.location || '', timezone: user.timezone || '', language: user.language || '',
      });
    }).catch(error => {
      if (!active) return;
      setProfile({
        full_name: storeUser?.full_name || '', phone: storeUser?.phone || '', bio: storeUser?.bio || '',
        location: storeUser?.location || '', timezone: storeUser?.timezone || '', language: storeUser?.language || '',
      });
      setProfileNotice({ ok: false, text: apiError(error, 'Could not refresh your profile; showing saved account details.') });
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [setUser]);

  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!profile.full_name.trim()) {
      setProfileNotice({ ok: false, text: 'Name cannot be blank.' });
      return;
    }
    setSaving(true);
    setProfileNotice(null);
    try {
      const updated = await authService.updateProfile({
        full_name: profile.full_name.trim(), phone: profile.phone.trim(), bio: profile.bio.trim(),
        location: profile.location.trim(), timezone: profile.timezone.trim(), language: profile.language.trim(),
      });
      setUser({ ...storeUser, ...updated });
      setProfile({
        full_name: updated.full_name || '', phone: updated.phone || '', bio: updated.bio || '',
        location: updated.location || '', timezone: updated.timezone || '', language: updated.language || '',
      });
      setProfileNotice({ ok: true, text: 'Profile saved. Your account header is updated.' });
    } catch (error) {
      setProfileNotice({ ok: false, text: apiError(error, 'Could not save your profile.') });
    } finally {
      setSaving(false);
    }
  };

  const changePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setPasswordNotice(null);
    if (password.next.length < 8) return setPasswordNotice({ ok: false, text: 'Use at least 8 characters for your new password.' });
    if (password.next !== password.confirm) return setPasswordNotice({ ok: false, text: 'The new passwords do not match.' });
    if (password.current === password.next) return setPasswordNotice({ ok: false, text: 'Choose a password different from your current one.' });
    setSavingPassword(true);
    try {
      const result = await authService.changePassword(password.current, password.next);
      if (result.user) setUser({ ...storeUser, ...result.user });
      setPassword({ current: '', next: '', confirm: '' });
      setPasswordNotice({ ok: true, text: 'Password changed successfully.' });
    } catch (error) {
      setPasswordNotice({ ok: false, text: apiError(error, 'Could not change the password.') });
    } finally {
      setSavingPassword(false);
    }
  };

  const field = (key: keyof typeof profile, title: string, placeholder = '') => (
    <div key={key}>
      <label htmlFor={`account-${key}`} style={label}>{title}</label>
      <input id={`account-${key}`} style={input} value={profile[key]} placeholder={placeholder}
        onChange={e => setProfile(current => ({ ...current, [key]: e.target.value }))} />
    </div>
  );

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 380px), 1fr))', gap: 18, alignItems: 'start', width: '100%' }}>
      <section style={card} aria-labelledby="account-profile-title">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 14 }}>
          <span style={{ width: 38, height: 38, borderRadius: 11, background: '#f5f3ff', color: '#7c3aed', display: 'grid', placeItems: 'center', flexShrink: 0 }}><UserRound size={18} /></span>
          <div><h2 id="account-profile-title" style={{ margin: 0, color: '#0f172a', fontSize: 16 }}>Personal profile</h2><p style={{ margin: '2px 0 0', color: '#64748b', fontSize: 12 }}>Edit the account details used across NexLab.</p></div>
        </div>
        {loading ? <div style={{ padding: 20, color: '#64748b', display: 'flex', alignItems: 'center', gap: 8 }}><Loader2 size={16} className="animate-spin" /> Loading profile…</div> : (
          <form onSubmit={saveProfile}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 210px), 1fr))', gap: 11 }}>
              {field('full_name', 'Full name')}
              <div><label htmlFor="account-email" style={label}>Login email</label><input id="account-email" style={{ ...input, background: '#f8fafc', color: '#64748b' }} value={storeUser?.email || ''} readOnly /><small style={{ display: 'block', marginTop: 4, color: '#64748b', fontSize: 11 }}>{resolvedEmailHelper}</small></div>
              {field('phone', 'Phone', 'Add a phone number')}
              {field('location', 'Location', 'City, region')}
              {field('timezone', 'Time zone', 'e.g. Asia/Kolkata')}
              {field('language', 'Language', 'e.g. English')}
              <div style={{ gridColumn: '1 / -1' }}>
                <label htmlFor="account-bio" style={label}>About me</label>
                <textarea
                  id="account-bio"
                  rows={2}
                  style={{ ...input, minHeight: 62, resize: 'vertical' }}
                  value={profile.bio}
                  placeholder="A short introduction"
                  onChange={e => setProfile(current => ({ ...current, bio: e.target.value }))}
                />
              </div>
            </div>
            {profileNotice && <p role="status" style={{ margin: '12px 0 0', color: profileNotice.ok ? '#15803d' : '#b91c1c', fontSize: 12.5, fontWeight: 600 }}>{profileNotice.text}</p>}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 14, gap: 12, flexWrap: 'wrap' }}>
              <span style={{ color: '#64748b', fontSize: 11.5 }}>{roleLabel} · Email is read-only</span>
              <button type="submit" style={{ ...primary, opacity: saving ? .7 : 1 }} disabled={saving || loading}>{saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} {saving ? 'Saving…' : 'Save profile'}</button>
            </div>
          </form>
        )}
      </section>

      <section style={card} aria-labelledby="account-password-title">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 14 }}>
          <span style={{ width: 38, height: 38, borderRadius: 11, background: '#f5f3ff', color: '#7c3aed', display: 'grid', placeItems: 'center', flexShrink: 0 }}><LockKeyhole size={18} /></span>
          <div><h2 id="account-password-title" style={{ margin: 0, color: '#0f172a', fontSize: 16 }}>Password &amp; security</h2><p style={{ margin: '2px 0 0', color: '#64748b', fontSize: 12 }}>Change your password. Your current session stays signed in.</p></div>
        </div>
        <form onSubmit={changePassword} style={{ display: 'grid', gap: 11 }}>
          <div><label htmlFor="current-password" style={label}>Current password</label><input id="current-password" type="password" autoComplete="current-password" required style={input} value={password.current} onChange={e => setPassword(v => ({ ...v, current: e.target.value }))} /></div>
          <div><label htmlFor="new-password" style={label}>New password</label><input id="new-password" type="password" autoComplete="new-password" minLength={8} required style={input} value={password.next} onChange={e => setPassword(v => ({ ...v, next: e.target.value }))} /></div>
          <div><label htmlFor="confirm-password" style={label}>Confirm new password</label><input id="confirm-password" type="password" autoComplete="new-password" minLength={8} required style={input} value={password.confirm} onChange={e => setPassword(v => ({ ...v, confirm: e.target.value }))} /></div>
          {passwordNotice && <p role="status" style={{ margin: 0, color: passwordNotice.ok ? '#15803d' : '#b91c1c', fontSize: 12.5, fontWeight: 600 }}>{passwordNotice.text}</p>}
          <button type="submit" style={{ ...primary, opacity: savingPassword ? .7 : 1, justifySelf: 'start', marginTop: 2 }} disabled={savingPassword}>{savingPassword ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />} {savingPassword ? 'Updating…' : 'Change password'}</button>
        </form>
        <div style={{ marginTop: 14, padding: '10px 12px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: '#0f172a' }}>Multi-Factor &amp; Session Policy</span>
            <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 9px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9', whiteSpace: 'nowrap', flexShrink: 0 }}>JWT Rotation Active</span>
          </div>
          <span style={{ fontSize: 11.5, color: '#475569', lineHeight: 1.45 }}>Session revocation and audit logging are enforced for administrator accounts. Hardware-key / TOTP MFA is managed via SSO policy.</span>
        </div>
      </section>
    </div>
  );
}
