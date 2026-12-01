'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { toast } from '@/components/ui/toast';
import { confirmDialog, promptDialog } from '@/components/ui/confirm';
import {
  ArrowLeft, Loader2, RefreshCw, Zap, Trophy, CheckCircle2, GraduationCap,
  ShieldCheck, ShieldOff, KeyRound, LogOut, Copy, Check, Eye, Download,
  Award, CreditCard, Flame, Sparkles, X, ExternalLink,
} from 'lucide-react';
import {
  adminUsersService, adminGovernanceService, adminOpsService,
  type AdminUser360, type AdminUserProgress, type AdminUserGrades,
  type AdminUserAttempts, type AdminUserActivity,
} from '@/services/admin.service';
import { apiClient } from '@/services/api-client';
import styles from '../page.module.css';
import localStyles from './page.module.css';
import { getAvatarInitials } from '@/lib/name-utils';

type Tab = 'overview' | 'subscription' | 'learning' | 'moderation';
const TABS: { key: Tab; label: string }[] = [
  { key: 'overview', label: 'Overview & Profile' },
  { key: 'subscription', label: 'Subscription & Plan' },
  { key: 'learning', label: 'Learning Progress & Certificates' },
  { key: 'moderation', label: 'Gamification & Moderation' },
];

interface EnrichedUser360 extends AdminUser360 {
  subscription?: {
    plan_key?: string;
    status?: string;
    billing_cycle?: string;
    current_period_start?: string | null;
    current_period_end?: string | null;
    auto_renew?: boolean;
    custom_ai_daily_calls?: number | null;
  };
  learner_progress?: {
    courses_completed: number;
    study_plans_enrolled: number;
    study_plans_completed: number;
    total_xp: number;
    level: number;
    level_name: string;
    streak_days: number;
    problems_solved: number;
    badges: { id?: string; badge_id: string; earned_at?: string | null }[];
    profile_public: boolean;
    shared_playgrounds_count: number;
  };
  ai_usage_summary?: {
    window_days: number;
    calls: number;
    tokens: number;
    estimated_cost_usd: number;
  };
  certificates_count?: number;
}

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
};

const formatPlanKey = (key?: string | null) => {
  switch (key) {
    case 'individual_pro': return 'NexLab Pro';
    case 'individual_free': return 'Free';
    case 'institution_managed': return 'Institution Managed';
    default: return key ? key.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase()) : 'Free';
  }
};

const capitalize = (s?: string | null) => (s ? s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, ' ') : '—');

