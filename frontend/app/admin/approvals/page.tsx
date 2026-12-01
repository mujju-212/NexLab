'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { confirmDialog, promptDialog } from '@/components/ui/confirm';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { adminService, type AdminDirectoryUser } from '@/services/admin.service';
import {
  adminBillingService,
  getApiErrorMessage,
  type PlanChangeRequest,
  type IndividualPlanRequest,
  type UserChangeRequest,
} from '@/services/admin-billing.service';
import { useAuthStore } from '@/store/auth-store';
import {
  AlertTriangle, Boxes, Check, CreditCard, Loader2, RefreshCw,
  ShieldCheck, X, UserCheck, Building2, ChevronRight,
} from 'lucide-react';
import styles from './page.module.css';

type ApprovalTab = 'plan' | 'individual' | 'access' | 'onboarding' | 'environments';

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString();
};

export default function AccessApprovalsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const currentUserId = useAuthStore(s => s.user?.id);

  const [tab, setTab] = useState<ApprovalTab>('plan');
  const tabBtnRefs = useRef<Partial<Record<ApprovalTab, HTMLButtonElement | null>>>({});

  useEffect(() => {
    const el = tabBtnRefs.current[tab];
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
  }, [tab]);

  const [planStatus, setPlanStatus] = useState('pending');
  const [indivStatus, setIndivStatus] = useState('pending');
  const [accessStatus, setAccessStatus] = useState('pending');

  // Role change creation form
  const [query, setQuery] = useState('');
  const [candidates, setCandidates] = useState<AdminDirectoryUser[]>([]);
  const [userId, setUserId] = useState('');
  const [toRole, setToRole] = useState('student');
  const [toInstitution, setToInstitution] = useState('');
  const [reason, setReason] = useState('');

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Queries for all 4 queues (keeps live pending badge counts accurate)
  const { data: planData, isLoading: loadingPlans, refetch: refetchPlans } = useQuery({
    queryKey: ['admin', 'approvals', 'plans', planStatus],
    queryFn: () => adminBillingService.listPlanRequests({ status: planStatus }),
  });

  const { data: indivData, isLoading: loadingIndiv, refetch: refetchIndiv } = useQuery({
    queryKey: ['admin', 'approvals', 'individual', indivStatus],
    queryFn: () => adminBillingService.listIndividualRequests({ status: indivStatus === 'all' ? undefined : indivStatus, page: 1, per_page: 50 }),
  });

  const { data: indivPendingCountData } = useQuery({
    queryKey: ['admin', 'approvals', 'individual-count'],
    queryFn: () => adminBillingService.listIndividualRequests({ status: 'pending', page: 1, per_page: 1 }),
  });

  const { data: accessData, isLoading: loadingAccess, refetch: refetchAccess } = useQuery({
    queryKey: ['admin', 'approvals', 'access', accessStatus],
    queryFn: () => adminBillingService.listUserChangeRequests(accessStatus),
  });

  const { data: accessPendingCountData } = useQuery({
    queryKey: ['admin', 'approvals', 'access-count'],
    queryFn: () => adminBillingService.listUserChangeRequests('pending'),
  });

  const [envStatus, setEnvStatus] = useState<'pending' | 'approved' | 'rejected' | 'all'>('pending');

  const { data: pendingOnboardingData, isLoading: loadingOnboarding, refetch: refetchOnboarding } = useQuery({
    queryKey: ['admin', 'approvals', 'onboarding'],
    queryFn: () => adminBillingService.listPendingInstitutions(),
  });

  const { data: envData, isLoading: loadingEnvs, refetch: refetchEnvs } = useQuery({
    queryKey: ['admin', 'approvals', 'environments', envStatus],
    queryFn: () => adminService.getPendingEnvironments(envStatus),
  });

  const { data: institutions = [] } = useQuery({
    queryKey: ['admin', 'institutions-picker'],
    queryFn: () => adminBillingService.listInstitutions(),
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!toInstitution && institutions.length > 0) {
      setToInstitution(institutions.find(i => i.is_active)?.id || '');
    }
  }, [institutions, toInstitution]);

  // Debounced user search for role-change request form
  useEffect(() => {
    let cancelled = false;
    if (query.trim().length < 2) { setCandidates([]); return; }
    const timer = window.setTimeout(async () => {
      try {
        const result = await adminService.searchUsers({ q: query.trim() }) as { users?: AdminDirectoryUser[] };
        if (!cancelled) setCandidates((result.users || []).filter(u => u.role !== 'platform_admin'));
      } catch {
        if (!cancelled) setCandidates([]);
      }
    }, 300);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [query]);

  // Mutations
  const planDecisionMut = useMutation({
    mutationFn: async ({ item, decision, createInvoice, note }: {
      item: PlanChangeRequest; decision: 'approve' | 'reject'; createInvoice: boolean; note: string;
    }) => {
      return decision === 'approve'
        ? adminBillingService.approvePlanRequest(item.id, { review_note: note, create_invoice: createInvoice, invoice_status: 'pending' })
        : adminBillingService.rejectPlanRequest(item.id, note);
    },
    onSuccess: (res, vars) => {
      setNotice(res.message || `Plan request ${vars.decision}d.`);
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'plans'] });
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not process plan request.')),
  });

  const indivDecisionMut = useMutation({
    mutationFn: async ({ item, decision, note, amountInr }: {
      item: IndividualPlanRequest; decision: 'approve' | 'reject'; note: string; amountInr?: number;
    }) => {
      return decision === 'approve'
        ? adminBillingService.approveIndividualRequest(item.id, { admin_note: note || undefined, amount_inr: amountInr })
        : adminBillingService.rejectIndividualRequest(item.id, note);
    },
    onSuccess: (_res, vars) => {
      setNotice(`Individual upgrade request ${vars.decision}d.`);
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'individual'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'individual-count'] });
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not process individual request.')),
  });

  const createAccessMut = useMutation({
    mutationFn: () => adminBillingService.createUserChangeRequest({
      user_id: userId, to_role: toRole, to_institution_id: toInstitution, reason: reason.trim(),
    }),
    onSuccess: () => {
      setNotice('Change request submitted. A different platform admin must review it.');
      setError('');
      setUserId(''); setQuery(''); setCandidates([]); setReason('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'access'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'access-count'] });
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not submit the change request.')),
  });

  const accessDecisionMut = useMutation({
    mutationFn: async ({ item, decision, note }: { item: UserChangeRequest; decision: 'approve' | 'reject'; note: string }) => {
      return decision === 'approve'
        ? adminBillingService.approveUserChangeRequest(item.id, note)
        : adminBillingService.rejectUserChangeRequest(item.id, note);
    },
    onSuccess: (res, vars) => {
      setNotice(res.message || `Request ${vars.decision}d.`);
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'access'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'access-count'] });
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not process change request.')),
  });

  const envDecisionMut = useMutation({
    mutationFn: async ({ id, action, note }: { id: string; action: 'approve' | 'reject'; note: string }) =>
      action === 'approve'
        ? adminService.approveEnvironment(id, note)
        : adminService.rejectEnvironment(id, note),
    onSuccess: (res, vars) => {
      setNotice(res.message || `Environment request ${vars.action}d.`);
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'approvals', 'environments'] });
      void queryClient.invalidateQueries({ queryKey: ['admin-environments'] });
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not process environment request.')),
  });

  const badgeClass = (s: string) =>
    s === 'pending' ? styles.badgePending : s === 'approved' ? styles.badgeApproved : styles.badgeRejected;

  const planPendingCount = planData?.counts?.pending ?? 0;
  const indivPendingCount = indivPendingCountData?.total ?? 0;
  const accessPendingCount = (accessPendingCountData?.requests || []).length;
  const onboardingPendingCount = pendingOnboardingData?.count ?? 0;
  const envCounts = envData?.counts || { pending: 0, approved: 0, rejected: 0 };
  const envPendingCount = envCounts.pending ?? 0;

  const decidePlan = async (item: PlanChangeRequest, decision: 'approve' | 'reject', createInvoice = false) => {
    const note = await promptDialog({
      title: decision === 'approve' ? (createInvoice ? 'Approve & Issue Invoice?' : 'Approve Plan Upgrade?') : 'Reject Plan Upgrade Request?',
      message: `${item.institution_name}: ${item.current_plan.toUpperCase()} → ${item.requested_plan.toUpperCase()} (${item.billing_cycle})`,
      label: 'Review note (optional)',
      placeholder: decision === 'approve' ? 'e.g. PO verified, seats provisioned…' : 'e.g. Pending payment confirmation…',
      confirmLabel: decision === 'approve' ? (createInvoice ? 'Approve & Invoice' : 'Approve') : 'Reject',
      danger: decision === 'reject',
      required: false,
    });
    if (note === null) return;
    planDecisionMut.mutate({ item, decision, createInvoice, note });
  };

  const decideIndividual = async (item: IndividualPlanRequest, decision: 'approve' | 'reject') => {
    const note = await promptDialog({
      title: decision === 'approve' ? 'Approve Individual Pro Upgrade?' : 'Reject Individual Upgrade Request?',
      message: `${item.user_name || item.user_email}: ${item.current_plan.toUpperCase()} → ${item.requested_plan.toUpperCase()}`,
      label: decision === 'reject' ? 'Rejection reason (required)' : 'Admin note (optional)',
      placeholder: decision === 'reject' ? 'Explain why this request is rejected…' : 'Optional note…',
      confirmLabel: decision === 'approve' ? 'Approve' : 'Reject',
      danger: decision === 'reject',
      required: decision === 'reject',
    });
    if (note === null) return;
    indivDecisionMut.mutate({ item, decision, note });
  };

  const decideAccess = async (item: UserChangeRequest, decision: 'approve' | 'reject') => {
    if (item.requested_by === currentUserId) {
      setError('A different platform admin must review this request.');
      return;
    }
    let note = '';
    if (decision === 'reject') {
      const entered = await promptDialog({
        title: 'Reject change request?',
        message: `Reject ${item.user_email} → ${item.to_role}?`,
        label: 'Reason for rejection (optional)',
        placeholder: 'Add context for the requester…',
        confirmLabel: 'Reject',
        danger: true,
        required: false,
      });
      if (entered === null) return;
      note = entered;
    } else if (!(await confirmDialog({
      title: 'Approve role change?',
      message: `Approve ${item.user_email} → ${item.to_role} at ${item.to_institution_name}? Active sessions will be signed out.`,
      confirmLabel: 'Approve',
      danger: true,
    }))) {
      return;
    }
    accessDecisionMut.mutate({ item, decision, note });
  };

  const decideEnv = async (item: { id: string; display_name: string; institution_name?: string }, action: 'approve' | 'reject') => {
    const note = await promptDialog({
      title: action === 'approve' ? 'Approve environment request?' : 'Reject environment request?',
      message: `${action === 'approve' ? 'Approve' : 'Reject'} "${item.display_name}" for ${item.institution_name || 'this institution'}?`,
      label: 'Review note (optional)',
      placeholder: action === 'approve' ? 'e.g. Approved for lab track…' : 'e.g. Unsupported base image…',
      confirmLabel: action === 'approve' ? 'Approve' : 'Reject',
      danger: action === 'reject',
      required: false,
    });
    if (note === null) return;
    envDecisionMut.mutate({ id: item.id, action, note });
  };

  const refreshAll = () => {
    void refetchPlans();
    void refetchIndiv();
    void refetchAccess();
    void refetchOnboarding();
    void refetchEnvs();
  };

  const activeInstitutions = institutions.filter(i => i.is_active);
  const planRequests = planData?.requests || [];
  const indivRequests = indivData?.requests || [];
  const accessRequests = accessData?.requests || [];
  const pendingInsts = pendingOnboardingData?.pending || [];
  const envRequests = (envData?.environments || envData?.pending || []) as Array<{
    id: string;
    name: string;
    display_name: string;
    docker_image: string;
    institution_name?: string;
    requester_name?: string;
    build_status: string;
    pip_packages?: string[];
    apt_packages?: string[];
    review_note?: string;
    created_at?: string | null;
  }>;

  return (
    <AdminShell activePage="Access Approvals">
      <div className={styles.pageWrap}>
        {/* Single H1 */}
        <header className={styles.header}>
          <div>
            <h1 className={styles.pageTitle}>Access Approvals</h1>
            <p className={styles.pageSub}>Review institution plan upgrades, direct user Pro requests, role changes, pending onboarding, and custom environments.</p>
          </div>
          <button type="button" onClick={refreshAll} className={styles.btn}>
            <RefreshCw size={14} /> Refresh
          </button>
        </header>

        {/* 5 Unified Tabs */}
        <div className={styles.tabBarWrap}>
        <div className={styles.tabBar} role="tablist">
          <button ref={el => { tabBtnRefs.current.plan = el; }} type="button" role="tab" aria-selected={tab === 'plan'} className={`${styles.tabBtn} ${tab === 'plan' ? styles.tabBtnActive : ''}`} onClick={() => setTab('plan')}>
            <CreditCard size={15} /> Institution Plan Upgrades
            {loadingPlans ? <span className={styles.countBadgeLoading} aria-hidden="true" /> : planPendingCount > 0 && <span className={styles.countBadge}>{planPendingCount}</span>}
          </button>
          <button ref={el => { tabBtnRefs.current.individual = el; }} type="button" role="tab" aria-selected={tab === 'individual'} className={`${styles.tabBtn} ${tab === 'individual' ? styles.tabBtnActive : ''}`} onClick={() => setTab('individual')}>
            <UserCheck size={15} /> Direct User Pro Upgrades
            {loadingIndiv ? <span className={styles.countBadgeLoading} aria-hidden="true" /> : indivPendingCount > 0 && <span className={styles.countBadge}>{indivPendingCount}</span>}
          </button>
          <button ref={el => { tabBtnRefs.current.access = el; }} type="button" role="tab" aria-selected={tab === 'access'} className={`${styles.tabBtn} ${tab === 'access' ? styles.tabBtnActive : ''}`} onClick={() => setTab('access')}>
            <ShieldCheck size={15} /> User Role/Tenant Changes
            {loadingAccess ? <span className={styles.countBadgeLoading} aria-hidden="true" /> : accessPendingCount > 0 && <span className={styles.countBadge}>{accessPendingCount}</span>}
          </button>
          <button ref={el => { tabBtnRefs.current.onboarding = el; }} type="button" role="tab" aria-selected={tab === 'onboarding'} className={`${styles.tabBtn} ${tab === 'onboarding' ? styles.tabBtnActive : ''}`} onClick={() => setTab('onboarding')}>
            <Building2 size={15} /> Pending Onboarding
            {loadingOnboarding ? <span className={styles.countBadgeLoading} aria-hidden="true" /> : onboardingPendingCount > 0 && <span className={styles.countBadge}>{onboardingPendingCount}</span>}
          </button>
          <button ref={el => { tabBtnRefs.current.environments = el; }} type="button" role="tab" aria-selected={tab === 'environments'} className={`${styles.tabBtn} ${tab === 'environments' ? styles.tabBtnActive : ''}`} onClick={() => setTab('environments')}>
            <Boxes size={15} /> Custom Environments
            {loadingEnvs ? <span className={styles.countBadgeLoading} aria-hidden="true" /> : envPendingCount > 0 && <span className={styles.countBadge}>{envPendingCount}</span>}
          </button>
        </div>
        </div>

        {error && (
          <div role="alert" className={styles.alert}>
            <span>{error}</span>
            <button type="button" onClick={() => setError('')} style={{ border: 0, background: 'transparent', color: 'inherit', cursor: 'pointer' }}><X size={14} /></button>
          </div>
        )}
        {notice && (
          <div role="status" className={styles.success}>
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} style={{ border: 0, background: 'transparent', color: 'inherit', cursor: 'pointer' }}><X size={14} /></button>
          </div>
        )}

        {/* ── Tab 1: Institution Plan Upgrades ── */}
        {tab === 'plan' && (
          <section>
            <div className={styles.queueHeader}>
              <h2 className={styles.queueTitle}>Institution subscription requests</h2>
              <select value={planStatus} onChange={e => setPlanStatus(e.target.value)} className={styles.selectCompact}>
                <option value="pending">Pending ({planData?.counts?.pending ?? 0})</option>
                <option value="approved">Approved ({planData?.counts?.approved ?? 0})</option>
                <option value="rejected">Rejected ({planData?.counts?.rejected ?? 0})</option>
                <option value="all">All requests</option>
              </select>
            </div>
            {loadingPlans ? (
              <RouteSkeleton label="Loading plan requests…" variant="table" />
            ) : planRequests.length === 0 ? (
              <div className={styles.empty}>
                <div className={styles.emptyIcon}><CreditCard size={18} /></div>
                <p className={styles.emptyTitle}>No institution plan upgrade requests in this view.</p>
                <p className={styles.emptyHint}>Switch the status dropdown to view approved, rejected, or all historical requests.</p>
              </div>
            ) : (
              <div className={styles.requestList}>
                {planRequests.map(item => {
                  const rowBusy = planDecisionMut.isPending && planDecisionMut.variables?.item.id === item.id;
                  return (
                  <article key={item.id} className={styles.card}>
                    <div className={styles.requestTop}>
                      <div>
                        <strong className={styles.requestName}>{item.institution_name}</strong>
                        <div className={styles.requestMeta}>Requested by {item.requester_name} · Cycle: {item.billing_cycle}</div>
                      </div>
                      <span className={badgeClass(item.status)}>{item.status}</span>
                    </div>
                    <p className={styles.requestMove}>
                      <strong>{item.current_plan.toUpperCase()}</strong> → <strong>{item.requested_plan.toUpperCase()}</strong> ({item.billing_cycle})
                    </p>
                    {item.notes && <p className={styles.requestReason}>{item.notes}</p>}
                    <div className={styles.requestFooter}>
                      <span className={styles.requestTimestamp}>
                        Submitted {fmtDate(item.created_at)}{item.review_note ? ` · Note: ${item.review_note}` : ''}
                      </span>
                      {item.status === 'pending' && (
                        <div className={styles.actions}>
                          <button type="button" disabled={rowBusy} onClick={() => void decidePlan(item, 'reject')} className={styles.btnDanger}>
                            {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <X size={14} />} Reject
                          </button>
                          <button type="button" disabled={rowBusy} onClick={() => void decidePlan(item, 'approve', false)} className={styles.btn}>
                            {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <Check size={14} />} Approve Only
                          </button>
                          <button type="button" disabled={rowBusy} onClick={() => void decidePlan(item, 'approve', true)} className={styles.btnPrimary}>
                            {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <CreditCard size={14} />} Approve &amp; Invoice
                          </button>
                        </div>
                      )}
                    </div>
                  </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* ── Tab 2: Direct User Pro Upgrades ── */}
        {tab === 'individual' && (
          <section>
            <div className={styles.queueHeader}>
              <h2 className={styles.queueTitle}>Direct individual Pro upgrade requests</h2>
              <select value={indivStatus} onChange={e => setIndivStatus(e.target.value)} className={styles.selectCompact}>
                <option value="pending">Pending ({indivPendingCount})</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="all">All requests</option>
              </select>
            </div>
            {loadingIndiv ? (
              <RouteSkeleton label="Loading individual requests…" variant="table" />
            ) : indivRequests.length === 0 ? (
              <div className={styles.empty}>
                <div className={styles.emptyIcon}><UserCheck size={18} /></div>
                <p className={styles.emptyTitle}>No direct user upgrade requests in this view.</p>
                <p className={styles.emptyHint}>Switch the status dropdown to review approved, rejected, or all past requests.</p>
              </div>
            ) : (
              <div className={styles.requestList}>
                {indivRequests.map(item => {
                  const rowBusy = indivDecisionMut.isPending && indivDecisionMut.variables?.item.id === item.id;
                  return (
                  <article key={item.id} className={styles.card}>
                    <div className={styles.requestTop}>
                      <div>
                        <strong className={styles.requestName}>{item.user_name || item.user_email || item.user_id}</strong>
                        <div className={styles.requestMeta}>{item.user_email || '—'} · Cycle: {item.billing_cycle}</div>
                      </div>
                      <span className={badgeClass(item.status)}>{item.status}</span>
                    </div>
                    <p className={styles.requestMove}>
                      <strong>{item.current_plan.toUpperCase()}</strong> → <strong>{item.requested_plan.toUpperCase()}</strong>
                      {item.amount_inr != null ? ` · ₹${Number(item.amount_inr).toLocaleString('en-IN')}` : ''}
                    </p>
                    <div className={styles.requestFooter}>
                      <span className={styles.requestTimestamp}>
                        Submitted {fmtDate(item.created_at)}{item.admin_note ? ` · Note: ${item.admin_note}` : ''}
                      </span>
                      {item.status === 'pending' && (
                        <div className={styles.actions}>
                          <button type="button" disabled={rowBusy} onClick={() => void decideIndividual(item, 'reject')} className={styles.btnDanger}>
                            {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <X size={14} />} Reject
                          </button>
                          <button type="button" disabled={rowBusy} onClick={() => void decideIndividual(item, 'approve')} className={styles.btnPrimary}>
                            {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <Check size={14} />} Approve
                          </button>
                        </div>
                      )}
                    </div>
                  </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* ── Tab 3: User Role / Tenant Changes ── */}
        {tab === 'access' && (
          <>
            <div className={styles.noteRow}>
              <AlertTriangle size={16} />
              Approved changes update the account&apos;s role and tenant and force a fresh login. Platform-admin role changes require out-of-band approval.
            </div>
            <section className={styles.card} style={{ marginBottom: 20 }}>
              <h2 className={styles.cardTitle}>Request a role or institution change</h2>
              <div className={styles.formGrid}>
                <label className={styles.label}>Find user
                  <input value={query} onChange={e => { setQuery(e.target.value); setUserId(''); }} placeholder="Search by name or email" className={styles.input} />
                  <select value={userId} onChange={e => setUserId(e.target.value)} className={styles.input}>
                    <option value="">Select a user…</option>
                    {candidates.map(u => <option key={u.id} value={u.id}>{u.full_name} · {u.email} · {u.role}</option>)}
                  </select>
                </label>
                <label className={styles.label}>Requested role
                  <select value={toRole} onChange={e => setToRole(e.target.value)} className={styles.input}>
                    <option value="student">Student</option>
                    <option value="instructor">Instructor</option>
                    <option value="institution_admin">Institution admin</option>
                  </select>
                </label>
                <label className={styles.label}>Destination institution
                  <select value={toInstitution} onChange={e => setToInstitution(e.target.value)} className={styles.input}>
                    <option value="">Select an active institution…</option>
                    {activeInstitutions.map(i => <option key={i.id} value={i.id}>{i.name} ({i.code})</option>)}
                  </select>
                </label>
                <label className={styles.formGridWide}>Business reason (20–1000 characters)
                  <textarea value={reason} maxLength={1000} rows={3} onChange={e => setReason(e.target.value)} className={styles.input} style={{ resize: 'vertical' }} />
                </label>
              </div>
              <div className={styles.formFooter}>
                <button
                  type="button"
                  disabled={createAccessMut.isPending || !userId || !toInstitution || reason.trim().length < 20}
                  onClick={() => createAccessMut.mutate()}
                  className={styles.btnPrimary}
                >
                  {createAccessMut.isPending ? <Loader2 size={14} className={styles.spin} /> : <ShieldCheck size={14} />}
                  Submit for independent approval
                </button>
              </div>
            </section>

            <section>
              <div className={styles.queueHeader}>
                <h2 className={styles.queueTitle}>Review queue</h2>
                <select value={accessStatus} onChange={e => setAccessStatus(e.target.value)} className={styles.selectCompact}>
                  <option value="pending">Pending ({accessPendingCount})</option>
                  <option value="all">All requests</option>
                  <option value="approved">Approved</option>
                  <option value="rejected">Rejected</option>
                </select>
              </div>
              {loadingAccess ? (
                <RouteSkeleton label="Loading change requests…" variant="table" />
              ) : accessRequests.length === 0 ? (
                <div className={styles.empty}>
                  <div className={styles.emptyIcon}><ShieldCheck size={18} /></div>
                  <p className={styles.emptyTitle}>No role or tenant change requests in this view.</p>
                  <p className={styles.emptyHint}>Submit a request above or switch the status filter to inspect reviewed history.</p>
                </div>
              ) : (
                <div className={styles.requestList}>
                  {accessRequests.map(item => {
                    const rowBusy = accessDecisionMut.isPending && accessDecisionMut.variables?.item.id === item.id;
                    return (
                    <article key={item.id} className={styles.card}>
                      <div className={styles.requestTop}>
                        <div>
                          <strong className={styles.requestName}>{item.user_name || item.user_email}</strong>
                          <div className={styles.requestMeta}>{item.user_email} · requested by {item.requester_name || 'platform admin'}</div>
                        </div>
                        <span className={badgeClass(item.status)}>{item.status}</span>
                      </div>
                      <p className={styles.requestMove}>
                        <strong>{item.from_role}</strong> at {item.from_institution_name || 'No tenant'} → <strong>{item.to_role}</strong> at <strong>{item.to_institution_name || 'Unknown tenant'}</strong>
                      </p>
                      <p className={styles.requestReason}>{item.reason}</p>
                      <div className={styles.requestFooter}>
                        <span className={styles.requestTimestamp}>
                          Submitted {fmtDate(item.created_at)}
                          {item.reviewer_name ? ` · reviewed by ${item.reviewer_name}` : ''}
                          {item.review_note ? ` · ${item.review_note}` : ''}
                        </span>
                        {item.status === 'pending' && item.requested_by !== currentUserId && (
                          <div className={styles.actions}>
                            <button type="button" disabled={rowBusy} onClick={() => void decideAccess(item, 'reject')} className={styles.btnDanger}>
                              {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <X size={14} />} Reject
                            </button>
                            <button type="button" disabled={rowBusy} onClick={() => void decideAccess(item, 'approve')} className={styles.btnPrimary}>
                              {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <Check size={14} />} Approve
                            </button>
                          </div>
                        )}
                        {item.status === 'pending' && item.requested_by === currentUserId && (
                          <span className={styles.waitNote}>Waiting for another platform admin</span>
                        )}
                      </div>
                    </article>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        )}

        {/* ── Tab 4: Pending Onboarding ── */}
        {tab === 'onboarding' && (
          <section>
            <div className={styles.queueHeader}>
              <h2 className={styles.queueTitle}>Institutions awaiting onboarding completion</h2>
            </div>
            {loadingOnboarding ? (
              <RouteSkeleton label="Loading pending onboarding…" variant="table" />
            ) : pendingInsts.length === 0 ? (
              <div className={styles.empty}>
                <div className={styles.emptyIcon}><Building2 size={18} /></div>
                <p className={styles.emptyTitle}>All registered institutions have completed onboarding.</p>
                <p className={styles.emptyHint}>New institutions with incomplete setup checklists will appear here automatically.</p>
              </div>
            ) : (
              <div className={styles.requestList}>
                {pendingInsts.map(inst => {
                  const checklist = inst.checklist || {};
                  const doneCount = Object.values(checklist).filter(Boolean).length;
                  return (
                    <article key={inst.id} className={styles.card}>
                      <div className={styles.requestTop}>
                        <div>
                          <strong className={styles.requestName}>{inst.name}</strong>
                          <div className={styles.requestMeta}>Code: {inst.code} · Plan: {inst.plan} · Contact: {inst.contact_email}</div>
                        </div>
                        <span className={styles.badgePending}>Pending ({doneCount}/3)</span>
                      </div>
                      <div className={styles.requestFooter}>
                        <span className={styles.requestTimestamp}>Joined {fmtDate(inst.onboarded_at || inst.created_at)}</span>
                        <button type="button" className={styles.btnPrimary} onClick={() => router.push(`/admin/institutions/${inst.id}`)}>
                          Review Onboarding <ChevronRight size={14} />
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* ── Tab 5: Custom Environments ── */}
        {tab === 'environments' && (
          <section>
            <div className={styles.queueHeader}>
              <h2 className={styles.queueTitle}>Custom Docker environment requests</h2>
              <select value={envStatus} onChange={e => setEnvStatus(e.target.value as 'pending' | 'approved' | 'rejected' | 'all')} className={styles.selectCompact}>
                <option value="pending">Pending ({envCounts.pending ?? 0})</option>
                <option value="approved">Approved ({envCounts.approved ?? 0})</option>
                <option value="rejected">Rejected ({envCounts.rejected ?? 0})</option>
                <option value="all">All requests</option>
              </select>
            </div>
            {loadingEnvs ? (
              <RouteSkeleton label="Loading environment requests…" variant="table" />
            ) : envRequests.length === 0 ? (
              <div className={styles.empty}>
                <div className={styles.emptyIcon}><Boxes size={18} /></div>
                <p className={styles.emptyTitle}>No custom environment requests in this view.</p>
                <p className={styles.emptyHint}>Switch the status dropdown to view approved, rejected, or all custom Docker requests.</p>
              </div>
            ) : (
              <div className={styles.requestList}>
                {envRequests.map(item => {
                  const rowBusy = envDecisionMut.isPending && envDecisionMut.variables?.id === item.id;
                  return (
                    <article key={item.id} className={styles.card}>
                      <div className={styles.requestTop}>
                        <div>
                          <strong className={styles.requestName}>{item.display_name}</strong>
                          <div className={styles.requestMeta}>
                            {item.name} · {item.institution_name || 'Platform request'}
                            {item.requester_name ? ` · by ${item.requester_name}` : ''}
                          </div>
                        </div>
                        <span className={badgeClass(item.build_status)}>{item.build_status}</span>
                      </div>
                      <p className={styles.requestMove} style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 12.5 }}>
                        {item.docker_image}
                      </p>
                      {(item.pip_packages?.length || item.apt_packages?.length) ? (
                        <p className={styles.requestReason}>
                          {item.pip_packages?.length ? `pip: ${item.pip_packages.join(', ')}` : ''}
                          {item.pip_packages?.length && item.apt_packages?.length ? ' · ' : ''}
                          {item.apt_packages?.length ? `apt: ${item.apt_packages.join(', ')}` : ''}
                        </p>
                      ) : null}
                      <div className={styles.requestFooter}>
                        <span className={styles.requestTimestamp}>
                          Submitted {fmtDate(item.created_at)}{item.review_note ? ` · Note: ${item.review_note}` : ''}
                        </span>
                        {item.build_status === 'pending' && (
                          <div className={styles.actions}>
                            <button type="button" disabled={rowBusy} onClick={() => void decideEnv(item, 'reject')} className={styles.btnDanger}>
                              {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <X size={14} />} Reject
                            </button>
                            <button type="button" disabled={rowBusy} onClick={() => void decideEnv(item, 'approve')} className={styles.btnPrimary}>
                              {rowBusy ? <Loader2 size={14} className={styles.spin} /> : <Check size={14} />} Approve
                            </button>
                          </div>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}
      </div>
    </AdminShell>
  );
}
