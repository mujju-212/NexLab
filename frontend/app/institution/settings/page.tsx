'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Building2, Globe, Mail, Phone, MapPin, ShieldCheck,
  Bell, CreditCard, Cpu, User, CheckCircle2, AlertCircle, Save, Loader2,
  ArrowRight, RefreshCw, PackagePlus, Upload, RotateCcw, Lock, GraduationCap,
  FileCheck2, X, Edit3, Trash2
} from 'lucide-react';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { institutionService } from '@/services/institution.service';
import { useAuthStore } from '@/store/auth-store';
import { SkeletonBlock, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { confirmDialog } from '@/components/ui/confirm';
import styles from './settings.module.css';

interface OperationalSettings {
  enforce_email_domain: boolean;
  require_password_reset_first_login: boolean;
  default_timezone: string;
  default_language: string;
  default_session_duration_mins: number;
  allow_late_submissions: boolean;
  late_grace_minutes: number;
  default_passing_score: number;
  auto_close_session_mins: number;
  default_strict_exam_mode: boolean;
  plagiarism_threshold_pct: number;
  allow_student_certificates: boolean;
  require_resubmission_approval: boolean;
}

interface SettingsForm {
  institution_type: string;
  email_domain: string;
  contact_email: string;
  billing_email: string;
  phone: string;
  website: string;
  address: string;
  logo_url: string;
  operational_settings: OperationalSettings;
}

const DEFAULT_OP: OperationalSettings = {
  enforce_email_domain: false,
  require_password_reset_first_login: true,
  default_timezone: '(GMT+05:30) Asia/Kolkata',
  default_language: 'English (India)',
  default_session_duration_mins: 90,
  allow_late_submissions: true,
  late_grace_minutes: 30,
  default_passing_score: 40,
  auto_close_session_mins: 180,
  default_strict_exam_mode: true,
  plagiarism_threshold_pct: 80,
  allow_student_certificates: true,
  require_resubmission_approval: false,
};

const EMPTY_FORM: SettingsForm = {
  institution_type: 'University',
  email_domain: '',
  contact_email: '',
  billing_email: '',
  phone: '',
  website: '',
  address: '',
  logo_url: '',
  operational_settings: { ...DEFAULT_OP },
};

const TIMEZONES = [
  '(GMT+05:30) Asia/Kolkata',
  '(GMT+00:00) UTC',
  '(GMT-05:00) America/New_York',
  '(GMT-08:00) America/Los_Angeles',
  '(GMT+01:00) Europe/London',
  '(GMT+04:00) Asia/Dubai',
  '(GMT+08:00) Asia/Singapore',
];

const LANGUAGES = [
  'English (India)',
  'English (US)',
  'English (UK)',
];

type SettingsTab = 'org' | 'access' | 'academic' | 'integrity';

export default function InstitutionSettingsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const logoInputRef = useRef<HTMLInputElement>(null);

  const [activeTab, setActiveTab] = useState<SettingsTab>('org');
  const [saving, setSaving] = useState(false);
  const [uploadingLogo, setUploadingLogo] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [logoBroken, setLogoBroken] = useState(false);

  const [identity, setIdentity] = useState({ name: '', code: '', plan: 'FREE' });
  const [form, setForm] = useState<SettingsForm>(EMPTY_FORM);
  const [savedSnapshot, setSavedSnapshot] = useState<string>(JSON.stringify(EMPTY_FORM));
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);

  // Name / Code change request modal
  const [showChangeModal, setShowChangeModal] = useState(false);
  const [changeRequestText, setChangeRequestText] = useState('');
  const [submittingChange, setSubmittingChange] = useState(false);

  const buildFormFromData = useCallback((data: any): SettingsForm => ({
    institution_type: data.institution_type || 'University',
    email_domain: data.email_domain || '',
    contact_email: data.contact_email || '',
    billing_email: data.billing_email || '',
    phone: data.phone || '',
    website: data.website || '',
    address: data.address || '',
    logo_url: data.logo_url || '',
    operational_settings: {
      ...DEFAULT_OP,
      ...(data.operational_settings || {}),
    },
  }), []);

  const {
    data: settingsData,
    isLoading: loading,
    error: settingsQueryError,
    refetch: refetchSettings,
  } = useQuery({
    queryKey: ['institution', 'settings'],
    queryFn: () => institutionService.getSettings(),
    staleTime: 60 * 1000,
  });

  const loadError = settingsQueryError
    ? ((settingsQueryError as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not load institution settings.')
    : '';

  useEffect(() => {
    if (!settingsData) return;
    setIdentity({
      name: settingsData.name || user?.institution_name || 'Institution',
      code: settingsData.code || '—',
      plan: (settingsData.plan || 'free').toUpperCase(),
    });
    const built = buildFormFromData(settingsData);
    setForm(built);
    setSavedSnapshot(JSON.stringify(built));
    setLogoBroken(false);
  }, [settingsData, user?.institution_name, buildFormFromData]);

  const isDirty = useMemo(() => JSON.stringify(form) !== savedSnapshot, [form, savedSnapshot]);

  const setOp = <K extends keyof OperationalSettings>(key: K, val: OperationalSettings[K]) => {
    setForm(prev => ({
      ...prev,
      operational_settings: { ...prev.operational_settings, [key]: val },
    }));
  };

  const handleDiscard = () => {
    try {
      const parsed = JSON.parse(savedSnapshot) as SettingsForm;
      setForm(parsed);
      setLogoBroken(false);
      setToast(null);
    } catch {
      void refetchSettings();
    }
  };

  const handleSave = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (loadError) return;
    if (form.operational_settings.enforce_email_domain && !form.email_domain.trim()) {
      setToast({ type: 'err', msg: 'Set a Verified Email Domain under Organization & Branding before enabling domain enforcement.' });
      setActiveTab('org');
      return;
    }
    setSaving(true);
    setToast(null);
    try {
      const res: any = await institutionService.updateSettings({
        institution_type: form.institution_type.trim() || 'University',
        email_domain: form.email_domain.trim(),
        contact_email: form.contact_email.trim(),
        billing_email: form.billing_email.trim(),
        phone: form.phone.trim(),
        website: form.website.trim(),
        address: form.address.trim(),
        logo_url: form.logo_url.trim(),
        operational_settings: {
          ...form.operational_settings,
          default_session_duration_mins: Math.max(30, Math.min(360, Number(form.operational_settings.default_session_duration_mins) || 90)),
          default_passing_score: Math.max(0, Math.min(100, Number(form.operational_settings.default_passing_score) || 0)),
          late_grace_minutes: Math.max(0, Math.min(1440, Number(form.operational_settings.late_grace_minutes) || 0)),
        },
      });
      const updated = res?.institution;
      if (updated) {
        const built = buildFormFromData({
          ...updated,
          operational_settings: res?.operational_settings || updated.operational_settings,
        });
        setForm(built);
        setSavedSnapshot(JSON.stringify(built));
        setLogoBroken(false);
      }
      await queryClient.invalidateQueries({ queryKey: ['institution', 'settings'] });
      setToast({ type: 'ok', msg: 'Institution settings and policies saved.' });
    } catch (err: any) {
      setToast({
        type: 'err',
        msg: err?.response?.data?.error || 'Could not save settings. Please check your inputs.',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleLogoFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingLogo(true);
    setToast(null);
    try {
      const res = await institutionService.uploadInstitutionLogo(file);
      const nextUrl = res.logo_url || '';
      setForm(prev => {
        const next = { ...prev, logo_url: nextUrl };
        setSavedSnapshot(JSON.stringify(next));
        return next;
      });
      setLogoBroken(false);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'settings'] });
      setToast({ type: 'ok', msg: 'Institution logo uploaded successfully.' });
    } catch (err: any) {
      setToast({ type: 'err', msg: err?.response?.data?.error || 'Failed to upload logo image.' });
    } finally {
      setUploadingLogo(false);
      if (logoInputRef.current) logoInputRef.current.value = '';
    }
  };

  const handleResetDefaults = async () => {
    const ok = await confirmDialog({
      title: 'Reset policy defaults?',
      message: 'This will revert all operational policy settings to the recommended defaults.',
      confirmLabel: 'Reset Defaults',
      danger: true,
    });
    if (!ok) return;
    setResetting(true);
    setToast(null);
    try {
      const res = await institutionService.resetOperationalSettings();
      const nextOp = { ...DEFAULT_OP, ...(res.operational_settings || {}) };
      setForm(prev => {
        const next = { ...prev, operational_settings: nextOp };
        setSavedSnapshot(JSON.stringify(next));
        return next;
      });
      await queryClient.invalidateQueries({ queryKey: ['institution', 'settings'] });
      setToast({ type: 'ok', msg: 'Operational policies reset to recommended defaults.' });
    } catch (err: any) {
      setToast({ type: 'err', msg: err?.response?.data?.error || 'Could not reset policy defaults.' });
    } finally {
      setResetting(false);
    }
  };

  const handleSubmitNameChange = async () => {
    if (!changeRequestText.trim()) return;
    setSubmittingChange(true);
    try {
      await institutionService.createSupportTicket({
        subject: `Institution Identity Change Request (${identity.code})`,
        message: changeRequestText.trim(),
        category: 'account',
        priority: 'medium',
      });
      setShowChangeModal(false);
      setChangeRequestText('');
      setToast({ type: 'ok', msg: 'Identity change request sent to NexLab Platform Support.' });
    } catch (err: any) {
      setToast({ type: 'err', msg: err?.response?.data?.error || 'Could not submit request.' });
    } finally {
      setSubmittingChange(false);
    }
  };

  const quickLinks = [
    { label: 'Billing & Plan', desc: 'Manage seats, plan tier, invoices & AI quota', route: '/institution/billing', Icon: CreditCard },
    { label: 'Notifications', desc: 'In-app notices & delivery preferences', route: '/institution/notifications', Icon: Bell },
    { label: 'Environment Requests', desc: 'Custom runtime profile requests & review status', route: '/institution/environments', Icon: PackagePlus },
    { label: 'Security & Compliance', desc: '2FA posture, retention & security events', route: '/institution/security', Icon: ShieldCheck },
    { label: 'AI & Usage', desc: 'Feature toggles, token quotas & audit logs', route: '/institution/ai-usage', Icon: Cpu },
    { label: 'Admin Profile', desc: 'Your account details & password security', route: '/institution/profile', Icon: User },
  ];

  const tabs: { id: SettingsTab; label: string; Icon: any }[] = [
    { id: 'org', label: 'Organization & Branding', Icon: Building2 },
    { id: 'access', label: 'Access & Onboarding', Icon: Lock },
    { id: 'academic', label: 'Academic & Lab Defaults', Icon: GraduationCap },
    { id: 'integrity', label: 'Integrity & Certificates', Icon: FileCheck2 },
  ];

  const op = form.operational_settings;

  return (
    <InstitutionShell activePage="Institution Settings">
      <div className={styles.page}>
        <div className={styles.headerRow}>
          <div>
            <h1 className={styles.title}>Institution Settings</h1>
            <p className={styles.subtitle}>
              Configure campus identity, user onboarding rules, academic defaults, and exam integrity policies.
            </p>
          </div>
          <div className={styles.headerActions}>
            {isDirty && (
              <>
                <span className={styles.dirtyBadge}>Unsaved changes</span>
                <button type="button" className={styles.ghostBtn} onClick={handleDiscard}>
                  Discard
                </button>
              </>
            )}
            <button
              type="button"
              className={styles.primaryBtn}
              disabled={saving || loading || Boolean(loadError)}
              onClick={() => void handleSave()}
            >
              {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
              {saving ? 'Saving…' : 'Save Settings'}
            </button>
          </div>
        </div>

        {toast && (
          <div role="status" className={`${styles.toast} ${toast.type === 'ok' ? styles.toastOk : styles.toastErr}`}>
            {toast.type === 'ok' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{toast.msg}</span>
          </div>
        )}

        <div className={styles.tabsBar} role="tablist" aria-label="Institution Settings Sections">
          {tabs.map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={activeTab === id}
              className={`${styles.tabBtn} ${activeTab === id ? styles.tabBtnActive : ''}`}
              onClick={() => setActiveTab(id)}
            >
              <Icon size={15} />
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className={styles.layoutGrid}>
          {/* Main Settings Panel */}
          <form onSubmit={handleSave} className={styles.card}>
            <div className={styles.cardHeader}>
              <div className={styles.identityRow}>
                <div className={styles.logoBox}>
                  {form.logo_url && !logoBroken ? (
                    <img
                      src={form.logo_url}
                      alt={`${identity.name} logo`}
                      onError={() => setLogoBroken(true)}
                      className={styles.logoImg}
                    />
                  ) : (
                    <Building2 size={22} />
                  )}
                </div>
                <div style={{ minWidth: 0 }}>
                  <h2 className={styles.cardTitle}>{loading ? 'Loading…' : identity.name}</h2>
                  <p className={styles.cardSub}>
                    {loading
                      ? 'Fetching institution configuration…'
                      : `Institution Code: ${identity.code} · ${form.institution_type ? form.institution_type.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()) : 'University'}`}
                  </p>
                </div>
              </div>
              <span className={styles.planPill}>{identity.plan}</span>
            </div>

            {loading ? (
              <div className={styles.skeletonWrap} aria-busy="true">
                <SkeletonBlock width="100%" height="44px" />
                <SkeletonBlock width="100%" height="44px" />
                <SkeletonBlock width="100%" height="44px" />
                <SkeletonBlock width="82%" height="44px" />
              </div>
            ) : loadError ? (
              <div style={{ padding: '12px 0' }}>
                <ErrorRetryBanner message={loadError} onRetry={() => void refetchSettings()} />
              </div>
            ) : (
              <>
                {activeTab === 'org' && (
                  <div className={styles.formGrid}>
                    <div className={`${styles.fieldLabel} ${styles.fullSpan}`}>
                      <span>Campus Logo</span>
                      <div className={styles.logoUploadBar}>
                        <input
                          ref={logoInputRef}
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          onChange={handleLogoFileChange}
                          style={{ display: 'none' }}
                        />
                        <button
                          type="button"
                          className={styles.secondaryBtn}
                          disabled={uploadingLogo}
                          onClick={() => logoInputRef.current?.click()}
                        >
                          {uploadingLogo ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
                          {uploadingLogo ? 'Uploading…' : 'Upload Logo'}
                        </button>
                        {form.logo_url && (
                          <button
                            type="button"
                            className={styles.ghostBtn}
                            onClick={() => { setForm(prev => ({ ...prev, logo_url: '' })); setLogoBroken(false); }}
                          >
                            <Trash2 size={13} /> Remove Logo
                          </button>
                        )}
                        <span className={styles.fieldHint}>PNG, JPG, or WEBP up to 2 MB, or paste a URL below.</span>
                      </div>
                      <input
                        type="text"
                        value={form.logo_url}
                        onChange={e => { setForm({ ...form, logo_url: e.target.value }); setLogoBroken(false); }}
                        placeholder="https://college.edu/logo.png or uploaded path"
                        maxLength={500}
                        className={styles.input}
                      />
                    </div>

                    <label className={styles.fieldLabel}>
                      <span>Institution Type</span>
                      <select
                        value={form.institution_type}
                        onChange={e => setForm({ ...form, institution_type: e.target.value })}
                        className={styles.select}
                      >
                        <option value="University">University</option>
                        <option value="Engineering College">Engineering College</option>
                        <option value="Polytechnic / Diploma">Polytechnic / Diploma</option>
                        <option value="High School / K-12">High School / K-12</option>
                        <option value="Training Institute">Training Institute</option>
                      </select>
                    </label>

                    <label className={styles.fieldLabel}>
                      <span className={styles.fieldLabelRow}><Globe size={13} /> Verified Email Domain</span>
                      <input
                        type="text"
                        value={form.email_domain}
                        onChange={e => setForm({ ...form, email_domain: e.target.value })}
                        placeholder="e.g. college.edu"
                        maxLength={120}
                        className={styles.input}
                      />
                      <span className={styles.fieldHint}>Used for optional domain enforcement during user onboarding.</span>
                    </label>

                    <label className={styles.fieldLabel}>
                      <span className={styles.fieldLabelRow}><Mail size={13} /> Primary Contact Email</span>
                      <input
                        type="email"
                        value={form.contact_email}
                        onChange={e => setForm({ ...form, contact_email: e.target.value })}
                        placeholder="admin@college.edu"
                        maxLength={254}
                        className={styles.input}
                      />
                    </label>

                    <label className={styles.fieldLabel}>
                      <span className={styles.fieldLabelRow}><Mail size={13} /> Billing Email</span>
                      <input
                        type="email"
                        value={form.billing_email}
                        onChange={e => setForm({ ...form, billing_email: e.target.value })}
                        placeholder="accounts@college.edu"
                        maxLength={254}
                        className={styles.input}
                      />
                    </label>

                    <label className={styles.fieldLabel}>
                      <span className={styles.fieldLabelRow}><Phone size={13} /> Campus Phone</span>
                      <input
                        type="text"
                        value={form.phone}
                        onChange={e => setForm({ ...form, phone: e.target.value })}
                        placeholder="+91 80 1234 5678"
                        maxLength={20}
                        className={styles.input}
                      />
                    </label>

                    <label className={styles.fieldLabel}>
                      <span className={styles.fieldLabelRow}><Globe size={13} /> Website</span>
                      <input
                        type="url"
                        value={form.website}
                        onChange={e => setForm({ ...form, website: e.target.value })}
                        placeholder="https://college.edu"
                        maxLength={300}
                        className={styles.input}
                      />
                    </label>

                    <label className={`${styles.fieldLabel} ${styles.fullSpan}`}>
                      <span className={styles.fieldLabelRow}><MapPin size={13} /> Campus Address</span>
                      <input
                        type="text"
                        value={form.address}
                        onChange={e => setForm({ ...form, address: e.target.value })}
                        placeholder="Street, City, State, Postal Code"
                        maxLength={500}
                        className={styles.input}
                      />
                    </label>
                  </div>
                )}

                {activeTab === 'access' && (
                  <div className={styles.toggleList}>
                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>
                          Enforce Verified Email Domain
                          {form.email_domain.trim() ? (
                            <span className={styles.liveTag}>@{form.email_domain.trim().replace(/^@/, '')}</span>
                          ) : (
                            <span className={styles.warnTag}>Set domain first</span>
                          )}
                        </div>
                        <div className={styles.toggleDesc}>
                          Reject newly created students, instructors, or admins whose email does not end with your verified campus domain.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.enforce_email_domain}
                        aria-label="Enforce Verified Email Domain"
                        disabled={!form.email_domain.trim() && !op.enforce_email_domain}
                        className={`${styles.switch} ${op.enforce_email_domain ? styles.switchOn : ''} ${!form.email_domain.trim() && !op.enforce_email_domain ? styles.switchDisabled : ''}`}
                        onClick={() => setOp('enforce_email_domain', !op.enforce_email_domain)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>

                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Require Password Reset on First Login</div>
                        <div className={styles.toggleDesc}>
                          Force newly onboarded users with admin-issued credentials to set a personal password on first sign-in.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.require_password_reset_first_login}
                        aria-label="Require Password Reset on First Login"
                        className={`${styles.switch} ${op.require_password_reset_first_login ? styles.switchOn : ''}`}
                        onClick={() => setOp('require_password_reset_first_login', !op.require_password_reset_first_login)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>

                    <div className={styles.formGrid} style={{ marginTop: 6 }}>
                      <label className={styles.fieldLabel}>
                        <span>Default Institution Timezone</span>
                        <select
                          value={op.default_timezone}
                          onChange={e => setOp('default_timezone', e.target.value)}
                          className={styles.select}
                        >
                          {TIMEZONES.map(tz => <option key={tz} value={tz}>{tz}</option>)}
                        </select>
                        <span className={styles.fieldHint}>Applied to newly onboarded users and timetable defaults.</span>
                      </label>

                      <label className={styles.fieldLabel}>
                        <span>Default Portal Language</span>
                        <select
                          value={op.default_language}
                          onChange={e => setOp('default_language', e.target.value)}
                          className={styles.select}
                        >
                          {LANGUAGES.map(l => <option key={l} value={l}>{l}</option>)}
                        </select>
                      </label>
                    </div>
                  </div>
                )}

                {activeTab === 'academic' && (
                  <div className={styles.toggleList}>
                    <div className={styles.formGrid}>
                      <label className={styles.fieldLabel}>
                        <span>Default Lab Session Duration (minutes)</span>
                        <input
                          type="number"
                          min={30}
                          max={360}
                          value={op.default_session_duration_mins === 0 ? '' : op.default_session_duration_mins}
                          onChange={e => setOp('default_session_duration_mins', e.target.value === '' ? 0 : Number(e.target.value))}
                          onBlur={() => setOp('default_session_duration_mins', Math.max(30, Math.min(360, Number(op.default_session_duration_mins) || 90)))}
                          className={styles.input}
                        />
                        <span className={styles.fieldHint}>Range: 30–360 minutes (default 90).</span>
                      </label>

                      <label className={styles.fieldLabel}>
                        <span>Default Passing Score (%)</span>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          value={op.default_passing_score === -1 ? '' : op.default_passing_score}
                          onChange={e => setOp('default_passing_score', e.target.value === '' ? -1 : Number(e.target.value))}
                          onBlur={() => setOp('default_passing_score', Math.max(0, Math.min(100, op.default_passing_score < 0 ? 0 : Number(op.default_passing_score))))}
                          className={styles.input}
                        />
                        <span className={styles.fieldHint}>Baseline threshold for lab & exam pass status.</span>
                      </label>

                      <label className={`${styles.fieldLabel} ${styles.fullSpan}`}>
                        <span>Auto-Close Idle Live Sessions (minutes)</span>
                        <select
                          value={op.auto_close_session_mins}
                          onChange={e => setOp('auto_close_session_mins', Number(e.target.value))}
                          className={styles.select}
                        >
                          <option value={0}>Disabled (manual close only)</option>
                          <option value={60}>After 60 minutes</option>
                          <option value={120}>After 120 minutes</option>
                          <option value={180}>After 180 minutes (recommended)</option>
                          <option value={240}>After 240 minutes</option>
                          <option value={360}>After 360 minutes</option>
                        </select>
                        <span className={styles.fieldHint}>Prevents forgotten live sessions from staying open indefinitely.</span>
                      </label>
                    </div>

                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Allow Late Lab Submissions</div>
                        <div className={styles.toggleDesc}>
                          Let students submit lab work after the scheduled deadline within the grace period below.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.allow_late_submissions}
                        aria-label="Allow Late Lab Submissions"
                        className={`${styles.switch} ${op.allow_late_submissions ? styles.switchOn : ''}`}
                        onClick={() => setOp('allow_late_submissions', !op.allow_late_submissions)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>

                    {op.allow_late_submissions && (
                      <label className={styles.fieldLabel}>
                        <span>Late Submission Grace Period (minutes)</span>
                        <input
                          type="number"
                          min={0}
                          max={1440}
                          value={op.late_grace_minutes === -1 ? '' : op.late_grace_minutes}
                          onChange={e => setOp('late_grace_minutes', e.target.value === '' ? -1 : Number(e.target.value))}
                          onBlur={() => setOp('late_grace_minutes', Math.max(0, Math.min(1440, op.late_grace_minutes < 0 ? 0 : Number(op.late_grace_minutes))))}
                          className={styles.input}
                        />
                        <span className={styles.fieldHint}>0 to 1,440 minutes (24 hours) after session deadline.</span>
                      </label>
                    )}
                  </div>
                )}

                {activeTab === 'integrity' && (
                  <div className={styles.toggleList}>
                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Strict Exam Mode by Default</div>
                        <div className={styles.toggleDesc}>
                          Enable fullscreen lock and tab-switch telemetry by default when instructors create new exams.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.default_strict_exam_mode}
                        aria-label="Strict Exam Mode by Default"
                        className={`${styles.switch} ${op.default_strict_exam_mode ? styles.switchOn : ''}`}
                        onClick={() => setOp('default_strict_exam_mode', !op.default_strict_exam_mode)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>

                    <div className={styles.toggleRow} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Plagiarism Flag Threshold</div>
                        <div className={styles.toggleDesc}>
                          Automatically highlight code submissions whose similarity score meets or exceeds this percentage.
                        </div>
                      </div>
                      <div className={styles.rangeRow}>
                        <input
                          type="range"
                          min={50}
                          max={100}
                          step={5}
                          value={op.plagiarism_threshold_pct}
                          onChange={e => setOp('plagiarism_threshold_pct', Number(e.target.value))}
                          className={styles.rangeInput}
                          aria-label="Plagiarism Flag Threshold Percentage"
                        />
                        <span className={styles.rangeValue}>{op.plagiarism_threshold_pct}%</span>
                      </div>
                    </div>

                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Allow Student Certificate Downloads</div>
                        <div className={styles.toggleDesc}>
                          Let students download verified completion certificates once they pass required lab modules.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.allow_student_certificates}
                        aria-label="Allow Student Certificate Downloads"
                        className={`${styles.switch} ${op.allow_student_certificates ? styles.switchOn : ''}`}
                        onClick={() => setOp('allow_student_certificates', !op.allow_student_certificates)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>

                    <div className={styles.toggleRow}>
                      <div className={styles.toggleInfo}>
                        <div className={styles.toggleTitle}>Require Instructor Approval for Re-submissions</div>
                        <div className={styles.toggleDesc}>
                          Lock graded lab attempts until the section instructor explicitly unlocks a re-submission.
                        </div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={op.require_resubmission_approval}
                        aria-label="Require Instructor Approval for Re-submissions"
                        className={`${styles.switch} ${op.require_resubmission_approval ? styles.switchOn : ''}`}
                        onClick={() => setOp('require_resubmission_approval', !op.require_resubmission_approval)}
                      >
                        <span className={styles.switchKnob} />
                      </button>
                    </div>
                  </div>
                )}

                <div className={styles.footerBar}>
                  <div className={styles.footerLeft}>
                    <button
                      type="button"
                      className={styles.ghostBtn}
                      onClick={() => setShowChangeModal(true)}
                    >
                      <Edit3 size={13} /> Request Name / Code Change
                    </button>
                    {activeTab !== 'org' && (
                      <button
                        type="button"
                        className={styles.ghostBtn}
                        disabled={resetting}
                        onClick={() => void handleResetDefaults()}
                      >
                        {resetting ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />}
                        Reset Policy Defaults
                      </button>
                    )}
                  </div>
                  <button
                    type="submit"
                    disabled={saving || Boolean(loadError)}
                    className={styles.primaryBtn}
                  >
                    {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
                    {saving ? 'Saving…' : 'Save Settings'}
                  </button>
                </div>
              </>
            )}
          </form>

          {/* Right Rail: Active Policy Summary + Related Administration */}
          <aside className={styles.rail}>
            <div className={styles.card} style={{ padding: 18 }}>
              <h3 className={styles.cardTitle} style={{ fontSize: 14, marginBottom: 12 }}>Active Policy Summary</h3>
              <div className={styles.summaryList}>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>Domain Enforcement</span>
                  <span className={styles.summaryVal}>
                    {op.enforce_email_domain && form.email_domain ? `@${form.email_domain}` : 'Off'}
                  </span>
                </div>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>First-Login PW Reset</span>
                  <span className={styles.summaryVal}>{op.require_password_reset_first_login ? 'Required' : 'Optional'}</span>
                </div>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>Default Lab Duration</span>
                  <span className={styles.summaryVal}>{op.default_session_duration_mins} min</span>
                </div>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>Passing Threshold</span>
                  <span className={styles.summaryVal}>{op.default_passing_score}%</span>
                </div>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>Strict Exam Mode</span>
                  <span className={styles.summaryVal}>{op.default_strict_exam_mode ? 'On' : 'Off'}</span>
                </div>
                <div className={styles.summaryItem}>
                  <span className={styles.summaryKey}>Plagiarism Flag</span>
                  <span className={styles.summaryVal}>≥ {op.plagiarism_threshold_pct}%</span>
                </div>
              </div>
            </div>

            <div className={styles.card} style={{ padding: 18 }}>
              <h3 className={styles.cardTitle} style={{ fontSize: 14, marginBottom: 12 }}>Related Administration</h3>
              <div className={styles.quickLinksList}>
                {quickLinks.map(({ label, desc, route, Icon }) => (
                  <button
                    key={route}
                    type="button"
                    onClick={() => router.push(route)}
                    className={styles.quickLinkBtn}
                  >
                    <span className={styles.quickLinkIcon}><Icon size={15} /></span>
                    <span className={styles.quickLinkBody}>
                      <span className={styles.quickLinkLabel}>{label}</span>
                      <span className={styles.quickLinkDesc}>{desc}</span>
                    </span>
                    <ArrowRight size={14} color="#94a3b8" />
                  </button>
                ))}
              </div>
            </div>
          </aside>
        </div>

        {/* Request Name / Code Change Modal */}
        {showChangeModal && (
          <div className={styles.modalOverlay} role="dialog" aria-modal="true" aria-label="Request Name or Code Change">
            <div className={styles.modalCard}>
              <div className={styles.modalHeader}>
                <h3 className={styles.cardTitle}>Request Institution Identity Change</h3>
                <button
                  type="button"
                  className={styles.modalClose}
                  aria-label="Close"
                  onClick={() => setShowChangeModal(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <p className={styles.cardSub} style={{ marginBottom: 14 }}>
                Institution name (<strong>{identity.name}</strong>) and code (<strong>{identity.code}</strong>) are verified tenant identifiers. Describe the requested change below and our platform team will process it.
              </p>
              <label className={styles.fieldLabel}>
                <span>Requested Change Details</span>
                <textarea
                  rows={4}
                  value={changeRequestText}
                  onChange={e => setChangeRequestText(e.target.value)}
                  placeholder="e.g. Please update our official institution name to Apex Institute of Technology (keep code APEX-QA)."
                  className={styles.textarea}
                />
              </label>
              <div className={styles.modalActions}>
                <button type="button" className={styles.ghostBtn} onClick={() => setShowChangeModal(false)}>
                  Cancel
                </button>
                <button
                  type="button"
                  className={styles.primaryBtn}
                  disabled={submittingChange || !changeRequestText.trim()}
                  onClick={() => void handleSubmitNameChange()}
                >
                  {submittingChange ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                  {submittingChange ? 'Submitting…' : 'Submit Support Request'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </InstitutionShell>
  );
}
