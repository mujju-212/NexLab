'use client';

import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  ComposedChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import {
  TrendingUp,
  IndianRupee,
  Building2,
  Brain,
  RefreshCw,
  Download,
  AlertCircle,
  ArrowUpDown,
  ChevronRight,
  Users,
  Activity,
  Cpu,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import {
  adminService,
  adminGrowthService,
  adminOpsService,
  downloadAdminBlob,
  type InstitutionBenchmarkRow,
} from '@/services/admin.service';
import styles from './page.module.css';

type TabId = 'growth' | 'revenue' | 'benchmark' | 'ai';
type PeriodDays = 7 | 30 | 90;
type SortKey = 'health_score' | 'students' | 'seats_pct' | 'ai_quota_pct' | 'active_sessions' | 'open_tickets';

const PERIODS: { days: PeriodDays; label: string }[] = [
  { days: 7, label: '7d' },
  { days: 30, label: '30d' },
  { days: 90, label: '90d' },
];

const PIE_COLORS = ['#7c3aed', '#10b981', '#a78bfa', '#f59e0b', '#5b21b6', '#64748b'];

const INR_PER_USD = 83;

function formatInr(n: number): string {
  const digits = Math.abs(n) > 0 && Math.abs(n) < 10 ? 2 : 0;
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

function formatInrFromUsd(usd: number): string {
  return formatInr((Number(usd) || 0) * INR_PER_USD);
}

const fmtNum = (v: number | null | undefined, d = 1, fallback = '—') =>
  v == null || !Number.isFinite(Number(v)) ? fallback : Number(v).toFixed(d);

function shortDate(d: string): string {
  if (!d) return '';
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return d.slice(5);
  return dt.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function AdminAnalyticsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialTab = (searchParams.get('tab') as TabId) || 'growth';
  const [activeTab, setActiveTab] = useState<TabId>(
    ['growth', 'revenue', 'benchmark', 'ai'].includes(initialTab) ? initialTab : 'growth',
  );
  const tabBarRef = useRef<HTMLElement | null>(null);
  const tabBtnRefs = useRef<Record<TabId, HTMLButtonElement | null>>({
    growth: null,
    revenue: null,
    benchmark: null,
    ai: null,
  });
  const [days, setDays] = useState<PeriodDays>(30);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>('health_score');
  const [sortAsc, setSortAsc] = useState(false);

  const overviewQuery = useQuery({
    queryKey: ['admin', 'analytics', 'overview', days],
    queryFn: () => adminService.getAnalyticsOverview(days),
    staleTime: 60_000,
  });

  const hasLoaded = Boolean(overviewQuery.data) || !overviewQuery.isLoading;

  useEffect(() => {
    if (!hasLoaded) return;
    const frame = window.requestAnimationFrame(() => {
      const container = tabBarRef.current;
      const el = tabBtnRefs.current[activeTab];
      if (!container || !el) return;
      const cRect = container.getBoundingClientRect();
      const eRect = el.getBoundingClientRect();
      const targetLeft =
        container.scrollLeft + (eRect.left - cRect.left) - (cRect.width - eRect.width) / 2;
      container.scrollLeft = Math.max(0, targetLeft);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activeTab, hasLoaded]);

  const sessionsTrendQuery = useQuery({
    queryKey: ['admin', 'analytics', 'sessions-trend', days],
    queryFn: () => adminService.getSessionsTrend(days),
    staleTime: 60_000,
  });

  const groqTrendQuery = useQuery({
    queryKey: ['admin', 'analytics', 'groq-trend', days],
    queryFn: () => adminService.getGroqTrend(days),
    staleTime: 60_000,
  });

  const platformUsersQuery = useQuery({
    queryKey: ['admin', 'analytics', 'platform-users', days],
    queryFn: () => adminGrowthService.getPlatformUsers(days),
    enabled: activeTab === 'growth',
    staleTime: 60_000,
  });

  const funnelQuery = useQuery({
    queryKey: ['admin', 'analytics', 'funnel', days],
    queryFn: () => adminGrowthService.getFunnel(Math.max(days, 30)),
    enabled: activeTab === 'growth',
    staleTime: 60_000,
  });

  const cohortsQuery = useQuery({
    queryKey: ['admin', 'analytics', 'cohorts', 8],
    queryFn: () => adminGrowthService.getCohorts(8),
    enabled: activeTab === 'growth',
    staleTime: 60_000,
  });

  const unitEconQuery = useQuery({
    queryKey: ['admin', 'analytics', 'unit-economics', days],
    queryFn: () => adminOpsService.getUnitEconomics({ days }),
    staleTime: 60_000,
  });

  const benchmarkQuery = useQuery({
    queryKey: ['admin', 'analytics', 'benchmark', days],
    queryFn: () => adminOpsService.getInstitutionBenchmark({ days }),
    enabled: activeTab === 'benchmark',
    staleTime: 60_000,
  });

  const aiCrossQuery = useQuery({
    queryKey: ['admin', 'analytics', 'ai-cross', days],
    queryFn: () => adminService.getAiUsageCrossInstitution(days),
    enabled: activeTab === 'ai',
    staleTime: 60_000,
  });

  const aiUsersQuery = useQuery({
    queryKey: ['admin', 'analytics', 'ai-users', days],
    queryFn: () => adminOpsService.getAIUsageByUsers({ days, limit: 12 }),
    enabled: activeTab === 'ai',
    staleTime: 60_000,
  });

  const aiPricingQuery = useQuery({
    queryKey: ['admin', 'analytics', 'ai-pricing'],
    queryFn: () => adminOpsService.getAIPricing(),
    staleTime: 120_000,
  });

  const isRefreshing =
    overviewQuery.isFetching ||
    sessionsTrendQuery.isFetching ||
    cohortsQuery.isFetching ||
    unitEconQuery.isFetching ||
    benchmarkQuery.isFetching ||
    aiCrossQuery.isFetching;

  const refetchAll = () => {
    overviewQuery.refetch();
    sessionsTrendQuery.refetch();
    groqTrendQuery.refetch();
    platformUsersQuery.refetch();
    funnelQuery.refetch();
    cohortsQuery.refetch();
    unitEconQuery.refetch();
    benchmarkQuery.refetch();
    aiCrossQuery.refetch();
    aiUsersQuery.refetch();
    aiPricingQuery.refetch();
  };

  const handleExport = async (report: 'users' | 'activity') => {
    setExportError(null);
    setExporting(report);
    try {
      await downloadAdminBlob(`/admin/analytics/export?report=${report}`, `nexlab-${report}-${days}d.csv`);
    } catch {
      setExportError(`Failed to export ${report} CSV. Please verify your session and try again.`);
    } finally {
      setExporting(null);
    }
  };

  const handleTabChange = (tab: TabId) => {
    setActiveTab(tab);
    const params = new URLSearchParams(searchParams.toString());
    params.set('tab', tab);
    router.replace(`/admin/analytics?${params.toString()}`, { scroll: false });
  };

  // ── Derived Chart Data ──
  const dauGrowthSeries = useMemo(() => {
    const dau = platformUsersQuery.data?.dau || [];
    const growth = platformUsersQuery.data?.growth || [];
    const map = new Map<string, { date: string; label: string; dau: number; signups: number }>();
    for (const pt of dau) {
      map.set(pt.date, { date: pt.date, label: shortDate(pt.date), dau: pt.count, signups: 0 });
    }
    for (const pt of growth) {
      const existing = map.get(pt.date) || { date: pt.date, label: shortDate(pt.date), dau: 0, signups: 0 };
      existing.signups = pt.count;
      map.set(pt.date, existing);
    }
    return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
  }, [platformUsersQuery.data]);

  const learnerMixData = useMemo(() => {
    const total = overviewQuery.data?.total_users ?? 0;
    const direct = platformUsersQuery.data?.total ?? 0;
    const institutional = Math.max(0, total - direct);
    return [
      { name: 'Institutional', value: institutional },
      { name: 'Direct Individual', value: direct },
    ].filter((d) => d.value > 0);
  }, [overviewQuery.data, platformUsersQuery.data]);

  const sessionChartSeries = useMemo(() => {
    return (sessionsTrendQuery.data || []).map((pt) => ({
      date: pt.date,
      label: shortDate(pt.date),
      sessions: pt.sessions,
    }));
  }, [sessionsTrendQuery.data]);

  const planMixSeries = useMemo(() => {
    const mix = unitEconQuery.data?.plan_mix || {};
    return Object.entries(mix).map(([plan, count]) => ({
      name: plan.charAt(0).toUpperCase() + plan.slice(1),
      value: count,
    }));
  }, [unitEconQuery.data]);

  const marginComparisonSeries = useMemo(() => {
    const econ = unitEconQuery.data;
    if (!econ) return [];
    return [
      { metric: 'MRR (INR)', amount: Math.round((econ.mrr_inr ?? econ.mrr_usd * INR_PER_USD) * 100) / 100 },
      { metric: 'AI Cost / mo', amount: Math.round(econ.ai_cost_usd_monthly_run_rate * INR_PER_USD * 100) / 100 },
      { metric: 'Est. Gross Margin', amount: Math.round(econ.estimated_gross_margin_usd * INR_PER_USD * 100) / 100 },
    ];
  }, [unitEconQuery.data]);

  const sortedBenchmarks = useMemo(() => {
    const rows: InstitutionBenchmarkRow[] = [...(benchmarkQuery.data?.institutions || [])];
    rows.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return sortAsc ? av - bv : bv - av;
    });
    return rows;
  }, [benchmarkQuery.data, sortKey, sortAsc]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc((p) => !p);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  const groqSeries = useMemo(() => {
    return (groqTrendQuery.data || []).map((pt) => ({
      date: pt.date,
      label: shortDate(pt.date),
      calls: pt.total,
    }));
  }, [groqTrendQuery.data]);

  const aiFeatureSeries = useMemo(() => {
    const tally = new Map<string, number>();
    for (const inst of aiCrossQuery.data?.institutions || []) {
      for (const [feat, cnt] of Object.entries(inst.by_feature || {})) {
        tally.set(feat, (tally.get(feat) || 0) + cnt);
      }
    }
    if (aiCrossQuery.data?.platform_unscoped?.by_feature) {
      for (const [feat, cnt] of Object.entries(aiCrossQuery.data.platform_unscoped.by_feature)) {
        tally.set(feat, (tally.get(feat) || 0) + cnt);
      }
    }
    return Array.from(tally.entries())
      .map(([feature, calls]) => ({ feature, calls }))
      .sort((a, b) => b.calls - a.calls)
      .slice(0, 8);
  }, [aiCrossQuery.data]);

  const topAiInsts = useMemo(() => {
    return [...(aiCrossQuery.data?.institutions || [])]
      .sort((a, b) => b.cost_usd - a.cost_usd)
      .slice(0, 8);
  }, [aiCrossQuery.data]);

  if (overviewQuery.isLoading && !overviewQuery.data) {
    return (
      <AdminShell activePage="Platform Analytics">
        <RouteSkeleton label="Loading platform analytics…" variant="dashboard" />
      </AdminShell>
    );
  }

  return (
    <AdminShell activePage="Platform Analytics">
      <div className={styles.page}>
        {/* ── Header & Toolbar ── */}
        <div className={styles.headerRow}>
          <div>
            <h1 className={styles.title}>Platform Analytics</h1>
            <p className={styles.subtitle}>
              Growth, unit economics, cross-tenant health benchmarking, and AI telemetry.
            </p>
          </div>
          <div className={styles.controls}>
            <div className={styles.periodGroup} role="tablist" aria-label="Time period">
              {PERIODS.map((p) => (
                <button
                  key={p.days}
                  type="button"
                  role="tab"
                  aria-selected={days === p.days}
                  className={`${styles.periodBtn} ${days === p.days ? styles.periodBtnActive : ''}`}
                  onClick={() => setDays(p.days)}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <button type="button" className={styles.btnSecondary} onClick={refetchAll} disabled={isRefreshing}>
              <RefreshCw size={14} className={isRefreshing ? styles.spin : ''} />
              <span>Refresh</span>
            </button>
            <div className={styles.exportGroup}>
              <button
                type="button"
                className={styles.btnSecondary}
                onClick={() => handleExport('users')}
                disabled={exporting !== null}
              >
                <Download size={14} />
                <span>{exporting === 'users' ? 'Exporting…' : 'Users CSV'}</span>
              </button>
              <button
                type="button"
                className={styles.btnSecondary}
                onClick={() => handleExport('activity')}
                disabled={exporting !== null}
              >
                <Download size={14} />
                <span>{exporting === 'activity' ? 'Exporting…' : 'Activity CSV'}</span>
              </button>
            </div>
          </div>
        </div>

        {(overviewQuery.isError || exportError) && (
          <div className={styles.errorBanner} role="alert">
            <span className={styles.errorText}>
              <AlertCircle size={15} />
              {exportError || 'Some analytics widgets failed to load. Click Refresh to retry.'}
            </span>
            <button type="button" className={styles.retryBtn} onClick={() => { setExportError(null); refetchAll(); }}>
              Retry
            </button>
          </div>
        )}

        {/* ── 4 Tabs ── */}
        <div className={styles.tabBarWrap}>
          <nav ref={tabBarRef} className={styles.tabBar} aria-label="Analytics tabs">
            {[
              { id: 'growth' as TabId, label: 'Growth & Engagement', Icon: TrendingUp },
              { id: 'revenue' as TabId, label: 'Revenue & Unit Economics', Icon: IndianRupee },
              { id: 'benchmark' as TabId, label: 'Institution Benchmarking', Icon: Building2 },
              { id: 'ai' as TabId, label: 'AI & Execution Telemetry', Icon: Brain },
            ].map(({ id, label, Icon }) => (
              <button
                key={id}
                ref={(el) => {
                  tabBtnRefs.current[id] = el;
                }}
                type="button"
                className={`${styles.tabBtn} ${activeTab === id ? styles.tabBtnActive : ''}`}
                onClick={() => handleTabChange(id)}
              >
                <Icon size={15} />
                <span>{label}</span>
              </button>
            ))}
          </nav>
        </div>

        {/* ══ TAB 1: Growth & Engagement ══ */}
        {activeTab === 'growth' && (
          <div className={styles.tabContent}>
            <div className={styles.kpiRow4}>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Total Users</span>
                <span className={styles.kpiValue}>{overviewQuery.data?.total_users?.toLocaleString() ?? '—'}</span>
                <span className={styles.kpiMeta}>
                  <Users size={12} /> +{overviewQuery.data?.new_users ?? 0} in {days}d
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Direct Learners</span>
                <span className={styles.kpiValue}>{platformUsersQuery.data?.total?.toLocaleString() ?? '—'}</span>
                <span className={styles.kpiMeta}>
                  {platformUsersQuery.data?.active ?? 0} active in window
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Lab Sessions ({days}d)</span>
                <span className={styles.kpiValue}>{overviewQuery.data?.sessions_in_period?.toLocaleString() ?? '—'}</span>
                <span className={styles.kpiMeta}>
                  <Activity size={12} /> {overviewQuery.data?.total_sessions?.toLocaleString() ?? 0} cumulative
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Active Institutions</span>
                <span className={styles.kpiValue}>{overviewQuery.data?.active_institutions ?? '—'}</span>
                <span className={styles.kpiMeta}>Across all paid &amp; free tiers</span>
              </div>
            </div>

            <div className={styles.chartGrid2}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>DAU &amp; New Signups Trend</h2>
                    <p className={styles.cardSub}>Daily active direct learners vs. new registrations ({days}d)</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {dauGrowthSeries.length === 0 || dauGrowthSeries.every((pt) => pt.dau === 0 && pt.signups === 0) ? (
                    <div className={styles.emptyStateBox}>
                      <Activity size={24} color="#94a3b8" />
                      {(overviewQuery.data?.sessions_in_period ?? 0) > 0 ||
                      (overviewQuery.data?.new_users ?? 0) > 0 ||
                      (platformUsersQuery.data?.active ?? 0) > 0 ? (
                        <>
                          <p className={styles.emptyStateTitle}>No daily direct-learner activity yet</p>
                          <p className={styles.emptyStateDesc}>
                            This {days}-day series tracks daily direct-learner activity and signups. Platform totals still show{' '}
                            {overviewQuery.data?.sessions_in_period ?? 0}{' '}
                            {(overviewQuery.data?.sessions_in_period ?? 0) === 1 ? 'lab session' : 'lab sessions'},{' '}
                            {overviewQuery.data?.new_users ?? 0} new{' '}
                            {(overviewQuery.data?.new_users ?? 0) === 1 ? 'user' : 'users'}, and{' '}
                            {platformUsersQuery.data?.active ?? 0} active direct{' '}
                            {(platformUsersQuery.data?.active ?? 0) === 1 ? 'learner' : 'learners'} in the window.
                          </p>
                        </>
                      ) : (
                        <>
                          <p className={styles.emptyStateTitle}>No activity recorded in this window</p>
                          <p className={styles.emptyStateDesc}>
                            No daily direct-learner activity or new signups were recorded over the selected {days}-day period.
                          </p>
                        </>
                      )}
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height={260}>
                      <ComposedChart data={dauGrowthSeries}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                        <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Area type="monotone" dataKey="dau" name="DAU" stroke="#7c3aed" fill="#f5f3ff" strokeWidth={2} />
                        <Line type="monotone" dataKey="signups" name="New Signups" stroke="#059669" strokeWidth={2} dot={false} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Institutional vs. Direct Learners</h2>
                    <p className={styles.cardSub}>Account distribution across NexLab</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {learnerMixData.length === 0 ? (
                    <p className={styles.emptyChart}>No user distribution data available.</p>
                  ) : (
                    <div className={styles.donutWrap}>
                      <ResponsiveContainer width="100%" height={260}>
                        <PieChart>
                          <Pie
                            data={learnerMixData}
                            dataKey="value"
                            nameKey="name"
                            cx="50%"
                            cy="50%"
                            innerRadius={62}
                            outerRadius={95}
                            paddingAngle={3}
                          >
                            {learnerMixData.map((_, idx) => (
                              <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                            ))}
                          </Pie>
                          <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                          <Legend wrapperStyle={{ fontSize: 12 }} />
                        </PieChart>
                      </ResponsiveContainer>
                      <div className={styles.donutCenter}>
                        <span className={styles.donutTotal}>
                          {learnerMixData.reduce((sum, d) => sum + d.value, 0).toLocaleString()}
                        </span>
                        <span className={styles.donutLabel}>Total</span>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className={styles.chartGrid2}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Lab Session Activity</h2>
                    <p className={styles.cardSub}>Daily lab sessions across all institutions ({days}d)</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {sessionChartSeries.length === 0 ? (
                    <p className={styles.emptyChart}>No sessions recorded in this period.</p>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <AreaChart data={sessionChartSeries}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                        <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                        <Area type="monotone" dataKey="sessions" name="Sessions" stroke="#7c3aed" fill="#f5f3ff" strokeWidth={2} />
                      </AreaChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Acquisition Funnel</h2>
                    <p className={styles.cardSub}>Signup-to-activation conversion stages</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {!funnelQuery.data?.stages?.length ? (
                    <p className={styles.emptyChart}>Funnel metrics unavailable.</p>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={funnelQuery.data.stages} layout="vertical" margin={{ left: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis type="category" dataKey="label" width={110} tick={{ fontSize: 11, fill: '#334155' }} />
                        <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                        <Bar dataKey="count" name="Users" fill="#7c3aed" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>
            </div>

            {/* Weekly Retention Cohorts Heatmap */}
            <div className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Weekly Retention Cohorts</h2>
                  <p className={styles.cardSub}>
                    Percentage of each weekly signup cohort returning in subsequent weeks (Week 0 = signup week)
                  </p>
                </div>
                <span className={styles.pillCount}>{cohortsQuery.data?.weeks ?? 8} weeks</span>
              </div>
              {cohortsQuery.isLoading ? (
                <p className={styles.emptyChart} style={{ padding: '24px 0' }}>Loading cohort retention matrix…</p>
              ) : !cohortsQuery.data?.cohorts?.length ? (
                <div className={styles.emptyStateBox}>
                  <Users size={22} color="#94a3b8" />
                  <p className={styles.emptyStateTitle}>No cohort data yet</p>
                  <p className={styles.emptyStateDesc}>Weekly signup cohorts appear once users register and return over time.</p>
                </div>
              ) : (
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Cohort Week</th>
                        <th>Size</th>
                        {Array.from({ length: cohortsQuery.data.weeks }, (_, wk) => (
                          <th key={wk} style={{ textAlign: 'center' }}>W{wk}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {cohortsQuery.data.cohorts.map((row) => (
                        <tr key={row.cohort}>
                          <td style={{ whiteSpace: 'nowrap', fontWeight: 600 }}>{shortDate(row.cohort)}</td>
                          <td style={{ fontWeight: 700 }}>{row.size.toLocaleString()}</td>
                          {Array.from({ length: cohortsQuery.data.weeks }, (_, wk) => {
                            const cell = row.cells.find((c) => c.week === wk);
                            if (!cell) {
                              return <td key={wk} />;
                            }
                            const pct = cell.pct;
                            const bg =
                              pct == null
                                ? '#f8fafc'
                                : pct >= 60
                                  ? '#7c3aed'
                                  : pct >= 35
                                    ? '#a78bfa'
                                    : pct >= 15
                                      ? '#ddd6fe'
                                      : pct > 0
                                        ? '#f5f3ff'
                                        : '#f1f5f9';
                            const color = pct != null && pct >= 35 ? '#ffffff' : pct != null && pct > 0 ? '#5b21b6' : '#64748b';
                            return (
                              <td key={wk} style={{ padding: '6px 6px' }}>
                                <div
                                  className={styles.cohortCell}
                                  style={{ background: bg, color }}
                                  title={`${cell.count} of ${row.size} active in Week ${wk}`}
                                >
                                  {pct == null ? '—' : `${Math.round(pct)}%`}
                                </div>
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ══ TAB 2: Revenue & Unit Economics ══ */}
        {activeTab === 'revenue' && (
          <div className={styles.tabContent}>
            <div className={styles.kpiRow4}>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Assigned Plan Run Rate (Est. MRR)</span>
                <span className={styles.kpiValue}>
                  {unitEconQuery.data
                    ? formatInr(unitEconQuery.data.assigned_plan_mrr_inr ?? unitEconQuery.data.mrr_inr)
                    : '—'}
                </span>
                <span className={styles.kpiMeta}>
                  {unitEconQuery.data
                    ? `${unitEconQuery.data.billed_institutions ?? 0} assigned paid ${(unitEconQuery.data.billed_institutions ?? 0) === 1 ? 'plan' : 'plans'} · INR`
                    : 'INR'}
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Invoiced Collected ({days}d)</span>
                <span className={styles.kpiValue}>
                  {unitEconQuery.data
                    ? formatInr(unitEconQuery.data.invoiced_paid_inr_window ?? 0)
                    : '—'}
                </span>
                <span className={styles.kpiMeta}>
                  {unitEconQuery.data
                    ? `Est. ARR ${formatInr(unitEconQuery.data.assigned_plan_arr_inr ?? unitEconQuery.data.arr_inr)} INR`
                    : 'Annualized run rate (INR)'}
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>AI Cost Run Rate / mo (INR)</span>
                <span className={styles.kpiValue}>
                  {unitEconQuery.data ? formatInrFromUsd(unitEconQuery.data.ai_cost_usd_monthly_run_rate) : '—'}
                </span>
                <span className={styles.kpiMeta}>
                  {unitEconQuery.data ? `${formatInrFromUsd(unitEconQuery.data.ai_cost_usd_window)} in ${days}d` : 'Based on usage ledger (INR)'}
                </span>
              </div>
              <div className={styles.kpiCard}>
                <span className={styles.kpiLabel}>Est. Run-Rate Less AI Cost</span>
                <span className={styles.kpiValue}>
                  {unitEconQuery.data?.estimated_gross_margin_pct != null && Number.isFinite(Number(unitEconQuery.data.estimated_gross_margin_pct))
                    ? `${fmtNum(unitEconQuery.data.estimated_gross_margin_pct, 1)}%`
                    : '—'}
                </span>
                <span className={styles.kpiMeta}>
                  {unitEconQuery.data ? `${formatInrFromUsd(unitEconQuery.data.estimated_gross_margin_usd)} net / mo` : 'Run rate minus AI cost (INR)'}
                </span>
              </div>
            </div>

            {unitEconQuery.data?.currency_note && (
              <p className={styles.noteBar}>{unitEconQuery.data.currency_note}</p>
            )}

            <div className={styles.chartGrid2}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Tenant Plan Mix</h2>
                    <p className={styles.cardSub}>Active institutions by subscription tier</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {planMixSeries.length === 0 ? (
                    <p className={styles.emptyChart}>No plan mix data available.</p>
                  ) : (
                    <div className={styles.donutWrap}>
                      <ResponsiveContainer width="100%" height={260}>
                        <PieChart>
                          <Pie
                            data={planMixSeries}
                            dataKey="value"
                            nameKey="name"
                            cx="50%"
                            cy="50%"
                            innerRadius={56}
                            outerRadius={92}
                            paddingAngle={3}
                          >
                            {planMixSeries.map((_, idx) => (
                              <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                            ))}
                          </Pie>
                          <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                          <Legend wrapperStyle={{ fontSize: 12 }} />
                        </PieChart>
                      </ResponsiveContainer>
                      <div className={styles.donutCenter}>
                        <span className={styles.donutTotal}>
                          {planMixSeries.reduce((sum, d) => sum + d.value, 0).toLocaleString()}
                        </span>
                        <span className={styles.donutLabel}>
                          {planMixSeries.reduce((sum, d) => sum + d.value, 0) === 1 ? 'Tenant' : 'Tenants'}
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>AI Cost vs. Revenue Margin (INR)</h2>
                    <p className={styles.cardSub}>Monthly run-rate comparison in INR for platform sustainability</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {marginComparisonSeries.length === 0 ? (
                    <p className={styles.emptyChart}>No unit economics data available.</p>
                  ) : (
                    <ResponsiveContainer width="100%" height={260}>
                      <BarChart data={marginComparisonSeries}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="metric" tick={{ fontSize: 11, fill: '#334155' }} />
                        <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                        <Tooltip
                          formatter={(val: number) => formatInr(val)}
                          contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }}
                        />
                        <Bar dataKey="amount" name="INR" radius={[6, 6, 0, 0]}>
                          <Cell fill="#7c3aed" />
                          <Cell fill="#e11d48" />
                          <Cell fill="#059669" />
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ══ TAB 3: Institution Benchmarking ══ */}
        {activeTab === 'benchmark' && (
          <div className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h2 className={styles.cardTitle}>Cross-Tenant Institution Benchmarking</h2>
                <p className={styles.cardSub}>
                  Click any column header to sort. Health Score (0–100) factors seats, sessions, AI adoption, and open tickets.
                </p>
              </div>
              <span className={styles.pillCount}>
                {sortedBenchmarks.length} {sortedBenchmarks.length === 1 ? 'tenant' : 'tenants'}
              </span>
            </div>

            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Institution</th>
                    <th>Plan</th>
                    <th>
                      <button type="button" className={styles.sortBtn} onClick={() => toggleSort('seats_pct')}>
                        Seats % <ArrowUpDown size={12} />
                      </button>
                    </th>
                    <th>
                      <button type="button" className={styles.sortBtn} onClick={() => toggleSort('ai_quota_pct')}>
                        AI Quota % <ArrowUpDown size={12} />
                      </button>
                    </th>
                    <th>
                      <button type="button" className={styles.sortBtn} onClick={() => toggleSort('active_sessions')}>
                        Active Sessions <ArrowUpDown size={12} />
                      </button>
                    </th>
                    <th>
                      <button type="button" className={styles.sortBtn} onClick={() => toggleSort('open_tickets')}>
                        Open Tickets <ArrowUpDown size={12} />
                      </button>
                    </th>
                    <th>
                      <button type="button" className={styles.sortBtn} onClick={() => toggleSort('health_score')}>
                        Health Score <ArrowUpDown size={12} />
                      </button>
                    </th>
                    <th>Churn Risk</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {sortedBenchmarks.length === 0 ? (
                    <tr>
                      <td colSpan={9} className={styles.emptyCell}>
                        No institution benchmarking data found for this period.
                      </td>
                    </tr>
                  ) : (
                    sortedBenchmarks.map((row) => (
                      <tr key={row.institution_id}>
                        <td>
                          <div className={styles.tenantCell}>
                            <span className={styles.tenantName}>{row.name}</span>
                            <span className={styles.tenantCode}>{row.code}</span>
                          </div>
                        </td>
                        <td>
                          <span className={styles.planTag}>{row.plan}</span>
                        </td>
                        <td>
                          {row.seats_pct != null && Number.isFinite(Number(row.seats_pct)) ? `${fmtNum(row.seats_pct, 0)}%` : '—'}{' '}
                          <span className={styles.mutedSmall}>
                            ({row.students}/{row.seat_limit})
                          </span>
                        </td>
                        <td>{row.ai_quota_pct != null && Number.isFinite(Number(row.ai_quota_pct)) ? `${fmtNum(row.ai_quota_pct, 0)}%` : '—'}</td>
                        <td>{row.active_sessions}</td>
                        <td>
                          <span className={row.open_tickets > 0 ? styles.warnNum : ''}>{row.open_tickets}</span>
                        </td>
                        <td>
                          <div className={styles.healthBarCell}>
                            <div className={styles.healthTrack}>
                              <div
                                className={styles.healthFill}
                                style={{
                                  width: `${Math.max(2, Math.min(100, row.health_score))}%`,
                                  background:
                                    row.health_score >= 70
                                      ? '#10b981'
                                      : row.health_score >= 45
                                        ? '#f59e0b'
                                        : '#ef4444',
                                }}
                              />
                            </div>
                            <span className={styles.healthNum}>{row.health_score}</span>
                          </div>
                        </td>
                        <td>
                          <span className={`${styles.riskPill} ${styles[`risk_${row.churn_risk}`]}`}>
                            {row.churn_risk}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className={styles.rowLinkBtn}
                            onClick={() => router.push(`/admin/institutions/${row.institution_id}`)}
                          >
                            View <ChevronRight size={13} />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* ══ TAB 4: AI & Execution Telemetry ══ */}
        {activeTab === 'ai' && (
          <div className={styles.tabContent}>
            <div className={styles.chartGrid2}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>AI Calls Trend ({days}d)</h2>
                    <p className={styles.cardSub}>Daily volume served across the AI gateway</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {groqSeries.length === 0 ? (
                    <div className={styles.emptyStateBox}>
                      <Brain size={24} color="#94a3b8" />
                      <p className={styles.emptyStateTitle}>No AI call volume recorded</p>
                      <p className={styles.emptyStateDesc}>
                        Daily gateway requests will appear here once institutions or direct learners invoke AI features over the selected {days}-day window.
                      </p>
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={groqSeries}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                        <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                        <Bar dataKey="calls" name="AI Calls" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Usage by Feature</h2>
                    <p className={styles.cardSub}>Top AI capabilities driving token consumption</p>
                  </div>
                </div>
                <div className={styles.chartWrap}>
                  {aiFeatureSeries.length === 0 ? (
                    <div className={styles.emptyStateBox}>
                      <Cpu size={24} color="#94a3b8" />
                      <p className={styles.emptyStateTitle}>No feature breakdown yet</p>
                      <p className={styles.emptyStateDesc}>
                        Token consumption by AI capability (e.g., tutoring, grading, code review) populates automatically as calls are logged.
                      </p>
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={aiFeatureSeries} layout="vertical" margin={{ left: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis type="category" dataKey="feature" width={110} tick={{ fontSize: 11, fill: '#334155' }} />
                        <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12 }} />
                        <Bar dataKey="calls" name="Calls" fill="#7c3aed" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>
            </div>

            <div className={styles.chartGrid2}>
              {/* Top Institutional Consumers */}
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Top Institutional AI Consumers</h2>
                    <p className={styles.cardSub}>Cost, calls, failure rate &amp; average latency ({days}d)</p>
                  </div>
                </div>
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Institution</th>
                        <th>Calls</th>
                        <th>Latency</th>
                        <th>Fail %</th>
                        <th>Cost (INR)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {topAiInsts.length === 0 ? (
                        <tr>
                          <td colSpan={5} className={styles.emptyCell}>No institutional AI consumption yet.</td>
                        </tr>
                      ) : (
                        topAiInsts.map((inst) => (
                          <tr key={inst.institution_id}>
                            <td>
                              <button
                                type="button"
                                className={styles.tenantLink}
                                onClick={() => router.push(`/admin/institutions/${inst.institution_id}`)}
                              >
                                {inst.name}
                              </button>
                            </td>
                            <td>{inst.calls.toLocaleString()}</td>
                            <td>{inst.avg_latency_ms ? `${Math.round(inst.avg_latency_ms)} ms` : '—'}</td>
                            <td>{inst.failure_rate_pct != null && Number.isFinite(Number(inst.failure_rate_pct)) ? `${fmtNum(inst.failure_rate_pct, 1)}%` : '—'}</td>
                            <td>{formatInrFromUsd(inst.cost_usd)}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Top Individual / Direct AI Consumers */}
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Top Individual &amp; User AI Consumers</h2>
                    <p className={styles.cardSub}>Highest-volume users across tenants &amp; direct learners</p>
                  </div>
                </div>
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>User</th>
                        <th>Scope</th>
                        <th>Calls</th>
                        <th>Tokens</th>
                        <th>Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {!aiUsersQuery.data?.users?.length ? (
                        <tr>
                          <td colSpan={5} className={styles.emptyCell}>No per-user AI telemetry available yet.</td>
                        </tr>
                      ) : (
                        aiUsersQuery.data.users.map((u) => (
                          <tr key={u.user_id}>
                            <td>
                              <button
                                type="button"
                                className={styles.tenantLink}
                                onClick={() => router.push(`/admin/users/${u.user_id}`)}
                              >
                                {u.full_name || u.email || u.user_id.slice(0, 8)}
                              </button>
                            </td>
                            <td className={styles.mutedSmall}>{u.institution_name || u.account_type || 'Direct'}</td>
                            <td>{u.calls.toLocaleString()}</td>
                            <td>{u.tokens.toLocaleString()}</td>
                            <td>{formatInrFromUsd(u.cost_usd)}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {/* Model Pricing Table */}
            <div className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>
                    <Cpu size={15} style={{ verticalAlign: 'middle', marginRight: 6, color: '#7c3aed' }} />
                    Provider &amp; Model Pricing Ledger
                  </h2>
                  <p className={styles.cardSub}>Active unit rates used to compute estimated AI spend</p>
                </div>
              </div>
              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Provider</th>
                      <th>Model</th>
                      <th>Input / 1M tokens</th>
                      <th>Output / 1M tokens</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {!aiPricingQuery.data?.pricing?.length ? (
                      <tr>
                        <td colSpan={5} className={styles.emptyCell}>No custom AI pricing entries configured.</td>
                      </tr>
                    ) : (
                      aiPricingQuery.data.pricing.map((p) => (
                        <tr key={p.id}>
                          <td style={{ fontWeight: 600, textTransform: 'capitalize' }}>{p.provider}</td>
                          <td style={{ fontFamily: 'var(--font-mono)', fontSize: 12 }}>{p.model}</td>
                          <td>{p.input_cost_per_1m_usd != null && Number.isFinite(Number(p.input_cost_per_1m_usd)) ? `₹${(Number(p.input_cost_per_1m_usd) * INR_PER_USD).toFixed(2)}` : '—'}</td>
                          <td>{p.output_cost_per_1m_usd != null && Number.isFinite(Number(p.output_cost_per_1m_usd)) ? `₹${(Number(p.output_cost_per_1m_usd) * INR_PER_USD).toFixed(2)}` : '—'}</td>
                          <td>
                            <span className={`${styles.riskPill} ${p.is_active !== false ? styles.risk_low : styles.risk_medium}`}>
                              {p.is_active !== false ? 'Active' : 'Inactive'}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminShell>
  );
}


export default function AdminAnalyticsPage() {
  return (
    <Suspense fallback={<div style={{ padding: 32, color: '#64748b' }}>Loading platform analytics…</div>}>
      <AdminAnalyticsContent />
    </Suspense>
  );
}
