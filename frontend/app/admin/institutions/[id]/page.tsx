'use client';

import { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { confirmDialog, promptDialog } from '@/components/ui/confirm';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { TablePagination } from '@/components/ui/TablePagination';
import {
  ArrowLeft, Loader2, RefreshCw, Building2, Users as UsersIcon, Zap, FlaskConical,
  Activity, Trophy, ShieldOff, ShieldCheck, KeyRound, Search, Copy, Check, X,
  LifeBuoy, CalendarPlus, Cpu, Network, AlertTriangle, CheckCircle2, ChevronRight,
} from 'lucide-react';
import {
  adminService, adminTenantService,
  type AdminDirectoryUser,
} from '@/services/admin.service';
import {
  adminBillingService,
  getApiErrorMessage,
  type InstitutionAIPolicy,
  type InstitutionCustomLimits,
} from '@/services/admin-billing.service';
import styles from './page.module.css';

type Tab = 'overview' | 'profile' | 'users' | 'usage' | 'billing' | 'ai_policy' | 'enterprise' | 'onboarding' | 'danger';

type OnboardingStatus = {
  institution_id: string;
  name: string;
  status: string;
  checklist: Record<string, boolean>;
  complete: boolean;
  completed_at: string | null;
};

type BillingDetails = {
  plan: 'free' | 'starter' | 'pro' | 'enterprise';
  billing_cycle?: 'monthly' | 'yearly';
  auto_renewal?: boolean;
  next_billing_date?: string | null;
  billing_email: string | null;
  billing_notes: string | null;
  groq_limit: number;
  groq_limit_source: string;
  student_limit: number | null;
  student_count: number;
  student_headroom: number | null;
};

type AdminInvoice = {
  id: string;
  invoice_number: string;
  amount: number;
  currency?: string;
  plan?: string;
  billing_cycle?: string;
  status: string;
  payment_method?: string;
  notes?: string;
  created_at?: string;
};

const TABS: { key: Tab; label: string }[] = [
  { key: 'overview', label: 'Overview' },
  { key: 'profile', label: 'Profile' },
  { key: 'users', label: 'Users' },
  { key: 'usage', label: 'Usage' },
  { key: 'billing', label: 'Billing' },
  { key: 'ai_policy', label: 'AI Policy' },
  { key: 'enterprise', label: 'Limits & Campuses' },
  { key: 'onboarding', label: 'Onboarding' },
  { key: 'danger', label: 'Danger' },
];

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};
const fmtDay = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

