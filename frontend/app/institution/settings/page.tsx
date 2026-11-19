'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Building2, Globe, Mail, Phone, MapPin, ShieldCheck,
  Bell, CreditCard, Cpu, User, CheckCircle2, AlertCircle, Save, Loader2, ArrowRight
} from 'lucide-react';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { institutionService } from '@/services/institution.service';
import { useAuthStore } from '@/store/auth-store';

interface SettingsForm {
  institution_type: string;
  email_domain: string;
  contact_email: string;
  billing_email: string;
  phone: string;
  website: string;
  address: string;
  logo_url: string;
}

export default function InstitutionSettingsPage() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [identity, setIdentity] = useState({ name: '', code: '', plan: 'free' });
  const [form, setForm] = useState<SettingsForm>({
    institution_type: 'University',
    email_domain: '',
    contact_email: '',
    billing_email: '',
    phone: '',
    website: '',
    address: '',
    logo_url: '',
  });
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);

  useEffect(() => {
    let active = true;
    institutionService.getSettings()
      .then((data) => {
        if (!active) return;
        setIdentity({
          name: data.name || user?.institution_name || 'Institution',
          code: data.code || '—',
          plan: (data.plan || 'free').toUpperCase(),
        });
        setForm({
          institution_type: data.institution_type || 'University',
          email_domain: data.email_domain || '',
          contact_email: data.contact_email || '',
          billing_email: data.billing_email || '',
          phone: data.phone || '',
          website: data.website || '',
          address: data.address || '',
          logo_url: data.logo_url || '',
        });
      })
      .catch(() => {
        if (active) setToast({ type: 'err', msg: 'Could not load institution settings.' });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [user?.institution_name]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setToast(null);
    try {
      await institutionService.updateSettings({
        institution_type: form.institution_type.trim() || 'University',
        email_domain: form.email_domain.trim(),
        contact_email: form.contact_email.trim(),
        billing_email: form.billing_email.trim(),
        phone: form.phone.trim(),
        website: form.website.trim(),
        address: form.address.trim(),
        logo_url: form.logo_url.trim(),
      });
      setToast({ type: 'ok', msg: 'Institution settings saved successfully.' });
    } catch (err: any) {
      setToast({
        type: 'err',
        msg: err?.response?.data?.error || 'Could not save settings. Please check your inputs.',
      });
    } finally {
      setSaving(false);
    }
  };

  const quickLinks = [
    { label: 'Billing & Plan', desc: 'Manage seats, plan tier, invoices & AI quota', route: '/institution/billing', Icon: CreditCard },
    { label: 'Notifications', desc: 'In-app notices & delivery status', route: '/institution/notifications', Icon: Bell },
    { label: 'Security & Compliance', desc: '2FA posture, retention & security events', route: '/institution/security', Icon: ShieldCheck },
    { label: 'AI & Usage', desc: 'Feature toggles, token quotas & audit logs', route: '/institution/ai-usage', Icon: Cpu },
    { label: 'Admin Profile', desc: 'Your account details & password security', route: '/institution/profile', Icon: User },
  ];

  return (
    <InstitutionShell activePage="Institution Settings">
      <div style={{ maxWidth: 1120, margin: '0 auto', padding: '4px 0 40px' }}>
        <div style={{ marginBottom: 22 }}>
          <h1 style={{ margin: 0, fontSize: 24, fontWeight: 800, color: '#1e1b4b', fontFamily: 'Space Grotesk, sans-serif' }}>
            Institution Settings
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#64748b' }}>
            Configure organization details, domain policy, contact channels, and campus identity.
          </p>
        </div>

        {toast && (
          <div style={{
            display: 'flex', alignItems: 'center', gap: 10, padding: '12px 16px', borderRadius: 12, marginBottom: 18,
            background: toast.type === 'ok' ? '#ecfdf5' : '#fef2f2',
            border: `1px solid ${toast.type === 'ok' ? '#a7f3d0' : '#fecaca'}`,
            color: toast.type === 'ok' ? '#065f46' : '#991b1b', fontSize: 13.5, fontWeight: 600,
          }}>
            {toast.type === 'ok' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{toast.msg}</span>
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 380px), 1fr))', gap: 20, alignItems: 'start' }}>
          {/* Main Editable Settings Form */}
          <form onSubmit={handleSave} style={{
            background: '#ffffff', border: '1px solid #ede9fe', borderRadius: 18, padding: 24,
            boxShadow: '0 4px 18px rgba(124,58,237,0.05)', display: 'flex', flexDirection: 'column', gap: 14,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, paddingBottom: 14, borderBottom: '1px solid #f1f5f9' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <div style={{ width: 40, height: 40, borderRadius: 12, background: '#f5f3ff', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Building2 size={20} />
                </div>
                <div>
                  <h2 style={{ margin: 0, fontSize: 16, fontWeight: 750, color: '#1e1b4b' }}>Organization Profile</h2>
                  <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#64748b' }}>
                    {loading ? 'Loading…' : `${identity.name} · Code: ${identity.code}`}
                  </p>
                </div>
              </div>
              <span style={{ fontSize: 11.5, fontWeight: 700, color: '#7c3aed', background: '#f5f3ff', padding: '4px 10px', borderRadius: 999 }}>
                {identity.plan}
              </span>
            </div>

            {loading ? (
              <div style={{ padding: '40px 0', textAlign: 'center', color: '#64748b', fontSize: 13.5 }}>
                <Loader2 size={20} className="animate-spin" style={{ margin: '0 auto 8px' }} />
                Loading institution settings…
              </div>
            ) : (
              <>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
                  <label style={labelStyle}>
                    <span>Institution Type</span>
                    <select
                      value={form.institution_type}
                      onChange={e => setForm({ ...form, institution_type: e.target.value })}
                      style={inputStyle}
                    >
                      <option value="University">University</option>
                      <option value="Engineering College">Engineering College</option>
                      <option value="Polytechnic / Diploma">Polytechnic / Diploma</option>
                      <option value="High School / K-12">High School / K-12</option>
                      <option value="Training Institute">Training Institute</option>
                    </select>
                  </label>

                  <label style={labelStyle}>
                    <span><Globe size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Verified Email Domain</span>
                    <input
                      type="text"
                      value={form.email_domain}
                      onChange={e => setForm({ ...form, email_domain: e.target.value })}
                      placeholder="e.g. college.edu"
                      style={inputStyle}
                    />
                  </label>

                  <label style={labelStyle}>
                    <span><Mail size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Primary Contact Email</span>
                    <input
                      type="email"
                      value={form.contact_email}
                      onChange={e => setForm({ ...form, contact_email: e.target.value })}
                      placeholder="admin@college.edu"
                      style={inputStyle}
                    />
                  </label>

                  <label style={labelStyle}>
                    <span><Mail size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Billing Email</span>
                    <input
                      type="email"
                      value={form.billing_email}
                      onChange={e => setForm({ ...form, billing_email: e.target.value })}
                      placeholder="accounts@college.edu"
                      style={inputStyle}
                    />
                  </label>

                  <label style={labelStyle}>
                    <span><Phone size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Campus Phone</span>
                    <input
                      type="text"
                      value={form.phone}
                      onChange={e => setForm({ ...form, phone: e.target.value })}
                      placeholder="+91 80 1234 5678"
                      style={inputStyle}
                    />
                  </label>

                  <label style={labelStyle}>
                    <span><Globe size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Website</span>
                    <input
                      type="url"
                      value={form.website}
                      onChange={e => setForm({ ...form, website: e.target.value })}
                      placeholder="https://college.edu"
                      style={inputStyle}
                    />
                  </label>
                </div>

                <label style={labelStyle}>
                  <span><MapPin size={13} style={{ verticalAlign: -2, marginRight: 5 }} />Campus Address</span>
                  <input
                    type="text"
                    value={form.address}
                    onChange={e => setForm({ ...form, address: e.target.value })}
                    placeholder="Street, City, State, Postal Code"
                    style={inputStyle}
                  />
                </label>

                <label style={labelStyle}>
                  <span>Institution Logo URL</span>
                  <input
                    type="url"
                    value={form.logo_url}
                    onChange={e => setForm({ ...form, logo_url: e.target.value })}
                    placeholder="https://college.edu/logo.png"
                    style={inputStyle}
                  />
                </label>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, paddingTop: 10, borderTop: '1px solid #f1f5f9' }}>
                  <span style={{ fontSize: 12, color: '#64748b' }}>
                    Need to change institution name or code? Contact <strong>support@nexlab.io</strong>.
                  </span>
                  <button
                    type="submit"
                    disabled={saving}
                    style={{
                      display: 'inline-flex', alignItems: 'center', gap: 8, padding: '10px 20px',
                      borderRadius: 12, border: 'none', background: '#7c3aed', color: '#fff',
                      fontSize: 13.5, fontWeight: 700, cursor: saving ? 'not-allowed' : 'pointer',
                    }}
                  >
                    {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
                    {saving ? 'Saving…' : 'Save Settings'}
                  </button>
                </div>
              </>
            )}
          </form>

          {/* Right Rail: Related Settings Hub Links */}
          <aside style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{
              background: '#ffffff', border: '1px solid #ede9fe', borderRadius: 18, padding: 18,
              boxShadow: '0 4px 18px rgba(124,58,237,0.04)',
            }}>
              <h3 style={{ margin: '0 0 12px', fontSize: 14, fontWeight: 750, color: '#1e1b4b' }}>
                Related Administration
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {quickLinks.map(({ label, desc, route, Icon }) => (
                  <button
                    key={route}
                    type="button"
                    onClick={() => router.push(route)}
                    style={{
                      display: 'flex', alignItems: 'center', gap: 12, width: '100%', textAlign: 'left',
                      padding: '10px 12px', borderRadius: 12, border: '1px solid #f1f5f9',
                      background: '#faf9ff', cursor: 'pointer',
                    }}
                  >
                    <span style={{ width: 32, height: 32, borderRadius: 9, background: '#ede9fe', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                      <Icon size={15} />
                    </span>
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <span style={{ display: 'block', fontSize: 13, fontWeight: 700, color: '#1e1b4b' }}>{label}</span>
                      <span style={{ display: 'block', fontSize: 11.5, color: '#64748b' }}>{desc}</span>
                    </span>
                    <ArrowRight size={14} color="#94a3b8" />
                  </button>
                ))}
              </div>
            </div>
          </aside>
        </div>
      </div>
    </InstitutionShell>
  );
}

const labelStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 6,
  fontSize: 12.5,
  fontWeight: 700,
  color: '#334155',
};

const inputStyle: React.CSSProperties = {
  width: '100%',
  padding: '10px 12px',
  borderRadius: 10,
  border: '1px solid #e2e8f0',
  background: '#ffffff',
  fontSize: 13.5,
  color: '#0f172a',
  outline: 'none',
};
