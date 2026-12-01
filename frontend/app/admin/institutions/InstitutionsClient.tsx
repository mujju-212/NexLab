'use client';

import { useState, useEffect, useMemo } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { adminService, type Institution } from '@/services/admin.service';
import {
  adminBillingService,
  getApiErrorMessage,
  type AdminCreateInstitutionDto,
} from '@/services/admin-billing.service';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';
import {
  Plus, Search, Building2, RefreshCw, CheckCircle2, XCircle,
  ChevronRight, Shield, Zap, Crown, Eye, EyeOff, Copy, Check,
  MoreVertical, Pencil, AlertTriangle, Users, FlaskConical,
  Download, X, Layers,
} from 'lucide-react';
import styles from './institutions.module.css';

const PLAN_META: Record<string, { label: string; color: string; bg: string; border: string; icon: typeof Shield }> = {
  free:       { label: 'Free',       color: '#475569', bg: '#f1f5f9', border: '#cbd5e1', icon: Shield },
  starter:    { label: 'Starter',    color: '#0f766e', bg: '#f0fdfa', border: '#99f6e4', icon: Layers },
  standard:   { label: 'Standard',   color: '#6d28d9', bg: '#f5f3ff', border: '#ddd6fe', icon: Layers },
  pro:        { label: 'Pro',        color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe', icon: Zap },
  enterprise: { label: 'Enterprise', color: '#b45309', bg: '#fffbeb', border: '#fde68a', icon: Crown },
};

// ── Create Institution Modal ──────────────────────────────────────────────────

function CreateModal({ onClose, onCreated }: {
  onClose: () => void;
  onCreated: (result: { institution: Institution; admin_user: { email: string }; temp_password: string }) => void;
}) {
  const [form, setForm] = useState<AdminCreateInstitutionDto>({
    name: '', code: '', contact_email: '',
    email_domain: '', address: '',
    plan: 'free', admin_name: '',
  });
  const [error, setError] = useState<string | null>(null);

  const createMutation = useMutation({
    mutationFn: (payload: AdminCreateInstitutionDto) => adminBillingService.createInstitution(payload),
    onSuccess: (res) => onCreated(res),
    onError: (err) => setError(getApiErrorMessage(err, 'Failed to create institution.')),
  });

  const handle = (k: keyof AdminCreateInstitutionDto) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm(f => ({ ...f, [k]: e.target.value }));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.code.trim() || !form.contact_email.trim()) {
      setError('Name, Code, and Contact Email are required.');
      return;
    }
    setError(null);
    createMutation.mutate({
      ...form,
      name: form.name.trim(),
      code: form.code.trim().toUpperCase(),
      contact_email: form.contact_email.trim(),
      email_domain: form.email_domain?.trim() || undefined,
      address: form.address?.trim() || undefined,
      admin_name: form.admin_name?.trim() || undefined,
    });
  };

  return (
    <div className={styles.overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={styles.modal} role="dialog" aria-modal="true" aria-label="Register New Institution">
        <div className={styles.modalHeader}>
          <div className={styles.modalIcon}><Building2 size={20} /></div>
          <div>
            <h2 className={styles.modalTitle}>Register New Institution</h2>
            <p className={styles.modalSub}>Creates institution and institution admin account automatically</p>
          </div>
          <button type="button" className={styles.modalClose} onClick={onClose} aria-label="Close">✕</button>
        </div>

        <form onSubmit={submit} className={styles.modalForm}>
          <div className={styles.fieldGrid}>
            <div className={styles.fieldGroup}>
              <p className={styles.fieldSection}>Required Information</p>
              <div className={styles.field}>
                <label className={styles.label}>Institution Name *</label>
                <input className={styles.input} placeholder="e.g. Kumaraguru College of Technology"
                  value={form.name} onChange={handle('name')} required />
              </div>

              <div className={styles.fieldRow}>
                <div className={styles.field}>
                  <label className={styles.label}>Institution Code *</label>
                  <input className={styles.input} placeholder="e.g. KCT" maxLength={20}
                    value={form.code} onChange={handle('code')}
                    style={{ textTransform: 'uppercase' }} required />
                  <span className={styles.hint}>Short unique code. Auto-uppercased.</span>
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>Plan *</label>
                  <select className={styles.input} value={form.plan} onChange={handle('plan')}>
                    <option value="free">Free (100 students, 50 AI/day)</option>
                    <option value="starter">Starter (250 students, 100 AI/day)</option>
                    <option value="standard">Standard (350 students, 150 AI/day)</option>
                    <option value="pro">Pro (500 students, 200 AI/day)</option>
                    <option value="enterprise">Enterprise (Custom / Unlimited)</option>
                  </select>
                </div>
              </div>

              <div className={styles.field}>
                <label className={styles.label}>Admin Contact Email *</label>
                <input className={styles.input} type="email" placeholder="admin@institution.edu"
                  value={form.contact_email} onChange={handle('contact_email')} required />
                <span className={styles.hint}>This email becomes the institution admin login.</span>
              </div>
            </div>

            <div className={styles.fieldGroup}>
              <p className={styles.fieldSection}>Optional Details</p>
              <div className={styles.fieldRow}>
                <div className={styles.field}>
                  <label className={styles.label}>Email Domain</label>
                  <input className={styles.input} placeholder="institution.edu"
                    value={form.email_domain} onChange={handle('email_domain')} />
                  <span className={styles.hint}>For email verification</span>
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>Admin Name</label>
                  <input className={styles.input} placeholder="Institution Admin"
                    value={form.admin_name} onChange={handle('admin_name')} />
                </div>
              </div>

              <div className={styles.field}>
                <label className={styles.label}>Address</label>
                <input className={styles.input} placeholder="City, State, Country"
                  value={form.address} onChange={handle('address')} />
              </div>
            </div>
          </div>

          {error && <div className={styles.errorBox}><AlertTriangle size={14} />{error}</div>}

          <div className={styles.modalActions}>
            <button type="button" className={styles.btnCancel} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.btnCreate} disabled={createMutation.isPending}>
              {createMutation.isPending ? <><RefreshCw size={14} className={styles.spin} /> Registering…</> : <><Plus size={14} /> Register Institution</>}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Suspension Reason Modal (single & bulk) ───────────────────────────────────

function SuspendReasonModal({
  title,
  subtitle,
  busy,
  error,
  onCancel,
  onConfirm,
}: {
  title: string;
  subtitle: string;
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (reason.trim().length < 5) {
      setLocalError('Please enter a suspension reason (at least 5 characters) for the audit log.');
      return;
    }
    setLocalError(null);
    onConfirm(reason.trim());
  };

  return (
    <div className={styles.overlay} onClick={e => e.target === e.currentTarget && !busy && onCancel()}>
      <div className={styles.modal} style={{ maxWidth: 460 }} role="dialog" aria-modal="true" aria-label={title}>
        <div className={styles.modalHeader}>
          <div className={styles.modalIcon} style={{ background: '#fef2f2', color: '#dc2626' }}>
            <AlertTriangle size={20} />
          </div>
          <div>
            <h2 className={styles.modalTitle}>{title}</h2>
            <p className={styles.modalSub}>{subtitle}</p>
          </div>
          <button type="button" className={styles.modalClose} onClick={onCancel} disabled={busy}>✕</button>
        </div>
        <form onSubmit={submit} className={styles.modalForm}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="suspend-reason-input">Suspension reason (required) *</label>
            <textarea
              id="suspend-reason-input"
              className={styles.textarea}
              rows={3}
              maxLength={500}
              placeholder="e.g. Overdue invoice INV-2026-042 past 30-day grace period"
              value={reason}
              onChange={e => setReason(e.target.value)}
              required
              autoFocus
            />
            <span className={styles.hint}>Recorded in the platform audit log. All member logins will be blocked.</span>
          </div>
          {(localError || error) && (
            <div className={styles.errorBox}><AlertTriangle size={14} />{localError || error}</div>
          )}
          <div className={styles.modalActions}>
            <button type="button" className={styles.btnCancel} onClick={onCancel} disabled={busy}>Cancel</button>
            <button type="submit" className={styles.btnDanger} disabled={busy}>
              {busy ? <><RefreshCw size={14} className={styles.spin} /> Suspending…</> : 'Confirm Suspend'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Success Modal — show created credentials ──────────────────────────────────

function CredentialsModal({ data, onClose }: {
  data: { institution: Institution; admin_user: { email: string }; temp_password: string };
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch { /* ignore clipboard errors */ }
  };

  return (
    <div className={styles.overlay}>
      <div className={styles.modal} style={{ maxWidth: 480 }}>
        <div className={styles.modalHeader}>
          <div className={styles.modalIcon} style={{ background: '#ecfdf5', color: '#059669' }}>
            <CheckCircle2 size={20} />
          </div>
          <div>
            <h2 className={styles.modalTitle}>Institution Created</h2>
            <p className={styles.modalSub}>{data.institution.name} — Code: {data.institution.code}</p>
          </div>
        </div>
        <div className={styles.credBox}>
          <p className={styles.credLabel}>Share these credentials with the institution admin:</p>
          <div className={styles.credRow}>
            <span className={styles.credKey}>Login Email</span>
            <span className={styles.credVal}>{data.admin_user.email}</span>
          </div>
          <div className={styles.credRow}>
            <span className={styles.credKey}>Temp Password</span>
            <span className={styles.credVal} style={{ fontFamily: 'ui-monospace, monospace' }}>{data.temp_password}</span>
            <button type="button" className={styles.copyBtn} onClick={() => void copy(`Email: ${data.admin_user.email}\nPassword: ${data.temp_password}`)}>
              {copied ? <Check size={13} /> : <Copy size={13} />}
            </button>
          </div>
          <div className={styles.credRow}>
            <span className={styles.credKey}>Plan</span>
            <span className={styles.credVal} style={{ textTransform: 'capitalize' }}>{data.institution.plan}</span>
          </div>
          <div className={styles.credNote}>Admin must change their password on first login. Store these credentials securely.</div>
        </div>
        <div className={styles.modalActions} style={{ padding: '12px 22px 18px' }}>
          <button type="button" className={styles.btnCreate} onClick={onClose}>Done</button>
        </div>
      </div>
    </div>
  );
}

// ── Quick Edit Modal (Groq limit override) ────────────────────────────────────

function DetailsModal({ inst, onClose, onSaved }: {
  inst: Institution;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const [groqLimit, setGroqLimit] = useState<string>(inst.groq_limit_override == null ? '' : String(inst.groq_limit_override));
  const [error, setError] = useState<string | null>(null);

  const { data: billing } = useQuery({
    queryKey: ['admin', 'institution-billing-quick', inst.id],
    queryFn: () => adminService.getBilling(inst.id),
  });

  useEffect(() => {
    const cur = (billing as { groq_limit_override?: number | null } | undefined)?.groq_limit_override;
    if (cur !== undefined) {
      setGroqLimit(cur == null ? '' : String(cur));
    }
  }, [billing]);

  const saveMutation = useMutation({
    mutationFn: (parsed: number | null) => adminService.updateGroqLimit(inst.id, parsed),
    onSuccess: () => {
      onSaved(`AI daily limit updated for ${inst.name}.`);
      onClose();
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Failed to update AI limit.')),
  });

  const saveLimit = () => {
    setError(null);
    const parsed = groqLimit.trim() === '' ? null : Number(groqLimit);
    if (parsed !== null && (!Number.isFinite(parsed) || parsed < 0 || !Number.isInteger(parsed))) {
      setError('Limit must be a non-negative whole number, or blank for plan default.');
      return;
    }
    saveMutation.mutate(parsed);
  };

  const planMeta = PLAN_META[inst.plan] ?? PLAN_META.free;
  const bRec = billing as { student_count?: number; students_used?: number; student_limit?: number | null } | undefined;

  return (
    <div className={styles.overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={styles.modal} style={{ maxWidth: 460 }}>
        <div className={styles.modalHeader}>
          <div className={styles.modalIcon} style={{ background: planMeta.bg, color: planMeta.color }}>
            <Building2 size={20} />
          </div>
          <div>
            <h2 className={styles.modalTitle}>{inst.name}</h2>
            <p className={styles.modalSub}>Code {inst.code} · {planMeta.label} plan · {inst.onboarding_status}</p>
          </div>
          <button type="button" className={styles.modalClose} onClick={onClose}>✕</button>
        </div>

        <div className={styles.credBox}>
          <div className={styles.credRow}><span className={styles.credKey}>Contact</span><span className={styles.credVal}>{inst.contact_email || '—'}</span></div>
          {bRec && (
            <div className={styles.credRow}>
              <span className={styles.credKey}>Seats</span>
              <span className={styles.credVal}>
                {bRec.student_count ?? bRec.students_used ?? 0} / {bRec.student_limit ?? '∞'}
              </span>
            </div>
          )}
          <div className={styles.field} style={{ marginTop: 6 }}>
            <label className={styles.label} htmlFor="groq-limit">Daily AI request override</label>
            <div style={{ display: 'flex', gap: 8 }}>
              <input
                id="groq-limit"
                className={styles.input}
                inputMode="numeric"
                placeholder="Plan default"
                value={groqLimit}
                onChange={e => setGroqLimit(e.target.value)}
              />
              <button type="button" className={styles.btnCreate} onClick={saveLimit} disabled={saveMutation.isPending}>
                {saveMutation.isPending ? 'Saving…' : 'Save'}
              </button>
            </div>
            <span className={styles.hint}>Blank uses plan default. 0 disables AI requests for this tenant.</span>
          </div>
          {error && <div className={styles.errorBox}><AlertTriangle size={14} />{error}</div>}
        </div>
      </div>
    </div>
  );
}

// ── Main Client Component ─────────────────────────────────────────────────────

export default function InstitutionsClient() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  // Initialize filter state from URL query params
  const [rawSearch, setRawSearch] = useState(searchParams.get('q') ?? '');
  const [debouncedSearch, setDebouncedSearch] = useState(searchParams.get('q') ?? '');
  const [planFilter, setPlanFilter] = useState(searchParams.get('plan') ?? '');
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') ?? '');
  const [onboardingFilter, setOnboardingFilter] = useState(searchParams.get('onboarding_status') ?? '');
  const [typeFilter, setTypeFilter] = useState(searchParams.get('type') ?? '');

  // UI state
  const [showCreate, setShowCreate] = useState(false);
  const [credResult, setCredResult] = useState<{
    institution: Institution;
    admin_user: { email: string };
    temp_password: string;
  } | null>(null);
  const [actionMenu, setActionMenu] = useState<string | null>(null);
  const [detailsInst, setDetailsInst] = useState<Institution | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [suspendTarget, setSuspendTarget] = useState<{ mode: 'single'; inst: Institution } | { mode: 'bulk'; ids: string[] } | null>(null);
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [bannerSuccess, setBannerSuccess] = useState<string | null>(null);

  // Debounce search (300ms)
  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedSearch(rawSearch.trim()), 300);
    return () => window.clearTimeout(t);
  }, [rawSearch]);

  // Sync filters to URL query params without losing history
  useEffect(() => {
    const params = new URLSearchParams();
    if (planFilter) params.set('plan', planFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (onboardingFilter) params.set('onboarding_status', onboardingFilter);
    if (typeFilter) params.set('type', typeFilter);
    if (debouncedSearch) params.set('q', debouncedSearch);
    const qs = params.toString();
    router.replace(qs ? `/admin/institutions?${qs}` : '/admin/institutions', { scroll: false });
  }, [planFilter, statusFilter, onboardingFilter, typeFilter, debouncedSearch, router]);

  // Query all institutions
  const { data: institutions = [], isLoading, isFetching, error: loadError, refetch } = useQuery({
    queryKey: ['admin', 'institutions'],
    queryFn: () => adminBillingService.listInstitutions(),
    staleTime: 30_000,
  });

  // Extract distinct institution types for the type filter dropdown
  const institutionTypes = useMemo(() => {
    const set = new Set<string>();
    institutions.forEach(i => { if (i.institution_type) set.add(i.institution_type); });
    return Array.from(set).sort();
  }, [institutions]);

  // Filtered dataset
  const filtered = useMemo(() => {
    const q = debouncedSearch.toLowerCase();
    return institutions.filter(i => {
      if (planFilter && i.plan !== planFilter) return false;
      if (statusFilter === 'active' && !i.is_active) return false;
      if (statusFilter === 'inactive' && i.is_active) return false;
      if (onboardingFilter && i.onboarding_status !== onboardingFilter) return false;
      if (typeFilter && (i.institution_type || '') !== typeFilter) return false;
      if (q) {
        const hay = `${i.name} ${i.code} ${i.contact_email || ''} ${i.email_domain || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [institutions, debouncedSearch, planFilter, statusFilter, onboardingFilter, typeFilter]);

  const pagination = usePagination(filtered, 10);

  // Reset to page 1 when filters change
  useEffect(() => {
    pagination.setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch, planFilter, statusFilter, onboardingFilter, typeFilter]);

  // Mutations
  const activateMutation = useMutation({
    mutationFn: (id: string) => adminBillingService.activateInstitution(id),
    onSuccess: (_data, id) => {
      const target = institutions.find(i => i.id === id);
      setBannerSuccess(`${target?.name ?? 'Institution'} activated.`);
      setBannerError(null);
      setActionMenu(null);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institutions'] });
    },
    onError: (err) => setBannerError(getApiErrorMessage(err, 'Failed to activate institution.')),
  });

  const suspendSingleMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => adminBillingService.suspendInstitution(id, reason),
    onSuccess: () => {
      setBannerSuccess('Institution suspended and logged in audit trail.');
      setBannerError(null);
      setSuspendTarget(null);
      setActionMenu(null);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institutions'] });
    },
    onError: (err) => setBannerError(getApiErrorMessage(err, 'Failed to suspend institution.')),
  });

  const bulkStatusMutation = useMutation({
    mutationFn: (payload: { institution_ids: string[]; action: 'suspend' | 'activate'; reason?: string }) =>
      adminBillingService.bulkInstitutionStatus(payload),
    onSuccess: (res) => {
      setBannerSuccess(res.message || 'Bulk status update applied.');
      setBannerError(null);
      setSelectedIds(new Set());
      setSuspendTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institutions'] });
    },
    onError: (err) => setBannerError(getApiErrorMessage(err, 'Bulk status update failed.')),
  });

  // Summary counts
  const total = institutions.length;
  const activeCount = institutions.filter(i => i.is_active).length;
  const byPlan = useMemo(() => {
    const counts = { free: 0, starter: 0, standard: 0, pro: 0, enterprise: 0 };
    institutions.forEach(i => {
      if (i.plan in counts) counts[i.plan as keyof typeof counts] += 1;
    });
    return counts;
  }, [institutions]);

  // Selection helpers
  const pageIds = pagination.pageItems.map(i => i.id);
  const allPageSelected = pageIds.length > 0 && pageIds.every(id => selectedIds.has(id));
  const toggleSelectAllPage = () => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (allPageSelected) pageIds.forEach(id => next.delete(id));
      else pageIds.forEach(id => next.add(id));
      return next;
    });
  };
  const toggleRow = (id: string) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  // CSV Export
  const exportCsv = () => {
    const headers = ['Name', 'Code', 'Plan', 'Type', 'Contact Email', 'Domain', 'Status', 'Onboarding'];
    const escape = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = filtered.map(i => [
      i.name, i.code, i.plan, i.institution_type || '', i.contact_email,
      i.email_domain || '', i.is_active ? 'active' : 'inactive', i.onboarding_status,
    ].map(escape).join(','));
    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nexlab-institutions-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const clearFilters = () => {
    setRawSearch('');
    setDebouncedSearch('');
    setPlanFilter('');
    setStatusFilter('');
    setOnboardingFilter('');
    setTypeFilter('');
  };

  const hasActiveFilters = Boolean(debouncedSearch || planFilter || statusFilter || onboardingFilter || typeFilter);

  return (
    <AdminShell activePage="Institutions">
      <div className={styles.pageWrap}>
        {/* Header (single h1) */}
        <div className={styles.header}>
          <div>
            <h1 className={styles.title}>Institutions</h1>
            <p className={styles.subtitle}>Manage all registered institutions, plans, onboarding, and access status</p>
          </div>
          <div className={styles.headerActions}>
            <button type="button" className={styles.btnSecondary} onClick={exportCsv} disabled={filtered.length === 0}>
              <Download size={14} /> Export CSV
            </button>
            <button type="button" className={styles.btnSecondary} onClick={() => void refetch()} disabled={isFetching}>
              <RefreshCw size={14} className={isFetching ? styles.spin : ''} /> Refresh
            </button>
            <button type="button" className={styles.btnCreate} onClick={() => setShowCreate(true)}>
              <Plus size={15} strokeWidth={2.5} /> Register Institution
            </button>
          </div>
        </div>

        {/* Feedback Banners */}
        {(bannerError || loadError) && (
          <div className={styles.bannerError} role="alert">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <AlertTriangle size={15} />
              {bannerError || getApiErrorMessage(loadError, 'Could not load institutions.')}
            </span>
            <button type="button" className={styles.bannerClose} onClick={() => setBannerError(null)} aria-label="Dismiss"><X size={15} /></button>
          </div>
        )}
        {bannerSuccess && (
          <div className={styles.bannerSuccess} role="status">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <CheckCircle2 size={15} /> {bannerSuccess}
            </span>
            <button type="button" className={styles.bannerClose} onClick={() => setBannerSuccess(null)} aria-label="Dismiss"><X size={15} /></button>
          </div>
        )}

        {/* KPI Strip */}
        <div className={styles.statsRow}>
          {[
            { label: 'Total',      value: total,                 color: '#0f172a', onClick: () => clearFilters(), active: !planFilter && !statusFilter },
            { label: 'Active',     value: activeCount,           color: '#059669', onClick: () => setStatusFilter(s => s === 'active' ? '' : 'active'), active: statusFilter === 'active' },
            { label: 'Inactive',   value: total - activeCount,   color: '#dc2626', onClick: () => setStatusFilter(s => s === 'inactive' ? '' : 'inactive'), active: statusFilter === 'inactive' },
            { label: 'Free',       value: byPlan.free,           color: '#475569', onClick: () => setPlanFilter(p => p === 'free' ? '' : 'free'), active: planFilter === 'free' },
            { label: 'Starter',    value: byPlan.starter,        color: '#0f766e', onClick: () => setPlanFilter(p => p === 'starter' ? '' : 'starter'), active: planFilter === 'starter' },
            { label: 'Standard',   value: byPlan.standard,       color: '#6d28d9', onClick: () => setPlanFilter(p => p === 'standard' ? '' : 'standard'), active: planFilter === 'standard' },
            { label: 'Pro',        value: byPlan.pro,            color: '#7c3aed', onClick: () => setPlanFilter(p => p === 'pro' ? '' : 'pro'), active: planFilter === 'pro' },
            { label: 'Enterprise', value: byPlan.enterprise,     color: '#b45309', onClick: () => setPlanFilter(p => p === 'enterprise' ? '' : 'enterprise'), active: planFilter === 'enterprise' },
          ].map(s => (
            <button
              type="button"
              key={s.label}
              className={`${styles.statPill} ${s.active ? styles.statPillActive : ''}`}
              onClick={s.onClick}
            >
              <span className={styles.statPillVal} style={{ color: s.color }}>
                {isLoading ? <span className={styles.statSkeleton} aria-hidden="true" /> : s.value}
              </span>
              <span className={styles.statPillLbl}>{s.label}</span>
            </button>
          ))}
        </div>

        {/* Search & Multi-Filters */}
        <div className={styles.toolbar}>
          <div className={styles.searchWrap}>
            <Search size={15} className={styles.searchIcon} />
            <input
              className={styles.searchInput}
              placeholder="Search by name, code, domain or email…"
              value={rawSearch}
              onChange={e => setRawSearch(e.target.value)}
            />
          </div>
          <select className={styles.filterSelect} value={planFilter} onChange={e => setPlanFilter(e.target.value)} aria-label="Filter by plan">
            <option value="">All Plans</option>
            <option value="free">Free</option>
            <option value="starter">Starter</option>
            <option value="standard">Standard</option>
            <option value="pro">Pro</option>
            <option value="enterprise">Enterprise</option>
          </select>
          <select className={styles.filterSelect} value={statusFilter} onChange={e => setStatusFilter(e.target.value)} aria-label="Filter by status">
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
          <select className={styles.filterSelect} value={onboardingFilter} onChange={e => setOnboardingFilter(e.target.value)} aria-label="Filter by onboarding">
            <option value="">All Onboarding</option>
            <option value="active">Complete</option>
            <option value="pending">Pending</option>
            <option value="suspended">Suspended</option>
          </select>
          {institutionTypes.length > 0 && (
            <select className={styles.filterSelect} value={typeFilter} onChange={e => setTypeFilter(e.target.value)} aria-label="Filter by institution type">
              <option value="">All Types</option>
              {institutionTypes.map(t => (
                <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>
              ))}
            </select>
          )}
          {hasActiveFilters && (
            <button type="button" className={styles.btnSecondary} onClick={clearFilters}>
              <X size={13} /> Clear
            </button>
          )}
        </div>

        {/* Bulk Actions Bar */}
        {selectedIds.size > 0 && (
          <div className={styles.bulkBar} role="region" aria-label="Bulk actions">
            <span className={styles.bulkInfo}>{selectedIds.size} institution{selectedIds.size === 1 ? '' : 's'} selected</span>
            <div className={styles.bulkActions}>
              <button
                type="button"
                className={styles.btnEmerald}
                disabled={bulkStatusMutation.isPending}
                onClick={() => bulkStatusMutation.mutate({ institution_ids: Array.from(selectedIds), action: 'activate' })}
              >
                <Eye size={14} /> Bulk Activate
              </button>
              <button
                type="button"
                className={styles.btnDanger}
                disabled={bulkStatusMutation.isPending}
                onClick={() => setSuspendTarget({ mode: 'bulk', ids: Array.from(selectedIds) })}
              >
                <EyeOff size={14} /> Bulk Suspend
              </button>
              <button type="button" className={styles.btnSecondary} onClick={() => setSelectedIds(new Set())}>
                Clear selection
              </button>
            </div>
          </div>
        )}

        {/* Data Table */}
        {isLoading ? (
          <RouteSkeleton label="Loading institutions…" variant="table" />
        ) : filtered.length === 0 ? (
          <div className={styles.empty}>
            <Building2 size={38} className={styles.emptyIcon} />
            <p style={{ margin: 0, fontWeight: 600 }}>
              {hasActiveFilters ? 'No institutions match your current filters.' : 'No institutions registered yet.'}
            </p>
            {hasActiveFilters ? (
              <button type="button" className={styles.btnSecondary} onClick={clearFilters}>Clear Filters</button>
            ) : (
              <button type="button" className={styles.btnCreate} onClick={() => setShowCreate(true)}>
                <Plus size={14} /> Register First Institution
              </button>
            )}
          </div>
        ) : (
          <div className={styles.tableCard}>
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th style={{ width: 38 }}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={allPageSelected}
                        onChange={toggleSelectAllPage}
                        aria-label="Select all on page"
                      />
                    </th>
                    <th>Institution</th>
                    <th className={styles.colHideS} style={{ paddingLeft: 8, paddingRight: 8 }}>Code</th>
                    <th>Plan</th>
                    <th className={styles.colHideS} style={{ minWidth: 230 }}>Admin Email</th>
                    <th>Status</th>
                    <th className={styles.colHideS}>Onboarding</th>
                    <th className={styles.colHideS} style={{ paddingLeft: 8, paddingRight: 8 }}>Checklist</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {pagination.pageItems.map(inst => {
                    const plan = PLAN_META[inst.plan] ?? PLAN_META.free;
                    const PlanIcon = plan.icon;
                    const checklist = inst.checklist ?? {};
                    const checkCount = Object.values(checklist).filter(Boolean).length;
                    const isSelected = selectedIds.has(inst.id);

                    return (
                      <tr key={inst.id} className={`${styles.row} ${isSelected ? styles.rowSelected : ''}`}>
                        <td>
                          <input
                            type="checkbox"
                            className={styles.checkbox}
                            checked={isSelected}
                            onChange={() => toggleRow(inst.id)}
                            aria-label={`Select ${inst.name}`}
                          />
                        </td>
                        <td>
                          <div className={styles.instName} onClick={() => router.push(`/admin/institutions/${inst.id}`)}>
                            <div className={styles.instAvatar}>
                              {inst.name.trim().split(/\s+/).filter(Boolean).map(w => w[0]).join('').slice(0, 2).toUpperCase() || '?'}
                            </div>
                            <div>
                              <p className={styles.nameText}>{inst.name}</p>
                              <p className={styles.nameSub}>
                                {inst.email_domain || inst.institution_type?.replace(/_/g, ' ') || '—'}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className={styles.colHideS} style={{ paddingLeft: 8, paddingRight: 8 }}><span className={styles.codePill}>{inst.code}</span></td>
                        <td>
                          <span className={styles.planBadge} style={{ color: plan.color, background: plan.bg, borderColor: plan.border }}>
                            <PlanIcon size={11} /> {plan.label}
                          </span>
                        </td>
                        <td className={`${styles.emailCell} ${styles.colHideS}`} style={{ minWidth: 230, maxWidth: 'none', whiteSpace: 'nowrap' }}>{inst.contact_email || '—'}</td>
                        <td>
                          {inst.is_active
                            ? <span className={styles.statusActive}><CheckCircle2 size={12} /> Active</span>
                            : <span className={styles.statusSuspended}><XCircle size={12} /> Inactive</span>
                          }
                        </td>
                        <td className={styles.colHideS}>
                          {(() => {
                            const ob = (inst.onboarding_status || '').toLowerCase();
                            const isComplete = ob === 'completed' || ob === 'complete' || ob === 'active' || ob === 'approved';
                            const isPending = ob === 'pending' || ob === 'in_progress';
                            return (
                              <span className={
                                isComplete ? styles.obActive :
                                isPending ? styles.obPending : styles.obSuspended
                              }>
                                {isComplete ? 'Complete' : isPending ? 'Pending' : 'Suspended'}
                              </span>
                            );
                          })()}
                        </td>
                        <td className={styles.colHideS} style={{ paddingLeft: 8, paddingRight: 8 }}>
                          <div className={styles.checkRow}>
                            <Users size={12} aria-label="Users" className={checklist.has_users ? styles.checkOk : styles.checkNo} />
                            <FlaskConical size={12} aria-label="Experiments" className={checklist.has_experiments ? styles.checkOk : styles.checkNo} />
                            <Zap size={12} aria-label="Environment" className={checklist.has_environment ? styles.checkOk : styles.checkNo} />
                            <span className={styles.checkScore}>{checkCount}/3</span>
                          </div>
                        </td>
                        <td className={styles.actionsCell}>
                          <div style={{ position: 'relative', display: 'inline-block' }}>
                            <button
                              type="button"
                              className={styles.moreBtn}
                              aria-label={`Actions for ${inst.name}`}
                              onClick={() => setActionMenu(actionMenu === inst.id ? null : inst.id)}
                            >
                              <MoreVertical size={15} />
                            </button>
                            {actionMenu === inst.id && (
                              <div className={styles.actionMenu}>
                                <button type="button" className={styles.actionItem} onClick={() => { setActionMenu(null); router.push(`/admin/institutions/${inst.id}`); }}>
                                  <ChevronRight size={13} /> Open Profile
                                </button>
                                <button type="button" className={styles.actionItem} onClick={() => { setActionMenu(null); setDetailsInst(inst); }}>
                                  <Pencil size={13} /> Quick Edit AI Limit
                                </button>
                                {inst.is_active ? (
                                  <button
                                    type="button"
                                    className={`${styles.actionItem} ${styles.actionItemDanger}`}
                                    onClick={() => { setActionMenu(null); setSuspendTarget({ mode: 'single', inst }); }}
                                  >
                                    <EyeOff size={13} /> Suspend…
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    className={styles.actionItem}
                                    disabled={activateMutation.isPending}
                                    onClick={() => activateMutation.mutate(inst.id)}
                                  >
                                    <Eye size={13} /> Activate
                                  </button>
                                )}
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <TablePagination
              page={pagination.page}
              totalItems={pagination.totalItems}
              pageSize={pagination.pageSize}
              onPageChange={pagination.setPage}
              onPageSizeChange={pagination.setPageSize}
              itemLabel="institutions"
            />
          </div>
        )}

        {/* Modals */}
        {showCreate && (
          <CreateModal
            onClose={() => setShowCreate(false)}
            onCreated={(result) => {
              setShowCreate(false);
              setCredResult(result);
              setBannerSuccess(`Created ${result.institution.name}.`);
              void queryClient.invalidateQueries({ queryKey: ['admin', 'institutions'] });
            }}
          />
        )}
        {credResult && <CredentialsModal data={credResult} onClose={() => setCredResult(null)} />}
        {detailsInst && (
          <DetailsModal
            inst={detailsInst}
            onClose={() => setDetailsInst(null)}
            onSaved={(msg) => {
              setBannerSuccess(msg);
              void queryClient.invalidateQueries({ queryKey: ['admin', 'institutions'] });
            }}
          />
        )}
        {suspendTarget && (
          <SuspendReasonModal
            title={suspendTarget.mode === 'bulk' ? `Suspend ${suspendTarget.ids.length} institutions?` : `Suspend ${suspendTarget.inst.name}?`}
            subtitle={suspendTarget.mode === 'bulk' ? 'This blocks logins across all selected institutions.' : 'This blocks logins for every member of this institution.'}
            busy={suspendSingleMutation.isPending || bulkStatusMutation.isPending}
            error={bannerError}
            onCancel={() => setSuspendTarget(null)}
            onConfirm={(reason) => {
              if (suspendTarget.mode === 'single') {
                suspendSingleMutation.mutate({ id: suspendTarget.inst.id, reason });
              } else {
                bulkStatusMutation.mutate({ institution_ids: suspendTarget.ids, action: 'suspend', reason });
              }
            }}
          />
        )}
      </div>
    </AdminShell>
  );
}