export default function InstitutionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<Tab>('overview');
  const [notice, setNotice] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [tempCredentials, setTempCredentials] = useState<{ email: string; password: string } | null>(null);
  const [copiedCredentials, setCopiedCredentials] = useState(false);

  // Trial extend modal state
  const [showTrialModal, setShowTrialModal] = useState(false);
  const [trialDays, setTrialDays] = useState('14');
  const [trialReason, setTrialReason] = useState('');

  // Profile form
  const [profileForm, setProfileForm] = useState({ name: '', contact_email: '', email_domain: '', address: '', phone: '', website: '' });

  // Users tab state
  const [uq, setUq] = useState('');
  const [debouncedUq, setDebouncedUq] = useState('');
  const [uRole, setURole] = useState('');
  const [uPage, setUPage] = useState(1);

  // Billing forms
  const [billingForm, setBillingForm] = useState({
    plan: 'free' as BillingDetails['plan'],
    billing_cycle: 'monthly' as 'monthly' | 'yearly',
    auto_renewal: true,
    billing_email: '',
    billing_notes: '',
  });
  const [groqLimitForm, setGroqLimitForm] = useState('');
  const [invoiceForm, setInvoiceForm] = useState({
    amount: '4999',
    billing_cycle: 'monthly' as 'monthly' | 'yearly',
    status: 'pending' as 'pending' | 'paid',
    payment_method: 'Bank Transfer / NEFT',
    notes: '',
  });

  // AI policy form
  const [aiForm, setAiForm] = useState({
    monthly_token_quota: '',
    daily_token_quota: '',
    per_student_daily_quota: '',
    hard_stop: false,
    ai_enabled_global: true,
    ai_enabled_students: true,
    ai_enabled_instructors: true,
    features_enabled: {} as Record<string, boolean>,
  });

  // Enterprise custom limits form
  const [limitsForm, setLimitsForm] = useState({
    students_limit: '',
    instructors_limit: '',
    subjects_limit: '',
    cpu_limit_per_run: '',
    memory_mb_per_run: '',
    storage_gb_limit: '',
    max_concurrent_runs: '',
    daily_exec_runs_limit: '',
    run_timeout_sec: '',
    parent_institution_id: '',
  });

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedUq(uq.trim()), 300);
    return () => window.clearTimeout(t);
  }, [uq]);

  // Core queries
  const { data: detail, isLoading: detailLoading, error: detailError, refetch: refetchDetail } = useQuery({
    queryKey: ['admin', 'institution', id],
    queryFn: async () => {
      const res = await adminService.getInstitution(id);
      return res as unknown as {
        institution: Record<string, unknown> & {
          id: string; name: string; plan: string; is_active: boolean; code?: string;
          created_at?: string; subscription_status?: string; trial_ends_at?: string | null;
          parent_institution_id?: string | null; custom_limits?: InstitutionCustomLimits;
        };
        stats: Record<string, number>;
      };
    },
  });

  const { data: analytics } = useQuery({
    queryKey: ['admin', 'institution-analytics', id],
    queryFn: () => adminTenantService.getInstitutionAnalytics(id, 30),
  });

  const { data: usersData, isLoading: uLoading } = useQuery({
    queryKey: ['admin', 'institution-users', id, debouncedUq, uRole, uPage],
    queryFn: () => adminTenantService.getInstitutionUsers(id, {
      q: debouncedUq || undefined, role: uRole || undefined, page: uPage, per_page: 15,
    }),
    enabled: tab === 'users',
  });

  const { data: billingData } = useQuery({
    queryKey: ['admin', 'institution-billing', id],
    queryFn: () => adminService.getBilling(id) as Promise<BillingDetails>,
    enabled: tab === 'billing',
  });

  const { data: invoicesData } = useQuery({
    queryKey: ['admin', 'institution-invoices', id],
    queryFn: () => adminService.getInstitutionInvoices(id) as Promise<{ invoices: AdminInvoice[] }>,
    enabled: tab === 'billing',
  });

  const { data: aiPolicy } = useQuery({
    queryKey: ['admin', 'institution-ai-policy', id],
    queryFn: () => adminBillingService.getInstitutionAIPolicy(id),
    enabled: tab === 'ai_policy',
  });

  const { data: campusesData } = useQuery({
    queryKey: ['admin', 'institution-campuses', id],
    queryFn: () => adminBillingService.listInstitutionCampuses(id),
    enabled: tab === 'enterprise',
  });

  const { data: allInstitutions = [] } = useQuery({
    queryKey: ['admin', 'institutions-picker'],
    queryFn: () => adminBillingService.listInstitutions(),
    enabled: tab === 'enterprise',
    staleTime: 60_000,
  });

  const { data: onboarding } = useQuery({
    queryKey: ['admin', 'institution-onboarding', id],
    queryFn: () => adminService.getOnboardingChecklist(id) as Promise<OnboardingStatus>,
    enabled: tab === 'onboarding',
  });

  // Sync forms from loaded data
  useEffect(() => {
    const inst = detail?.institution;
    if (!inst) return;
    setProfileForm({
      name: String(inst.name || ''),
      contact_email: String(inst.contact_email || ''),
      email_domain: String(inst.email_domain || ''),
      address: String(inst.address || ''),
      phone: String(inst.phone || ''),
      website: String(inst.website || ''),
    });
    const cl = (inst.custom_limits || {}) as InstitutionCustomLimits;
    setLimitsForm({
      students_limit: cl.students_limit != null ? String(cl.students_limit) : '',
      instructors_limit: cl.instructors_limit != null ? String(cl.instructors_limit) : '',
      subjects_limit: cl.subjects_limit != null ? String(cl.subjects_limit) : '',
      cpu_limit_per_run: cl.cpu_limit_per_run != null ? String(cl.cpu_limit_per_run) : '',
      memory_mb_per_run: cl.memory_mb_per_run != null ? String(cl.memory_mb_per_run) : '',
      storage_gb_limit: cl.storage_gb_limit != null ? String(cl.storage_gb_limit) : cl.storage_gb != null ? String(cl.storage_gb) : '',
      max_concurrent_runs: cl.max_concurrent_runs != null ? String(cl.max_concurrent_runs) : '',
      daily_exec_runs_limit: cl.daily_exec_runs_limit != null ? String(cl.daily_exec_runs_limit) : '',
      run_timeout_sec: cl.run_timeout_sec != null ? String(cl.run_timeout_sec) : '',
      parent_institution_id: inst.parent_institution_id || '',
    });
  }, [detail]);

  useEffect(() => {
    if (!billingData) return;
    setBillingForm({
      plan: billingData.plan,
      billing_cycle: billingData.billing_cycle === 'yearly' ? 'yearly' : 'monthly',
      auto_renewal: billingData.auto_renewal !== false,
      billing_email: billingData.billing_email || '',
      billing_notes: billingData.billing_notes || '',
    });
    setGroqLimitForm(billingData.groq_limit_source === 'override' ? String(billingData.groq_limit) : '');
  }, [billingData]);

  useEffect(() => {
    if (!aiPolicy) return;
    setAiForm({
      monthly_token_quota: aiPolicy.monthly_token_quota != null ? String(aiPolicy.monthly_token_quota) : '',
      daily_token_quota: aiPolicy.daily_token_quota != null ? String(aiPolicy.daily_token_quota) : '',
      per_student_daily_quota: aiPolicy.per_student_daily_quota != null ? String(aiPolicy.per_student_daily_quota) : '',
      hard_stop: Boolean(aiPolicy.hard_stop),
      ai_enabled_global: Boolean(aiPolicy.ai_enabled_global),
      ai_enabled_students: Boolean(aiPolicy.ai_enabled_students),
      ai_enabled_instructors: Boolean(aiPolicy.ai_enabled_instructors),
      features_enabled: { ...(aiPolicy.features_enabled || {}) },
    });
  }, [aiPolicy]);

  // Helper mutations
  const showOk = (text: string) => setNotice({ type: 'success', text });
  const showErr = (err: unknown, fallback: string) => setNotice({ type: 'error', text: getApiErrorMessage(err, fallback) });

  const saveProfileMut = useMutation({
    mutationFn: () => adminService.updateInstitution(id, profileForm),
    onSuccess: () => {
      showOk('Institution profile saved.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution', id] });
    },
    onError: (e) => showErr(e, 'Could not save institution profile.'),
  });

  const saveBillingMut = useMutation({
    mutationFn: () => adminService.updateBillingPlan(id, billingForm),
    onSuccess: () => {
      showOk('Plan and billing details saved.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-billing', id] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution', id] });
    },
    onError: (e) => showErr(e, 'Could not save billing details.'),
  });

  const saveGroqMut = useMutation({
    mutationFn: (value: number | null) => adminService.setInstitutionGroqLimit(id, value),
    onSuccess: (_d, value) => {
      showOk(value === null ? 'AI request limit reset to plan default.' : 'AI request override saved.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-billing', id] });
    },
    onError: (e) => showErr(e, 'Could not save AI request limit.'),
  });

  const issueInvoiceMut = useMutation({
    mutationFn: (amt: number) => adminService.createInstitutionInvoice(id, {
      amount: amt,
      plan: billingData?.plan || billingForm.plan,
      billing_cycle: invoiceForm.billing_cycle,
      status: invoiceForm.status,
      payment_method: invoiceForm.payment_method.trim() || 'Invoice',
      notes: invoiceForm.notes.trim() || undefined,
    }),
    onSuccess: () => {
      setInvoiceForm(f => ({ ...f, notes: '' }));
      showOk('Invoice issued and synced to the institution.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-invoices', id] });
    },
    onError: (e) => showErr(e, 'Could not issue invoice.'),
  });

  const invoiceStatusMut = useMutation({
    mutationFn: ({ invoiceId, status }: { invoiceId: string; status: 'paid' | 'void' }) =>
      adminBillingService.updateInvoiceStatus(invoiceId, status),
    onSuccess: (_d, vars) => {
      showOk(`Invoice marked ${vars.status}.`);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-invoices', id] });
    },
    onError: (e) => showErr(e, 'Could not update invoice.'),
  });

  const extendTrialMut = useMutation({
    mutationFn: () => adminBillingService.extendTrial(id, Math.max(1, Number(trialDays) || 14), trialReason.trim() || undefined),
    onSuccess: (res) => {
      setShowTrialModal(false);
      setTrialReason('');
      showOk(`${res.message} New trial end: ${fmtDate(res.trial_ends_at)}`);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution', id] });
    },
    onError: (e) => showErr(e, 'Could not extend trial.'),
  });

  const saveAiPolicyMut = useMutation({
    mutationFn: () => {
      const parseOpt = (s: string) => (s.trim() === '' ? null : Number(s));
      const payload: Partial<InstitutionAIPolicy> = {
        monthly_token_quota: parseOpt(aiForm.monthly_token_quota),
        daily_token_quota: parseOpt(aiForm.daily_token_quota),
        per_student_daily_quota: parseOpt(aiForm.per_student_daily_quota),
        hard_stop: aiForm.hard_stop,
        ai_enabled_global: aiForm.ai_enabled_global,
        ai_enabled_students: aiForm.ai_enabled_students,
        ai_enabled_instructors: aiForm.ai_enabled_instructors,
        features_enabled: aiForm.features_enabled,
      };
      return adminBillingService.updateInstitutionAIPolicy(id, payload);
    },
    onSuccess: (res) => {
      showOk(res.message || 'AI policy updated.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-ai-policy', id] });
    },
    onError: (e) => showErr(e, 'Could not update AI policy.'),
  });

  const saveLimitsMut = useMutation({
    mutationFn: () => {
      const parseOpt = (s: string) => (s.trim() === '' ? null : Number(s));
      return adminBillingService.updateInstitutionCustomLimits(id, {
        custom_limits: {
          students_limit: parseOpt(limitsForm.students_limit),
          instructors_limit: parseOpt(limitsForm.instructors_limit),
          subjects_limit: parseOpt(limitsForm.subjects_limit),
          cpu_limit_per_run: parseOpt(limitsForm.cpu_limit_per_run),
          memory_mb_per_run: parseOpt(limitsForm.memory_mb_per_run),
          storage_gb_limit: parseOpt(limitsForm.storage_gb_limit),
          max_concurrent_runs: parseOpt(limitsForm.max_concurrent_runs),
          daily_exec_runs_limit: parseOpt(limitsForm.daily_exec_runs_limit),
          run_timeout_sec: parseOpt(limitsForm.run_timeout_sec),
        },
        parent_institution_id: limitsForm.parent_institution_id.trim() || null,
      });
    },
    onSuccess: (res) => {
      showOk(res.message || 'Enterprise limits and campus link saved.');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution', id] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-campuses', id] });
    },
    onError: (e) => showErr(e, 'Could not update custom limits.'),
  });

  const onboardingMut = useMutation({
    mutationFn: (action: 'complete' | 'reset') =>
      action === 'complete' ? adminService.completeOnboarding(id) : adminService.resetOnboarding(id),
    onSuccess: (res, action) => {
      showOk(res.message || `Onboarding ${action === 'complete' ? 'completed' : 'reset'}.`);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'institution-onboarding', id] });
    },
    onError: (e) => showErr(e, 'Onboarding action failed.'),
  });

  const busy = saveProfileMut.isPending || saveBillingMut.isPending || saveGroqMut.isPending
    || issueInvoiceMut.isPending || invoiceStatusMut.isPending || extendTrialMut.isPending
    || saveAiPolicyMut.isPending || saveLimitsMut.isPending || onboardingMut.isPending;

  if (detailLoading) {
    return (
      <AdminShell activePage="Institutions">
        <RouteSkeleton label="Loading institution details…" variant="detail" />
      </AdminShell>
    );
  }

  if (detailError || !detail) {
    return (
      <AdminShell activePage="Institutions">
        <div style={cardStyle}>
          <div style={{ textAlign: 'center', padding: '2rem' }}>
            <AlertTriangle size={32} color="#dc2626" style={{ marginBottom: 8 }} />
            <p style={{ color: '#b91c1c', fontWeight: 700, margin: '0 0 12px' }}>Could not load this institution.</p>
            <button type="button" style={btnSecondary} onClick={() => void refetchDetail()}><RefreshCw size={14} /> Retry</button>
          </div>
        </div>
      </AdminShell>
    );
  }

  const inst = detail.institution;
  const stats = detail.stats || {};
  const people = analytics?.people;
  const users = (usersData?.users || []) as AdminDirectoryUser[];
  const uTotal = usersData?.total || 0;
  const invoices = invoicesData?.invoices || [];
  const campuses = campusesData?.campuses || [];
  const parentCandidates = allInstitutions.filter(item => item.id !== id);

  const renderRoleBadge = (r: string) => {
    const palette: Record<string, { bg: string; color: string; border: string; label: string }> = {
      platform_admin: { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe', label: 'Platform Admin' },
      institution_admin: { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe', label: 'Institution Admin' },
      instructor: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', label: 'Instructor' },
      student: { bg: '#fffbeb', color: '#b45309', border: '#fde68a', label: 'Student' },
      platform_user: { bg: '#f1f5f9', color: '#475569', border: '#e2e8f0', label: 'Platform User' },
    };
    const item = palette[r] ?? {
      bg: '#f1f5f9',
      color: '#475569',
      border: '#e2e8f0',
      label: r.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    };
    return (
      <span style={{
        display: 'inline-flex', alignItems: 'center', gap: 5,
        padding: '3px 10px', borderRadius: 999, fontSize: 11.5, fontWeight: 700,
        background: item.bg, color: item.color, border: `1px solid ${item.border}`,
        whiteSpace: 'nowrap',
      }}>
        {item.label}
      </span>
    );
  };

  const renderStatusBadge = (s: string) => {
    const palette: Record<string, { bg: string; color: string; border: string; label: string }> = {
      active: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', label: 'Active' },
      inactive: { bg: '#f1f5f9', color: '#475569', border: '#e2e8f0', label: 'Inactive' },
      suspended: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'Suspended' },
      pending_deletion: { bg: '#fffbeb', color: '#b45309', border: '#fde68a', label: 'Pending deletion' },
    };
    const item = palette[s] ?? {
      bg: '#f1f5f9',
      color: '#475569',
      border: '#e2e8f0',
      label: s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    };
    return (
      <span style={{
        display: 'inline-flex', alignItems: 'center', gap: 5,
        padding: '3px 10px', borderRadius: 999, fontSize: 11.5, fontWeight: 700,
        background: item.bg, color: item.color, border: `1px solid ${item.border}`,
        whiteSpace: 'nowrap',
      }}>
        ● {item.label}
      </span>
    );
  };

  const Trend = ({ data, color, total }: { data: { date: string; count: number }[] | undefined; color: string; total?: number }) => {
    if (!data || data.length === 0) {
      return (
        <div style={{
          height: 82, display: 'flex', alignItems: 'center', justifyContent: 'center',
          background: '#f8fafc', border: '1px dashed #cbd5e1', borderRadius: 8,
          color: '#64748b', fontSize: 12.5, fontWeight: 500,
        }}>
          No activity in last 30 days
        </div>
      );
    }
    const maxRaw = Math.max(...data.map(d => d.count), 0);
    const max = Math.max(maxRaw, 1);
    const hasActivity = (total ?? maxRaw) > 0 && maxRaw > 0;
    const startLabel = fmtDay(data[0].date);
    const midIdx = Math.floor((data.length - 1) / 2);
    const midLabel = data.length > 2 ? fmtDay(data[midIdx].date) : null;
    const endLabel = fmtDay(data[data.length - 1].date);

    return (
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6, fontSize: 11, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
          <span>Peak: <strong style={{ color: '#334155' }}>{maxRaw.toLocaleString()}</strong>/day</span>
          {!hasActivity && <span style={{ color: '#64748b', fontStyle: 'italic' }}>No activity in last 30 days</span>}
        </div>
        <div style={{
          position: 'relative', display: 'flex', alignItems: 'flex-end', gap: 1.5, height: 64,
          width: '100%', overflow: 'hidden',
          paddingTop: 4, borderBottom: '1px solid #cbd5e1', borderTop: '1px dashed #e2e8f0',
        }}>
          {data.map(d => (
            <div
              key={d.date}
              title={`${fmtDay(d.date)}: ${d.count}`}
              style={{
                flex: '1 1 0', minWidth: 0, height: `${d.count > 0 ? Math.max(8, (d.count / max) * 100) : 4}%`,
                background: d.count > 0 ? color : '#e2e8f0',
                borderRadius: '3px 3px 0 0',
                transition: 'height 0.15s ease',
              }}
            />
          ))}
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 6, fontSize: 11, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
          <span>{startLabel}</span>
          {midLabel && <span>{midLabel}</span>}
          <span>{endLabel}</span>
        </div>
      </div>
    );
  };

  return (
    <AdminShell activePage="Institutions">
      <div style={{ maxWidth: 1280, margin: '0 auto', paddingBottom: 96, width: '100%', minWidth: 0 }}>
        <div className={styles.topBar}>
          <button type="button" style={btnSecondary} onClick={() => router.push('/admin/institutions')}>
            <ArrowLeft size={14} /> All institutions
          </button>
          <div className={styles.topBarActions}>
            <Link href={`/admin/support?institution_id=${encodeURIComponent(id)}`} style={{ ...btnSecondary, textDecoration: 'none' }}>
              <LifeBuoy size={14} /> Support Tickets
            </Link>
            <button type="button" style={btnSecondary} onClick={() => setShowTrialModal(true)}>
              <CalendarPlus size={14} /> Extend Trial
            </button>
            <button type="button" style={btnSecondary} onClick={() => void refetchDetail()}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {notice && (
          <div
            role={notice.type === 'error' ? 'alert' : 'status'}
            style={{
              display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10,
              margin: '0 0 14px', padding: '11px 14px', borderRadius: 10,
              background: notice.type === 'error' ? '#fef2f2' : '#ecfdf5',
              border: `1px solid ${notice.type === 'error' ? '#fecaca' : '#a7f3d0'}`,
              color: notice.type === 'error' ? '#b91c1c' : '#047857',
              fontSize: 13, fontWeight: 600,
            }}
          >
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
              {notice.type === 'error' ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}
              {notice.text}
            </span>
            <button type="button" onClick={() => setNotice(null)} style={{ border: 0, background: 'transparent', color: 'inherit', cursor: 'pointer' }}>
              <X size={14} />
            </button>
          </div>
        )}

        {/* Header Card */}
        <div style={{ ...cardStyle, marginBottom: 18 }}>
          <div style={{ display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
            <div style={{
              width: 52, height: 52, borderRadius: 12, background: '#f5f3ff',
              color: '#7c3aed', border: '1px solid #ddd6fe',
              display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
            }}>
              <Building2 size={24} />
            </div>
            <div style={{ flex: 1, minWidth: 220 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>{inst.name}</h1>
                <span style={{ padding: '3px 10px', borderRadius: 999, fontSize: 11.5, fontWeight: 700, background: '#f5f3ff', color: '#7c3aed', border: '1px solid #ddd6fe', textTransform: 'capitalize' }}>
                  {inst.plan || 'free'} plan
                </span>
                <span style={{
                  padding: '3px 10px', borderRadius: 999, fontSize: 11.5, fontWeight: 700,
                  background: inst.is_active ? '#ecfdf5' : '#fef2f2',
                  color: inst.is_active ? '#047857' : '#b91c1c',
                  border: `1px solid ${inst.is_active ? '#a7f3d0' : '#fecaca'}`,
                }}>
                  {inst.is_active ? 'Active' : 'Suspended'}
                </span>
                {inst.subscription_status === 'trialing' && (
                  <span style={{ padding: '3px 10px', borderRadius: 999, fontSize: 11.5, fontWeight: 700, background: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' }}>
                    Trial until {fmtDate(inst.trial_ends_at)}
                  </span>
                )}
              </div>
              <p style={{ margin: '5px 0 0', fontSize: 13, color: '#475569', fontWeight: 500 }}>
                Code: <strong style={{ color: '#0f172a' }}>{inst.code || '—'}</strong> · Joined {fmtDate(inst.created_at)}
              </p>
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className={styles.tabsWrap}>
          <div className={styles.tabsScroll}>
            {TABS.map(t => {
              const active = tab === t.key;
              return (
                <button
                  type="button"
                  key={t.key}
                  onClick={() => setTab(t.key)}
                  style={{
                    border: 0,
                    borderBottom: active ? '2px solid #7c3aed' : '2px solid transparent',
                    background: 'transparent',
                    color: active ? '#7c3aed' : '#475569',
                    padding: '10px 14px',
                    fontSize: 13.5,
                    fontWeight: active ? 700 : 600,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                    flexShrink: 0,
                  }}
                >
                  {t.label}
                </button>
              );
            })}
          </div>
          <div className={styles.tabsFade} aria-hidden="true" />
        </div>

        {/* ── Overview Tab ── */}
        {tab === 'overview' && (
          <div className={styles.kpiGrid}>
            {[
              {
                label: 'Total Users',
                value: people?.total_users ?? (stats.students || 0) + (stats.instructors || 0),
                sub: people
                  ? Object.entries(people.role_counts)
                    .map(([r, n]) => {
                      const label = r.replace(/_/g, ' ');
                      return `${n} ${n === 1 ? label : `${label}s`}`;
                    })
                    .join(' · ')
                  : `${stats.students || 0} student${(stats.students || 0) === 1 ? '' : 's'} · ${stats.instructors || 0} instructor${(stats.instructors || 0) === 1 ? '' : 's'}`,
                icon: UsersIcon,
                color: '#7c3aed',
                bg: '#f5f3ff',
              },
              { label: 'Lab Sessions', value: analytics?.sessions.total ?? stats.sessions ?? 0, sub: `${analytics?.sessions.live ?? stats.live ?? 0} live now`, icon: Activity, color: '#059669', bg: '#ecfdf5' },
              { label: 'Active Users (30d)', value: people?.active_users_30d ?? 0, sub: `${people?.suspended_users ?? 0} suspended`, icon: Zap, color: '#d97706', bg: '#fffbeb' },
              { label: 'Executions (30d)', value: analytics?.executions.runs_in_window ?? 0, sub: 'Code & lab runs', icon: FlaskConical, color: '#be185d', bg: '#fce7f3' },
              { label: 'Course Solves', value: analytics?.learning.course_solves_total ?? 0, sub: 'All time', icon: Trophy, color: '#7c3aed', bg: '#f5f3ff' },
              { label: 'AI Calls (30d)', value: analytics?.ai.calls_in_window ?? 0, sub: 'Model invocations', icon: Cpu, color: '#0284c7', bg: '#e0f2fe' },
            ].map(k => {
              const Icon = k.icon;
              return (
                <div key={k.label} style={{ ...cardStyle, display: 'flex', gap: 14, alignItems: 'flex-start', minWidth: 0 }}>
                  <div style={{ width: 40, height: 40, borderRadius: 10, background: k.bg, color: k.color, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    <Icon size={20} />
                  </div>
                  <div className={styles.kpiCardText}>
                    <div style={{ fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.03em' }}>{k.label}</div>
                    <div style={{ fontSize: 24, fontWeight: 800, color: '#0f172a', marginTop: 2, fontVariantNumeric: 'tabular-nums' }}>{k.value}</div>
                    <div style={{ fontSize: 12, color: '#475569', marginTop: 2 }}>{k.sub}</div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* ── Profile Tab ── */}
        {tab === 'profile' && (
          <section style={{ ...cardStyle, maxWidth: 780 }}>
            <h2 style={sectionTitle}>Institution profile</h2>
            <p style={sectionSub}>Edit contact and identity details. Plan and activation controls remain in their dedicated tabs.</p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 14 }}>
              <label style={fieldLabel}>Institution name
                <input value={profileForm.name} maxLength={200} onChange={e => setProfileForm(f => ({ ...f, name: e.target.value }))} style={fieldInput} />
              </label>
              <label style={fieldLabel}>Contact email
                <input type="email" value={profileForm.contact_email} onChange={e => setProfileForm(f => ({ ...f, contact_email: e.target.value }))} placeholder="contact@example.edu" style={fieldInput} />
              </label>
              <label style={fieldLabel}>Allowed email domain
                <input value={profileForm.email_domain} onChange={e => setProfileForm(f => ({ ...f, email_domain: e.target.value }))} placeholder="example.edu" style={fieldInput} />
              </label>
              <label style={fieldLabel}>Phone
                <input value={profileForm.phone} maxLength={50} onChange={e => setProfileForm(f => ({ ...f, phone: e.target.value }))} style={fieldInput} />
              </label>
              <label style={fieldLabel}>Website
                <input type="url" value={profileForm.website} maxLength={500} onChange={e => setProfileForm(f => ({ ...f, website: e.target.value }))} placeholder="https://example.edu" style={fieldInput} />
              </label>
              <label style={{ ...fieldLabel, gridColumn: '1 / -1' }}>Address
                <textarea value={profileForm.address} maxLength={1000} rows={3} onChange={e => setProfileForm(f => ({ ...f, address: e.target.value }))} style={{ ...fieldInput, resize: 'vertical' }} />
              </label>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
              <button type="button" style={btnPrimary} disabled={busy} onClick={() => saveProfileMut.mutate()}>
                {saveProfileMut.isPending ? <Loader2 size={14} className="spin" /> : <Check size={14} />} Save profile
              </button>
            </div>
          </section>
        )}

        {/* ── Users Tab ── */}
        {tab === 'users' && (
          <div>
            <div className={styles.usersToolbar}>
              <div className={styles.searchWrap}>
                <Search size={15} color="#94a3b8" style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none' }} />
                <input
                  style={{ ...fieldInput, paddingLeft: 36 }}
                  placeholder="Search members by name or email…"
                  value={uq}
                  onChange={e => { setUq(e.target.value); setUPage(1); }}
                />
              </div>
              <select className={styles.roleSelect} value={uRole} onChange={e => { setURole(e.target.value); setUPage(1); }} style={fieldInput}>
                <option value="">All roles</option>
                {['student', 'instructor', 'institution_admin'].map(r => (
                  <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>
                ))}
              </select>
            </div>
            <div style={{ ...cardStyle, padding: 0, overflow: 'hidden' }}>
              {uLoading ? (
                <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b', display: 'flex', justifyContent: 'center', gap: 8 }}>
                  <Loader2 size={16} className="spin" /> Loading members…
                </div>
              ) : users.length === 0 ? (
                <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b', fontSize: 13.5 }}>No members match your filter.</div>
              ) : (
                <>
                  <div className={styles.scrollHint} aria-hidden="true">
                    <span>Swipe horizontally to view all columns →</span>
                  </div>
                  <div style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13.5 }}>
                      <thead>
                        <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
                          <th style={thStyle}>Member</th>
                          <th style={thStyle}>Role</th>
                          <th style={thStyle}>Status</th>
                          <th style={thStyle}>Last active</th>
                          <th style={thStyle} />
                        </tr>
                      </thead>
                      <tbody>
                        {users.map(u => (
                          <tr key={u.id} style={{ borderBottom: '1px solid #f1f5f9', cursor: 'pointer' }} onClick={() => router.push(`/admin/users/${u.id}`)}>
                            <td style={tdStyle}>
                              <div style={{ fontWeight: 700, color: '#0f172a' }}>{u.full_name}</div>
                              <div style={{ fontSize: 12, color: '#64748b' }}>{u.email}</div>
                            </td>
                            <td style={tdStyle}>{renderRoleBadge(u.role)}</td>
                            <td style={tdStyle}>{renderStatusBadge(u.status)}</td>
                            <td style={tdStyle}>{u.last_login ? fmtDate(u.last_login) : 'Never'}</td>
                            <td style={{ ...tdStyle, textAlign: 'right' }}><ChevronRight size={14} color="#94a3b8" /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
              <TablePagination
                page={uPage}
                totalItems={uTotal}
                pageSize={15}
                onPageChange={setUPage}
                itemLabel="members"
              />
            </div>
          </div>
        )}

        {/* ── Usage Tab ── */}
        {tab === 'usage' && analytics && (
          <div className={styles.usageGrid}>
            {[
              { title: 'Lab sessions (30d)', data: analytics.sessions.trend, color: '#059669', total: analytics.sessions.total },
              { title: 'Code executions (30d)', data: analytics.executions.trend, color: '#7c3aed', total: analytics.executions.runs_in_window },
              { title: 'AI calls (30d)', data: analytics.ai.trend, color: '#d97706', total: analytics.ai.calls_in_window },
              { title: 'Practice solves (30d)', data: analytics.learning.solves_trend, color: '#0284c7', total: analytics.learning.practice_solves_in_window },
            ].map(c => (
              <div key={c.title} className={styles.usageCard} style={cardStyle}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 12 }}>
                  <h3 style={{ margin: 0, fontSize: 14.5, fontWeight: 800, color: '#0f172a' }}>{c.title}</h3>
                  <span style={{ fontSize: 13, fontWeight: 700, color: '#475569', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>{c.total.toLocaleString()} total</span>
                </div>
                <Trend data={c.data} color={c.color} total={c.total} />
              </div>
            ))}
          </div>
        )}

        {/* ── Billing Tab ── */}
        {tab === 'billing' && (
          billingData ? (
            <div style={{ display: 'grid', gap: 16, maxWidth: 880 }}>
              <section style={cardStyle}>
                <h2 style={sectionTitle}>Plan and billing details</h2>
                <p style={sectionSub}>Manage subscription tier, cycle, renewal, and billing contact.</p>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 14 }}>
                  <label style={fieldLabel}>Plan
                    <select value={billingForm.plan} onChange={e => setBillingForm(f => ({ ...f, plan: e.target.value as BillingDetails['plan'] }))} style={fieldInput}>
                      <option value="free">Free (100 seats)</option>
                      <option value="starter">Starter (250 seats)</option>
                      <option value="pro">Pro (500 seats)</option>
                      <option value="enterprise">Enterprise (Custom / Uncapped)</option>
                    </select>
                  </label>
                  <label style={fieldLabel}>Billing cycle
                    <select value={billingForm.billing_cycle} onChange={e => setBillingForm(f => ({ ...f, billing_cycle: e.target.value as 'monthly' | 'yearly' }))} style={fieldInput}>
                      <option value="monthly">Monthly</option>
                      <option value="yearly">Yearly</option>
                    </select>
                  </label>
                  <label style={fieldLabel}>Billing email
                    <input type="email" value={billingForm.billing_email} onChange={e => setBillingForm(f => ({ ...f, billing_email: e.target.value }))} placeholder="billing@example.com" style={fieldInput} />
                  </label>
                  <label style={{ ...fieldLabel, alignContent: 'center' }}>Auto-renewal
                    <span style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 0', fontWeight: 600, fontSize: 13, color: '#0f172a' }}>
                      <input type="checkbox" checked={billingForm.auto_renewal} onChange={e => setBillingForm(f => ({ ...f, auto_renewal: e.target.checked }))} />
                      {billingForm.auto_renewal ? 'Enabled' : 'Disabled'}
                    </span>
                  </label>
                  <label style={{ ...fieldLabel, gridColumn: '1 / -1' }}>Billing notes
                    <textarea value={billingForm.billing_notes} onChange={e => setBillingForm(f => ({ ...f, billing_notes: e.target.value }))} rows={2} maxLength={4000} style={{ ...fieldInput, resize: 'vertical' }} />
                  </label>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16, flexWrap: 'wrap', gap: 10 }}>
                  <span style={{ fontSize: 12.5, color: '#475569' }}>
                    Students: <strong>{billingData.student_count}</strong> / {billingData.student_limit ?? 'uncapped'} · {billingData.student_headroom ?? '—'} seats remaining
                    {billingData.next_billing_date ? ` · Next renewal: ${fmtDate(billingData.next_billing_date)}` : ''}
                  </span>
                  <button type="button" style={btnPrimary} disabled={busy} onClick={() => saveBillingMut.mutate()}>
                    {saveBillingMut.isPending ? <Loader2 size={14} className="spin" /> : <Check size={14} />} Save billing details
                  </button>
                </div>
              </section>

              <section style={cardStyle}>
                <h2 style={sectionTitle}>Quick daily AI call override</h2>
                <p style={sectionSub}>Blank resets to the plan default. Set 0 to disable AI allowance. For token quotas and feature toggles, use the AI Policy tab.</p>
                <div style={{ display: 'flex', gap: 10, alignItems: 'end', flexWrap: 'wrap' }}>
                  <label style={{ ...fieldLabel, minWidth: 220, flex: 1 }}>Requests per day
                    <input type="number" min={0} max={1000000} step={1} value={groqLimitForm} onChange={e => setGroqLimitForm(e.target.value)} placeholder={`Plan default (${billingData.groq_limit})`} style={fieldInput} />
                  </label>
                  <button
                    type="button"
                    style={btnSecondary}
                    disabled={busy}
                    onClick={() => {
                      const v = groqLimitForm.trim() === '' ? null : Number(groqLimitForm);
                      if (v !== null && (!Number.isInteger(v) || v < 0 || v > 1_000_000)) {
                        setNotice({ type: 'error', text: 'AI limit must be a whole number from 0 to 1,000,000, or blank.' });
                        return;
                      }
                      saveGroqMut.mutate(v);
                    }}
                  >
                    <Check size={14} /> Save AI limit
                  </button>
                </div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 8 }}>
                  Effective limit: <strong>{billingData.groq_limit.toLocaleString()}</strong>/day ({billingData.groq_limit_source === 'override' ? 'custom override' : 'plan default'}).
                </div>
              </section>

              <section style={cardStyle}>
                <h2 style={sectionTitle}>Invoices & billing ledger</h2>
                <p style={sectionSub}>Issue invoices to this institution or mark pending invoices as paid or void.</p>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginBottom: 12 }}>
                  <label style={fieldLabel}>Amount (₹)
                    <input type="number" min={1} step={1} value={invoiceForm.amount} onChange={e => setInvoiceForm(f => ({ ...f, amount: e.target.value }))} style={fieldInput} />
                  </label>
                  <label style={fieldLabel}>Cycle
                    <select value={invoiceForm.billing_cycle} onChange={e => setInvoiceForm(f => ({ ...f, billing_cycle: e.target.value as 'monthly' | 'yearly' }))} style={fieldInput}>
                      <option value="monthly">Monthly</option>
                      <option value="yearly">Yearly</option>
                    </select>
                  </label>
                  <label style={fieldLabel}>Status
                    <select value={invoiceForm.status} onChange={e => setInvoiceForm(f => ({ ...f, status: e.target.value as 'pending' | 'paid' }))} style={fieldInput}>
                      <option value="pending">Pending</option>
                      <option value="paid">Paid</option>
                    </select>
                  </label>
                  <label style={fieldLabel}>Payment method
                    <input type="text" value={invoiceForm.payment_method} onChange={e => setInvoiceForm(f => ({ ...f, payment_method: e.target.value }))} style={fieldInput} />
                  </label>
                </div>
                <div style={{ display: 'flex', gap: 10, alignItems: 'end', flexWrap: 'wrap', marginBottom: 18 }}>
                  <label style={{ ...fieldLabel, flex: 1, minWidth: 200 }}>Notes (optional)
                    <input type="text" value={invoiceForm.notes} onChange={e => setInvoiceForm(f => ({ ...f, notes: e.target.value }))} placeholder="e.g. Annual Pro renewal PO #442" style={fieldInput} />
                  </label>
                  <button
                    type="button"
                    style={btnPrimary}
                    disabled={busy}
                    onClick={() => {
                      const amt = Number(invoiceForm.amount);
                      if (!Number.isFinite(amt) || amt <= 0) {
                        setNotice({ type: 'error', text: 'Enter a valid positive invoice amount.' });
                        return;
                      }
                      issueInvoiceMut.mutate(amt);
                    }}
                  >
                    <Check size={14} /> Issue invoice
                  </button>
                </div>
                {invoices.length === 0 ? (
                  <div style={{ fontSize: 13, color: '#64748b', padding: '10px 0' }}>No invoices issued yet for this institution.</div>
                ) : (
                  <div style={{ display: 'grid', gap: 8 }}>
                    {invoices.map(inv => {
                      const isPaid = inv.status === 'paid';
                      const isPending = inv.status === 'pending';
                      return (
                        <div key={inv.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, padding: '11px 14px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                          <div>
                            <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>
                              {inv.invoice_number} · ₹{Number(inv.amount || 0).toLocaleString('en-IN')}
                            </div>
                            <div style={{ fontSize: 12, color: '#475569' }}>
                              {(inv.plan || 'pro').toUpperCase()} ({inv.billing_cycle || 'monthly'}) · {inv.payment_method || 'Invoice'} · {fmtDate(inv.created_at)}
                              {inv.notes ? ` · ${inv.notes}` : ''}
                            </div>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span style={{
                              fontSize: 11.5, fontWeight: 700, padding: '3px 9px', borderRadius: 999, textTransform: 'capitalize',
                              background: isPaid ? '#ecfdf5' : isPending ? '#fffbeb' : '#fef2f2',
                              color: isPaid ? '#047857' : isPending ? '#b45309' : '#b91c1c',
                            }}>{inv.status}</span>
                            {isPending && (
                              <button type="button" style={btnSecondary} disabled={busy} onClick={() => invoiceStatusMut.mutate({ invoiceId: inv.id, status: 'paid' })}>Mark paid</button>
                            )}
                            {inv.status !== 'void' && (
                              <button type="button" style={btnSecondary} disabled={busy} onClick={() => invoiceStatusMut.mutate({ invoiceId: inv.id, status: 'void' })}>Void</button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>
          ) : (
            <div style={cardStyle}><p style={{ color: '#64748b', margin: 0 }}>Loading billing details…</p></div>
          )
        )}

        {/* ── AI Policy Override Tab ── */}
        {tab === 'ai_policy' && (
          <section style={{ ...cardStyle, maxWidth: 820 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
              <Cpu size={18} color="#7c3aed" />
              <h2 style={{ ...sectionTitle, margin: 0 }}>AI Policy Override</h2>
            </div>
            <p style={sectionSub}>Override token quotas, hard-stop behavior, role access, and AI feature flags for this tenant. Leave quota fields blank to inherit plan defaults.</p>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 14, marginBottom: 18 }}>
              <label style={fieldLabel}>Monthly Token Quota
                <input type="number" min={0} placeholder="Plan default" value={aiForm.monthly_token_quota} onChange={e => setAiForm(f => ({ ...f, monthly_token_quota: e.target.value }))} style={fieldInput} />
              </label>
              <label style={fieldLabel}>Daily Token Quota
                <input type="number" min={0} placeholder="Plan default" value={aiForm.daily_token_quota} onChange={e => setAiForm(f => ({ ...f, daily_token_quota: e.target.value }))} style={fieldInput} />
              </label>
              <label style={fieldLabel}>Per-Student Daily Quota
                <input type="number" min={0} placeholder="Plan default" value={aiForm.per_student_daily_quota} onChange={e => setAiForm(f => ({ ...f, per_student_daily_quota: e.target.value }))} style={fieldInput} />
              </label>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10, marginBottom: 18 }}>
              {[
                { key: 'ai_enabled_global', label: 'AI Enabled Globally' },
                { key: 'ai_enabled_students', label: 'Enabled for Students' },
                { key: 'ai_enabled_instructors', label: 'Enabled for Instructors' },
                { key: 'hard_stop', label: 'Hard Stop at Quota Limit' },
              ].map(item => (
                <label key={item.key} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 12px', borderRadius: 9, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(aiForm[item.key as keyof typeof aiForm])}
                    onChange={e => setAiForm(f => ({ ...f, [item.key]: e.target.checked }))}
                  />
                  {item.label}
                </label>
              ))}
            </div>

            {Object.keys(aiForm.features_enabled).length > 0 && (
              <div style={{ marginBottom: 18 }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 8 }}>Feature Toggles</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 8 }}>
                  {Object.entries(aiForm.features_enabled).map(([featKey, enabled]) => (
                    <label key={featKey} style={{ display: 'flex', alignItems: 'center', gap: 9, padding: '9px 12px', borderRadius: 8, background: '#ffffff', border: '1px solid #e2e8f0', fontSize: 12.5, fontWeight: 600, color: '#334155', cursor: 'pointer', textTransform: 'capitalize' }}>
                      <input
                        type="checkbox"
                        checked={Boolean(enabled)}
                        onChange={e => setAiForm(f => ({
                          ...f,
                          features_enabled: { ...f.features_enabled, [featKey]: e.target.checked },
                        }))}
                      />
                      {featKey.replace(/_/g, ' ')}
                    </label>
                  ))}
                </div>
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="button" style={btnPrimary} disabled={saveAiPolicyMut.isPending} onClick={() => saveAiPolicyMut.mutate()}>
                {saveAiPolicyMut.isPending ? <Loader2 size={14} className="spin" /> : <Check size={14} />} Save AI Policy
              </button>
            </div>
          </section>
        )}

        {/* ── Enterprise Custom Limits & Multi-Campus Tab ── */}
        {tab === 'enterprise' && (
          <div style={{ display: 'grid', gap: 16, maxWidth: 880 }}>
            <section style={cardStyle}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
                <Network size={18} color="#7c3aed" />
                <h2 style={{ ...sectionTitle, margin: 0 }}>Enterprise Custom Limits & Hierarchy</h2>
              </div>
              <p style={sectionSub}>Override default seat/subject quotas or link this institution under a parent university/group.</p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 14 }}>
                <label style={fieldLabel}>Students Limit Override
                  <input type="number" min={0} placeholder="Plan default" value={limitsForm.students_limit} onChange={e => setLimitsForm(f => ({ ...f, students_limit: e.target.value }))} style={fieldInput} />
                </label>
                <label style={fieldLabel}>Instructors Limit Override
                  <input type="number" min={0} placeholder="Plan default" value={limitsForm.instructors_limit} onChange={e => setLimitsForm(f => ({ ...f, instructors_limit: e.target.value }))} style={fieldInput} />
                </label>
                <label style={fieldLabel}>Subjects Limit Override
                  <input type="number" min={0} placeholder="Plan default" value={limitsForm.subjects_limit} onChange={e => setLimitsForm(f => ({ ...f, subjects_limit: e.target.value }))} style={fieldInput} />
                </label>
                <div style={{ gridColumn: '1 / -1', borderTop: '1px solid #f1f5f9', paddingTop: 10, fontSize: 11.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Compute &amp; Storage Resource Overrides
                </div>
                <label style={fieldLabel}>CPU Cores / Run
                  <input type="number" min={0.1} step="0.1" placeholder="Plan default" value={limitsForm.cpu_limit_per_run} onChange={e => setLimitsForm(f => ({ ...f, cpu_limit_per_run: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={fieldLabel}>RAM (MB) / Run
                  <input type="number" min={64} step="64" placeholder="Plan default" value={limitsForm.memory_mb_per_run} onChange={e => setLimitsForm(f => ({ ...f, memory_mb_per_run: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={fieldLabel}>Storage (GB)
                  <input type="number" min={0} step="0.5" placeholder="Plan default" value={limitsForm.storage_gb_limit} onChange={e => setLimitsForm(f => ({ ...f, storage_gb_limit: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={fieldLabel}>Max Concurrent Runs
                  <input type="number" min={1} step="1" placeholder="Plan default" value={limitsForm.max_concurrent_runs} onChange={e => setLimitsForm(f => ({ ...f, max_concurrent_runs: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={fieldLabel}>Daily Exec Runs
                  <input type="number" min={1} step="1" placeholder="Plan default" value={limitsForm.daily_exec_runs_limit} onChange={e => setLimitsForm(f => ({ ...f, daily_exec_runs_limit: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={fieldLabel}>Exec Timeout (sec)
                  <input type="number" min={1} step="1" placeholder="Plan default" value={limitsForm.run_timeout_sec} onChange={e => setLimitsForm(f => ({ ...f, run_timeout_sec: e.target.value }))} style={{ ...fieldInput, fontVariantNumeric: 'tabular-nums' }} />
                </label>
                <label style={{ ...fieldLabel, gridColumn: '1 / -1' }}>Parent Institution (optional)
                  <select value={limitsForm.parent_institution_id} onChange={e => setLimitsForm(f => ({ ...f, parent_institution_id: e.target.value }))} style={fieldInput}>
                    <option value="">None (Standalone / Top-level)</option>
                    {parentCandidates.map(p => (
                      <option key={p.id} value={p.id}>{p.name} ({p.code})</option>
                    ))}
                  </select>
                </label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
                <button type="button" style={btnPrimary} disabled={saveLimitsMut.isPending} onClick={() => saveLimitsMut.mutate()}>
                  {saveLimitsMut.isPending ? <Loader2 size={14} className="spin" /> : <Check size={14} />} Save Limits & Hierarchy
                </button>
              </div>
            </section>

            <section style={cardStyle}>
              <h2 style={sectionTitle}>Child Campuses ({campuses.length})</h2>
              <p style={sectionSub}>Institutions linked under {inst.name} as sub-campuses.</p>
              {campuses.length === 0 ? (
                <div style={{ padding: '16px 0', color: '#64748b', fontSize: 13 }}>No child campuses are linked to this institution yet.</div>
              ) : (
                <div style={{ display: 'grid', gap: 8 }}>
                  {campuses.map(c => (
                    <div
                      key={c.id}
                      style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '11px 14px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', cursor: 'pointer' }}
                      onClick={() => router.push(`/admin/institutions/${c.id}`)}
                    >
                      <div>
                        <div style={{ fontWeight: 700, fontSize: 13.5, color: '#0f172a' }}>{c.name} <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>({c.code})</span></div>
                        <div style={{ fontSize: 12, color: '#475569' }}>{c.user_count} users · {c.plan} plan · {c.is_active ? 'active' : 'suspended'}</div>
                      </div>
                      <ChevronRight size={15} color="#64748b" />
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}

        {/* ── Onboarding Tab ── */}
        {tab === 'onboarding' && (
          onboarding ? (
            <section style={{ ...cardStyle, maxWidth: 640 }}>
              <h2 style={sectionTitle}>Onboarding checklist</h2>
              <p style={sectionSub}>
                {onboarding.name} · status: <strong>{onboarding.status}</strong> · {onboarding.complete ? 'All steps complete' : 'Setup remains incomplete'}
              </p>
              {Object.entries(onboarding.checklist || {}).map(([key, done]) => (
                <div key={key} style={{ display: 'flex', justifyContent: 'space-between', padding: '10px 0', borderBottom: '1px solid #f1f5f9', fontSize: 13.5, fontWeight: 600, color: '#334155', textTransform: 'capitalize' }}>
                  <span>{key.replace(/_/g, ' ')}</span>
                  <span style={{ color: done ? '#047857' : '#b45309' }}>{done ? '✓ Done' : 'Pending'}</span>
                </div>
              ))}
              {onboarding.completed_at && <p style={{ margin: '12px 0 0', fontSize: 12, color: '#64748b' }}>Completed {fmtDate(onboarding.completed_at)}</p>}
              <div style={{ display: 'flex', gap: 8, marginTop: 18, flexWrap: 'wrap', alignItems: 'center' }}>
                {onboarding.status !== 'active' ? (
                  <button type="button" style={btnPrimary} disabled={busy || !onboarding.complete} onClick={() => onboardingMut.mutate('complete')}>
                    <Check size={14} /> Mark onboarding complete
                  </button>
                ) : (
                  <button type="button" style={btnSecondary} disabled={busy} onClick={() => onboardingMut.mutate('reset')}>
                    Reset onboarding to pending
                  </button>
                )}
                {!onboarding.complete && <span style={{ color: '#b45309', fontSize: 12, fontWeight: 600 }}>Complete every checklist item before activating.</span>}
              </div>
            </section>
          ) : (
            <div style={cardStyle}><p style={{ color: '#64748b', margin: 0 }}>Onboarding data unavailable.</p></div>
          )
        )}

        {/* ── Danger Tab ── */}
        {tab === 'danger' && (
          <section style={{ ...cardStyle, maxWidth: 640, borderColor: '#fecaca' }}>
            <h2 style={{ ...sectionTitle, color: '#b91c1c' }}>Danger zone</h2>
            <p style={sectionSub}>Institution-level operations affect every member of this tenant.</p>
            <div style={{ display: 'grid', gap: 10 }}>
              {inst.is_active ? (
                <button
                  type="button"
                  style={{ ...btnSecondary, borderColor: '#fecaca', color: '#b91c1c', justifyContent: 'flex-start' }}
                  disabled={busy}
                  onClick={async () => {
                    const reason = await promptDialog({
                      title: 'Suspend institution?',
                      message: 'This blocks logins for every member of this institution.',
                      label: 'Suspension reason',
                      placeholder: 'Enter reason for audit log…',
                      confirmLabel: 'Suspend',
                      danger: true,
                      required: true,
                    });
                    if (reason) {
                      try {
                        await adminBillingService.suspendInstitution(id, reason);
                        showOk('Institution suspended — logins blocked.');
                        void refetchDetail();
                      } catch (e) { showErr(e, 'Could not suspend institution.'); }
                    }
                  }}
                >
                  <ShieldOff size={14} /> Suspend institution (blocks all logins)
                </button>
              ) : (
                <button
                  type="button"
                  style={{ ...btnSecondary, borderColor: '#a7f3d0', color: '#047857', justifyContent: 'flex-start' }}
                  disabled={busy}
                  onClick={async () => {
                    try {
                      await adminBillingService.activateInstitution(id);
                      showOk('Institution reactivated.');
                      void refetchDetail();
                    } catch (e) { showErr(e, 'Could not activate institution.'); }
                  }}
                >
                  <ShieldCheck size={14} /> Activate institution
                </button>
              )}
              <button
                type="button"
                style={{ ...btnSecondary, justifyContent: 'flex-start' }}
                disabled={busy}
                onClick={async () => {
                  if (await confirmDialog({
                    title: 'Reset institution admin password?',
                    message: 'Issue a new one-time password and sign the institution admin out of all sessions?',
                    confirmLabel: 'Reset password',
                    danger: true,
                  })) {
                    try {
                      const result = await adminService.resetAdminPassword(id);
                      setTempCredentials({ email: result.email, password: result.temp_password });
                    } catch (e) { showErr(e, 'Could not reset admin password.'); }
                  }
                }}
              >
                <KeyRound size={14} /> Reset institution admin password
              </button>
            </div>
          </section>
        )}

        {/* Trial Extension Modal */}
        {showTrialModal && (
          <div style={modalOverlay} onClick={e => e.target === e.currentTarget && setShowTrialModal(false)}>
            <div style={modalBox} role="dialog" aria-modal="true" aria-label="Extend Trial">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: '#0f172a' }}>Extend Trial</h2>
                <button type="button" onClick={() => setShowTrialModal(false)} style={{ border: 0, background: 'transparent', cursor: 'pointer', color: '#64748b' }}><X size={18} /></button>
              </div>
              <p style={{ margin: '0 0 14px', fontSize: 13, color: '#475569' }}>Extend {inst.name}&apos;s trial period and set status to <strong>trialing</strong>.</p>
              <div style={{ display: 'grid', gap: 12 }}>
                <label style={fieldLabel}>Days to extend
                  <input type="number" min={1} max={365} value={trialDays} onChange={e => setTrialDays(e.target.value)} style={fieldInput} />
                </label>
                <label style={fieldLabel}>Reason (optional)
                  <textarea rows={2} maxLength={500} placeholder="e.g. Evaluating enterprise labs for semester pilot" value={trialReason} onChange={e => setTrialReason(e.target.value)} style={{ ...fieldInput, resize: 'vertical' }} />
                </label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 18 }}>
                <button type="button" style={btnSecondary} onClick={() => setShowTrialModal(false)}>Cancel</button>
                <button type="button" style={btnPrimary} disabled={extendTrialMut.isPending} onClick={() => extendTrialMut.mutate()}>
                  {extendTrialMut.isPending ? 'Extending…' : 'Extend Trial'}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Temp Credentials Modal */}
        {tempCredentials && (
          <div style={modalOverlay} onClick={e => { if (e.target === e.currentTarget) setTempCredentials(null); }}>
            <section role="dialog" aria-modal="true" style={modalBox}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', gap: 12 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: '#0f172a' }}>Temporary password issued</h2>
                  <p style={{ margin: '6px 0 16px', color: '#475569', fontSize: 13 }}>Share once with {tempCredentials.email}. They must change it on next login.</p>
                </div>
                <button type="button" onClick={() => setTempCredentials(null)} style={{ border: 0, background: 'transparent', cursor: 'pointer' }}><X size={18} /></button>
              </div>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 9, padding: 12 }}>
                <code style={{ flex: 1, overflowWrap: 'anywhere', fontSize: 14, color: '#0f172a' }}>{tempCredentials.password}</code>
                <button
                  type="button"
                  onClick={async () => {
                    await navigator.clipboard.writeText(`Email: ${tempCredentials.email}\nTemporary password: ${tempCredentials.password}`);
                    setCopiedCredentials(true);
                    window.setTimeout(() => setCopiedCredentials(false), 1800);
                  }}
                  style={{ border: '1px solid #ddd6fe', background: '#f5f3ff', color: '#7c3aed', borderRadius: 7, padding: 7, cursor: 'pointer' }}
                >
                  {copiedCredentials ? <Check size={15} /> : <Copy size={15} />}
                </button>
              </div>
              <button type="button" style={{ ...btnPrimary, marginTop: 16 }} onClick={() => setTempCredentials(null)}>Done</button>
            </section>
          </div>
        )}
      </div>
    </AdminShell>
  );
}

const cardStyle: React.CSSProperties = {
  background: '#ffffff',
  border: '1px solid #e2e8f0',
  borderRadius: 12,
  padding: 20,
};

const sectionTitle: React.CSSProperties = {
  margin: '0 0 4px',
  fontSize: 16,
  fontWeight: 800,
  color: '#0f172a',
};

const sectionSub: React.CSSProperties = {
  margin: '0 0 16px',
  fontSize: 13,
  color: '#475569',
};

const fieldLabel: React.CSSProperties = {
  display: 'grid',
  gap: 5,
  color: '#334155',
  fontSize: 12,
  fontWeight: 700,
};

const fieldInput: React.CSSProperties = {
  width: '100%',
  boxSizing: 'border-box',
  border: '1px solid #cbd5e1',
  borderRadius: 8,
  padding: '9px 11px',
  background: '#ffffff',
  color: '#0f172a',
  font: 'inherit',
  fontSize: 13,
};

const btnPrimary: React.CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  justifyContent: 'center',
  gap: 6,
  padding: '8px 14px',
  borderRadius: 8,
  border: '1px solid #7c3aed',
  background: '#7c3aed',
  color: '#ffffff',
  fontSize: 13,
  fontWeight: 600,
  cursor: 'pointer',
};

const btnSecondary: React.CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  justifyContent: 'center',
  gap: 6,
  padding: '8px 13px',
  borderRadius: 8,
  border: '1px solid #cbd5e1',
  background: '#ffffff',
  color: '#334155',
  fontSize: 12.5,
  fontWeight: 600,
  cursor: 'pointer',
};

const thStyle: React.CSSProperties = {
  padding: '11px 14px',
  textAlign: 'left',
  fontSize: 11.5,
  fontWeight: 700,
  color: '#64748b',
  textTransform: 'uppercase',
  letterSpacing: '0.04em',
};

const tdStyle: React.CSSProperties = {
  padding: '12px 14px',
  color: '#334155',
};

const modalOverlay: React.CSSProperties = {
  position: 'fixed',
  inset: 0,
  zIndex: 120,
  background: 'rgba(15, 23, 42, 0.45)',
  display: 'grid',
  placeItems: 'center',
  padding: 16,
};

const modalBox: React.CSSProperties = {
  maxHeight: 'calc(100dvh - 32px)',
  overflowY: 'auto',
  boxSizing: 'border-box',
  width: 'min(480px, 100%)',
  background: '#ffffff',
  border: '1px solid #e2e8f0',
  borderRadius: 14,
  padding: 22,
  boxShadow: '0 24px 60px rgba(15, 23, 42, 0.2)',
};
