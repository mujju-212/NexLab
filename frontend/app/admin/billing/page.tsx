'use client';

import { useEffect, useRef, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { confirmDialog, promptDialog } from '@/components/ui/confirm';
import { TablePagination } from '@/components/ui/TablePagination';
import {
  adminBillingService,
  getApiErrorMessage,
  type PlanScope,
  type PlanTier,
  type PlanTierInput,
  type PlanChangeRequest,
  type IndividualPlanRequest,
  type PaymentGatewayConfig,
  type BillingCycle,
  type InvoiceStatus,
  type GatewayMode,
} from '@/services/admin-billing.service';
import { adminOpsService, type UserSubscriptionRow } from '@/services/admin.service';
import {
  IndianRupee, TrendingUp, CheckCircle2, Clock, AlertTriangle, CalendarClock,
  Plus, Pencil, Trash2, RefreshCw, CreditCard, FileText, ShieldCheck, Layers,
  Check, X, Search, CalendarPlus, Info, Users,
} from 'lucide-react';
import styles from './page.module.css';

type BillingTab = 'catalog' | 'users' | 'requests' | 'invoices' | 'gateways';

const fmtINR = (val: number | null | undefined, currency = 'INR') => {
  if (val == null) return 'Custom';
  const sym = currency === 'INR' || currency === '₹' ? '₹' : currency === 'USD' ? '$' : `${currency} `;
  return `${sym}${Math.round(Number(val)).toLocaleString('en-IN')}`;
};

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

// ── Plan Create / Edit Modal ──────────────────────────────────────────────────

function PlanModal({
  scope,
  initial,
  onClose,
  onSaved,
}: {
  scope: PlanScope;
  initial: PlanTier | null;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const isEdit = Boolean(initial);
  const effectiveScope: PlanScope = initial?.scope || scope;
  const isInstitution = effectiveScope === 'institution';
  const [name, setName] = useState(initial?.name || '');
  const [key, setKey] = useState(initial?.key || '');
  const [description, setDescription] = useState(initial?.description || '');
  const [priceMonthly, setPriceMonthly] = useState(initial?.price_monthly != null ? String(initial.price_monthly) : '');
  const [priceYearly, setPriceYearly] = useState(initial?.price_yearly != null ? String(initial.price_yearly) : '');
  const [priceLabel, setPriceLabel] = useState(initial?.price_label || '');
  const [currency, setCurrency] = useState(initial?.currency || 'INR');
  const [studentsLimit, setStudentsLimit] = useState(initial?.students_limit != null ? String(initial.students_limit) : '');
  const [instructorsLimit, setInstructorsLimit] = useState(initial?.instructors_limit != null ? String(initial.instructors_limit) : '');
  const [subjectsLimit, setSubjectsLimit] = useState(initial?.subjects_limit != null ? String(initial.subjects_limit) : '');
  const [aiDailyCalls, setAiDailyCalls] = useState(String(initial?.ai_daily_calls ?? 50));
  const [aiTokensMonthly, setAiTokensMonthly] = useState(String(initial?.ai_tokens_monthly ?? 500000));
  const [cpuLimitPerRun, setCpuLimitPerRun] = useState(initial?.cpu_limit_per_run != null ? String(initial.cpu_limit_per_run) : '');
  const [memoryMbPerRun, setMemoryMbPerRun] = useState(initial?.memory_mb_per_run != null ? String(initial.memory_mb_per_run) : '');
  const [storageGbLimit, setStorageGbLimit] = useState(initial?.storage_gb_limit != null ? String(initial.storage_gb_limit) : '');
  const [runTimeoutSec, setRunTimeoutSec] = useState(initial?.run_timeout_sec != null ? String(initial.run_timeout_sec) : '');
  const [maxConcurrentRuns, setMaxConcurrentRuns] = useState(initial?.max_concurrent_runs != null ? String(initial.max_concurrent_runs) : '');
  const [dailyExecRunsLimit, setDailyExecRunsLimit] = useState(initial?.daily_exec_runs_limit != null ? String(initial.daily_exec_runs_limit) : '');
  const [featuresText, setFeaturesText] = useState((initial?.features || []).join('\n'));
  const [isPublic, setIsPublic] = useState(initial?.is_public ?? true);
  const [isActive, setIsActive] = useState(initial?.is_active ?? true);
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (payload: PlanTierInput) =>
      isEdit && initial ? adminBillingService.updatePlan(initial.id, payload) : adminBillingService.createPlan(payload),
    onSuccess: (res) => {
      onSaved(res.message || 'Plan saved.');
      onClose();
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not save plan tier.')),
  });

  const parseOptNum = (s: string) => (s.trim() === '' ? null : Number(s));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) { setError('Plan name is required.'); return; }
    if (!isEdit && !/^[a-z0-9][a-z0-9_-]{1,48}$/.test(key.trim().toLowerCase())) {
      setError('Key must be 2–49 lowercase letters, digits, hyphens, or underscores.');
      return;
    }
    setError(null);
    mutation.mutate({
      key: isEdit ? undefined : key.trim().toLowerCase(),
      scope: effectiveScope,
      name: name.trim(),
      description: description.trim(),
      price_monthly: parseOptNum(priceMonthly),
      price_yearly: parseOptNum(priceYearly),
      price_label: priceLabel.trim() || null,
      currency: currency.trim().toUpperCase() || 'INR',
      students_limit: isInstitution ? parseOptNum(studentsLimit) : null,
      instructors_limit: isInstitution ? parseOptNum(instructorsLimit) : null,
      subjects_limit: isInstitution ? parseOptNum(subjectsLimit) : null,
      ai_daily_calls: Math.max(0, Number(aiDailyCalls) || 0),
      ai_tokens_monthly: Math.max(0, Number(aiTokensMonthly) || 0),
      cpu_limit_per_run: parseOptNum(cpuLimitPerRun),
      memory_mb_per_run: parseOptNum(memoryMbPerRun),
      storage_gb_limit: parseOptNum(storageGbLimit),
      run_timeout_sec: parseOptNum(runTimeoutSec),
      max_concurrent_runs: parseOptNum(maxConcurrentRuns),
      daily_exec_runs_limit: parseOptNum(dailyExecRunsLimit),
      features: featuresText.split('\n').map(l => l.trim()).filter(Boolean),
      is_public: isPublic,
      is_active: isActive,
    });
  };

  return (
    <div className={styles.overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={styles.modal} role="dialog" aria-modal="true" aria-label={isEdit ? 'Edit Plan' : 'Create Plan'}>
        <div className={styles.modalHeader}>
          <div>
            <h2 className={styles.modalTitle}>{isEdit ? `Edit Plan: ${initial?.name}` : 'Create New Plan Tier'}</h2>
            <p className={styles.modalSub}>Scope: {isInstitution ? 'Institution Plan' : 'Direct Individual Plan'}</p>
          </div>
          <button type="button" onClick={onClose} style={{ border: 0, background: 'transparent', cursor: 'pointer', color: '#64748b' }}><X size={18} /></button>
        </div>
        <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, overflow: 'hidden' }}>
          <div className={styles.modalBody}>
            <div className={styles.formGrid}>
              <label className={styles.label}>Plan Name *
                <input className={styles.input} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Starter" required />
              </label>
              <label className={styles.label}>Plan Key *
                <input className={styles.input} value={key} onChange={e => setKey(e.target.value)} placeholder="e.g. starter" disabled={isEdit} required />
              </label>
              <label className={styles.label}>Currency
                <input className={styles.input} value={currency} onChange={e => setCurrency(e.target.value)} placeholder="INR" />
              </label>
            </div>
            <label className={styles.label}>Description
              <input className={styles.input} value={description} onChange={e => setDescription(e.target.value)} placeholder="Short summary shown on pricing cards" />
            </label>
            <div className={styles.formGrid}>
              <label className={styles.label}>Monthly Price
                <input className={styles.input} type="number" min={0} step="0.01" value={priceMonthly} onChange={e => setPriceMonthly(e.target.value)} placeholder="Blank = Custom" />
              </label>
              <label className={styles.label}>Yearly Price (per mo)
                <input className={styles.input} type="number" min={0} step="0.01" value={priceYearly} onChange={e => setPriceYearly(e.target.value)} placeholder="Blank = Custom" />
              </label>
              <label className={styles.label}>Custom Price Label
                <input className={styles.input} value={priceLabel} onChange={e => setPriceLabel(e.target.value)} placeholder="e.g. Contact Sales" />
              </label>
            </div>
            {isInstitution && (
              <div className={styles.formGrid}>
                <label className={styles.label}>Students Limit
                  <input className={styles.input} type="number" min={0} value={studentsLimit} onChange={e => setStudentsLimit(e.target.value)} placeholder="Unlimited" />
                </label>
                <label className={styles.label}>Instructors Limit
                  <input className={styles.input} type="number" min={0} value={instructorsLimit} onChange={e => setInstructorsLimit(e.target.value)} placeholder="Unlimited" />
                </label>
                <label className={styles.label}>Subjects Limit
                  <input className={styles.input} type="number" min={0} value={subjectsLimit} onChange={e => setSubjectsLimit(e.target.value)} placeholder="Unlimited" />
                </label>
              </div>
            )}
            <div className={styles.formGrid}>
              <label className={styles.label}>AI Daily Calls
                <input className={styles.input} type="number" min={0} value={aiDailyCalls} onChange={e => setAiDailyCalls(e.target.value)} />
              </label>
              <label className={styles.label}>AI Monthly Tokens
                <input className={styles.input} type="number" min={0} value={aiTokensMonthly} onChange={e => setAiTokensMonthly(e.target.value)} />
              </label>
            </div>
            <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10 }}>
              <div style={{ fontSize: 11.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 8 }}>
                Compute &amp; Sandbox Allocation
              </div>
              <div className={styles.formGrid}>
                <label className={styles.label}>CPU Cores / Run
                  <input className={styles.input} type="number" min={0.1} step="0.1" value={cpuLimitPerRun} onChange={e => setCpuLimitPerRun(e.target.value)} placeholder="Default" />
                </label>
                <label className={styles.label}>RAM (MB) / Run
                  <input className={styles.input} type="number" min={64} step="64" value={memoryMbPerRun} onChange={e => setMemoryMbPerRun(e.target.value)} placeholder="Default" />
                </label>
                <label className={styles.label}>Storage (GB)
                  <input className={styles.input} type="number" min={0} step="0.5" value={storageGbLimit} onChange={e => setStorageGbLimit(e.target.value)} placeholder="Default" />
                </label>
                <label className={styles.label}>Exec Timeout (sec)
                  <input className={styles.input} type="number" min={1} step="1" value={runTimeoutSec} onChange={e => setRunTimeoutSec(e.target.value)} placeholder="Default" />
                </label>
                <label className={styles.label}>Max Concurrent Runs
                  <input className={styles.input} type="number" min={1} step="1" value={maxConcurrentRuns} onChange={e => setMaxConcurrentRuns(e.target.value)} placeholder="Default" />
                </label>
                <label className={styles.label}>Daily Exec Runs
                  <input className={styles.input} type="number" min={1} step="1" value={dailyExecRunsLimit} onChange={e => setDailyExecRunsLimit(e.target.value)} placeholder="Default" />
                </label>
              </div>
            </div>
            <label className={styles.label}>Features (one per line)
              <textarea className={styles.textarea} rows={4} value={featuresText} onChange={e => setFeaturesText(e.target.value)} placeholder="Up to 500 students&#10;AI coding assistant&#10;Custom lab environments" />
            </label>
            <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                <input type="checkbox" checked={isPublic} onChange={e => setIsPublic(e.target.checked)} />
                Public (visible on pricing)
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                <input type="checkbox" checked={isActive} onChange={e => setIsActive(e.target.checked)} />
                Active
              </label>
            </div>
            {error && <div className={styles.bannerError} style={{ margin: 0 }}>{error}</div>}
          </div>
          <div className={styles.modalFooter}>
            <button type="button" className={styles.btnSecondary} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.btnPrimary} disabled={mutation.isPending}>
              {mutation.isPending ? 'Saving…' : isEdit ? 'Save Changes' : 'Create Plan'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Approve Institution Plan Request Modal ────────────────────────────────────

function ApproveInstRequestModal({
  req,
  onClose,
  onApproved,
}: {
  req: PlanChangeRequest;
  onClose: () => void;
  onApproved: (msg: string) => void;
}) {
  const [createInvoice, setCreateInvoice] = useState(true);
  const [invoiceAmount, setInvoiceAmount] = useState('');
  const [billingCycle, setBillingCycle] = useState<BillingCycle>(req.billing_cycle === 'yearly' ? 'yearly' : 'monthly');
  const [invoiceStatus, setInvoiceStatus] = useState<InvoiceStatus>('pending');
  const [dueDate, setDueDate] = useState(() => {
    const d = new Date(Date.now() + 14 * 86_400_000);
    return d.toISOString().slice(0, 10);
  });
  const [reviewNote, setReviewNote] = useState('');
  const [error, setError] = useState<string | null>(null);

  const approveMut = useMutation({
    mutationFn: () => adminBillingService.approvePlanRequest(req.id, {
      review_note: reviewNote.trim() || undefined,
      create_invoice: createInvoice,
      invoice_amount: createInvoice && invoiceAmount.trim() !== '' ? Number(invoiceAmount) : undefined,
      billing_cycle: billingCycle,
      invoice_status: invoiceStatus,
      due_date: createInvoice ? dueDate : undefined,
    }),
    onSuccess: (res) => {
      onApproved(res.message || `Approved upgrade for ${req.institution_name}.`);
      onClose();
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not approve request.')),
  });

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (createInvoice && invoiceAmount.trim() !== '' && (!Number.isFinite(Number(invoiceAmount)) || Number(invoiceAmount) < 0)) {
      setError('Invoice amount must be a valid non-negative number.');
      return;
    }
    setError(null);
    approveMut.mutate();
  };

  return (
    <div className={styles.overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={styles.modal} style={{ maxWidth: 500 }} role="dialog" aria-modal="true" aria-label="Approve Plan Upgrade">
        <div className={styles.modalHeader}>
          <div>
            <h2 className={styles.modalTitle}>Approve Plan Upgrade</h2>
            <p className={styles.modalSub}>{req.institution_name}: {req.current_plan.toUpperCase()} → {req.requested_plan.toUpperCase()}</p>
          </div>
          <button type="button" onClick={onClose} style={{ border: 0, background: 'transparent', cursor: 'pointer', color: '#64748b' }}><X size={18} /></button>
        </div>
        <form onSubmit={submit}>
          <div className={styles.modalBody}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 700, color: '#0f172a', cursor: 'pointer' }}>
              <input type="checkbox" checked={createInvoice} onChange={e => setCreateInvoice(e.target.checked)} />
              Issue invoice upon approval
            </label>
            <div className={styles.formGrid}>
              <label className={styles.label}>Billing Cycle
                <select className={styles.select} value={billingCycle} onChange={e => setBillingCycle(e.target.value as BillingCycle)}>
                  <option value="monthly">Monthly</option>
                  <option value="yearly">Yearly</option>
                </select>
              </label>
              {createInvoice && (
                <>
                  <label className={styles.label}>Custom Invoice Amount (₹)
                    <input className={styles.input} type="number" min={0} step="0.01" placeholder="Plan default" value={invoiceAmount} onChange={e => setInvoiceAmount(e.target.value)} />
                  </label>
                  <label className={styles.label}>Invoice Status
                    <select className={styles.select} value={invoiceStatus} onChange={e => setInvoiceStatus(e.target.value as InvoiceStatus)}>
                      <option value="pending">Pending</option>
                      <option value="paid">Paid</option>
                    </select>
                  </label>
                  <label className={styles.label}>Due Date
                    <input className={styles.input} type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
                  </label>
                </>
              )}
            </div>
            <label className={styles.label}>Review Note (optional)
              <textarea className={styles.textarea} rows={2} value={reviewNote} onChange={e => setReviewNote(e.target.value)} placeholder="e.g. Approved with pilot discount" />
            </label>
            {error && <div className={styles.bannerError} style={{ margin: 0 }}>{error}</div>}
          </div>
          <div className={styles.modalFooter}>
            <button type="button" className={styles.btnSecondary} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.btnPrimary} disabled={approveMut.isPending}>
              {approveMut.isPending ? 'Approving…' : createInvoice ? 'Approve & Issue Invoice' : 'Approve Upgrade'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Gateway Card ──────────────────────────────────────────────────────────────

function GatewayCard({
  gw,
  onSave,
  saving,
}: {
  gw: PaymentGatewayConfig & { manual_instructions?: string | null };
  onSave: (payload: {
    provider: PaymentGatewayConfig['provider'];
    is_enabled: boolean;
    mode: GatewayMode;
    public_key_hint: string | null;
    webhook_url: string | null;
    manual_instructions?: string | null;
    payment_instructions?: string | null;
  }) => void;
  saving: boolean;
}) {
  const [enabled, setEnabled] = useState(gw.is_enabled);
  const [mode, setMode] = useState<GatewayMode>(gw.mode || 'test');
  const [keyHint, setKeyHint] = useState(gw.public_key_hint || '');
  const [webhookUrl, setWebhookUrl] = useState(gw.webhook_url || '');
  const [paymentInstructions, setPaymentInstructions] = useState(gw.manual_instructions ?? gw.payment_instructions ?? '');

  useEffect(() => {
    setEnabled(gw.is_enabled);
    setMode(gw.mode || 'test');
    setKeyHint(gw.public_key_hint || '');
    setWebhookUrl(gw.webhook_url || '');
    setPaymentInstructions(gw.manual_instructions ?? gw.payment_instructions ?? '');
  }, [gw]);

  return (
    <div className={styles.gatewayCard}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: '#0f172a' }}>{gw.display_name}</h3>
          <span style={{ fontSize: 12, color: '#64748b', textTransform: 'uppercase', fontWeight: 700 }}>{gw.provider}</span>
        </div>
        <span className={`${styles.pill} ${enabled ? styles.pillEmerald : styles.pillSlate}`}>
          {enabled ? 'Enabled' : 'Disabled'}
        </span>
      </div>

      <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
        <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} style={{ accentColor: '#7c3aed' }} />
        Accept payments via {gw.display_name}
      </label>

      {gw.provider === 'manual' ? (
        <label className={styles.label}>Payment Instructions
          <textarea
            className={styles.textarea}
            rows={4}
            value={paymentInstructions}
            onChange={e => setPaymentInstructions(e.target.value)}
            placeholder="Bank transfer details, PO submission email, NEFT/RTGS instructions shown on manual invoices…"
          />
        </label>
      ) : (
        <>
          <label className={styles.label}>Mode
            <select className={styles.select} value={mode} onChange={e => setMode(e.target.value as GatewayMode)}>
              <option value="test">Test / Sandbox</option>
              <option value="live">Live / Production</option>
            </select>
          </label>
          <label className={styles.label}>Public Key Hint (masked)
            <input className={styles.input} value={keyHint} onChange={e => setKeyHint(e.target.value)} placeholder={gw.provider === 'stripe' ? 'pk_test_...abcd' : 'rzp_test_...1234'} />
          </label>
          <label className={styles.label}>Webhook URL
            <input className={styles.input} value={webhookUrl} onChange={e => setWebhookUrl(e.target.value)} placeholder={`https://api.example.com/webhooks/${gw.provider}`} />
          </label>
        </>
      )}

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 'auto', paddingTop: 10, borderTop: '1px solid #f1f5f9' }}>
        <span style={{ fontSize: 11.5, color: '#64748b' }}>
          Currencies: {(gw.supported_currencies || ['INR']).join(', ')}
        </span>
        <button
          type="button"
          className={styles.btnPrimary}
          disabled={saving}
          onClick={() => {
            const trimmedInstr = paymentInstructions.trim() || null;
            onSave({
              provider: gw.provider,
              is_enabled: enabled,
              mode,
              public_key_hint: keyHint.trim() || null,
              webhook_url: webhookUrl.trim() || null,
              ...(gw.provider === 'manual' ? { manual_instructions: trimmedInstr, payment_instructions: trimmedInstr } : {}),
            });
          }}
        >
          <Check size={14} /> Save
        </button>
      </div>
    </div>
  );
}

