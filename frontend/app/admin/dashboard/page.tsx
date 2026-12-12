'use client';

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  Building2,
  Users,
  IndianRupee,
  Brain,
  LifeBuoy,
  Clock,
  Activity,
  Database,
  Server,
  Radio,
  Cpu,
  AlertCircle,
  RefreshCw,
  ChevronRight,
  CheckCircle2,
  Plus,
  Layers,
  UserRoundCog,
  CreditCard,
  ShieldCheck,
  Award,
  BarChart3,
  Settings,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { adminService, adminOpsService } from '@/services/admin.service';
import styles from './page.module.css';

const INR_PER_USD = 83;

function formatInr(amount: number): string {
  const digits = Math.abs(amount) > 0 && Math.abs(amount) < 10 ? 2 : 0;
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount);
}

function formatInrFromUsd(usdAmount: number): string {
  return formatInr((Number(usdAmount) || 0) * INR_PER_USD);
}

function healthStatusText(value: unknown): string {
  if (value == null) return 'unknown';
  if (typeof value === 'string') return value.replace(/_/g, ' ');
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (typeof value === 'object') {
    const obj = value as Record<string, unknown>;
    if (typeof obj.status === 'string') return obj.status.replace(/_/g, ' ');
    if (typeof obj.state === 'string') return obj.state.replace(/_/g, ' ');
    if (obj.ok === true) return 'ok';
    if (obj.ok === false) return 'down';
    if (obj.configured === false) return 'not configured';
  }
  return 'unknown';
}

function healthTone(value?: unknown): 'ok' | 'warn' | 'neutral' | 'down' {
  const v = healthStatusText(value).replace(/_/g, ' ').trim().toLowerCase();
  if (v === 'ok' || v === 'healthy' || v === 'online' || v === 'connected' || v === 'up' || v === 'configured') return 'ok';
  if (v === 'unconfigured' || v === 'not configured' || v === 'disabled' || v === 'unknown') return 'neutral';
  if (v === 'degraded' || v === 'warning' || v === 'fallback' || v === 'paused' || v === 'pending') return 'warn';
  return 'down';
}