export default function User360Page() {
  const { userId } = useParams<{ userId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<Tab>('overview');
  const [tempPassword, setTempPassword] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [copiedId, setCopiedId] = useState(false);

  // Impersonation modal (safe server-backed audit flow — never stores secrets in localStorage)
  const [impersonateOpen, setImpersonateOpen] = useState(false);
  const [impersonateReason, setImpersonateReason] = useState('');
  const [impersonateSession, setImpersonateSession] = useState<{ session_id: string; expires_in_minutes: number; read_only: boolean } | null>(null);

  // Subscription override form
  const [subPlanKey, setSubPlanKey] = useState('individual_free');
  const [subStatus, setSubStatus] = useState('active');
  const [subCycle, setSubCycle] = useState('monthly');
  const [subAiLimit, setSubAiLimit] = useState('');
  const [subAutoRenew, setSubAutoRenew] = useState(false);

  // Gamification forms
  const [xpDelta, setXpDelta] = useState('100');
  const [xpReason, setXpReason] = useState('');
  const [badgeId, setBadgeId] = useState('');
  const [badgeReason, setBadgeReason] = useState('');

  // Quick Issue Certificate modal
  const [certOpen, setCertOpen] = useState(false);
  const [certTitle, setCertTitle] = useState('');
  const [certTrack, setCertTrack] = useState<'course' | 'study_plan' | 'contest' | 'manual'>('manual');

  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});
  const [slowLoad, setSlowLoad] = useState(false);

  const { data, isLoading, isError, refetch } = useQuery<EnrichedUser360>({
    queryKey: ['admin-user-360', userId],
    queryFn: async () => (await adminUsersService.getUser360(userId)) as EnrichedUser360,
    enabled: Boolean(userId),
    retry: 1,
  });

  useEffect(() => {
    if (!isLoading) {
      setSlowLoad(false);
      return;
    }
    const timer = window.setTimeout(() => setSlowLoad(true), 10000);
    return () => window.clearTimeout(timer);
  }, [isLoading]);

  useEffect(() => {
    const el = tabRefs.current[tab];
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
  }, [tab]);

  useEffect(() => {
    const sub = data?.subscription;
    if (!sub) {
      setSubPlanKey('individual_free');
      setSubStatus('active');
      setSubCycle('monthly');
      setSubAiLimit('');
      setSubAutoRenew(false);
      return;
    }
    setSubPlanKey(sub.plan_key || 'individual_free');
    setSubStatus(sub.status || 'active');
    setSubCycle(sub.billing_cycle || 'monthly');
    setSubAiLimit(sub.custom_ai_daily_calls != null ? String(sub.custom_ai_daily_calls) : '');
    setSubAutoRenew(Boolean(sub.auto_renew));
  }, [data?.subscription]);

  useEffect(() => {
    if (!impersonateOpen && !certOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (impersonateOpen) setImpersonateOpen(false);
        if (certOpen) setCertOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [impersonateOpen, certOpen]);

  const { data: activity } = useQuery<AdminUserActivity>({
    queryKey: ['admin-user-activity', userId],
    queryFn: () => adminUsersService.getUserActivity(userId),
    enabled: tab === 'overview',
  });

  const { data: progress } = useQuery<AdminUserProgress>({
    queryKey: ['admin-user-progress', userId],
    queryFn: () => adminUsersService.getUserProgress(userId),
    enabled: tab === 'learning',
  });

  const { data: grades } = useQuery<AdminUserGrades>({
    queryKey: ['admin-user-grades', userId],
    queryFn: () => adminUsersService.getUserGrades(userId),
    enabled: tab === 'learning',
  });

  const { data: attempts } = useQuery<AdminUserAttempts>({
    queryKey: ['admin-user-attempts', userId],
    queryFn: () => adminUsersService.getUserAttempts(userId),
    enabled: tab === 'learning',
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin-user-360', userId] });
    void queryClient.invalidateQueries({ queryKey: ['admin-user-activity', userId] });
    void queryClient.invalidateQueries({ queryKey: ['admin-user-progress', userId] });
    void queryClient.invalidateQueries({ queryKey: ['admin-user-grades', userId] });
  };

  const suspendMutation = useMutation({
    mutationFn: (reason: string) => adminUsersService.suspendUser(userId, reason),
    onSuccess: () => { toast.success('User suspended.'); invalidateAll(); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Suspend failed.'),
  });

  const activateMutation = useMutation({
    mutationFn: () => adminUsersService.activateUser(userId),
    onSuccess: () => { toast.success('User reactivated.'); invalidateAll(); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Reactivation failed.'),
  });

  const resetMutation = useMutation({
    mutationFn: () => adminUsersService.resetUserPassword(userId),
    onSuccess: (r) => { setTempPassword(r.temp_password); toast.success('Temporary password issued.'); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Reset failed.'),
  });

  const forceLogoutMutation = useMutation({
    mutationFn: () => adminUsersService.forceLogoutUser(userId),
    onSuccess: () => toast.success('All active sessions ended.'),
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Force logout failed.'),
  });

  const exportMutation = useMutation({
    mutationFn: () => adminGovernanceService.createExport(userId),
    onSuccess: (res) => toast.success(`Export queued — expires ${new Date(res.job.expires_at).toLocaleDateString()}.`),
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Export failed.'),
  });

  const impersonateMutation = useMutation({
    mutationFn: (reason: string) => adminGovernanceService.impersonate(userId, reason),
    onSuccess: (res) => {
      // Security: Never write admin backup tokens or raw credentials into localStorage.
      // Store only the non-secret session metadata in memory and allow ending the audited session cleanly.
      setImpersonateSession({
        session_id: res.session_id,
        expires_in_minutes: res.expires_in_minutes,
        read_only: res.read_only,
      });
      setImpersonateOpen(false);
      setImpersonateReason('');
      toast.success(`Audited read-only impersonation session started (${res.expires_in_minutes}m).`);
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Impersonation failed.'),
  });

  const endImpersonateMutation = useMutation({
    mutationFn: (sessionId: string) => adminGovernanceService.endImpersonation(sessionId),
    onSuccess: () => {
      setImpersonateSession(null);
      toast.success('Impersonation session ended.');
      invalidateAll();
    },
    onError: () => toast.error('Could not end impersonation session.'),
  });

  const subMutation = useMutation({
    mutationFn: async () => {
      const payload: Record<string, unknown> = {
        plan_key: subPlanKey,
        status: subStatus,
        billing_cycle: subCycle,
        auto_renew: subAutoRenew,
      };
      if (subAiLimit.trim() !== '') {
        payload.custom_ai_daily_calls = Math.max(0, parseInt(subAiLimit, 10) || 0);
      } else {
        payload.custom_ai_daily_calls = null;
      }
      const { data: res } = await apiClient.patch(`/admin/users/${userId}/subscription`, payload);
      return res;
    },
    onSuccess: () => {
      toast.success('Subscription updated.');
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Failed to update subscription.'),
  });

  const xpMutation = useMutation({
    mutationFn: () => adminOpsService.adjustUserXp(userId, { delta: parseInt(xpDelta, 10), reason: xpReason.trim() }),
    onSuccess: () => {
      toast.success('XP adjusted.');
      setXpReason('');
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'XP adjustment failed.'),
  });

  const badgeMutation = useMutation({
    mutationFn: (action: 'grant' | 'revoke') =>
      adminOpsService.manageUserBadge(userId, { badge_id: badgeId.trim(), action, reason: badgeReason.trim() || undefined }),
    onSuccess: (_, action) => {
      toast.success(`Badge ${action === 'grant' ? 'granted' : 'revoked'}.`);
      setBadgeId('');
      setBadgeReason('');
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Badge update failed.'),
  });

  const moderationMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) => adminOpsService.updateUserModeration(userId, payload),
    onSuccess: () => {
      toast.success('Moderation settings updated.');
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Moderation update failed.'),
  });

  const issueCertMutation = useMutation({
    mutationFn: async () => {
      const { data: res } = await apiClient.post('/admin/certificates', {
        user_id: userId,
        course_title: certTitle.trim(),
        track_type: certTrack,
      });
      return res;
    },
    onSuccess: () => {
      toast.success('Certificate issued.');
      setCertOpen(false);
      setCertTitle('');
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not issue certificate.'),
  });

  if (isLoading) {
    return (
      <AdminShell activePage="Users">
        {slowLoad && (
          <div className={styles.card} style={{ marginBottom: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 13, color: '#475569', fontWeight: 500 }}>
              This profile is taking longer than usual to load.
            </span>
            <button type="button" className={styles.btnSecondary} onClick={() => void refetch()}>
              <RefreshCw size={14} /> Retry
            </button>
          </div>
        )}
        <RouteSkeleton label="Loading user profile…" variant="detail" />
      </AdminShell>
    );
  }

  if (isError || !data) {
    return (
      <AdminShell activePage="Users">
        <div className={styles.card} style={{ textAlign: 'center', padding: '3rem' }}>
          <p style={{ color: '#b91c1c', fontWeight: 700, margin: '0 0 12px' }}>Could not load this user profile.</p>
          <button type="button" className={styles.btnSecondary} onClick={() => void refetch()}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      </AdminShell>
    );
  }

  const u = data.user;
  const s = data.stats;
  const sub = data.subscription;
  const lp = data.learner_progress;
  const ai = data.ai_usage_summary;
  const initials = getAvatarInitials(u?.full_name || u?.email, 'U');

  return (
    <AdminShell activePage="Users">
      <div className={localStyles.pageBottomPad}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 8 }}>
        <button type="button" className={styles.btnSecondary} onClick={() => router.push('/admin/users')}>
          <ArrowLeft size={14} /> Back to Users
        </button>
        {impersonateSession && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 14px', borderRadius: 10, background: '#fffbeb', border: '1px solid #fde68a', fontSize: 12.5, fontWeight: 600, color: '#92400e', flexWrap: 'wrap' }}>
            <span>Audited read-only session active ({impersonateSession.expires_in_minutes}m)</span>
            <button
              type="button"
              className={styles.actionBtn}
              onClick={() => endImpersonateMutation.mutate(impersonateSession.session_id)}
              disabled={endImpersonateMutation.isPending}
            >
              End session
            </button>
          </div>
        )}
      </div>

      {/* Identity Header Card */}
      <div className={styles.card} style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', alignItems: 'flex-start' }}>
          <div style={{ width: 60, height: 60, borderRadius: 14, background: '#f5f3ff', border: '1px solid #ddd6fe', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 20, fontWeight: 800, flexShrink: 0 }}>
            {initials}
          </div>
          <div className={localStyles.headerIdentity}>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', wordBreak: 'break-word' }}>{u.full_name}</h1>
              <span className={`${styles.pill} ${styles.pillIndigo}`}>{u.role.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}</span>
              <span className={`${styles.pill} ${u.status === 'suspended' ? styles.pillRed : styles.pillGreen}`}>
                ● {capitalize(u.status)}
              </span>
              <span className={`${styles.pill} ${sub?.plan_key === 'individual_pro' ? styles.pillIndigo : styles.pillGray}`}>
                {formatPlanKey(sub?.plan_key)}
              </span>
              {u.account_type === 'direct' ? (
                <span className={`${styles.pill} ${styles.pillGray}`}>Direct Learner</span>
              ) : (
                <span className={`${styles.pill} ${styles.pillGray}`}>{u.institution_name || 'Institution'}</span>
              )}
            </div>
            <p style={{ margin: '4px 0 8px', fontSize: 13.5, color: '#475569', wordBreak: 'break-all' }}>{u.email}</p>
            <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12.5, color: '#64748b', fontWeight: 500 }}>
              <span>Joined {fmtDate(u.created_at)}</span>
              <span>Last login {fmtDate(u.last_login)}</span>
              {u.must_change_password && <span style={{ color: '#b45309', fontWeight: 600 }}>Password change pending</span>}
            </div>
            {u.status === 'suspended' && u.suspension_reason && (
              <div className={styles.alertError} style={{ marginTop: 10, marginBottom: 0 }}>
                <span>Suspended: {u.suspension_reason}{u.suspended_until ? ` · lifts ${fmtDate(u.suspended_until)}` : ''}</span>
              </div>
            )}
          </div>

          <div className={localStyles.headerActions}>
            {u.status === 'suspended' ? (
              <button type="button" className={styles.btnSecondary} onClick={() => activateMutation.mutate()} disabled={activateMutation.isPending}>
                <ShieldCheck size={14} /> Activate
              </button>
            ) : (
              <button
                type="button"
                className={styles.btnSecondary}
                style={{ background: '#fef2f2', color: '#b91c1c', borderColor: '#fecaca' }}
                disabled={suspendMutation.isPending || u.role === 'platform_admin'}
                onClick={async () => {
                  const reason = await promptDialog({
                    title: `Suspend ${u.full_name}?`,
                    label: 'Reason (required, audited)',
                    placeholder: 'Enter suspension reason…',
                    confirmLabel: 'Suspend',
                    danger: true,
                    required: true,
                  });
                  if (reason?.trim()) suspendMutation.mutate(reason.trim());
                }}
              >
                <ShieldOff size={14} /> Suspend
              </button>
            )}
            <button
              type="button"
              className={styles.btnSecondary}
              disabled={resetMutation.isPending || u.role === 'platform_admin'}
              onClick={async () => {
                if (await confirmDialog({
                  title: 'Reset user password?',
                  message: `Issue a temporary password for ${u.full_name}? Active sessions will be revoked.`,
                  confirmLabel: 'Reset password',
                  danger: true,
                })) resetMutation.mutate();
              }}
            >
              <KeyRound size={14} /> Reset password
            </button>
            <button
              type="button"
              className={styles.btnSecondary}
              disabled={forceLogoutMutation.isPending || u.role === 'platform_admin'}
              onClick={async () => {
                if (await confirmDialog({
                  title: 'Force logout?',
                  message: `End all active sessions for ${u.full_name}?`,
                  confirmLabel: 'Force logout',
                  danger: true,
                })) forceLogoutMutation.mutate();
              }}
            >
              <LogOut size={14} /> Force logout
            </button>
            <button
              type="button"
              className={styles.btnSecondary}
              disabled={u.role === 'platform_admin'}
              onClick={() => { setImpersonateReason(''); setImpersonateOpen(true); }}
            >
              <Eye size={14} /> Impersonate
            </button>
            <button type="button" className={styles.btnSecondary} onClick={() => exportMutation.mutate()} disabled={exportMutation.isPending}>
              <Download size={14} /> GDPR Export
            </button>
          </div>
        </div>

        {tempPassword && (
          <div style={{ marginTop: 14, display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', borderRadius: 10, background: '#fffbeb', border: '1px dashed #f59e0b' }}>
            <span style={{ fontSize: 12.5, fontWeight: 700, color: '#92400e' }}>Temp password (shown once):</span>
            <code style={{ fontSize: 14, fontWeight: 700, color: '#7c3aed' }}>{tempPassword}</code>
            <button
              type="button"
              className={styles.actionBtn}
              style={{ marginLeft: 'auto' }}
              onClick={() => { void navigator.clipboard.writeText(tempPassword); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
            >
              {copied ? <Check size={13} /> : <Copy size={13} />}
            </button>
          </div>
        )}
      </div>

      {/* KPI Strip */}
      <div className={styles.summaryGrid4}>
        <div className={styles.summaryCard}>
          <div className={styles.summaryIcon} style={{ background: '#fffbeb', color: '#d97706' }}><Zap size={18} /></div>
          <div>
            <p className={styles.summaryLabel}>XP & Level</p>
            <p className={styles.summaryValue}>{(lp?.total_xp ?? s.total_xp ?? 0).toLocaleString()}</p>
            <span style={{ fontSize: 12, color: '#64748b' }}>Lv {lp?.level ?? s.level ?? 1} · {lp?.level_name ?? s.level_name ?? 'Newcomer'}</span>
          </div>
        </div>
        <div className={styles.summaryCard}>
          <div className={styles.summaryIcon} style={{ background: '#ecfdf5', color: '#059669' }}><Flame size={18} /></div>
          <div>
            <p className={styles.summaryLabel}>Streak & Solves</p>
            <p className={styles.summaryValue}>{lp?.streak_days ?? 0}d</p>
            <span style={{ fontSize: 12, color: '#64748b' }}>{s.course_solves + s.practice_accepted} solved</span>
          </div>
        </div>
        <div className={styles.summaryCard}>
          <div className={styles.summaryIcon} style={{ background: '#f5f3ff', color: '#7c3aed' }}><Sparkles size={18} /></div>
          <div>
            <p className={styles.summaryLabel}>AI Usage (30d)</p>
            <p className={styles.summaryValue}>{(ai?.tokens ?? 0).toLocaleString()}</p>
            <span style={{ fontSize: 12, color: '#64748b' }}>{ai?.calls ?? 0} calls · ${(ai?.estimated_cost_usd ?? 0).toFixed(4)}</span>
          </div>
        </div>
        <div className={styles.summaryCard}>
          <div className={styles.summaryIcon} style={{ background: '#f1f5f9', color: '#334155' }}><Award size={18} /></div>
          <div>
            <p className={styles.summaryLabel}>Certificates</p>
            <p className={styles.summaryValue}>{data.certificates_count ?? 0}</p>
            <span style={{ fontSize: 12, color: '#64748b' }}>{(data.certificates_count ?? 0) === 1 ? '1 credential issued' : `${data.certificates_count ?? 0} credentials issued`}</span>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className={localStyles.tabsWrap}>
        <div className={`${styles.tabs} ${localStyles.userTabs}`}>
          {TABS.map((t) => (
            <button
              key={t.key}
              ref={(el) => { tabRefs.current[t.key] = el; }}
              type="button"
              className={`${styles.tab} ${localStyles.userTab} ${tab === t.key ? styles.tabActive : ''}`}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* TAB 1: Overview & Profile */}
      {tab === 'overview' && (
        <div style={{ display: 'grid', gap: 16 }}>
          <div className={styles.card}>
            <h2 style={{ margin: '0 0 14px', fontSize: 15, fontWeight: 700, color: '#0f172a' }}>Identity Summary</h2>
            <div className={localStyles.identityGrid}>
              <div className={localStyles.uuidCard}>
                <span className={styles.fieldLabel} style={{ marginBottom: 4 }}>User ID</span>
                <div className={localStyles.uuidRow}>
                  <code className={`${styles.code} ${localStyles.uuidText}`}>
                    {u.id}
                  </code>
                  <button
                    type="button"
                    className={styles.actionBtn}
                    onClick={() => {
                      void navigator.clipboard.writeText(u.id);
                      setCopiedId(true);
                      toast.success('User ID copied.');
                      setTimeout(() => setCopiedId(false), 1500);
                    }}
                    title="Copy User ID"
                    aria-label="Copy User ID"
                    style={{ padding: '5px 10px', flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: 5 }}
                  >
                    {copiedId ? <><Check size={12} /> Copied</> : <><Copy size={12} /> Copy</>}
                  </button>
                </div>
              </div>
              <div>
                <span className={styles.fieldLabel}>Account Type</span>
                <strong style={{ color: '#0f172a' }}>{u.account_type === 'direct' ? 'Direct Learner' : 'Institution Account'}</strong>
              </div>
              <div>
                <span className={styles.fieldLabel}>Current Plan</span>
                <strong style={{ color: '#7c3aed' }}>{formatPlanKey(sub?.plan_key)}</strong>
              </div>
              <div>
                <span className={styles.fieldLabel}>Public Profile</span>
                <strong style={{ color: '#0f172a' }}>{lp?.profile_public ? 'Public' : 'Hidden'}</strong>
              </div>
              <div>
                <span className={styles.fieldLabel}>Joined</span>
                <strong style={{ color: '#0f172a' }}>{fmtDate(u.created_at)}</strong>
              </div>
              <div>
                <span className={styles.fieldLabel}>Shared Playgrounds</span>
                <strong style={{ color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>{lp?.shared_playgrounds_count ?? 0}</strong>
              </div>
              <div>
                <span className={styles.fieldLabel}>Study Plans</span>
                <strong style={{ color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>{lp?.study_plans_completed ?? 0} / {lp?.study_plans_enrolled ?? 0} completed</strong>
              </div>
            </div>
          </div>

          <div className={styles.tableWrap}>
            <div style={{ padding: '14px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: 14, color: '#0f172a' }}>
              Activity Timeline (Audit Trail)
            </div>
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead><tr><th>Event</th><th>Source</th><th>Severity</th><th>When</th></tr></thead>
                <tbody>
                  {!activity && <tr><td colSpan={4} style={{ textAlign: 'center', color: '#64748b' }}>Loading timeline…</td></tr>}
                  {activity && activity.about_user.length === 0 && activity.by_user.length === 0 && (
                    <tr><td colSpan={4} style={{ textAlign: 'center', color: '#64748b' }}>No recorded activity events.</td></tr>
                  )}
                  {(activity?.about_user ?? []).map((a) => (
                    <tr key={`about-${a.id}`}>
                      <td><strong style={{ color: '#0f172a' }}>{a.action}</strong>{a.detail && <div style={{ fontSize: 12, color: '#64748b' }}>{a.detail}</div>}</td>
                      <td><span className={`${styles.pill} ${styles.pillIndigo}`}>Admin action</span></td>
                      <td><span className={`${styles.pill} ${a.severity === 'high' ? styles.pillRed : a.severity === 'medium' ? styles.pillAmber : styles.pillGray}`}>{capitalize(a.severity)}</span></td>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(a.created_at)}</td>
                    </tr>
                  ))}
                  {(activity?.by_user ?? []).map((a) => (
                    <tr key={`by-${a.id}`}>
                      <td><strong style={{ color: '#0f172a' }}>{a.action}</strong>{a.detail && <div style={{ fontSize: 12, color: '#64748b' }}>{a.detail}</div>}</td>
                      <td><span className={`${styles.pill} ${styles.pillGray}`}>By user</span></td>
                      <td><span className={`${styles.pill} ${a.severity === 'high' ? styles.pillRed : styles.pillGray}`}>{capitalize(a.severity)}</span></td>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(a.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Subscription & Plan */}
      {tab === 'subscription' && (
        <div className={localStyles.twoColGrid}>
          <div className={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
              <CreditCard size={18} color="#7c3aed" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Current Subscription</h2>
            </div>
            <div style={{ display: 'grid', gap: 10, fontSize: 13.5 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                <span style={{ color: '#475569' }}>Plan</span>
                <span className={`${styles.pill} ${sub?.plan_key === 'individual_pro' ? styles.pillIndigo : styles.pillGray}`}>{formatPlanKey(sub?.plan_key)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                <span style={{ color: '#475569' }}>Status</span>
                <span className={`${styles.pill} ${sub?.status === 'active' ? styles.pillGreen : styles.pillAmber}`}>{capitalize(sub?.status || 'active')}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                <span style={{ color: '#475569' }}>Billing cycle</span>
                <strong style={{ color: '#0f172a' }}>{capitalize(sub?.billing_cycle || 'monthly')}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                <span style={{ color: '#475569' }}>Expires / Period End</span>
                <strong style={{ color: '#0f172a' }}>{fmtDate(sub?.current_period_end)}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0' }}>
                <span style={{ color: '#475569' }}>Custom AI daily limit</span>
                <strong style={{ color: '#0f172a' }}>{sub?.custom_ai_daily_calls ?? 'Plan default'}</strong>
              </div>
            </div>
          </div>

          <div className={styles.card}>
            <h2 style={{ margin: '0 0 4px', fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Override Subscription</h2>
            <p style={{ margin: '0 0 14px', fontSize: 12.5, color: '#64748b' }}>Directly updates this user&apos;s subscription record (audited).</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                subMutation.mutate();
              }}
              style={{ display: 'grid', gap: 12 }}
            >
              <div>
                <label className={styles.fieldLabel} htmlFor="sub-plan">Plan key</label>
                <select id="sub-plan" className={styles.fieldInput} value={subPlanKey} onChange={(e) => setSubPlanKey(e.target.value)}>
                  <option value="individual_free">Free (individual_free)</option>
                  <option value="individual_pro">Pro (individual_pro)</option>
                  <option value="institution_managed">Institution Managed</option>
                </select>
              </div>
              <div className={localStyles.subFieldRow}>
                <div>
                  <label className={styles.fieldLabel} htmlFor="sub-status">Status</label>
                  <select id="sub-status" className={styles.fieldInput} value={subStatus} onChange={(e) => setSubStatus(e.target.value)}>
                    <option value="active">active</option>
                    <option value="trialing">trialing</option>
                    <option value="past_due">past_due</option>
                    <option value="cancelled">cancelled</option>
                  </select>
                </div>
                <div>
                  <label className={styles.fieldLabel} htmlFor="sub-cycle">Billing cycle</label>
                  <select id="sub-cycle" className={styles.fieldInput} value={subCycle} onChange={(e) => setSubCycle(e.target.value)}>
                    <option value="monthly">monthly</option>
                    <option value="yearly">yearly</option>
                  </select>
                </div>
              </div>
              <div>
                <label className={styles.fieldLabel} htmlFor="sub-ai">Custom AI daily calls (blank = default)</label>
                <input id="sub-ai" type="number" min={0} className={styles.fieldInput} value={subAiLimit} onChange={(e) => setSubAiLimit(e.target.value)} placeholder="e.g. 200" />
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: '#334155', fontWeight: 500 }}>
                <input type="checkbox" checked={subAutoRenew} onChange={(e) => setSubAutoRenew(e.target.checked)} />
                Enable auto-renew
              </label>
              <div>
                <button type="submit" className={styles.btnPrimary} disabled={subMutation.isPending}>
                  {subMutation.isPending && <Loader2 size={14} className="spin" />}
                  Save subscription override
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* TAB 3: Learning Progress & Certificates */}
      {tab === 'learning' && (
        <div style={{ display: 'grid', gap: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ fontSize: 13.5, color: '#475569' }}>
              Enrolled courses, problem submissions, and issued certificates.
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <Link href="/admin/certificates" className={styles.btnSecondary} style={{ textDecoration: 'none' }}>
                <ExternalLink size={14} /> Certificates registry
              </Link>
              <button type="button" className={styles.btnPrimary} onClick={() => setCertOpen(true)}>
                <Award size={14} /> Issue Certificate
              </button>
            </div>
          </div>

          <div className={styles.tableWrap}>
            <div style={{ padding: '12px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: 14, color: '#0f172a' }}>
              Course Progress
            </div>
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead><tr><th>Course</th><th>Completion</th><th>XP</th><th>Cert Eligible</th></tr></thead>
                <tbody>
                  {!progress && <tr><td colSpan={4} style={{ textAlign: 'center', color: '#64748b' }}>Loading courses…</td></tr>}
                  {progress && progress.courses.courses.length === 0 && (
                    <tr><td colSpan={4} style={{ textAlign: 'center', color: '#64748b' }}>No course enrollments yet.</td></tr>
                  )}
                  {progress?.courses.courses.map((c) => (
                    <tr key={c.id}>
                      <td style={{ fontWeight: 700, color: '#0f172a' }}>{c.title}</td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <div style={{ width: 100, height: 6, borderRadius: 99, background: '#e2e8f0', overflow: 'hidden' }}>
                            <div style={{ width: `${Math.min(100, c.completion_pct)}%`, height: '100%', background: '#7c3aed' }} />
                          </div>
                          <span style={{ fontSize: 12.5, fontWeight: 600 }}>{c.completion_pct}%</span>
                        </div>
                      </td>
                      <td>{c.xp_earned}</td>
                      <td>{c.cert_eligible ? <span className={`${styles.pill} ${styles.pillGreen}`}>Eligible</span> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className={styles.tableWrap}>
            <div style={{ padding: '12px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: 14, color: '#0f172a' }}>
              Recent Practice Submissions
            </div>
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead><tr><th>Problem</th><th>Language</th><th>Status</th><th>Cases</th><th>When</th></tr></thead>
                <tbody>
                  {!attempts && <tr><td colSpan={5} style={{ textAlign: 'center', color: '#64748b' }}>Loading submissions…</td></tr>}
                  {attempts && attempts.practice_submissions.items.length === 0 && (
                    <tr><td colSpan={5} style={{ textAlign: 'center', color: '#64748b' }}>No practice submissions yet.</td></tr>
                  )}
                  {attempts?.practice_submissions.items.map((a) => (
                    <tr key={a.id}>
                      <td style={{ fontWeight: 600, color: '#0f172a' }}>{a.problem_title || 'Problem'}</td>
                      <td><code className={styles.code}>{a.language}</code></td>
                      <td><span className={`${styles.pill} ${a.status === 'Accepted' ? styles.pillGreen : a.status === 'Wrong Answer' ? styles.pillAmber : styles.pillRed}`}>{a.status}</span></td>
                      <td>{a.passed ?? '—'}/{a.total_cases ?? '—'}</td>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(a.submitted_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className={styles.tableWrap}>
            <div style={{ padding: '12px 16px', borderBottom: '1px solid #e2e8f0', fontWeight: 700, fontSize: 14, color: '#0f172a' }}>
              Certificates
            </div>
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead><tr><th>Course</th><th>Certificate ID</th></tr></thead>
                <tbody>
                  {!grades && <tr><td colSpan={2} style={{ textAlign: 'center', color: '#64748b' }}>Loading certificates…</td></tr>}
                  {grades && grades.certificates.length === 0 && (
                    <tr><td colSpan={2} style={{ textAlign: 'center', color: '#64748b' }}>No certificates issued yet.</td></tr>
                  )}
                  {grades?.certificates.map((c) => (
                    <tr key={c.course_id}>
                      <td style={{ fontWeight: 700, color: '#0f172a' }}>{c.course_title || c.course_id}</td>
                      <td>
                        {c.certificate_id ? (
                          <Link href={`/verify/${encodeURIComponent(c.certificate_id)}`} style={{ color: '#7c3aed', fontWeight: 600, fontSize: 12.5 }}>
                            {c.certificate_id}
                          </Link>
                        ) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: Gamification & Moderation */}
      {tab === 'moderation' && (
        <div className={localStyles.twoColGrid}>
          {/* Adjust XP */}
          <div className={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
              <Zap size={17} color="#d97706" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Adjust XP</h2>
            </div>
            <p style={{ margin: '0 0 12px', fontSize: 12.5, color: '#64748b' }}>
              Current balance: <strong style={{ color: '#0f172a' }}>{(lp?.total_xp ?? s.total_xp ?? 0).toLocaleString()} XP</strong>. Use a negative value to deduct XP.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!parseInt(xpDelta, 10)) { toast.error('Delta must be a non-zero integer.'); return; }
                xpMutation.mutate();
              }}
              style={{ display: 'grid', gap: 10 }}
            >
              <div>
                <label className={styles.fieldLabel} htmlFor="xp-delta">XP Delta</label>
                <input id="xp-delta" type="number" className={styles.fieldInput} value={xpDelta} onChange={(e) => setXpDelta(e.target.value)} required />
              </div>
              <div>
                <label className={styles.fieldLabel} htmlFor="xp-reason">Reason (required, audited)</label>
                <input id="xp-reason" className={styles.fieldInput} value={xpReason} onChange={(e) => setXpReason(e.target.value)} placeholder="Contest reward, correction, etc." required />
              </div>
              <button type="submit" className={styles.btnPrimary} disabled={xpMutation.isPending || !xpReason.trim()}>
                {xpMutation.isPending && <Loader2 size={14} className="spin" />} Apply XP adjustment
              </button>
            </form>
          </div>

          {/* Grant / Revoke Badge */}
          <div className={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
              <Trophy size={17} color="#7c3aed" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Grant / Revoke Badge</h2>
            </div>
            <div style={{ display: 'grid', gap: 10 }}>
              <div>
                <label className={styles.fieldLabel} htmlFor="badge-id">Badge ID / slug</label>
                <input id="badge-id" className={styles.fieldInput} value={badgeId} onChange={(e) => setBadgeId(e.target.value)} placeholder="e.g. streak-30" />
              </div>
              <div>
                <label className={styles.fieldLabel} htmlFor="badge-reason">Reason</label>
                <input id="badge-reason" className={styles.fieldInput} value={badgeReason} onChange={(e) => setBadgeReason(e.target.value)} placeholder="Optional audit note" />
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={styles.btnPrimary}
                  disabled={!badgeId.trim() || badgeMutation.isPending}
                  onClick={() => badgeMutation.mutate('grant')}
                >
                  Grant badge
                </button>
                <button
                  type="button"
                  className={styles.btnDanger}
                  disabled={!badgeId.trim() || badgeMutation.isPending}
                  onClick={() => badgeMutation.mutate('revoke')}
                >
                  Revoke badge
                </button>
              </div>
              {lp && lp.badges.length > 0 && (
                <div style={{ marginTop: 8, paddingTop: 10, borderTop: '1px solid #f1f5f9' }}>
                  <span className={styles.fieldLabel}>Earned Badges ({lp.badges.length})</span>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {lp.badges.map((b) => (
                      <span key={b.badge_id} className={`${styles.pill} ${styles.pillIndigo}`}>{b.badge_id}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Moderation Controls */}
          <div className={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
              <CheckCircle2 size={17} color="#059669" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Moderation Controls</h2>
            </div>
            <div style={{ display: 'grid', gap: 12 }}>
              <div className={localStyles.modControlRow}>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>Public Leaderboard / Showcase</div>
                  <div style={{ fontSize: 12, color: '#64748b' }}>Currently {lp?.profile_public ? 'visible' : 'hidden'}</div>
                </div>
                <button
                  type="button"
                  className={styles.btnSecondary}
                  disabled={moderationMutation.isPending}
                  onClick={() => moderationMutation.mutate({ profile_public: !(lp?.profile_public ?? false) })}
                >
                  {lp?.profile_public ? 'Hide profile' : 'Make public'}
                </button>
              </div>
              <div className={localStyles.modControlRow}>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>Shared Playgrounds</div>
                  <div style={{ fontSize: 12, color: '#64748b' }}>{lp?.shared_playgrounds_count ?? 0} publicly shared</div>
                </div>
                <button
                  type="button"
                  className={styles.btnSecondary}
                  disabled={moderationMutation.isPending || !(lp?.shared_playgrounds_count)}
                  onClick={() => moderationMutation.mutate({ unshare_playgrounds: true })}
                >
                  Unshare all
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Impersonate Confirmation Modal */}
      {impersonateOpen && (
        <div className={styles.modalBackdrop} onClick={() => !impersonateMutation.isPending && setImpersonateOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2 className={styles.modalTitle}>Start audited impersonation</h2>
                <p className={styles.modalSubtitle}>
                  Opens a read-only server-audited session for {u.full_name} without storing credentials in browser storage.
                </p>
              </div>
              <button type="button" className={styles.actionBtn} onClick={() => setImpersonateOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <label className={styles.fieldLabel} htmlFor="imp-reason">Audit reason (required)</label>
            <textarea
              id="imp-reason"
              className={styles.fieldInput}
              rows={3}
              value={impersonateReason}
              onChange={(e) => setImpersonateReason(e.target.value)}
              placeholder="Support ticket #, bug investigation, etc."
            />
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 18 }}>
              <button type="button" className={styles.btnSecondary} onClick={() => setImpersonateOpen(false)}>Cancel</button>
              <button
                type="button"
                className={styles.btnPrimary}
                disabled={impersonateMutation.isPending || !impersonateReason.trim()}
                onClick={() => impersonateMutation.mutate(impersonateReason.trim())}
              >
                {impersonateMutation.isPending ? <Loader2 size={14} className="spin" /> : <Eye size={14} />}
                Start session
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Quick Issue Certificate Modal */}
      {certOpen && (
        <div className={styles.modalBackdrop} onClick={() => !issueCertMutation.isPending && setCertOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2 className={styles.modalTitle}>Issue Certificate</h2>
                <p className={styles.modalSubtitle}>Award a verified credential to {u.full_name}.</p>
              </div>
              <button type="button" className={styles.actionBtn} onClick={() => setCertOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!certTitle.trim()) return;
                issueCertMutation.mutate();
              }}
              style={{ display: 'grid', gap: 12 }}
            >
              <div>
                <label className={styles.fieldLabel} htmlFor="cert-title">Course / Credential Title</label>
                <input id="cert-title" className={styles.fieldInput} value={certTitle} onChange={(e) => setCertTitle(e.target.value)} placeholder="e.g. Python Mastery" required />
              </div>
              <div>
                <label className={styles.fieldLabel} htmlFor="cert-track">Track Type</label>
                <select id="cert-track" className={styles.fieldInput} value={certTrack} onChange={(e) => setCertTrack(e.target.value as 'course' | 'study_plan' | 'contest' | 'manual')}>
                  <option value="manual">Manual</option>
                  <option value="course">Course</option>
                  <option value="study_plan">Study Plan</option>
                  <option value="contest">Contest</option>
                </select>
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setCertOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={issueCertMutation.isPending || !certTitle.trim()}>
                  {issueCertMutation.isPending ? <Loader2 size={14} className="spin" /> : <GraduationCap size={14} />}
                  Issue certificate
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