// ── Main Billing Workspace ────────────────────────────────────────────────────

export default function AdminBillingPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<BillingTab>('catalog');
  const [planScope, setPlanScope] = useState<PlanScope>('institution');
  const [reqSubTab, setReqSubTab] = useState<'institution' | 'individual'>('institution');
  const [reqStatus, setReqStatus] = useState('pending');

  // Plan modal
  const [planModal, setPlanModal] = useState<{ open: boolean; editing: PlanTier | null }>({ open: false, editing: null });
  const [approvingReq, setApprovingReq] = useState<PlanChangeRequest | null>(null);

  // Invoices filters
  const [invPage, setInvPage] = useState(1);
  const [invScope, setInvScope] = useState<'all' | 'institution' | 'individual'>('all');
  const [invStatus, setInvStatus] = useState('all');
  const [invOverdueOnly, setInvOverdueOnly] = useState(false);
  const [invSearchRaw, setInvSearchRaw] = useState('');
  const [invSearch, setInvSearch] = useState('');

  useEffect(() => {
    const rawTab = new URLSearchParams(window.location.search).get('tab');
    if (!rawTab) return;
    if (rawTab === 'individual-requests') {
      setTab('requests');
      setReqSubTab('individual');
    } else if (rawTab === 'requests') {
      setTab('requests');
      setReqSubTab('institution');
    } else if (rawTab === 'catalog' || rawTab === 'users' || rawTab === 'invoices' || rawTab === 'gateways') {
      setTab(rawTab);
    }
  }, []);

  const tabBarRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const activeBtn = tabBarRef.current?.querySelector<HTMLButtonElement>('[role="tab"][aria-selected="true"]');
    activeBtn?.scrollIntoView({ inline: 'center', behavior: 'smooth', block: 'nearest' });
  }, [tab]);

  // Trial extend modal (quick action from Invoices & Trials tab)
  const [showTrialModal, setShowTrialModal] = useState(false);
  const [trialInstId, setTrialInstId] = useState('');
  const [trialDays, setTrialDays] = useState('14');
  const [trialReason, setTrialReason] = useState('');

  // Individual approve/reject modal
  const [indivModal, setIndivModal] = useState<{ mode: 'approve' | 'reject'; req: IndividualPlanRequest } | null>(null);
  const [indivNote, setIndivNote] = useState('');
  const [indivAmount, setIndivAmount] = useState('');

  // Individual User Subscriptions tab state
  const [userSubPage, setUserSubPage] = useState(1);
  const [userSubPlan, setUserSubPlan] = useState('all');
  const [userSubStatus, setUserSubStatus] = useState('all');
  const [userSubType, setUserSubType] = useState<'all' | 'direct' | 'institutional'>('all');
  const [userSubSearchRaw, setUserSubSearchRaw] = useState('');
  const [userSubSearch, setUserSubSearch] = useState('');
  const [editingUserSub, setEditingUserSub] = useState<UserSubscriptionRow | null>(null);
  const [editSubForm, setEditSubForm] = useState({
    plan_key: 'basic',
    status: 'active',
    billing_cycle: 'monthly',
    expires_at: '',
    billing_notes: '',
  });

  // Banners
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => { setUserSubSearch(userSubSearchRaw.trim()); setUserSubPage(1); }, 300);
    return () => window.clearTimeout(t);
  }, [userSubSearchRaw]);

  useEffect(() => {
    const t = window.setTimeout(() => { setInvSearch(invSearchRaw.trim()); setInvPage(1); }, 300);
    return () => window.clearTimeout(t);
  }, [invSearchRaw]);

  // Queries
  const { data: summary, isLoading: summaryLoading, refetch: refetchSummary } = useQuery({
    queryKey: ['admin', 'billing', 'summary'],
    queryFn: () => adminBillingService.getSummary(),
  });

  const { data: plans = [], isLoading: plansLoading } = useQuery({
    queryKey: ['admin', 'billing', 'plans', planScope],
    queryFn: () => adminBillingService.listPlans(planScope),
    enabled: tab === 'catalog',
  });

  const { data: userSubsData, isLoading: userSubsLoading } = useQuery({
    queryKey: ['admin', 'billing', 'user-subscriptions', { userSubPage, userSubPlan, userSubStatus, userSubType, userSubSearch }],
    queryFn: () => adminOpsService.getUserSubscriptions({
      page: userSubPage,
      per_page: 20,
      plan: userSubPlan === 'all' ? undefined : userSubPlan,
      status: userSubStatus === 'all' ? undefined : userSubStatus,
      account_type: userSubType,
      search: userSubSearch || undefined,
    }),
    enabled: tab === 'users',
  });

  const saveUserSubMut = useMutation({
    mutationFn: async () => {
      if (!editingUserSub) return;
      return adminOpsService.overrideUserSubscription(editingUserSub.user_id, {
        plan_key: editSubForm.plan_key,
        plan: editSubForm.plan_key,
        status: editSubForm.status,
        billing_cycle: editSubForm.billing_cycle,
        expires_at: editSubForm.expires_at ? new Date(editSubForm.expires_at).toISOString() : null,
        billing_notes: editSubForm.billing_notes.trim() || null,
      });
    },
    onSuccess: () => {
      setBanner({ type: 'success', text: `Updated subscription for ${editingUserSub?.full_name || 'user'}.` });
      setEditingUserSub(null);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing'] });
    },
    onError: (e) => setBanner({ type: 'error', text: getApiErrorMessage(e, 'Could not update user subscription.') }),
  });

  const { data: instReqData, isLoading: instReqLoading } = useQuery({
    queryKey: ['admin', 'billing', 'requests', reqStatus],
    queryFn: () => adminBillingService.listPlanRequests({ status: reqStatus }),
  });

  const { data: indivReqData, isLoading: indivReqLoading } = useQuery({
    queryKey: ['admin', 'billing', 'individual-requests', reqStatus],
    queryFn: () => adminBillingService.listIndividualRequests({ status: reqStatus === 'all' ? undefined : reqStatus, page: 1, per_page: 50 }),
  });

  const { data: indivPendingCountData } = useQuery({
    queryKey: ['admin', 'billing', 'individual-requests-pending-count'],
    queryFn: () => adminBillingService.listIndividualRequests({ status: 'pending', page: 1, per_page: 1 }),
  });

  const { data: invoicesData, isLoading: invoicesLoading } = useQuery({
    queryKey: ['admin', 'billing', 'invoices', invPage, invScope, invStatus, invOverdueOnly, invSearch],
    queryFn: () => adminBillingService.listGlobalInvoices({
      page: invPage,
      per_page: 20,
      status: invStatus === 'all' ? undefined : invStatus,
      overdue_only: invOverdueOnly,
      search: invSearch || undefined,
      ...(invScope !== 'all' ? { scope: invScope } : {}),
    } as Parameters<typeof adminBillingService.listGlobalInvoices>[0] & { scope?: string }),
    enabled: tab === 'invoices',
  });

  const { data: gateways = [], isLoading: gatewaysLoading } = useQuery({
    queryKey: ['admin', 'billing', 'gateways'],
    queryFn: () => adminBillingService.listGateways(),
    enabled: tab === 'gateways',
  });

  const { data: institutions = [] } = useQuery({
    queryKey: ['admin', 'institutions-trial-picker'],
    queryFn: () => adminBillingService.listInstitutions(),
    enabled: showTrialModal,
    staleTime: 60_000,
  });

  // Mutations
  const deletePlanMut = useMutation({
    mutationFn: (id: string) => adminBillingService.deletePlan(id),
    onSuccess: (res) => {
      setBanner({ type: 'success', text: res.message || 'Plan deleted.' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'plans'] });
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Could not delete plan.') }),
  });

  const rejectInstReqMut = useMutation({
    mutationFn: ({ id, note }: { id: string; note: string }) => adminBillingService.rejectPlanRequest(id, note),
    onSuccess: () => {
      setBanner({ type: 'success', text: 'Plan upgrade request rejected.' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'requests'] });
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Could not reject request.') }),
  });

  const indivDecisionMut = useMutation({
    mutationFn: () => {
      if (!indivModal) throw new Error('No request selected');
      if (indivModal.mode === 'approve') {
        const amt = indivAmount.trim() === '' ? undefined : Number(indivAmount);
        return adminBillingService.approveIndividualRequest(indivModal.req.id, {
          admin_note: indivNote.trim() || undefined,
          amount_inr: amt,
        });
      }
      return adminBillingService.rejectIndividualRequest(indivModal.req.id, indivNote.trim());
    },
    onSuccess: () => {
      setBanner({ type: 'success', text: `Individual request ${indivModal?.mode}d.` });
      setIndivModal(null);
      setIndivNote('');
      setIndivAmount('');
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'individual-requests'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'individual-requests-pending-count'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'summary'] });
      void refetchSummary();
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Action failed.') }),
  });

  const invStatusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: InvoiceStatus }) => adminBillingService.updateInvoiceStatus(id, status),
    onSuccess: (_d, vars) => {
      setBanner({ type: 'success', text: `Invoice marked ${vars.status}.` });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'invoices'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'summary'] });
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Could not update invoice.') }),
  });

  const extendTrialMut = useMutation({
    mutationFn: () => adminBillingService.extendTrial(trialInstId, Math.max(1, Number(trialDays) || 14), trialReason.trim() || undefined),
    onSuccess: (res) => {
      setShowTrialModal(false);
      setTrialReason('');
      setBanner({ type: 'success', text: `${res.message} Ends ${fmtDate(res.trial_ends_at)}.` });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'summary'] });
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Could not extend trial.') }),
  });

  const gatewayMut = useMutation({
    mutationFn: adminBillingService.updateGateway,
    onSuccess: (res) => {
      setBanner({ type: 'success', text: res.message || 'Gateway configuration saved.' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'gateways'] });
    },
    onError: (err) => setBanner({ type: 'error', text: getApiErrorMessage(err, 'Could not update gateway.') }),
  });

  const pendingInstCount = instReqData?.counts?.pending ?? 0;
  const pendingIndivCount = indivPendingCountData?.total ?? 0;
  const totalPendingReqs = pendingInstCount + pendingIndivCount;

  const refreshAll = () => {
    void refetchSummary();
    void queryClient.invalidateQueries({ queryKey: ['admin', 'billing'] });
  };

  return (
    <AdminShell activePage="Billing & Plans">
      <div className={styles.pageWrap}>
        {/* Single H1 */}
        <div className={styles.header}>
          <div>
            <h1 className={styles.title}>Billing &amp; Plans</h1>
            <p className={styles.subtitle}>Manage plan catalog, revenue metrics, upgrade requests, invoices, trials, and payment gateways</p>
          </div>
          <div className={styles.headerActions}>
            <button type="button" className={styles.btnSecondary} onClick={refreshAll}>
              <RefreshCw size={14} /> Refresh
            </button>
            <button type="button" className={styles.btnPrimary} onClick={() => setPlanModal({ open: true, editing: null })}>
              <Plus size={15} /> Create Plan
            </button>
          </div>
        </div>

        {banner && (
          <div className={banner.type === 'error' ? styles.bannerError : styles.bannerSuccess} role={banner.type === 'error' ? 'alert' : 'status'}>
            <span>{banner.text}</span>
            <button type="button" onClick={() => setBanner(null)} style={{ border: 0, background: 'transparent', color: 'inherit', cursor: 'pointer' }}><X size={15} /></button>
          </div>
        )}

        {/* 6 Revenue & Billing KPI Cards */}
        <div className={styles.kpiGrid}>
          {[
            { label: 'MRR', value: summaryLoading ? '…' : fmtINR((summary?.mrr ?? 0) + Number((summary as any)?.individual_mrr ?? 0), summary?.currency), sub: `${(summary as any)?.billed_institutions ?? (summary as any)?.active_institutions ?? summary?.total_institutions ?? 0}/${summary?.total_institutions ?? 0} paid inst · ${fmtINR(Number((summary as any)?.individual_mrr ?? 0), summary?.currency)} indiv`, icon: IndianRupee, color: '#7c3aed', bg: '#f5f3ff' },
            { label: 'ARR', value: summaryLoading ? '…' : fmtINR(Math.round((summary?.mrr ?? 0) + Number((summary as any)?.individual_mrr ?? 0)) * 12, summary?.currency), sub: 'Annualized run rate', icon: TrendingUp, color: '#059669', bg: '#ecfdf5' },
            { label: 'Collected', value: summaryLoading ? '…' : fmtINR(summary?.collected_total ?? 0, summary?.currency), sub: 'Paid invoices', icon: CheckCircle2, color: '#059669', bg: '#ecfdf5' },
            { label: 'Pending', value: summaryLoading ? '…' : fmtINR(summary?.pending_total ?? 0, summary?.currency), sub: 'Awaiting settlement', icon: Clock, color: '#d97706', bg: '#fffbeb' },
            { label: 'Overdue', value: summaryLoading ? '…' : fmtINR(summary?.overdue_total ?? 0, summary?.currency), sub: `${summary?.overdue_count ?? 0} overdue invoices`, icon: AlertTriangle, color: '#dc2626', bg: '#fef2f2' },
            { label: 'Expiring Trials', value: summaryLoading ? '…' : String(summary?.expiring_trials_count ?? 0), sub: 'Ending within 14 days', icon: CalendarClock, color: '#b45309', bg: '#fffbeb' },
          ].map(k => {
            const Icon = k.icon;
            return (
              <div key={k.label} className={styles.kpiCard}>
                <div className={styles.kpiTop}>
                  <span className={styles.kpiLabel}>{k.label}</span>
                  <span className={styles.kpiIcon} style={{ background: k.bg, color: k.color }}><Icon size={16} /></span>
                </div>
                <div className={styles.kpiValue}>{k.value}</div>
                <div className={styles.kpiSub}>{k.sub}</div>
              </div>
            );
          })}
        </div>

        {/* Workspace Tabs */}
        <div ref={tabBarRef} className={styles.tabBar} role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'catalog'} className={`${styles.tabBtn} ${tab === 'catalog' ? styles.tabBtnActive : ''}`} onClick={() => setTab('catalog')}>
            <Layers size={15} /> Plan Catalog
          </button>
          <button type="button" role="tab" aria-selected={tab === 'users'} className={`${styles.tabBtn} ${tab === 'users' ? styles.tabBtnActive : ''}`} onClick={() => setTab('users')}>
            <Users size={15} /> User Subscriptions
          </button>
          <button type="button" role="tab" aria-selected={tab === 'requests'} className={`${styles.tabBtn} ${tab === 'requests' ? styles.tabBtnActive : ''}`} onClick={() => setTab('requests')}>
            <ShieldCheck size={15} /> Upgrade Requests
            {totalPendingReqs > 0 && <span className={styles.countBadge}>{totalPendingReqs}</span>}
          </button>
          <button type="button" role="tab" aria-selected={tab === 'invoices'} className={`${styles.tabBtn} ${tab === 'invoices' ? styles.tabBtnActive : ''}`} onClick={() => setTab('invoices')}>
            <FileText size={15} /> Global Invoices &amp; Trials
          </button>
          <button type="button" role="tab" aria-selected={tab === 'gateways'} className={`${styles.tabBtn} ${tab === 'gateways' ? styles.tabBtnActive : ''}`} onClick={() => setTab('gateways')}>
            <CreditCard size={15} /> Payment Gateways
          </button>
        </div>

        {/* ── Tab 1: Plan Catalog ── */}
        {tab === 'catalog' && (
          <section>
            <div className={styles.toolbar}>
              <div className={styles.segmented}>
                <button type="button" className={`${styles.segBtn} ${planScope === 'institution' ? styles.segBtnActive : ''}`} onClick={() => setPlanScope('institution')}>
                  Institution Plans
                </button>
                <button type="button" className={`${styles.segBtn} ${planScope === 'individual' ? styles.segBtnActive : ''}`} onClick={() => setPlanScope('individual')}>
                  Direct Individual Plans
                </button>
              </div>
            </div>

            {plansLoading ? (
              <RouteSkeleton label="Loading plans…" variant="dashboard" />
            ) : plans.length === 0 ? (
              <div className={styles.empty}>No {planScope} plans found. Create the first plan tier above.</div>
            ) : (
              <div className={styles.planGrid}>
                {plans.map(plan => (
                  <div key={plan.id} className={styles.planCard}>
                    <div className={styles.planHeader}>
                      <div>
                        <h3 className={styles.planName}>{plan.name}</h3>
                        <span className={styles.planKey}>{plan.key}</span>
                      </div>
                      <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                        <span className={`${styles.pill} ${plan.is_active ? styles.pillEmerald : styles.pillRose}`}>
                          {plan.is_active ? 'Active' : 'Inactive'}
                        </span>
                        {!plan.is_public && <span className={`${styles.pill} ${styles.pillSlate}`}>Hidden</span>}
                      </div>
                    </div>

                    {plan.description && <p style={{ margin: 0, fontSize: 12.5, color: '#475569' }}>{plan.description}</p>}

                    <div>
                      <div className={styles.planPrice}>
                        {plan.price_label || fmtINR(plan.price_monthly, plan.currency)}
                        {!plan.price_label && plan.price_monthly != null && <span className={styles.planPriceSub}>/mo</span>}
                      </div>
                      {plan.price_yearly != null && plan.price_yearly > 0 && (
                        <div className={styles.planPriceSub}>
                          {plan.price_monthly != null && plan.price_monthly > 0 && plan.price_yearly <= plan.price_monthly
                            ? `Yearly: ${fmtINR(plan.price_yearly, plan.currency)}/mo (billed annually)`
                            : `Yearly: ${fmtINR(plan.price_yearly, plan.currency)}/yr`}
                        </div>
                      )}
                    </div>

                    <div className={styles.specList}>
                      {plan.scope !== 'individual' && (
                        <>
                          <span>Students: <strong>{plan.students_limit ?? '∞'}</strong></span>
                          <span>Instructors: <strong>{plan.instructors_limit ?? '∞'}</strong></span>
                          <span>Subjects: <strong>{plan.subjects_limit ?? '∞'}</strong></span>
                        </>
                      )}
                      <span>AI/day: <strong>{plan.ai_daily_calls}</strong></span>
                      <span style={{ gridColumn: '1 / -1' }}>AI tokens/mo: <strong>{Number(plan.ai_tokens_monthly || 0).toLocaleString()}</strong></span>
                      <span>CPU: <strong>{plan.cpu_limit_per_run != null ? `${plan.cpu_limit_per_run}c` : 'Default'}</strong></span>
                      <span>RAM: <strong>{plan.memory_mb_per_run != null ? `${plan.memory_mb_per_run} MB` : 'Default'}</strong></span>
                      <span>Storage: <strong>{plan.storage_gb_limit != null ? `${plan.storage_gb_limit} GB` : 'Default'}</strong></span>
                      <span>Timeout: <strong>{plan.run_timeout_sec != null ? `${plan.run_timeout_sec}s` : 'Default'}</strong></span>
                      <span>Concurrent: <strong>{plan.max_concurrent_runs ?? 'Default'}</strong></span>
                      <span>Runs/day: <strong>{plan.daily_exec_runs_limit ?? 'Default'}</strong></span>
                    </div>

                    {plan.features?.length > 0 && (
                      <ul className={styles.featureList}>
                        {plan.features.slice(0, 6).map((f, i) => (
                          <li key={i} className={styles.featureItem}><Check size={13} color="#059669" /> {f}</li>
                        ))}
                      </ul>
                    )}

                    <div className={styles.planFooter}>
                      <button type="button" className={styles.btnSecondary} onClick={() => setPlanModal({ open: true, editing: plan })}>
                        <Pencil size={13} /> Edit
                      </button>
                      <button
                        type="button"
                        className={styles.btnDanger}
                        disabled={deletePlanMut.isPending}
                        onClick={async () => {
                          const ok = await confirmDialog({
                            title: `Delete plan "${plan.name}"?`,
                            message: `Delete plan "${plan.name}" (${plan.key})? This fails if institutions are currently assigned.`,
                            confirmLabel: 'Delete Plan',
                            danger: true,
                          });
                          if (ok) deletePlanMut.mutate(plan.id);
                        }}
                      >
                        <Trash2 size={13} /> Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* ── Tab 1B: Individual User Subscriptions ── */}
        {tab === 'users' && (
          <section>
            <div className={styles.toolbar} style={{ flexWrap: 'wrap', gap: 10 }}>
              <div style={{ position: 'relative', flex: '1 1 240px', maxWidth: 320 }}>
                <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8' }} />
                <input
                  type="text"
                  className={styles.input}
                  style={{ paddingLeft: 32, width: '100%' }}
                  placeholder="Search user name or email…"
                  value={userSubSearchRaw}
                  onChange={(e) => setUserSubSearchRaw(e.target.value)}
                />
              </div>
              <div className={styles.segmented}>
                {([
                  { id: 'all', label: 'All Learners' },
                  { id: 'direct', label: 'Direct Users' },
                  { id: 'institutional', label: 'Inst. Students' },
                ] as const).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    className={`${styles.segBtn} ${userSubType === opt.id ? styles.segBtnActive : ''}`}
                    onClick={() => { setUserSubType(opt.id); setUserSubPage(1); }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              <select className={styles.select} style={{ width: 140 }} value={userSubPlan} onChange={(e) => { setUserSubPlan(e.target.value); setUserSubPage(1); }}>
                <option value="all">All Plans</option>
                <option value="basic">Basic (Free)</option>
                <option value="pro">Pro</option>
                <option value="ultimate">Ultimate</option>
              </select>
              <select className={styles.select} style={{ width: 140 }} value={userSubStatus} onChange={(e) => { setUserSubStatus(e.target.value); setUserSubPage(1); }}>
                <option value="all">All Statuses</option>
                <option value="active">Active</option>
                <option value="trialing">Trialing</option>
                <option value="cancelled">Cancelled</option>
                <option value="expired">Expired</option>
              </select>
            </div>

            {userSubsLoading ? (
              <RouteSkeleton label="Loading user subscriptions…" variant="table" />
            ) : (userSubsData?.subscriptions || []).length === 0 ? (
              <div className={styles.empty}>No user subscriptions match these filters.</div>
            ) : (
              <div className={styles.card}>
                <div className={styles.desktopTable}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Learner</th>
                      <th>Account</th>
                      <th>Plan</th>
                      <th>Cycle</th>
                      <th>Status</th>
                      <th>Expires</th>
                      <th style={{ textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(userSubsData?.subscriptions || []).map((row) => (
                      <tr key={row.user_id}>
                        <td>
                          <div style={{ fontWeight: 700, color: '#0f172a' }}>{row.full_name}</div>
                          <div style={{ fontSize: 12, color: '#64748b' }}>{row.email}</div>
                        </td>
                        <td>
                          <span className={`${styles.pill} ${row.account_type === 'direct' ? styles.pillIndigo : styles.pillSlate}`}>
                            {row.account_type === 'direct' ? 'Direct User' : (row.institution_name || 'Institutional')}
                          </span>
                        </td>
                        <td>
                          <span className={`${styles.pill} ${row.plan_key === 'ultimate' ? styles.pillAmber : row.plan_key === 'pro' ? styles.pillIndigo : styles.pillSlate}`} style={{ textTransform: 'capitalize' }}>
                            {row.plan_key}
                          </span>
                        </td>
                        <td style={{ textTransform: 'capitalize', fontSize: 13 }}>
                          {row.plan_key === 'basic' || row.plan_key === 'free' ? 'Free' : (row.billing_cycle || 'monthly')}
                        </td>
                        <td>
                          <span className={`${styles.pill} ${row.status === 'active' || row.status === 'trialing' ? styles.pillEmerald : styles.pillRose}`} style={{ textTransform: 'capitalize' }}>
                            {row.status}
                          </span>
                        </td>
                        <td style={{ fontSize: 12.5, color: '#475569' }}>{fmtDate(row.expires_at)}</td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            className={styles.btnSecondary}
                            onClick={() => {
                              setEditingUserSub(row);
                              setEditSubForm({
                                plan_key: row.plan_key || 'basic',
                                status: row.status || 'active',
                                billing_cycle: row.billing_cycle || 'monthly',
                                expires_at: row.expires_at ? row.expires_at.slice(0, 10) : '',
                                billing_notes: row.billing_notes || '',
                              });
                            }}
                          >
                            <Pencil size={13} /> Manage
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                </div>

                <div className={styles.mobileCardList}>
                  {(userSubsData?.subscriptions || []).map((row) => (
                    <div key={row.user_id} className={styles.mobileSubCard}>
                      <div className={styles.mobileCardTop}>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 700, fontSize: 13.5, color: '#0f172a', wordBreak: 'break-word' }}>{row.full_name}</div>
                          <div style={{ fontSize: 12, color: '#64748b', wordBreak: 'break-all' }}>{row.email}</div>
                        </div>
                        <span className={`${styles.pill} ${row.status === 'active' || row.status === 'trialing' ? styles.pillEmerald : styles.pillRose}`} style={{ textTransform: 'capitalize', flexShrink: 0 }}>
                          {row.status}
                        </span>
                      </div>
                      <div className={styles.mobileCardMeta}>
                        <span className={`${styles.pill} ${row.account_type === 'direct' ? styles.pillIndigo : styles.pillSlate}`}>
                          {row.account_type === 'direct' ? 'Direct User' : (row.institution_name || 'Institutional')}
                        </span>
                        <span className={`${styles.pill} ${row.plan_key === 'ultimate' ? styles.pillAmber : row.plan_key === 'pro' ? styles.pillIndigo : styles.pillSlate}`} style={{ textTransform: 'capitalize' }}>
                          {row.plan_key}
                        </span>
                        <span style={{ textTransform: 'capitalize' }}>
                          {row.plan_key === 'basic' || row.plan_key === 'free' ? 'Free' : (row.billing_cycle || 'monthly')}
                        </span>
                      </div>
                      <div className={styles.mobileCardFooter}>
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>
                          Expires: <strong style={{ color: '#334155' }}>{fmtDate(row.expires_at)}</strong>
                        </span>
                        <button
                          type="button"
                          className={styles.btnSecondary}
                          onClick={() => {
                            setEditingUserSub(row);
                            setEditSubForm({
                              plan_key: row.plan_key || 'basic',
                              status: row.status || 'active',
                              billing_cycle: row.billing_cycle || 'monthly',
                              expires_at: row.expires_at ? row.expires_at.slice(0, 10) : '',
                              billing_notes: row.billing_notes || '',
                            });
                          }}
                        >
                          <Pencil size={13} /> Manage
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
                <TablePagination
                  page={userSubPage}
                  pageSize={20}
                  totalItems={userSubsData?.total ?? 0}
                  onPageChange={setUserSubPage}
                  onPageSizeChange={() => {}}
                  pageSizeOptions={[20]}
                  itemLabel="subscriptions"
                />
              </div>
            )}
          </section>
        )}

        {/* Edit User Subscription Modal */}
        {editingUserSub && (
          <div className={styles.overlay} onClick={() => !saveUserSubMut.isPending && setEditingUserSub(null)}>
            <div className={styles.modal} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 460 }}>
              <div className={styles.modalHeader}>
                <div>
                  <h2 className={styles.modalTitle}>Manage User Subscription</h2>
                  <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#64748b' }}>
                    {editingUserSub.full_name} ({editingUserSub.email})
                  </p>
                </div>
                <button type="button" className={styles.btnSecondary} onClick={() => setEditingUserSub(null)}><X size={14} /></button>
              </div>
              <form onSubmit={(e) => { e.preventDefault(); saveUserSubMut.mutate(); }} style={{ display: 'grid', gap: 12, padding: '0 20px 20px' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                  <div>
                    <label className={styles.label}>Plan Tier</label>
                    <select className={styles.select} value={editSubForm.plan_key} onChange={(e) => setEditSubForm((f) => ({ ...f, plan_key: e.target.value }))}>
                      <option value="basic">Basic (Free)</option>
                      <option value="pro">Pro</option>
                      <option value="ultimate">Ultimate</option>
                    </select>
                  </div>
                  <div>
                    <label className={styles.label}>Status</label>
                    <select className={styles.select} value={editSubForm.status} onChange={(e) => setEditSubForm((f) => ({ ...f, status: e.target.value }))}>
                      <option value="active">Active</option>
                      <option value="trialing">Trialing</option>
                      <option value="cancelled">Cancelled</option>
                      <option value="expired">Expired</option>
                    </select>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                  <div>
                    <label className={styles.label}>Billing Cycle</label>
                    <select className={styles.select} value={editSubForm.billing_cycle} onChange={(e) => setEditSubForm((f) => ({ ...f, billing_cycle: e.target.value }))}>
                      <option value="monthly">Monthly</option>
                      <option value="yearly">Yearly</option>
                    </select>
                  </div>
                  <div>
                    <label className={styles.label}>Expires On (optional)</label>
                    <input type="date" className={styles.input} value={editSubForm.expires_at} onChange={(e) => setEditSubForm((f) => ({ ...f, expires_at: e.target.value }))} />
                  </div>
                </div>
                <div>
                  <label className={styles.label}>Admin Billing Notes</label>
                  <textarea className={styles.input} rows={2} value={editSubForm.billing_notes} onChange={(e) => setEditSubForm((f) => ({ ...f, billing_notes: e.target.value }))} placeholder="e.g. Scholarship grant, promotional comp, or payment reference" />
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                  <button type="button" className={styles.btnSecondary} onClick={() => setEditingUserSub(null)}>Cancel</button>
                  <button type="submit" className={styles.btnPrimary} disabled={saveUserSubMut.isPending}>
                    <Check size={14} /> {saveUserSubMut.isPending ? 'Saving…' : 'Save Subscription'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* ── Tab 2: Upgrade Requests ── */}
        {tab === 'requests' && (
          <section>
            <div className={styles.toolbar}>
              <div className={styles.segmented}>
                <button type="button" className={`${styles.segBtn} ${reqSubTab === 'institution' ? styles.segBtnActive : ''}`} onClick={() => setReqSubTab('institution')}>
                  Institution Plan Requests
                  {pendingInstCount > 0 && <span className={styles.countBadge}>{pendingInstCount}</span>}
                </button>
                <button type="button" className={`${styles.segBtn} ${reqSubTab === 'individual' ? styles.segBtnActive : ''}`} onClick={() => setReqSubTab('individual')}>
                  Direct Individual Pro Requests
                  {pendingIndivCount > 0 && <span className={styles.countBadge}>{pendingIndivCount}</span>}
                </button>
              </div>
              <select className={styles.select} style={{ width: 160 }} value={reqStatus} onChange={e => setReqStatus(e.target.value)}>
                <option value="pending">Pending Requests</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="all">All</option>
              </select>
            </div>

            {reqSubTab === 'institution' ? (
              instReqLoading ? (
                <RouteSkeleton label="Loading institution upgrade requests…" variant="table" />
              ) : (instReqData?.requests || []).length === 0 ? (
                <div className={styles.empty}>No institution plan requests in this status.</div>
              ) : (
                <div className={styles.requestList}>
                  {(instReqData?.requests || []).map(item => (
                    <div key={item.id} className={styles.requestCard}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
                        <div>
                          <div style={{ fontWeight: 800, fontSize: 15, color: '#0f172a' }}>{item.institution_name}</div>
                          <div style={{ fontSize: 12.5, color: '#64748b', marginTop: 2 }}>Requested by {item.requester_name} · Cycle: {item.billing_cycle}</div>
                        </div>
                        <span className={`${styles.pill} ${item.status === 'pending' ? styles.pillAmber : item.status === 'approved' ? styles.pillEmerald : styles.pillRose}`}>{item.status}</span>
                      </div>
                      <p style={{ margin: '10px 0 4px', fontSize: 13.5, color: '#334155' }}>
                        <strong>{item.current_plan.toUpperCase()}</strong> → <strong>{item.requested_plan.toUpperCase()}</strong> ({item.billing_cycle})
                      </p>
                      {item.notes && <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#475569' }}>{item.notes}</p>}
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12, gap: 10, flexWrap: 'wrap' }}>
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>Submitted {fmtDate(item.created_at)}{item.review_note ? ` · Note: ${item.review_note}` : ''}</span>
                        {item.status === 'pending' && (
                          <div style={{ display: 'flex', gap: 8 }}>
                            <button
                              type="button"
                              className={styles.btnDanger}
                              disabled={rejectInstReqMut.isPending}
                              onClick={async () => {
                                const note = await promptDialog({
                                  title: `Reject ${item.institution_name}`,
                                  message: 'Optional rejection note:',
                                  confirmLabel: 'Reject',
                                  danger: true,
                                });
                                if (note !== null) rejectInstReqMut.mutate({ id: item.id, note });
                              }}
                            >
                              <X size={13} /> Reject
                            </button>
                            <button type="button" className={styles.btnPrimary} onClick={() => setApprovingReq(item)}>
                              <Check size={13} /> Review &amp; Approve
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )
            ) : indivReqLoading ? (
              <RouteSkeleton label="Loading individual requests…" variant="table" />
            ) : (indivReqData?.requests || []).length === 0 ? (
              <div className={styles.empty}>No direct individual Pro requests in this status.</div>
            ) : (
              <div className={styles.requestList}>
                {(indivReqData?.requests || []).map(item => (
                  <div key={item.id} className={styles.requestCard}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
                      <div>
                        <div style={{ fontWeight: 800, fontSize: 15, color: '#0f172a' }}>{item.user_name || item.user_email || item.user_id}</div>
                        <div style={{ fontSize: 12.5, color: '#64748b', marginTop: 2 }}>{item.user_email || '—'} · Cycle: {item.billing_cycle}</div>
                      </div>
                      <span className={`${styles.pill} ${item.status === 'pending' ? styles.pillAmber : item.status === 'approved' ? styles.pillEmerald : styles.pillRose}`}>{item.status}</span>
                    </div>
                    <p style={{ margin: '10px 0 4px', fontSize: 13.5, color: '#334155' }}>
                      <strong>{item.current_plan.toUpperCase()}</strong> → <strong>{item.requested_plan.toUpperCase()}</strong>
                      {item.amount_inr != null ? ` · ₹${Number(item.amount_inr).toLocaleString('en-IN')}` : ''}
                    </p>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12, gap: 10, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 11.5, color: '#64748b' }}>Submitted {fmtDate(item.created_at)}{item.admin_note ? ` · Note: ${item.admin_note}` : ''}</span>
                      {item.status === 'pending' && (
                        <div style={{ display: 'flex', gap: 8 }}>
                          <button type="button" className={styles.btnDanger} onClick={() => { setIndivModal({ mode: 'reject', req: item }); setIndivNote(''); setIndivAmount(''); }}>
                            <X size={13} /> Reject
                          </button>
                          <button type="button" className={styles.btnPrimary} onClick={() => { setIndivModal({ mode: 'approve', req: item }); setIndivNote(''); setIndivAmount(item.amount_inr != null ? String(item.amount_inr) : ''); }}>
                            <Check size={13} /> Approve
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* ── Tab 3: Global Invoices & Trials ── */}
        {tab === 'invoices' && (
          <section>
            <div className={styles.toolbar}>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', flex: 1 }}>
                <div style={{ position: 'relative', flex: '1 1 240px', maxWidth: 360 }}>
                  <Search size={14} color="#94a3b8" style={{ position: 'absolute', left: 11, top: '50%', transform: 'translateY(-50%)' }} />
                  <input className={styles.input} style={{ paddingLeft: 34 }} placeholder="Search invoice #, institution, or plan…" value={invSearchRaw} onChange={e => setInvSearchRaw(e.target.value)} />
                </div>
                <select className={styles.select} style={{ width: 145 }} value={invScope} onChange={e => { setInvScope(e.target.value as 'all' | 'institution' | 'individual'); setInvPage(1); }}>
                  <option value="all">All Scopes</option>
                  <option value="institution">Institutional</option>
                  <option value="individual">Individual</option>
                </select>
                <select className={styles.select} style={{ width: 140 }} value={invStatus} onChange={e => { setInvStatus(e.target.value); setInvPage(1); }}>
                  <option value="all">All Statuses</option>
                  <option value="pending">Pending Invoices</option>
                  <option value="paid">Paid</option>
                  <option value="void">Void</option>
                  <option value="failed">Failed</option>
                </select>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 600, color: '#334155', cursor: 'pointer' }}>
                  <input type="checkbox" checked={invOverdueOnly} onChange={e => { setInvOverdueOnly(e.target.checked); setInvPage(1); }} />
                  Overdue only
                </label>
              </div>
              <button type="button" className={styles.btnSecondary} onClick={() => setShowTrialModal(true)}>
                <CalendarPlus size={14} /> Extend Trial
              </button>
            </div>

            {invoicesLoading ? (
              <RouteSkeleton label="Loading invoices…" variant="table" />
            ) : (invoicesData?.invoices || []).length === 0 ? (
              <div className={styles.empty}>
                {invSearchRaw.trim() || invScope !== 'all' || invStatus !== 'all' || invOverdueOnly
                  ? 'No invoices match your filters.'
                  : 'No invoices generated yet.'}
              </div>
            ) : (
              <div className={styles.card}>
                <div className={`${styles.tableScroll} ${styles.desktopTable}`}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Invoice #</th>
                        <th>Customer / Institution</th>
                        <th>Plan / Cycle</th>
                        <th>Amount</th>
                        <th>Due Date</th>
                        <th>Status</th>
                        <th style={{ textAlign: 'right' }}>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(invoicesData?.invoices || []).map(rawInv => {
                        const inv = rawInv as typeof rawInv & { user_name?: string | null; user_email?: string | null; billing_scope?: string | null; user_id?: string | null };
                        const isIndividual = inv.billing_scope === 'individual' || (!inv.institution_id && Boolean(inv.user_id || inv.user_email || inv.user_name));
                        const customerLabel = isIndividual
                          ? (inv.user_name || inv.user_email || 'Individual User')
                          : (inv.institution_name || '—');
                        const cls = inv.status === 'paid' ? styles.pillEmerald : inv.is_overdue ? styles.pillRose : inv.status === 'pending' ? styles.pillAmber : styles.pillSlate;
                        return (
                          <tr key={inv.id}>
                            <td style={{ fontFamily: 'ui-monospace, monospace', fontWeight: 700, color: '#0f172a' }}>{inv.invoice_number}</td>
                            <td>
                              <div style={{ fontWeight: 600, color: '#0f172a' }}>{customerLabel}</div>
                              {isIndividual && (
                                <div style={{ fontSize: 11.5, color: '#64748b' }}>
                                  Individual{inv.user_email && inv.user_name ? ` · ${inv.user_email}` : ''}
                                </div>
                              )}
                            </td>
                            <td>{inv.plan || '—'} · <span style={{ color: '#64748b' }}>{inv.billing_cycle || 'monthly'}</span></td>
                            <td style={{ fontWeight: 700, color: '#0f172a' }}>{fmtINR(inv.amount, inv.currency)}</td>
                            <td>{fmtDate(inv.due_date)}</td>
                            <td>
                              <span className={`${styles.pill} ${cls}`}>
                                {inv.is_overdue ? 'Overdue' : inv.status}
                              </span>
                            </td>
                            <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                              <div style={{ display: 'inline-flex', gap: 6 }}>
                                {inv.status === 'pending' && (
                                  <button type="button" className={styles.btnSecondary} disabled={invStatusMut.isPending} onClick={() => invStatusMut.mutate({ id: inv.id, status: 'paid' })}>
                                    Mark Paid
                                  </button>
                                )}
                                {inv.status !== 'void' && (
                                  <button
                                    type="button"
                                    className={styles.btnDanger}
                                    disabled={invStatusMut.isPending}
                                    onClick={async () => {
                                      const ok = await confirmDialog({
                                        title: `Void invoice ${inv.invoice_number}?`,
                                        message: `This will mark the invoice for ${customerLabel} (${fmtINR(inv.amount, inv.currency)}) as void. This cannot be easily undone.`,
                                        confirmLabel: 'Void Invoice',
                                        danger: true,
                                      });
                                      if (ok) invStatusMut.mutate({ id: inv.id, status: 'void' });
                                    }}
                                  >
                                    Void
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className={styles.mobileCardList}>
                  {(invoicesData?.invoices || []).map(rawInv => {
                    const inv = rawInv as typeof rawInv & { user_name?: string | null; user_email?: string | null; billing_scope?: string | null; user_id?: string | null };
                    const isIndividual = inv.billing_scope === 'individual' || (!inv.institution_id && Boolean(inv.user_id || inv.user_email || inv.user_name));
                    const customerLabel = isIndividual
                      ? (inv.user_name || inv.user_email || 'Individual User')
                      : (inv.institution_name || '—');
                    const cls = inv.status === 'paid' ? styles.pillEmerald : inv.is_overdue ? styles.pillRose : inv.status === 'pending' ? styles.pillAmber : styles.pillSlate;
                    return (
                      <div key={inv.id} className={styles.mobileSubCard}>
                        <div className={styles.mobileCardTop}>
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12, fontWeight: 700, color: '#0f172a' }}>{inv.invoice_number}</div>
                            <div style={{ fontWeight: 600, fontSize: 13.5, color: '#0f172a', wordBreak: 'break-word' }}>{customerLabel}</div>
                            {isIndividual && (
                              <div style={{ fontSize: 11.5, color: '#64748b', wordBreak: 'break-all' }}>
                                Individual{inv.user_email && inv.user_name ? ` · ${inv.user_email}` : ''}
                              </div>
                            )}
                          </div>
                          <span className={`${styles.pill} ${cls}`} style={{ flexShrink: 0 }}>
                            {inv.is_overdue ? 'Overdue' : inv.status}
                          </span>
                        </div>
                        <div className={styles.mobileCardMeta}>
                          <strong style={{ color: '#0f172a', fontSize: 13 }}>{fmtINR(inv.amount, inv.currency)}</strong>
                          <span>·</span>
                          <span>{inv.plan || '—'} ({inv.billing_cycle || 'monthly'})</span>
                          <span>·</span>
                          <span>Due {fmtDate(inv.due_date)}</span>
                        </div>
                        {(inv.status === 'pending' || inv.status !== 'void') && (
                          <div className={styles.mobileCardFooter}>
                            <div className={styles.mobileCardActions}>
                              {inv.status === 'pending' && (
                                <button type="button" className={styles.btnSecondary} disabled={invStatusMut.isPending} onClick={() => invStatusMut.mutate({ id: inv.id, status: 'paid' })}>
                                  Mark Paid
                                </button>
                              )}
                              {inv.status !== 'void' && (
                                <button
                                  type="button"
                                  className={styles.btnDanger}
                                  disabled={invStatusMut.isPending}
                                  onClick={async () => {
                                    const ok = await confirmDialog({
                                      title: `Void invoice ${inv.invoice_number}?`,
                                      message: `This will mark the invoice for ${customerLabel} (${fmtINR(inv.amount, inv.currency)}) as void. This cannot be easily undone.`,
                                      confirmLabel: 'Void Invoice',
                                      danger: true,
                                    });
                                    if (ok) invStatusMut.mutate({ id: inv.id, status: 'void' });
                                  }}
                                >
                                  Void
                                </button>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <TablePagination
                  page={invoicesData?.page || invPage}
                  totalItems={invoicesData?.total || 0}
                  pageSize={invoicesData?.per_page || 20}
                  onPageChange={setInvPage}
                  itemLabel="invoices"
                />
              </div>
            )}
          </section>
        )}

        {/* ── Tab 4: Payment Gateways ── */}
        {tab === 'gateways' && (
          <section>
            <div className={styles.infoNote}>
              <Info size={16} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                Gateway settings store masked key hints and webhook metadata ready for API key integration. Live payment SDK calls are not executed from this admin console.
              </span>
            </div>
            {gatewaysLoading ? (
              <RouteSkeleton label="Loading gateways…" variant="dashboard" />
            ) : (
              <div className={styles.gatewayGrid}>
                {gateways.map(gw => (
                  <GatewayCard
                    key={gw.id}
                    gw={gw}
                    saving={gatewayMut.isPending}
                    onSave={(payload) => gatewayMut.mutate(payload)}
                  />
                ))}
              </div>
            )}
          </section>
        )}

        {/* ── Modals ── */}
        {planModal.open && (
          <PlanModal
            scope={planScope}
            initial={planModal.editing}
            onClose={() => setPlanModal({ open: false, editing: null })}
            onSaved={(msg) => {
              setBanner({ type: 'success', text: msg });
              void queryClient.invalidateQueries({ queryKey: ['admin', 'billing', 'plans'] });
            }}
          />
        )}

        {approvingReq && (
          <ApproveInstRequestModal
            req={approvingReq}
            onClose={() => setApprovingReq(null)}
            onApproved={(msg) => {
              setBanner({ type: 'success', text: msg });
              void queryClient.invalidateQueries({ queryKey: ['admin', 'billing'] });
            }}
          />
        )}

        {indivModal && (
          <div className={styles.overlay} onClick={e => e.target === e.currentTarget && setIndivModal(null)}>
            <div className={styles.modal} style={{ maxWidth: 460 }} role="dialog" aria-modal="true">
              <div className={styles.modalHeader}>
                <div>
                  <h2 className={styles.modalTitle}>{indivModal.mode === 'approve' ? 'Approve Individual Pro Request' : 'Reject Individual Request'}</h2>
                  <p className={styles.modalSub}>{indivModal.req.user_name || indivModal.req.user_email} → {indivModal.req.requested_plan.toUpperCase()}</p>
                </div>
                <button type="button" onClick={() => setIndivModal(null)} style={{ border: 0, background: 'transparent', cursor: 'pointer', color: '#64748b' }}><X size={18} /></button>
              </div>
              <div className={styles.modalBody}>
                {indivModal.mode === 'approve' && (
                  <label className={styles.label}>Amount INR (optional)
                    <input className={styles.input} type="number" min={0} placeholder="e.g. 499" value={indivAmount} onChange={e => setIndivAmount(e.target.value)} />
                  </label>
                )}
                <label className={styles.label}>Admin Note {indivModal.mode === 'reject' ? '(required) *' : '(optional)'}
                  <textarea className={styles.textarea} rows={3} value={indivNote} onChange={e => setIndivNote(e.target.value)} placeholder={indivModal.mode === 'reject' ? 'Reason for rejection…' : 'Optional confirmation note…'} required={indivModal.mode === 'reject'} />
                </label>
              </div>
              <div className={styles.modalFooter}>
                <button type="button" className={styles.btnSecondary} onClick={() => setIndivModal(null)}>Cancel</button>
                <button
                  type="button"
                  className={indivModal.mode === 'reject' ? styles.btnDanger : styles.btnPrimary}
                  disabled={indivDecisionMut.isPending || (indivModal.mode === 'reject' && !indivNote.trim())}
                  onClick={() => indivDecisionMut.mutate()}
                >
                  {indivDecisionMut.isPending ? 'Saving…' : indivModal.mode === 'approve' ? 'Approve' : 'Reject'}
                </button>
              </div>
            </div>
          </div>
        )}

        {showTrialModal && (
          <div className={styles.overlay} onClick={e => e.target === e.currentTarget && setShowTrialModal(false)}>
            <div className={styles.modal} style={{ maxWidth: 460 }} role="dialog" aria-modal="true">
              <div className={styles.modalHeader}>
                <div>
                  <h2 className={styles.modalTitle}>Extend Institution Trial</h2>
                  <p className={styles.modalSub}>Sets subscription status to trialing and extends end date</p>
                </div>
                <button type="button" onClick={() => setShowTrialModal(false)} style={{ border: 0, background: 'transparent', cursor: 'pointer', color: '#64748b' }}><X size={18} /></button>
              </div>
              <div className={styles.modalBody}>
                <label className={styles.label}>Institution *
                  <select className={styles.select} value={trialInstId} onChange={e => setTrialInstId(e.target.value)}>
                    <option value="">Select an institution…</option>
                    {institutions.map(i => (
                      <option key={i.id} value={i.id}>{i.name} ({i.code})</option>
                    ))}
                  </select>
                </label>
                <label className={styles.label}>Days to Extend
                  <input className={styles.input} type="number" min={1} max={365} value={trialDays} onChange={e => setTrialDays(e.target.value)} />
                </label>
                <label className={styles.label}>Reason (optional)
                  <textarea className={styles.textarea} rows={2} value={trialReason} onChange={e => setTrialReason(e.target.value)} placeholder="e.g. Extended for department evaluation" />
                </label>
              </div>
              <div className={styles.modalFooter}>
                <button type="button" className={styles.btnSecondary} onClick={() => setShowTrialModal(false)}>Cancel</button>
                <button type="button" className={styles.btnPrimary} disabled={!trialInstId || extendTrialMut.isPending} onClick={() => extendTrialMut.mutate()}>
                  {extendTrialMut.isPending ? 'Extending…' : 'Extend Trial'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminShell>
  );
}