export default function AdminDashboardPage() {
  const router = useRouter();
  const [instFilter, setInstFilter] = useState<'all' | 'active' | 'inactive'>('all');

  const dashQuery = useQuery({
    queryKey: ['admin', 'dashboard'],
    queryFn: () => adminService.getDashboard(),
    staleTime: 30_000,
  });

  const healthQuery = useQuery({
    queryKey: ['admin', 'health'],
    queryFn: () => adminService.getHealth(),
    staleTime: 30_000,
    retry: 1,
  });

  const unitEconQuery = useQuery({
    queryKey: ['admin', 'unit-economics', 30],
    queryFn: () => adminOpsService.getUnitEconomics({ days: 30 }),
    staleTime: 60_000,
    retry: 1,
  });

  const supportQuery = useQuery({
    queryKey: ['admin', 'support-counts'],
    queryFn: () => adminService.listSupportTickets({ status: 'open' }),
    staleTime: 30_000,
    retry: 1,
  });

  const indReqsQuery = useQuery({
    queryKey: ['admin', 'individual-plan-requests', 'pending'],
    queryFn: () => adminOpsService.getIndividualPlanRequests({ status: 'pending' }),
    staleTime: 30_000,
    retry: 1,
  });

  const pendingInstsQuery = useQuery({
    queryKey: ['admin', 'pending-institutions'],
    queryFn: async () => {
      const res = (await adminService.getPendingInstitutions()) as { institutions?: unknown[]; pending?: unknown[] };
      return res;
    },
    staleTime: 30_000,
    retry: 1,
  });

  const aiUsageQuery = useQuery({
    queryKey: ['admin', 'ai-usage-cross', 30],
    queryFn: () => adminService.getAiUsageCrossInstitution(30),
    staleTime: 60_000,
    retry: 1,
  });

  const dash = dashQuery.data;
  const isRefreshing =
    dashQuery.isFetching ||
    healthQuery.isFetching ||
    unitEconQuery.isFetching ||
    supportQuery.isFetching;

  const refetchAll = () => {
    dashQuery.refetch();
    healthQuery.refetch();
    unitEconQuery.refetch();
    supportQuery.refetch();
    indReqsQuery.refetch();
    pendingInstsQuery.refetch();
    aiUsageQuery.refetch();
  };

  const aiTotals30d = useMemo(() => {
    const insts = aiUsageQuery.data?.institutions || [];
    const unscoped = aiUsageQuery.data?.platform_unscoped;
    const calls = insts.reduce((s, r) => s + (r.calls || 0), 0) + (unscoped?.calls || 0);
    const cost = insts.reduce((s, r) => s + (r.cost_usd || 0), 0) + (unscoped?.cost_usd || 0);
    return { calls, cost };
  }, [aiUsageQuery.data]);

  const directUsersCount = (dash?.users?.by_role as Record<string, number> | undefined)?.platform_user ?? dash?.users?.by_role?.individual ?? 0;
  const openTicketsCount =
    (supportQuery.data?.counts?.open ?? 0) + (supportQuery.data?.counts?.in_progress ?? 0);

  const queueCounts = useMemo(() => {
    const userChange = dash?.pending_approvals?.user_change_requests ?? 0;
    const planReqs = dash?.pending_approvals?.plan_requests ?? 0;
    const indReqs =
      indReqsQuery.data?.counts?.pending ??
      indReqsQuery.data?.requests?.length ??
      0;
    const envReqs = dash?.pending_approvals?.environments ?? 0;
    const pendingOnboarding =
      pendingInstsQuery.data?.institutions?.length ??
      pendingInstsQuery.data?.pending?.length ??
      0;
    const total = userChange + planReqs + indReqs + envReqs + pendingOnboarding;
    return { userChange, planReqs, indReqs, envReqs, pendingOnboarding, total };
  }, [dash, indReqsQuery.data, pendingInstsQuery.data]);

  const filteredInstitutions = useMemo(() => {
    const list = dash?.recent_institutions || [];
    if (instFilter === 'active') return list.filter((i) => i.is_active);
    if (instFilter === 'inactive') return list.filter((i) => !i.is_active);
    return list;
  }, [dash?.recent_institutions, instFilter]);

  const healthMap = (healthQuery.data?.health || {}) as Record<string, unknown>;
  const healthItems = useMemo(() => {
    const dbVal = healthStatusText(healthMap.database ?? healthMap.db ?? (healthQuery.isError ? 'down' : 'ok'));
    const redisVal = healthStatusText(healthMap.redis ?? healthMap.cache ?? 'offline');
    const execVal = healthStatusText(healthMap.execution ?? healthMap.docker_runner ?? 'disabled');
    const aiVal = healthStatusText(healthMap.ai_gateway ?? healthMap.groq ?? healthMap.ai ?? 'ok');
    const livekitVal = healthStatusText(healthMap.livekit ?? healthMap.realtime ?? 'not configured');
    const activeSessions = dash?.live_sessions?.active ?? 0;
    return [
      { label: 'Database', value: dbVal, tone: healthTone(dbVal), Icon: Database, detail: 'Primary store' },
      { label: 'Redis Cache', value: redisVal, tone: healthTone(redisVal), Icon: Server, detail: 'Queue & cache' },
      { label: 'Execution Engine', value: execVal, tone: healthTone(execVal), Icon: Cpu, detail: 'Code runner' },
      { label: 'AI Gateway', value: aiVal, tone: healthTone(aiVal), Icon: Cpu, detail: '4-provider failover' },
      { label: 'LiveKit RTC', value: livekitVal, tone: healthTone(livekitVal), Icon: Radio, detail: 'Audio/video rooms' },
      { label: 'Active Sessions', value: `${activeSessions} live`, tone: activeSessions > 0 ? 'ok' : 'neutral', Icon: Activity, detail: `${dash?.live_sessions?.scheduled_today ?? 0} scheduled today` },
    ];
  }, [healthMap, healthQuery.isError, dash?.live_sessions]);

  if (dashQuery.isLoading) {
    return (
      <AdminShell activePage="Dashboard">
        <RouteSkeleton label="Loading platform dashboard…" variant="dashboard" />
      </AdminShell>
    );
  }

  return (
    <AdminShell activePage="Dashboard">
      <div className={styles.page}>
        {/* ── Header Row (single h1) ── */}
        <div className={styles.headerRow}>
          <div>
            <h1 className={styles.title}>Platform Control Center</h1>
            <p className={styles.subtitle}>
              Real-time overview of institutions, direct learners, revenue, AI spend, and governance queues.
            </p>
          </div>
          <div className={styles.headerActions}>
            <button
              type="button"
              className={styles.btnSecondary}
              onClick={refetchAll}
              disabled={isRefreshing}
            >
              <RefreshCw size={14} className={isRefreshing ? styles.spin : ''} />
              <span>{isRefreshing ? 'Refreshing…' : 'Refresh'}</span>
            </button>
            <button
              type="button"
              className={styles.btnPrimary}
              onClick={() => router.push('/admin/institutions')}
            >
              <Plus size={15} strokeWidth={2.2} />
              <span>Register Institution</span>
            </button>
          </div>
        </div>

        {/* ── Error Banner ── */}
        {dashQuery.isError && (
          <div className={styles.errorBanner} role="alert">
            <div className={styles.errorText}>
              <AlertCircle size={16} />
              <span>Unable to load live platform dashboard metrics. Please try again.</span>
            </div>
            <button type="button" className={styles.retryBtn} onClick={refetchAll}>
              Retry
            </button>
          </div>
        )}

        {/* ── 6 Executive KPI Cards ── */}
        <section className={styles.kpiGrid} aria-label="Executive KPIs">
          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/institutions')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>Active Institutions</span>
              <span className={`${styles.kpiIcon} ${styles.iconIndigo}`}><Building2 size={16} /></span>
            </div>
            <div className={styles.kpiValue}>
              {dash?.institutions?.active ?? 0}
              <span className={styles.kpiDenom} style={{ marginLeft: 4 }}>/ {dash?.institutions?.total ?? 0}</span>
            </div>
            <p className={styles.kpiMeta}>
              {(() => {
                const n = dash?.institutions?.inactive ?? Math.max(0, (dash?.institutions?.total ?? 0) - (dash?.institutions?.active ?? 0));
                return (
                  <>
                    {n > 0 ? <AlertCircle size={12} style={{ color: '#d97706', flexShrink: 0 }} /> : <CheckCircle2 size={12} className={styles.metaOk} />}
                    <span>{n} inactive {n === 1 ? 'tenant' : 'tenants'}</span>
                  </>
                );
              })()}
            </p>
          </button>

          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/users?role=individual')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>Direct Individual Users</span>
              <span className={`${styles.kpiIcon} ${styles.iconEmerald}`}><Users size={16} /></span>
            </div>
            <div className={styles.kpiValue}>{directUsersCount.toLocaleString()}</div>
            <p className={styles.kpiMeta}>
              <span>{dash?.users?.total?.toLocaleString() ?? 0} total users platform-wide</span>
            </p>
          </button>

          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/billing')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>Total Run Rate (Est. MRR · INR)</span>
              <span className={`${styles.kpiIcon} ${styles.iconViolet}`}><IndianRupee size={16} /></span>
            </div>
            <div className={styles.kpiValue}>
              {unitEconQuery.data
                ? formatInr(unitEconQuery.data.mrr_inr ?? unitEconQuery.data.assigned_plan_mrr_inr)
                : '—'}
            </div>
            <p className={styles.kpiMeta}>
              <span>
                {unitEconQuery.data
                  ? (() => {
                      const billedCount = unitEconQuery.data.billed_institutions ?? 0;
                      const totalMrr = Number(unitEconQuery.data.mrr_inr ?? 0);
                      const instMrr = Number(unitEconQuery.data.assigned_plan_mrr_inr ?? totalMrr);
                      const indivMrr = Math.max(0, totalMrr - instMrr);
                      const totalInst = dash?.institutions?.total ?? billedCount;
                      const breakdown = indivMrr > 0
                        ? `${billedCount}/${totalInst} paid inst + ${formatInr(indivMrr)} indiv`
                        : `${billedCount}/${totalInst} paid inst`;
                      return `${breakdown} · ${formatInr(unitEconQuery.data.invoiced_paid_inr_window ?? 0)} invoiced (${unitEconQuery.data.window_days}d)`;
                    })()
                  : 'Revenue summary unavailable'}
              </span>
            </p>
          </button>

          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/analytics?tab=ai')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>30d AI Spend &amp; Calls (INR)</span>
              <span className={`${styles.kpiIcon} ${styles.iconSky}`}><Brain size={16} /></span>
            </div>
            <div className={styles.kpiValue}>
              {unitEconQuery.data
                ? formatInrFromUsd(unitEconQuery.data.ai_cost_usd_window)
                : formatInrFromUsd(aiTotals30d.cost)}
            </div>
            <p className={styles.kpiMeta}>
              <span>{aiTotals30d.calls.toLocaleString()} calls in last 30 days</span>
            </p>
          </button>

          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/support')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>Open Support Tickets</span>
              <span className={`${styles.kpiIcon} ${styles.iconAmber}`}><LifeBuoy size={16} /></span>
            </div>
            <div className={styles.kpiValue}>{openTicketsCount}</div>
            <p className={styles.kpiMeta}>
              <span>{supportQuery.data?.counts?.urgent_open ?? 0} urgent requiring attention</span>
            </p>
          </button>

          <button type="button" className={styles.kpiCard} onClick={() => router.push('/admin/approvals')}>
            <div className={styles.kpiTop}>
              <span className={styles.kpiLabel}>Pending Approvals</span>
              <span className={`${styles.kpiIcon} ${styles.iconRose}`}><Clock size={16} /></span>
            </div>
            <div className={styles.kpiValue}>{queueCounts.total}</div>
            <p className={styles.kpiMeta}>
              <span>Across 5 governance queues</span>
            </p>
          </button>
        </section>

        {/* ── Live Platform Health Strip ── */}
        <section className={styles.healthStrip} aria-label="Live Platform Health">
          <div className={styles.healthTitle}>
            <ShieldCheck size={15} className={styles.healthTitleIcon} />
            <span>Live Platform Health</span>
          </div>
          <div className={styles.healthItems}>
            {healthItems.map((item) => {
              const Icon = item.Icon;
              return (
                <button
                  key={item.label}
                  type="button"
                  className={styles.healthPill}
                  onClick={() => router.push('/admin/monitoring')}
                >
                  <span className={`${styles.statusDot} ${styles[`dot_${item.tone}`]}`} />
                  <Icon size={13} className={styles.healthItemIcon} />
                  <span className={styles.healthItemLabel}>{item.label}</span>
                  <span className={styles.healthItemVal}>{item.value}</span>
                </button>
              );
            })}
          </div>
        </section>

        {/* ── Middle Grid: Unified Action Queue + Recent Institutions ── */}
        <div className={styles.mainGrid}>
          {/* Unified Action Queue */}
          <section className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h2 className={styles.cardTitle}>Unified Action Queue</h2>
                <p className={styles.cardSub}>Items waiting for Platform Admin review</p>
              </div>
              <button
                type="button"
                className={styles.linkBtn}
                onClick={() => router.push('/admin/approvals')}
              >
                Open Approvals <ChevronRight size={14} />
              </button>
            </div>

            <div className={styles.queueList}>
              {[
                {
                  label: 'User Role & Transfer Requests',
                  count: queueCounts.userChange,
                  route: '/admin/approvals?tab=users',
                  desc: 'Cross-tenant transfers & role changes',
                  Icon: UserRoundCog,
                },
                {
                  label: 'Institution Plan Requests',
                  count: queueCounts.planReqs,
                  route: '/admin/billing?tab=requests',
                  desc: 'Upgrades, downgrades & renewals',
                  Icon: CreditCard,
                },
                {
                  label: 'Individual Plan Requests',
                  count: queueCounts.indReqs,
                  route: '/admin/billing?tab=individual-requests',
                  desc: 'Direct learner Pro subscription upgrades',
                  Icon: Users,
                },
                {
                  label: 'Environment Profile Approvals',
                  count: queueCounts.envReqs,
                  route: '/admin/environments?status=pending',
                  desc: 'Custom Docker images awaiting review',
                  Icon: Layers,
                },
                {
                  label: 'Pending Institution Onboarding',
                  count: queueCounts.pendingOnboarding,
                  route: '/admin/institutions?onboarding_status=pending',
                  desc: 'New tenant checklists to activate',
                  Icon: Building2,
                },
              ].map((q) => {
                const Icon = q.Icon;
                return (
                  <button
                    key={q.label}
                    type="button"
                    className={styles.queueRow}
                    onClick={() => router.push(q.route)}
                  >
                    <span className={styles.queueIcon}>
                      <Icon size={15} />
                    </span>
                    <span className={styles.queueText}>
                      <span className={styles.queueLabel}>{q.label}</span>
                      <span className={styles.queueDesc}>{q.desc}</span>
                    </span>
                    <span className={`${styles.queueCount} ${q.count > 0 ? styles.queueCountActive : ''}`}>
                      {q.count}
                    </span>
                    <ChevronRight size={14} className={styles.rowArrow} />
                  </button>
                );
              })}
            </div>
          </section>

          {/* Recent Institutions */}
          <section className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h2 className={styles.cardTitle}>Recent Institutions</h2>
                <p className={styles.cardSub}>Latest tenants onboarded on NexLab</p>
              </div>
              <div className={styles.filterPills}>
                {(['all', 'active', 'inactive'] as const).map((f) => (
                  <button
                    key={f}
                    type="button"
                    className={`${styles.filterPill} ${instFilter === f ? styles.filterPillActive : ''}`}
                    onClick={() => setInstFilter(f)}
                  >
                    {f[0].toUpperCase() + f.slice(1)}
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.instList}>
              {filteredInstitutions.length === 0 ? (
                <p className={styles.emptyText}>No {instFilter} institutions in recent activity.</p>
              ) : (
                filteredInstitutions.map((inst) => (
                  <button
                    key={inst.id}
                    type="button"
                    className={styles.instRow}
                    onClick={() => router.push(`/admin/institutions/${inst.id}`)}
                  >
                    <div className={styles.instInfo}>
                      <span className={styles.instName}>{inst.name}</span>
                      <span className={styles.instMeta}>
                        {inst.code} · {inst.plan.toUpperCase()}
                      </span>
                    </div>
                    <span
                      className={`${styles.statusBadge} ${inst.is_active ? styles.badgeActive : styles.badgeInactive}`}
                    >
                      {inst.is_active ? 'Active' : 'Inactive'}
                    </span>
                    <ChevronRight size={14} className={styles.rowArrow} />
                  </button>
                ))
              )}
            </div>

            <div className={styles.cardFooter}>
              <button
                type="button"
                className={styles.linkBtn}
                onClick={() => router.push('/admin/institutions')}
              >
                View all institutions <ChevronRight size={14} />
              </button>
            </div>
          </section>
        </div>

        {/* ── Quick Actions ── */}
        <section className={styles.card}>
          <div className={styles.cardHeader}>
            <div>
              <h2 className={styles.cardTitle}>Quick Actions</h2>
              <p className={styles.cardSub}>Jump directly to high-frequency Platform Admin operations</p>
            </div>
          </div>

          <div className={styles.quickGrid}>
            {[
              { label: 'Platform Analytics', desc: 'Growth, MRR, benchmarks & AI telemetry', route: '/admin/analytics', Icon: BarChart3 },
              { label: 'Billing & Plans', desc: 'Invoices, plans & gateway settings', route: '/admin/billing', Icon: CreditCard },
              { label: 'Certificates', desc: 'Issue, revoke & manage templates', route: '/admin/certificates', Icon: Award },
              { label: 'System Monitoring', desc: 'Health, jobs & live sessions ops', route: '/admin/monitoring', Icon: Activity },
              { label: 'Support Desk', desc: 'Triage institution & learner tickets', route: '/admin/support', Icon: LifeBuoy },
              { label: 'Platform Settings', desc: 'Feature flags & global config', route: '/admin/settings', Icon: Settings },
            ].map((action) => {
              const Icon = action.Icon;
              return (
                <button
                  key={action.label}
                  type="button"
                  className={styles.quickTile}
                  onClick={() => router.push(action.route)}
                >
                  <span className={styles.quickTileIcon}>
                    <Icon size={16} />
                  </span>
                  <span className={styles.quickTileBody}>
                    <span className={styles.quickTileTitle}>{action.label}</span>
                    <span className={styles.quickTileDesc}>{action.desc}</span>
                  </span>
                  <ChevronRight size={14} className={styles.rowArrow} />
                </button>
              );
            })}
          </div>
        </section>
      </div>
    </AdminShell>
  );
}
