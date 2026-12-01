'use client';

import React, { useEffect, useMemo, useState, useRef } from 'react';
import { useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import { SkeletonKpiRow, SkeletonTable, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';
import { useAuthStore } from '@/store/auth-store';
import {
  institutionService,
  type BillingPlanInfo,
  type PlanUsageBreakdown,
  type BillingContactInfo,
  type PaymentMethodItem,
  type InvoiceItem,
  type PlanCatalogItem,
  type BillingOverviewResponse,
} from '@/services/institution.service';
import {
  Crown,
  CreditCard,
  Download,
  Trash2,
  Clock,
  Sparkles,
  Edit,
  Plus,
  RefreshCw,
  Check,
  CheckCircle2,
  ChevronRight,
  GraduationCap,
  Building2,
  Mail,
  User,
  Phone,
  MapPin,
  X,
  FileText,
  HelpCircle,
  BarChart3,
  Loader2,
  BookOpen,
  Send,
  Users,
} from 'lucide-react';
import styles from './billing.module.css';

type SubTab = 'overview' | 'plans' | 'invoices' | 'payment_methods' | 'usage' | 'settings';

const formatBillingDate = (raw?: string | null): string => {
  if (!raw) return '';
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
};

const isUnlimitedLimit = (limit?: number | null): boolean =>
  typeof limit === 'number' && limit >= 9999;

export default function BillingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user } = useAuthStore();

  // Loading and action states
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [activeTab, setActiveTab] = useState<SubTab>('overview');
  const [billingCycle, setBillingCycle] = useState<'monthly' | 'yearly'>('monthly');

  // Data from backend
  const [plan, setPlan] = useState<BillingPlanInfo>({
    id: '',
    name: '',
    description: '',
    status: '',
    price: 0,
    currency: '₹',
    billing_cycle: 'monthly',
    next_billing_date: '',
    auto_renewal: false,
  });
  const [planHistory, setPlanHistory] = useState<Array<{ id: string; date: string; action: string; details: string; status: string }>>([]);
  const [pendingRequests, setPendingRequests] = useState<Array<{ id: string; current_plan: string; requested_plan: string; billing_cycle: string; status: string; notes: string; review_note?: string; created_at?: string | null }>>([]);
  const [deletingPmId, setDeletingPmId] = useState<string | null>(null);
  const [cancellingReqId, setCancellingReqId] = useState<string | null>(null);

  const [usage, setUsage] = useState<PlanUsageBreakdown>({
    resets_on: '',
    students: { used: 0, limit: 0, percent: 0 },
    instructors: { used: 0, limit: 0, percent: 0 },
    subjects: { used: 0, limit: 0, percent: 0 },
  });

  const [billingInfo, setBillingInfo] = useState<BillingContactInfo>({
    institution_name: user?.institution_name || 'Institution',
    billing_email: user?.email || '',
    contact_person: user?.full_name || 'Institution Admin',
    phone: '',
    address: '',
  });

  const [paymentMethods, setPaymentMethods] = useState<PaymentMethodItem[]>([]);
  const [recentInvoices, setRecentInvoices] = useState<InvoiceItem[]>([]);
  const [plansCatalog, setPlansCatalog] = useState<PlanCatalogItem[]>([]);

  const invoicesPagination = usePagination(recentInvoices, 5);
  const historyPagination = usePagination(planHistory, 8);
  const isEnterprise = useMemo(
    () => (plan.id || '').toLowerCase() === 'enterprise' || (plan.name || '').toLowerCase().includes('enterprise'),
    [plan.id, plan.name],
  );
  const isPro = useMemo(
    () => (plan.id || '').toLowerCase() === 'pro' || (plan.name || '').toLowerCase().includes('pro'),
    [plan.id, plan.name],
  );

  // Modals state
  const [showEditInfoModal, setShowEditInfoModal] = useState(false);
  const [editInfoForm, setEditInfoForm] = useState<BillingContactInfo>({ ...billingInfo });
  const [savingInfo, setSavingInfo] = useState(false);

  const [showAddCardModal, setShowAddCardModal] = useState(false);
  const [cardForm, setCardForm] = useState({
    cardholder_name: 'Institution Admin',
    card_number: '',
    exp_month: '04',
    exp_year: '2028',
    card_brand: 'VISA',
  });
  const [savingCard, setSavingCard] = useState(false);

  const [showContactModal, setShowContactModal] = useState(false);
  const [contactMsg, setContactMsg] = useState('');
  const [sendingContact, setSendingContact] = useState(false);

  const [showUsageModal, setShowUsageModal] = useState(false);
  const [updatingPlan, setUpdatingPlan] = useState(false);
  const [togglingAutoRenewal, setTogglingAutoRenewal] = useState(false);
  const [downloadingInvId, setDownloadingInvId] = useState<string | null>(null);

  // Section references for scrolling on tab click
  const plansSectionRef = useRef<HTMLDivElement>(null);
  const invoicesSectionRef = useRef<HTMLDivElement>(null);
  const paymentMethodsSectionRef = useRef<HTMLDivElement>(null);

  const showToast = (msg: string, type: 'success' | 'error' | 'info' = 'success') => toast[type](msg);

  // Load billing data from backend — through the react-query cache. The
  // mutation handlers below call loadBillingData(true) after a write, which
  // drops the cached copy first; simple revisits render from cache instantly.
  const loadBillingData = async (forceFresh = false) => {
    try {
      setLoading(true);
      setLoadError('');
      if (forceFresh) {
        queryClient.removeQueries({ queryKey: ['institution', 'billing-overview'] });
      }
      const data: BillingOverviewResponse = await queryClient.fetchQuery({
        queryKey: ['institution', 'billing-overview'],
        queryFn: () => institutionService.getBillingOverview(),
        staleTime: 60 * 1000,
      });
      if (data.plan) {
        setPlan(data.plan);
        if (data.plan.billing_cycle) setBillingCycle(data.plan.billing_cycle);
      }
      if (data.usage) setUsage(data.usage);
      if (data.billing_info) {
        setBillingInfo(data.billing_info);
        setEditInfoForm(data.billing_info);
      }
      if (data.payment_methods) setPaymentMethods(data.payment_methods);
      if (data.recent_invoices) setRecentInvoices(data.recent_invoices);
      if (data.plans_catalog) setPlansCatalog(data.plans_catalog);
      if ((data as any).plan_history) setPlanHistory((data as any).plan_history);
      setPendingRequests((data as any).pending_requests || []);
    } catch (err: any) {
      console.error('Failed to load billing overview:', err);
      const msg = err?.response?.data?.error || 'Could not load billing information. Please try again.';
      setLoadError(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBillingData();
  }, []);

  // Handle sub-tab click and smooth scroll
  const handleTabClick = (tabKey: SubTab) => {
    setActiveTab(tabKey);
    if (tabKey === 'plans' && plansSectionRef.current) {
      plansSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (tabKey === 'invoices' && invoicesSectionRef.current) {
      invoicesSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (tabKey === 'payment_methods' && paymentMethodsSectionRef.current) {
      paymentMethodsSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (tabKey === 'usage') {
      setShowUsageModal(true);
    } else if (tabKey === 'settings') {
      setShowEditInfoModal(true);
    }
  };

  // Request Plan Upgrade or Downgrade
  const handleSelectPlan = async (targetPlanKey: string) => {
    if (targetPlanKey === plan.id) return;
    const isPaid = targetPlanKey !== 'free';
    if (!(await confirmDialog({
      title: isPaid ? `Request upgrade to ${targetPlanKey.toUpperCase()}?` : 'Downgrade to Free Tier?',
      message: isPaid
        ? `Submit a formal ${targetPlanKey.toUpperCase()} (${billingCycle}) plan request to Platform Admin for provisioning and invoicing.`
        : 'Your institution will switch to the Free Tier (up to 100 active students). Auto-renewal will be disabled.',
      confirmLabel: isPaid ? 'Submit Request' : 'Confirm Downgrade',
    }))) return;
    try {
      setUpdatingPlan(true);
      const res = await institutionService.updateBillingPlan({
        plan: targetPlanKey,
        billing_cycle: billingCycle,
      });
      showToast(res.message || `Request submitted for ${targetPlanKey.toUpperCase()}.`);
      await loadBillingData(true);
    } catch (err: any) {
      console.error('Plan switch failed:', err);
      showToast(err?.response?.data?.error || 'Failed to update plan.');
    } finally {
      setUpdatingPlan(false);
    }
  };

  const handleCancelPlanRequest = async (reqId: string) => {
    if (!(await confirmDialog({
      title: 'Cancel pending upgrade request?',
      message: 'This will withdraw your pending plan upgrade request from the Platform Admin approval queue.',
      confirmLabel: 'Cancel Request',
      danger: true,
    }))) return;
    try {
      setCancellingReqId(reqId);
      await institutionService.cancelPlanChangeRequest(reqId);
      showToast('Pending plan change request cancelled.');
      await loadBillingData(true);
    } catch (err: any) {
      showToast(err?.response?.data?.error || 'Could not cancel plan request.');
    } finally {
      setCancellingReqId(null);
    }
  };

  const handleDeletePaymentMethod = async (pmId: string, label: string) => {
    if (!(await confirmDialog({
      title: `Remove ${label}?`,
      message: 'This payment card will be removed from your institution billing profile.',
      confirmLabel: 'Remove Card',
      danger: true,
    }))) return;
    try {
      setDeletingPmId(pmId);
      const res = await institutionService.deletePaymentMethod(pmId);
      showToast(res.message || 'Payment method removed.');
      await loadBillingData(true);
    } catch (err: any) {
      showToast(err?.response?.data?.error || 'Could not remove payment method.');
    } finally {
      setDeletingPmId(null);
    }
  };

  // Toggle Auto-Renewal
  const handleToggleAutoRenewal = async () => {
    const newStatus = !plan.auto_renewal;
    if (!(await confirmDialog({
      title: newStatus ? 'Enable auto-renewal?' : 'Disable auto-renewal?',
      message: newStatus
        ? 'Your subscription will automatically renew at the end of each billing cycle.'
        : 'Your subscription will not automatically renew at the end of the current billing cycle.',
      confirmLabel: newStatus ? 'Enable' : 'Disable',
      danger: !newStatus,
    }))) return;
    try {
      setTogglingAutoRenewal(true);
      const res = await institutionService.toggleAutoRenewal(newStatus);
      setPlan((p) => ({ ...p, auto_renewal: res.auto_renewal }));
      showToast(res.message);
    } catch (err: any) {
      console.error('Toggle auto-renewal failed:', err);
      showToast('Failed to toggle auto-renewal.');
    } finally {
      setTogglingAutoRenewal(false);
    }
  };

  // Save Edited Billing Information
  const handleSaveBillingInfo = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSavingInfo(true);
      const res = await institutionService.updateBillingInfo(editInfoForm);
      setBillingInfo(res.billing_info);
      setShowEditInfoModal(false);
      showToast('Billing information saved successfully!');
    } catch (err: any) {
      console.error('Save billing info failed:', err);
      showToast(err?.response?.data?.error || 'Failed to update billing info.');
    } finally {
      setSavingInfo(false);
    }
  };

  // Add New Payment Method (client-side masking: never transmit full card PAN)
  const handleAddCard = async (e: React.FormEvent) => {
    e.preventDefault();
    const digits = cardForm.card_number.replace(/\D/g, '');
    if (digits.length < 12) {
      showToast('Please enter a valid card number (at least 12 digits).');
      return;
    }
    const last4 = digits.slice(-4);
    const detectedBrand =
      cardForm.card_brand ||
      (digits.startsWith('4') ? 'VISA'
        : /^5[1-5]/.test(digits) ? 'Mastercard'
        : /^(60|65)/.test(digits) ? 'RuPay'
        : /^(34|37)/.test(digits) ? 'Amex'
        : 'VISA');
    try {
      setSavingCard(true);
      const res = await institutionService.addPaymentMethod({
        cardholder_name: cardForm.cardholder_name,
        last4,
        exp_month: parseInt(cardForm.exp_month, 10),
        exp_year: parseInt(cardForm.exp_year, 10),
        card_brand: detectedBrand,
        is_default: true,
      });
      showToast(res.message);
      setShowAddCardModal(false);
      setCardForm({
        cardholder_name: 'Institution Admin',
        card_number: '',
        exp_month: '04',
        exp_year: '2028',
        card_brand: 'VISA',
      });
      await loadBillingData(true);
    } catch (err: any) {
      console.error('Add card failed:', err);
      showToast(err?.response?.data?.error || 'Failed to add card.');
    } finally {
      setSavingCard(false);
    }
  };

  // Download Invoice
  const handleDownloadInvoice = async (inv: InvoiceItem) => {
    try {
      setDownloadingInvId(inv.id);
      await institutionService.downloadInvoice(inv.id, inv.invoice_number);
      showToast(`Downloaded invoice receipt ${inv.invoice_number}`);
    } catch (err: any) {
      console.error('Download invoice failed:', err);
      showToast('Could not download invoice file.');
    } finally {
      setDownloadingInvId(null);
    }
  };

  // Contact Sales Submit — creates a REAL support ticket (billing category)
  const handleSendContact = async (e: React.FormEvent) => {
    e.preventDefault();
    setSendingContact(true);
    try {
      await institutionService.createSupportTicket({
        subject: 'Enterprise plan inquiry',
        category: 'billing',
        message: contactMsg || 'Our institution is interested in the Enterprise plan. Please contact us.',
        priority: 'high',
      });
      setShowContactModal(false);
      setContactMsg('');
      showToast('Inquiry submitted — the sales team will contact you via support tickets.');
    } catch (err: any) {
      console.error('Contact sales failed:', err);
      showToast(err?.response?.data?.error || 'Could not submit your inquiry. Please try again.');
    } finally {
      setSendingContact(false);
    }
  };

  return (
    <InstitutionShell activePage="Billing & Plan">
      {(loading && !plan.id) && (
        <div className={styles.pageContainer} aria-busy="true" aria-label="Loading billing overview" style={{ display: 'grid', gap: 18 }}>
          <SkeletonKpiRow count={4} />
          <SkeletonTable rows={5} cols={5} />
        </div>
      )}
      {(!loading && loadError && !plan.id) && (
        <div className={styles.pageContainer}>
          <ErrorRetryBanner message={loadError} onRetry={() => void loadBillingData(true)} />
        </div>
      )}
      {(!loading || plan.id) && (plan.id || !loadError) && (
      <div className={styles.pageContainer}>
        {loadError && (
          <div style={{ marginBottom: 14 }}>
            <ErrorRetryBanner message={loadError} onRetry={() => void loadBillingData(true)} />
          </div>
        )}

        {/* ── Header Row with Banner Card ─────────────────────────────────────── */}
        <div className={styles.headerRow}>
          <div className={styles.titleGroup}>
            <h1 className={styles.pageTitle}>Billing &amp; Plan</h1>
            <p className={styles.pageSubtitle}>
              Manage your subscription, view usage, invoices and payment methods.
            </p>
          </div>

          {/* Top Amber Highlight Banner */}
          <div className={styles.upgradeBannerCard}>
            <div className={styles.upgradeBannerLeft}>
              <div className={styles.upgradeCrownIconBox}>
                <Crown size={20} />
              </div>
              <div className={styles.upgradeBannerText}>
                <div className={styles.upgradeBannerTitle}>You&apos;re on {plan?.name?.startsWith('NexLab') ? plan.name : `NexLab ${plan?.name || 'Active'}`}!</div>
                <div className={styles.upgradeBannerDesc}>
                  {isEnterprise
                    ? 'You have our highest tier with dedicated capacity and custom support.'
                    : isPro
                    ? 'Need custom seat capacity, dedicated SLA, or SSO? Explore Enterprise.'
                    : 'Unlock more power for your institution with advanced features.'}
                </div>
              </div>
            </div>

            <button
              type="button"
              className={styles.upgradeBannerBtn}
              onClick={() => {
                if (isEnterprise || isPro) {
                  setShowContactModal(true);
                } else if (plansSectionRef.current) {
                  plansSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
              }}
            >
              {isEnterprise ? 'Manage Enterprise' : isPro ? 'Explore Enterprise' : 'Upgrade Plan'}
            </button>
          </div>
        </div>

        {/* ── Sub-Navigation Tabs Row ────────────────────────────────────────── */}
        <div className={styles.tabsRow}>
          {[
            { id: 'overview', label: 'Overview', Icon: FileText },
            { id: 'plans', label: 'Plans', Icon: Crown },
            { id: 'invoices', label: 'Invoices', Icon: FileText },
            { id: 'payment_methods', label: 'Payment Methods', Icon: CreditCard },
            { id: 'usage', label: 'Usage & Limits', Icon: BarChart3 },
            { id: 'settings', label: 'Billing Settings', Icon: Edit },
          ].map((tabItem) => (
            <button
              key={tabItem.id}
              type="button"
              className={`${styles.tabItem} ${activeTab === tabItem.id ? styles.tabItemActive : ''}`}
              onClick={() => handleTabClick(tabItem.id as SubTab)}
            >
              <tabItem.Icon size={14} />
              <span>{tabItem.label}</span>
            </button>
          ))}
        </div>

        {/* ── Main Content Grid ──────────────────────────────────────────────── */}
        <div className={styles.contentGrid}>
          {/* ════ LEFT COLUMN ════ */}
          <div className={styles.leftColumn}>
            {/* Top Dual Cards Row (Current Plan + Plan Usage) */}
            <div className={styles.topDualRow}>
              {/* Card 1: Current Plan */}
              <div className={styles.currentPlanCard}>
                <div className={styles.planCardTop}>
                  <div className={styles.planBadgeAndTitle}>
                    <div className={styles.currentPlanBadge}>
                      <Crown size={14} />
                      <span>Current Plan</span>
                    </div>
                    <h2 className={styles.planTitle}>{plan.name}</h2>
                    <p className={styles.planDesc}>{plan.description}</p>
                  </div>

                  <div className={styles.planPriceCol}>
                    <div className={styles.planPrice}>
                      {isEnterprise ? 'Custom' : `${plan.currency}${(plan.price || 0).toLocaleString()}`}
                      {!isEnterprise && (
                        <span className={styles.planPricePeriod}>
                          {plan.billing_cycle === 'yearly' ? ' / year' : ' / month'}
                        </span>
                      )}
                    </div>
                    {!isEnterprise && plan.billing_cycle === 'yearly' && (plan.price || 0) > 0 && (
                      <div style={{ fontSize: 12, color: '#ddd6fe', fontWeight: 500, marginTop: 2 }}>
                        ({plan.currency}{Math.round((plan.price || 0) / 12).toLocaleString()}/mo billed annually)
                      </div>
                    )}
                    <div className={styles.planBillingDate}>
                      Next billing date: {formatBillingDate(plan.next_billing_date) || (plan.price === 0 ? 'No renewal (Free Tier)' : 'Not scheduled')}
                    </div>
                  </div>
                </div>

                <div className={styles.planStatusRow}>
                  <div className={styles.activeStatusPill}>
                    <span style={{ fontSize: 9 }}>●</span>
                    <span>{plan.status === 'active' ? 'Active' : 'Inactive'}</span>
                  </div>
                </div>

                <div className={styles.planCardActions}>
                  <button
                    type="button"
                    className={styles.managePlanBtn}
                    onClick={() => setShowEditInfoModal(true)}
                  >
                    Manage Plan
                  </button>
                  {isEnterprise && (
                    <button
                      type="button"
                      className={styles.upgradePlanActionBtn}
                      onClick={() => setShowContactModal(true)}
                    >
                      Contact Sales
                    </button>
                  )}
                </div>

                <Crown size={140} className={styles.planWatermarkCrown} />
              </div>

              {/* Card 2: Plan Usage */}
              <div className={styles.planUsageCard}>
                <div className={styles.usageHeader}>
                  <div className={styles.usageTitleGroup}>
                    <h3 className={styles.usageTitle}>Plan Usage</h3>
                    <p className={styles.usageResetSub}>Resets on {usage.resets_on || '1st of next month'}</p>
                  </div>
                  <button
                    type="button"
                    className={styles.viewDetailedUsageLink}
                    onClick={() => setShowUsageModal(true)}
                  >
                    <span>View Detailed Usage</span>
                    <ChevronRight size={13} />
                  </button>
                </div>

                <div className={styles.usageMetersList}>
                  {/* Students Meter */}
                  {(() => {
                    const unlimited = isUnlimitedLimit(usage.students.limit);
                    return (
                      <div className={styles.usageMeterItem}>
                        <div className={styles.meterIconBox}>
                          <Users size={16} />
                        </div>
                        <div className={styles.meterContent}>
                          <div className={styles.meterLabelsRow}>
                            <span className={styles.meterLabel}>Students</span>
                            <div style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>
                              <span className={styles.meterFraction}>{usage.students.used}</span>
                              <span className={styles.meterLimit}>
                                {' '}/ {unlimited ? 'Unlimited' : usage.students.limit}
                              </span>
                            </div>
                          </div>
                          {!unlimited && (
                            <div className={styles.meterProgressBarBg}>
                              <div
                                className={styles.meterProgressBarFill}
                                style={{ width: `${Math.min(100, usage.students.percent)}%` }}
                              />
                            </div>
                          )}
                        </div>
                        <div className={styles.meterPercent}>{unlimited ? '∞' : `${usage.students.percent}%`}</div>
                      </div>
                    );
                  })()}

                  {/* Instructors Meter */}
                  {(() => {
                    const unlimited = isUnlimitedLimit(usage.instructors.limit);
                    return (
                      <div className={styles.usageMeterItem}>
                        <div className={styles.meterIconBox}>
                          <User size={16} />
                        </div>
                        <div className={styles.meterContent}>
                          <div className={styles.meterLabelsRow}>
                            <span className={styles.meterLabel}>Instructors</span>
                            <div style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>
                              <span className={styles.meterFraction}>{usage.instructors.used}</span>
                              <span className={styles.meterLimit}>
                                {' '}/ {unlimited ? 'Unlimited' : usage.instructors.limit}
                              </span>
                            </div>
                          </div>
                          {!unlimited && (
                            <div className={styles.meterProgressBarBg}>
                              <div
                                className={styles.meterProgressBarFill}
                                style={{ width: `${Math.min(100, usage.instructors.percent)}%` }}
                              />
                            </div>
                          )}
                        </div>
                        <div className={styles.meterPercent}>{unlimited ? '∞' : `${usage.instructors.percent}%`}</div>
                      </div>
                    );
                  })()}

                  {/* Subjects Meter */}
                  {(() => {
                    const unlimited = isUnlimitedLimit(usage.subjects.limit);
                    return (
                      <div className={styles.usageMeterItem}>
                        <div className={styles.meterIconBox}>
                          <BookOpen size={16} />
                        </div>
                        <div className={styles.meterContent}>
                          <div className={styles.meterLabelsRow}>
                            <span className={styles.meterLabel}>Subjects</span>
                            <div style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>
                              <span className={styles.meterFraction}>{usage.subjects.used}</span>
                              <span className={styles.meterLimit}>
                                {' '}/ {unlimited ? 'Unlimited' : usage.subjects.limit}
                              </span>
                            </div>
                          </div>
                          {!unlimited && (
                            <div className={styles.meterProgressBarBg}>
                              <div
                                className={styles.meterProgressBarFill}
                                style={{ width: `${Math.min(100, usage.subjects.percent)}%` }}
                              />
                            </div>
                          )}
                        </div>
                        <div className={styles.meterPercent}>{unlimited ? '∞' : `${usage.subjects.percent}%`}</div>
                      </div>
                    );
                  })()}

                  {/* AI Tokens Meter */}
                  {usage.ai_tokens && (() => {
                    const unlimited = isUnlimitedLimit(usage.ai_tokens.limit);
                    return (
                      <div className={styles.usageMeterItem}>
                        <div className={styles.meterIconBox}>
                          <Sparkles size={16} />
                        </div>
                        <div className={styles.meterContent}>
                          <div className={styles.meterLabelsRow}>
                            <span className={styles.meterLabel}>AI Tokens (Monthly)</span>
                            <div style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>
                              <span className={styles.meterFraction}>{usage.ai_tokens.used.toLocaleString()}</span>
                              <span className={styles.meterLimit}>
                                {' '}/ {unlimited ? 'Unlimited' : usage.ai_tokens.limit.toLocaleString()}
                              </span>
                            </div>
                          </div>
                          {!unlimited && (
                            <div className={styles.meterProgressBarBg}>
                              <div
                                className={styles.meterProgressBarFill}
                                style={{ width: `${Math.min(100, usage.ai_tokens.percent)}%` }}
                              />
                            </div>
                          )}
                        </div>
                        <div className={styles.meterPercent}>{unlimited ? '∞' : `${usage.ai_tokens.percent}%`}</div>
                      </div>
                    );
                  })()}
                </div>
              </div>
            </div>

            {/* Card 3: Choose the Right Plan */}
            <div ref={plansSectionRef} className={styles.plansMatrixCard}>
              <div className={styles.matrixHeader}>
                <div className={styles.matrixTitleGroup}>
                  <h3 className={styles.matrixTitle}>Choose the Right Plan</h3>
                  <p className={styles.matrixSubtitle}>
                    Upgrade or downgrade anytime. All plans include core lab management features.
                  </p>
                </div>

                <div className={styles.cycleToggleContainer}>
                  <div className={styles.cycleTogglePill}>
                    <button
                      type="button"
                      className={`${styles.cycleToggleBtn} ${
                        billingCycle === 'monthly' ? styles.cycleToggleBtnActive : ''
                      }`}
                      onClick={() => setBillingCycle('monthly')}
                    >
                      Monthly
                    </button>
                    <button
                      type="button"
                      className={`${styles.cycleToggleBtn} ${
                        billingCycle === 'yearly' ? styles.cycleToggleBtnActive : ''
                      }`}
                      onClick={() => setBillingCycle('yearly')}
                    >
                      Yearly
                    </button>
                  </div>
                  <span className={styles.saveBadge}>Save 20%</span>
                </div>
              </div>

              {pendingRequests.length > 0 && (
                <div style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12,
                  padding: '12px 16px', borderRadius: 12, background: '#fffbeb', border: '1px solid #fde68a', marginBottom: 16,
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13, color: '#92400e' }}>
                    <Clock size={16} style={{ flexShrink: 0 }} />
                    <span>
                      <strong>Pending Plan Request:</strong> Upgrade from <b>{pendingRequests[0].current_plan.toUpperCase()}</b> to{' '}
                      <b>{pendingRequests[0].requested_plan.toUpperCase()}</b> ({pendingRequests[0].billing_cycle}) is awaiting Platform Admin approval.
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={cancellingReqId === pendingRequests[0].id}
                    onClick={() => handleCancelPlanRequest(pendingRequests[0].id)}
                    style={{
                      padding: '6px 12px', borderRadius: 8, border: '1px solid #fca5a5', background: '#fff',
                      color: '#b91c1c', fontSize: 12, fontWeight: 700, cursor: 'pointer',
                    }}
                  >
                    {cancellingReqId === pendingRequests[0].id ? 'Cancelling…' : 'Cancel Request'}
                  </button>
                </div>
              )}

              {/* Dynamic Plan Catalog Grid (all 4 tiers from PlatformConfig) */}
              <div className={styles.planColsGrid} style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 215px), 1fr))' }}>
                {(plansCatalog.length > 0 ? plansCatalog : [
                  { key: 'free', name: 'Free Tier', subtitle: 'For small pilot labs.', price_monthly: 0, price_yearly: 0, popular: false, features: ['Up to 100 students', 'Up to 10 instructors'] },
                  { key: 'starter', name: 'Starter', subtitle: 'For growing departments.', price_monthly: 1999, price_yearly: 1599, popular: false, features: ['Up to 250 students', 'Up to 25 instructors'] },
                  { key: 'pro', name: 'NexLab Pro', subtitle: 'For institutions at scale.', price_monthly: 4999, price_yearly: 3999, popular: true, features: ['Up to 500 students', 'Up to 50 instructors'] },
                  { key: 'enterprise', name: 'Enterprise', subtitle: 'Custom capacity & SSO.', price_monthly: null, price_yearly: null, price_label: 'Custom', popular: false, features: ['Unlimited students', 'Dedicated support'] },
                ]).map((tier) => {
                  const isCurrent = plan.id === tier.key;
                  const isPendingTarget = pendingRequests.some(r => r.requested_plan === tier.key);
                  const priceVal = billingCycle === 'yearly' ? tier.price_yearly : tier.price_monthly;
                  return (
                    <div
                      key={tier.key}
                      className={`${styles.planColCard} ${tier.popular ? styles.planColFeatured : ''}`}
                    >
                      {tier.popular && <div className={styles.popularBadge}>Most Popular</div>}
                      <div className={styles.planColTop}>
                        <div className={`${styles.planColIconBox} ${tier.popular ? styles.planColIconGold : styles.planColIconPurple}`}>
                          {tier.key === 'enterprise' ? <Building2 size={20} /> : tier.popular ? <Crown size={20} /> : <GraduationCap size={20} />}
                        </div>
                        <div className={styles.planColName}>{tier.name}</div>
                        <div className={styles.planColSubtitle}>{tier.subtitle}</div>
                        <div className={styles.planColPriceBox}>
                          {priceVal === null || priceVal === undefined ? (
                            <span className={styles.planColPriceAmount}>{tier.price_label || 'Custom'}</span>
                          ) : (
                            <>
                              <span className={styles.planColPriceAmount}>₹{priceVal.toLocaleString()}</span>
                              <span className={styles.planColPricePeriod}>/ month</span>
                            </>
                          )}
                        </div>
                        <ul className={styles.planFeaturesList}>
                          {(tier.features || []).map((feat, idx) => (
                            <li key={idx} className={styles.planFeatureItem}>
                              <Check size={15} className={styles.planFeatureCheck} />
                              <span>{feat}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                      {isCurrent ? (
                        <button type="button" className={styles.currentPlanBtn} disabled>
                          Current Plan
                        </button>
                      ) : isPendingTarget ? (
                        <button type="button" className={styles.currentPlanBtn} disabled style={{ background: '#fef3c7', color: '#92400e', borderColor: '#fde68a' }}>
                          Pending Approval
                        </button>
                      ) : (
                        <button
                          type="button"
                          className={tier.key === 'enterprise' ? styles.contactSalesBtn : styles.selectPlanBtn}
                          onClick={() => handleSelectPlan(tier.key)}
                          disabled={updatingPlan || (pendingRequests.length > 0 && tier.key !== 'free')}
                        >
                          {updatingPlan ? 'Submitting…' : tier.key === 'free' ? 'Switch to Free' : 'Request Plan'}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Card 4: Recent Invoices */}
            <div ref={invoicesSectionRef} className={styles.invoicesCard}>
              <div className={styles.invoicesHeader}>
                <h3 className={styles.invoicesTitle}>Recent Invoices</h3>
              </div>

              {recentInvoices.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '24px 0', color: '#94a3b8', fontSize: 13 }}>
                  No recent invoices found.
                </div>
              ) : (
                <>
                  <div style={{ overflowX: 'auto' }}>
                    <table className={styles.invoicesTable}>
                      <thead>
                        <tr>
                          <th>Invoice #</th>
                          <th>Date</th>
                          <th>Plan</th>
                          <th>Amount</th>
                          <th>Status</th>
                          <th>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {invoicesPagination.pageItems.map((inv) => (
                          <tr key={inv.id}>
                            <td className={styles.invoiceNumber}>{inv.invoice_number}</td>
                            <td>{inv.date}</td>
                            <td>{inv.plan}</td>
                            <td style={{ fontWeight: 600 }}>{(inv.amount_formatted || '').replace(/^INR\s*/i, '₹')}</td>
                            <td>
                              <span
                                className={styles.paidStatusBadge}
                                style={
                                  inv.status === 'paid'
                                    ? undefined
                                    : inv.status === 'pending'
                                    ? { background: '#fef3c7', color: '#92400e' }
                                    : { background: '#fef2f2', color: '#b91c1c' }
                                }
                              >
                                <span style={{ fontSize: 9 }}>●</span>
                                <span>{((inv.status || 'unknown').charAt(0).toUpperCase() + (inv.status || 'unknown').slice(1))}</span>
                              </span>
                            </td>
                            <td>
                              <button
                                type="button"
                                className={styles.downloadInvoiceBtn}
                                onClick={() => handleDownloadInvoice(inv)}
                                disabled={downloadingInvId === inv.id}
                              >
                                {downloadingInvId === inv.id ? (
                                  <Loader2 size={13} className={styles.spin} />
                                ) : (
                                  <Download size={13} />
                                )}
                                <span>Download</span>
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <TablePagination
                    page={invoicesPagination.page}
                    totalItems={invoicesPagination.totalItems}
                    pageSize={invoicesPagination.pageSize}
                    onPageChange={invoicesPagination.setPage}
                    onPageSizeChange={invoicesPagination.setPageSize}
                    pageSizeOptions={[5, 10, 20]}
                    itemLabel="invoices"
                    compact
                    hideIfSinglePage
                  />
                </>
              )}
            </div>

            {/* Card 5: Plan & Subscription History */}
            {planHistory.length > 0 && (
              <div className={styles.invoicesCard}>
                <div className={styles.invoicesHeader}>
                  <h3 className={styles.invoicesTitle}>Plan & Subscription History</h3>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {historyPagination.pageItems.map((item) => (
                    <div
                      key={item.id}
                      style={{
                        display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12,
                        padding: '10px 12px', borderRadius: 10, background: '#faf9ff', border: '1px solid #f1f5f9',
                        flexWrap: 'wrap',
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{item.action}</div>
                        {item.details && <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{item.details}</div>}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>{item.date}</span>
                        <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 999, background: '#ede9fe', color: '#6d28d9' }}>
                          {item.status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
                <div style={{ marginTop: 12 }}>
                  <TablePagination
                    page={historyPagination.page}
                    totalItems={historyPagination.totalItems}
                    pageSize={historyPagination.pageSize}
                    onPageChange={historyPagination.setPage}
                    onPageSizeChange={historyPagination.setPageSize}
                    pageSizeOptions={[8, 16, 32]}
                    itemLabel="events"
                    compact
                    hideIfSinglePage
                  />
                </div>
              </div>
            )}
          </div>

          {/* ════ RIGHT COLUMN ════ */}
          <div className={styles.rightColumn}>
            {/* Card 1: Billing Information */}
            <div className={styles.sideSectionCard}>
              <div className={styles.sideCardHeader}>
                <h3 className={styles.sideCardTitle}>Billing Information</h3>
                <button
                  type="button"
                  className={styles.editBtn}
                  onClick={() => setShowEditInfoModal(true)}
                >
                  <Edit size={12} />
                  <span>Edit</span>
                </button>
              </div>

              <div className={styles.billingInfoList}>
                <div className={styles.billingInfoItem}>
                  <Building2 size={16} className={styles.infoIconBox} />
                  <div className={styles.infoContent}>
                    <span className={styles.infoLabel}>Institution Name</span>
                    <span className={styles.infoValue}>{billingInfo.institution_name}</span>
                  </div>
                </div>

                <div className={styles.billingInfoItem}>
                  <Mail size={16} className={styles.infoIconBox} />
                  <div className={styles.infoContent}>
                    <span className={styles.infoLabel}>Billing Email</span>
                    <span className={styles.infoValue}>{billingInfo.billing_email || 'Not provided'}</span>
                  </div>
                </div>

                <div className={styles.billingInfoItem}>
                  <User size={16} className={styles.infoIconBox} />
                  <div className={styles.infoContent}>
                    <span className={styles.infoLabel}>Contact Person</span>
                    <span className={styles.infoValue}>
                      {(billingInfo.contact_person && billingInfo.contact_person.trim() && billingInfo.contact_person.trim() !== 'Institution Admin')
                        ? billingInfo.contact_person
                        : (user?.full_name || 'Institution Admin')}
                    </span>
                  </div>
                </div>

                <div className={styles.billingInfoItem}>
                  <Phone size={16} className={styles.infoIconBox} />
                  <div className={styles.infoContent}>
                    <span className={styles.infoLabel}>Phone Number</span>
                    <span className={styles.infoValue}>{billingInfo.phone || 'Not provided'}</span>
                  </div>
                </div>

                <div className={styles.billingInfoItem}>
                  <MapPin size={16} className={styles.infoIconBox} />
                  <div className={styles.infoContent}>
                    <span className={styles.infoLabel}>Address</span>
                    <span className={styles.infoValue}>{billingInfo.address || 'Not provided'}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Card 2: Payment Methods */}
            <div ref={paymentMethodsSectionRef} className={styles.sideSectionCard}>
              <div className={styles.sideCardHeader}>
                <h3 className={styles.sideCardTitle}>Payment Methods</h3>
                <button
                  type="button"
                  className={styles.addCardBtn}
                  onClick={() => setShowAddCardModal(true)}
                >
                  <Plus size={12} />
                  <span>Add New</span>
                </button>
              </div>

              {/* Stored Card Tile */}
              {paymentMethods.length > 0 ? (
                paymentMethods.map((pm) => (
                  <div key={pm.id} className={styles.cardTile}>
                    <div className={styles.cardTileLeft}>
                      <span className={styles.cardBrandBadge}>{pm.card_brand || 'VISA'}</span>
                      <div className={styles.cardDetails}>
                        <div className={styles.cardMask}>•••• {pm.last4}</div>
                        <div className={styles.cardExpiry}>Expires {pm.expiry}</div>
                      </div>
                    </div>

                    <div className={styles.cardTileRight}>
                      {pm.is_default && <span className={styles.defaultPill}>Default</span>}
                    </div>
                  </div>
                ))
              ) : (
                <div style={{ padding: '16px 14px', borderRadius: 12, border: '1px dashed #cbd5e1', background: '#f8fafc', textAlign: 'center', marginBottom: 12 }}>
                  <p style={{ margin: '0 0 4px', fontSize: 13, fontWeight: 700, color: '#334155' }}>No payment method saved</p>
                  <p style={{ margin: 0, fontSize: 12, color: '#64748b' }}>
                    {isEnterprise
                      ? 'Enterprise billing is handled by invoice. You may optionally add a backup card.'
                      : (plan?.price ?? 0) > 0
                        ? 'Add a payment method to manage automatic renewals and invoices.'
                        : 'Add a card when you are ready to upgrade to a paid plan.'}
                  </p>
                </div>
              )}

              {/* Auto-Renewal Box */}
              <div className={styles.autoRenewalBox}>
                <div className={styles.autoRenewalLeft}>
                  <RefreshCw size={18} className={styles.autoRenewalIconBox} />
                  <div className={styles.autoRenewalText}>
                    <div className={styles.autoRenewalTitle}>Auto-Renewal</div>
                    <div className={styles.autoRenewalDesc}>
                      {plan?.next_billing_date ? `Your subscription will automatically renew on ${formatBillingDate(plan.next_billing_date)}.` : 'Your current plan has no upcoming renewal charge.'} {(plan.price ?? 0) > 0 && plan.next_billing_date ? `You'll be charged ${plan.currency}${(plan.price ?? 0).toLocaleString()}.` : ''}
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  className={`${styles.toggleSwitch} ${
                    plan.auto_renewal ? styles.toggleSwitchOn : styles.toggleSwitchOff
                  }`}
                  onClick={handleToggleAutoRenewal}
                  disabled={togglingAutoRenewal}
                 aria-label="Toggle auto-renewal">
                  <span
                    className={`${styles.toggleSlider} ${
                      plan.auto_renewal ? styles.toggleSliderOn : styles.toggleSliderOff
                    }`}
                  />
                </button>
              </div>
            </div>

            {/* Card 3: Quick Actions */}
            <div className={styles.sideSectionCard}>
              <h3 className={styles.sideCardTitle} style={{ marginBottom: 14 }}>
                Quick Actions
              </h3>

              <div className={styles.quickActionsList}>
                <div
                  className={styles.quickActionItem}
                  onClick={() => {
                    if (recentInvoices.length > 0) {
                      handleDownloadInvoice(recentInvoices[0]);
                    } else {
                      showToast('No invoices to download.');
                    }
                  }}
                >
                  <div className={styles.quickActionLeft}>
                    <Download size={15} className={styles.quickActionIcon} />
                    <span>Download Invoices</span>
                  </div>
                  <ChevronRight size={14} color="#94a3b8" />
                </div>

                <div
                  className={styles.quickActionItem}
                  onClick={() => setShowEditInfoModal(true)}
                >
                  <div className={styles.quickActionLeft}>
                    <Edit size={15} className={styles.quickActionIcon} />
                    <span>Update Billing Information</span>
                  </div>
                  <ChevronRight size={14} color="#94a3b8" />
                </div>

                <div
                  className={styles.quickActionItem}
                  onClick={() => setShowUsageModal(true)}
                >
                  <div className={styles.quickActionLeft}>
                    <BarChart3 size={15} className={styles.quickActionIcon} />
                    <span>View Usage Reports</span>
                  </div>
                  <ChevronRight size={14} color="#94a3b8" />
                </div>

                <div
                  className={styles.quickActionItem}
                  onClick={() => setShowContactModal(true)}
                >
                  <div className={styles.quickActionLeft}>
                    <HelpCircle size={15} className={styles.quickActionIcon} />
                    <span>Contact Support</span>
                  </div>
                  <ChevronRight size={14} color="#94a3b8" />
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* ── Modal: Edit Billing Information ───────────────────────────────── */}
        {showEditInfoModal && (
          <div className={styles.modalOverlay} onClick={() => setShowEditInfoModal(false)}>
            <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Edit Billing Information</h3>
                <button
                  type="button"
                  className={styles.modalCloseBtn}
                  onClick={() => setShowEditInfoModal(false)}
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleSaveBillingInfo}>
                <div className={styles.modalBody}>
                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Billing Email Address</label>
                    <input
                      type="email"
                      required
                      className={styles.textInput}
                      value={editInfoForm.billing_email}
                      onChange={(e) =>
                        setEditInfoForm({ ...editInfoForm, billing_email: e.target.value })
                      }
                    />
                  </div>

                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Contact Person</label>
                    <input
                      type="text"
                      required
                      className={styles.textInput}
                      value={editInfoForm.contact_person}
                      onChange={(e) =>
                        setEditInfoForm({ ...editInfoForm, contact_person: e.target.value })
                      }
                    />
                  </div>

                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Phone Number</label>
                    <input
                      type="text"
                      required
                      className={styles.textInput}
                      value={editInfoForm.phone}
                      onChange={(e) =>
                        setEditInfoForm({ ...editInfoForm, phone: e.target.value })
                      }
                    />
                  </div>

                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Registered Billing Address</label>
                    <textarea
                      rows={3}
                      required
                      className={styles.textInput}
                      value={editInfoForm.address}
                      onChange={(e) =>
                        setEditInfoForm({ ...editInfoForm, address: e.target.value })
                      }
                    />
                  </div>
                </div>

                <div className={styles.modalFooter}>
                  <button
                    type="button"
                    className={styles.cancelBtn}
                    onClick={() => setShowEditInfoModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className={styles.saveModalBtn}
                    disabled={savingInfo}
                  >
                    {savingInfo ? <Loader2 size={14} className={styles.spin} /> : <Check size={14} />}
                    <span>Save Changes</span>
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* ── Modal: Add Payment Method ─────────────────────────────────────── */}
        {showAddCardModal && (
          <div className={styles.modalOverlay} onClick={() => setShowAddCardModal(false)}>
            <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Add Payment Method</h3>
                <button
                  type="button"
                  className={styles.modalCloseBtn}
                  onClick={() => setShowAddCardModal(false)}
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleAddCard}>
                <div className={styles.modalBody}>
                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Cardholder Name</label>
                    <input
                      type="text"
                      required
                      className={styles.textInput}
                      value={cardForm.cardholder_name}
                      onChange={(e) =>
                        setCardForm({ ...cardForm, cardholder_name: e.target.value })
                      }
                    />
                  </div>

                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Card Number</label>
                    <input
                      type="text"
                      required
                      placeholder="4242 •••• •••• 4242"
                      className={styles.textInput}
                      value={cardForm.card_number}
                      onChange={(e) => setCardForm({ ...cardForm, card_number: e.target.value })}
                    />
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                    <div className={styles.formField}>
                      <label className={styles.fieldLabel}>Expiry Month</label>
                      <input
                        type="text"
                        placeholder="MM (e.g. 04)"
                        required
                        className={styles.textInput}
                        value={cardForm.exp_month}
                        onChange={(e) => setCardForm({ ...cardForm, exp_month: e.target.value })}
                      />
                    </div>

                    <div className={styles.formField}>
                      <label className={styles.fieldLabel}>Expiry Year</label>
                      <input
                        type="text"
                        placeholder="YYYY (e.g. 2028)"
                        required
                        className={styles.textInput}
                        value={cardForm.exp_year}
                        onChange={(e) => setCardForm({ ...cardForm, exp_year: e.target.value })}
                      />
                    </div>
                  </div>
                </div>

                <div className={styles.modalFooter}>
                  <button
                    type="button"
                    className={styles.cancelBtn}
                    onClick={() => setShowAddCardModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className={styles.saveModalBtn}
                    disabled={savingCard}
                  >
                    {savingCard ? <Loader2 size={14} className={styles.spin} /> : <Plus size={14} />}
                    <span>Add Card</span>
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* ── Modal: Contact Enterprise Sales ──────────────────────────────── */}
        {showContactModal && (
          <div className={styles.modalOverlay} onClick={() => setShowContactModal(false)}>
            <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Contact Enterprise Sales</h3>
                <button
                  type="button"
                  className={styles.modalCloseBtn}
                  onClick={() => setShowContactModal(false)}
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleSendContact}>
                <div className={styles.modalBody}>
                  <p style={{ fontSize: 13, color: '#64748b', margin: 0 }}>
                    Looking for custom student volume, dedicated servers, on-premise installation or SSO integrations?
                    Submit your requirement below.
                  </p>

                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Institution Requirements</label>
                    <textarea
                      rows={4}
                      required
                      placeholder="Specify your expected student cohort size, custom lab environments, or timeline..."
                      className={styles.textInput}
                      value={contactMsg}
                      onChange={(e) => setContactMsg(e.target.value)}
                    />
                  </div>
                </div>

                <div className={styles.modalFooter}>
                  <button
                    type="button"
                    className={styles.cancelBtn}
                    onClick={() => setShowContactModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className={styles.saveModalBtn}
                    disabled={sendingContact}
                  >
                    {sendingContact ? <Loader2 size={14} className={styles.spin} /> : <Send size={14} />}
                    <span>Submit Inquiry</span>
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* ── Modal: Detailed Usage Breakdown ───────────────────────────────── */}
        {showUsageModal && (
          <div className={styles.modalOverlay} onClick={() => setShowUsageModal(false)}>
            <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Detailed Usage &amp; Limits</h3>
                <button
                  type="button"
                  className={styles.modalCloseBtn}
                  onClick={() => setShowUsageModal(false)}
                >
                  <X size={18} />
                </button>
              </div>

              <div className={styles.modalBody}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, fontWeight: 700 }}>
                      <span>Student Seats</span>
                      <span>
                        {usage.students.used} / {isUnlimitedLimit(usage.students.limit) ? 'Unlimited' : `${usage.students.limit} seats`}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>
                      Active student accounts enrolled across all academic sections.
                    </div>
                  </div>

                  <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, fontWeight: 700 }}>
                      <span>Instructor Seats</span>
                      <span>
                        {usage.instructors.used} / {isUnlimitedLimit(usage.instructors.limit) ? 'Unlimited' : `${usage.instructors.limit} seats`}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>
                      Faculty and lab conductors with experiment authoring access.
                    </div>
                  </div>

                  <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, fontWeight: 700 }}>
                      <span>Subjects &amp; Course Labs</span>
                      <span>
                        {usage.subjects.used} / {isUnlimitedLimit(usage.subjects.limit) ? 'Unlimited' : `${usage.subjects.limit} active`}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>
                      Total course laboratories configured with virtual execution profiles.
                    </div>
                  </div>
                </div>
              </div>

              <div className={styles.modalFooter}>
                <button
                  type="button"
                  className={styles.saveModalBtn}
                  onClick={() => setShowUsageModal(false)}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ── Toast Alert ───────────────────────────────────────────────────── */}
      </div>
      )}
    </InstitutionShell>
  );
}
