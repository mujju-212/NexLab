'use client';

import { useMemo, useState, type KeyboardEvent } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import dynamic from 'next/dynamic';
import { useQuery } from '@tanstack/react-query';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { institutionService } from '@/services/institution.service';
import { useAuthStore } from '@/store/auth-store';
import { SkeletonBlock, SkeletonKpiRow, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { getGreetingName } from '@/lib/name-utils';
import {
  Users, GraduationCap, BookOpen, Layers, Radio, Calendar,
  CalendarPlus, UserPlus, UsersRound, BarChart2, Settings,
  ShieldCheck, CheckCircle2, Clock, AlertCircle, ArrowRight, ChevronRight,
  Rocket, Database, Sparkles, RefreshCw, Filter
} from 'lucide-react';
import styles from './page.module.css';

const DashboardCharts = dynamic(() => import('./DashboardCharts'), {
  ssr: false,
  loading: () => (
    <>
      <div className={styles.chartCard} style={{ minHeight: 280, gap: 14 }} aria-busy="true">
        <SkeletonBlock width="52%" height="18px" />
        <SkeletonBlock width="38%" height="12px" />
        <SkeletonBlock width="100%" height="190px" borderRadius="12px" />
      </div>
      <div className={styles.chartCard} style={{ minHeight: 280, gap: 14 }} aria-busy="true">
        <SkeletonBlock width="46%" height="18px" />
        <SkeletonBlock width="44%" height="12px" />
        <SkeletonBlock width="100%" height="190px" borderRadius="12px" />
      </div>
    </>
  ),
});

export default function InstitutionDashboardPage() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [departmentId, setDepartmentId] = useState<string>('');

  const { data, isPending: loading, isFetching, isError, refetch } = useQuery({
    queryKey: ['institution', 'dashboard', departmentId],
    queryFn: () => institutionService.getDashboard(departmentId || undefined),
    enabled: !user?.must_change_password,
  });

  const onActivate = (href: string) => (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      router.push(href);
    }
  };

  const greeting = useMemo(() => {
    const h = new Date().getHours();
    return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  }, []);

  const formattedDate = useMemo(() => {
    return new Intl.DateTimeFormat('en-US', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric'
    }).format(new Date());
  }, []);

  const institutionTitle = data?.institution_name || user?.institution_name || 'Institution';
  const departments = data?.departments || [];
  const stats = data?.stats;

  const deptParam = departmentId ? `&department_id=${encodeURIComponent(departmentId)}` : '';

  const formatGrowth = (growth?: string, delta?: string, value?: number) => {
    if (!growth || growth === '0%') return undefined;
    if (growth === '+100%' && value !== undefined && delta === `+${value} this month`) {
      return undefined;
    }
    return growth;
  };

  const KPI_CARDS = [
    {
      id: 'students',
      label: 'Total Students',
      value: stats?.students ?? 0,
      growth: formatGrowth(stats?.students_growth, stats?.students_delta, stats?.students),
      delta: stats?.students_delta ?? (stats?.students === 0 ? 'No students enrolled' : '0 this month'),
      Icon: GraduationCap,
      color: '#4f46e5',
      bg: '#eef2ff',
      href: `/institution/users?role=student${deptParam}`,
    },
    {
      id: 'instructors',
      label: 'Total Instructors',
      value: stats?.instructors ?? 0,
      growth: formatGrowth(stats?.instructors_growth, stats?.instructors_delta, stats?.instructors),
      delta: stats?.instructors_delta ?? (stats?.instructors === 0 ? 'No instructors yet' : '0 this month'),
      Icon: Users,
      color: '#334155',
      bg: '#f1f5f9',
      href: `/institution/users?role=instructor${deptParam}`,
    },
    {
      id: 'batches',
      label: 'Total Batches',
      value: stats?.batches ?? 0,
      growth: formatGrowth(stats?.batches_growth, stats?.batches_delta, stats?.batches),
      delta: stats?.batches_delta ?? (stats?.batches === 0 ? 'No batches yet' : '0 this month'),
      Icon: Layers,
      color: '#475569',
      bg: '#f1f5f9',
      href: '/institution/academic?tab=sections',
    },
    {
      id: 'subjects',
      label: 'Total Subjects',
      value: stats?.subjects ?? 0,
      growth: formatGrowth(stats?.subjects_growth, stats?.subjects_delta, stats?.subjects),
      delta: stats?.subjects_delta ?? (stats?.subjects === 0 ? 'No subjects yet' : '0 this month'),
      Icon: BookOpen,
      color: '#4338ca',
      bg: '#eef2ff',
      href: '/institution/academic?tab=subjects',
    },
    {
      id: 'sessions',
      label: 'Live & Scheduled',
      value: stats?.live_sessions ?? 0,
      isLiveBadge: true,
      liveCount: stats?.live_sessions ?? 0,
      scheduledCount: stats?.scheduled_sessions ?? Math.max(0, (stats?.active_sessions ?? 0) - (stats?.live_sessions ?? 0)),
      Icon: Radio,
      color: '#0f766e',
      bg: '#f0fdfa',
      href: '/institution/sessions',
    },
  ];

  const QUICK_ACTIONS = [
    { label: 'Add Student', Icon: UserPlus, color: '#4f46e5', bg: '#eef2ff', href: '/institution/users?role=student' },
    { label: 'Add Instructor', Icon: UserPlus, color: '#334155', bg: '#f1f5f9', href: '/institution/users?role=instructor' },
    { label: 'Create Batch', Icon: Layers, color: '#475569', bg: '#f1f5f9', href: '/institution/academic?tab=sections' },
    { label: 'Create Subject', Icon: BookOpen, color: '#4338ca', bg: '#eef2ff', href: '/institution/academic?tab=subjects' },
    { label: 'Schedule Session', Icon: CalendarPlus, color: '#334155', bg: '#f1f5f9', href: '/institution/sessions' },
    { label: 'Manage Enrollments', Icon: UsersRound, color: '#4f46e5', bg: '#eef2ff', href: '/institution/academic?tab=enroll' },
    { label: 'View Analytics', Icon: BarChart2, color: '#475569', bg: '#f1f5f9', href: '/institution/analytics' },
    { label: 'Institution Settings', Icon: Settings, color: '#334155', bg: '#f1f5f9', href: '/institution/settings' },
  ];

  const formatSessionDate = (isoString?: string) => {
    const d = isoString ? new Date(isoString) : new Date();
    const valid = !isNaN(d.getTime()) ? d : new Date();
    const month = valid.toLocaleString('en-US', { month: 'short' }).toUpperCase();
    const day = String(valid.getDate()).padStart(2, '0');
    return { month, day };
  };

  const formatSessionTime = (isoString?: string, durationMins = 90, instructorName?: string | null) => {
    const instructor = instructorName || 'Faculty';
    if (!isoString) return `Time TBD · ${instructor}`;
    const start = new Date(isoString);
    if (isNaN(start.getTime())) return `Time TBD · ${instructor}`;
    const end = new Date(start.getTime() + durationMins * 60000);
    const timeFmt = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', hour12: true });
    return `${timeFmt.format(start)} - ${timeFmt.format(end)} · ${instructor}`;
  };

  const activityHref = (type?: string) => {
    if (type === 'student') return '/institution/users?role=student';
    if (type === 'instructor') return '/institution/users?role=instructor';
    if (type === 'batch') return '/institution/academic?tab=sections';
    if (type === 'subject') return '/institution/academic?tab=subjects';
    if (type === 'session') return '/institution/sessions';
    return '/institution/audit-log';
  };

  return (
    <InstitutionShell activePage="Dashboard">
      <div className={styles.dashContainer}>
        {/* ── TOP ROW: Hero Greeting Banner + Date Card ── */}
        <div className={styles.topRow}>
          <div className={styles.heroBanner}>
            <div className={styles.heroContent}>
              <p className={styles.heroGreeting}>
                {greeting}, {getGreetingName(user?.full_name)}
              </p>
              <h1
                className={`${styles.heroTitle} ${institutionTitle.length > 28 ? styles.heroTitleLong : ''}`}
                title={institutionTitle}
              >
                {institutionTitle}
              </h1>
              <p className={styles.heroTagline}>
                Manage. Monitor. Empower. Build brighter learners together.
              </p>
            </div>

            <div className={styles.heroBuildingWrap}>
              <Image
                src="/institution_building_vector.png"
                alt={`${institutionTitle} campus illustration`}
                className={styles.heroBuildingImg}
                width={331}
                height={155}
                priority
              />
            </div>
          </div>

          <div className={styles.dateCard}>
            <div className={styles.dateHeader}>
              <Calendar size={18} className={styles.dateCalendarIcon} />
              <span>{formattedDate}</span>
            </div>
            <p className={styles.dateQuote}>
              &ldquo;A well-managed institution today shapes a brighter tomorrow.&rdquo;
            </p>
          </div>
        </div>

        {/* ── FILTER & REFRESH BAR ── */}
        <div className={styles.toolbarRow}>
          <div className={styles.toolbarLeft}>
            <Filter size={15} className={styles.toolbarIcon} />
            <label htmlFor="inst-dept-filter" className={styles.toolbarLabel}>Department:</label>
            <select
              id="inst-dept-filter"
              className={styles.toolbarSelect}
              value={departmentId}
              onChange={e => setDepartmentId(e.target.value)}
            >
              <option value="">All Departments ({departments.length})</option>
              {departments.map(d => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.code})
                </option>
              ))}
            </select>
            {departmentId && (
              <button
                type="button"
                className={styles.clearFilterBtn}
                onClick={() => setDepartmentId('')}
              >
                Clear filter
              </button>
            )}
          </div>
          <button
            type="button"
            className={styles.refreshBtn}
            onClick={() => refetch()}
            disabled={isFetching}
            title="Refresh live metrics"
          >
            <RefreshCw size={14} className={isFetching ? styles.spinIcon : ''} />
            <span>{isFetching ? 'Refreshing…' : 'Refresh'}</span>
          </button>
        </div>

        {isError && (
          <ErrorRetryBanner
            message="Could not load institution dashboard metrics. Check your connection and try again."
            onRetry={() => refetch()}
          />
        )}

        {/* ── 5 KPI STAT CARDS ROW ── */}
        {loading ? (
          <SkeletonKpiRow count={5} />
        ) : (
        <div className={styles.statsRow}>
          {KPI_CARDS.map(card => {
            const Icon = card.Icon;
            return (
              <div
                key={card.id}
                role="button"
                tabIndex={0}
                className={styles.kpiCard}
                onClick={() => router.push(card.href)}
                onKeyDown={onActivate(card.href)}
                title={`View ${card.label}`}
              >
                <div className={styles.kpiIcon} style={{ background: card.bg, color: card.color }}>
                  <Icon size={22} strokeWidth={2} />
                </div>
                <div className={styles.kpiBody}>
                  <p className={styles.kpiLabel}>{card.label}</p>
                  <div className={styles.kpiValueRow}>
                    <p className={styles.kpiValue}>
                      {card.value.toLocaleString()}
                    </p>
                    {card.growth && (
                      <span className={styles.kpiGrowthPill}>{card.growth}</span>
                    )}
                  </div>
                  <div className={styles.kpiFooter}>
                    {card.isLiveBadge ? (
                      (card.liveCount ?? 0) > 0 ? (
                        <span className={styles.kpiLiveBadge}>
                          <span className={styles.kpiLiveDot} />
                          {card.liveCount} live · {card.scheduledCount ?? 0} scheduled
                        </span>
                      ) : (
                        <span className={styles.kpiDelta}>0 live · {card.scheduledCount ?? 0} scheduled</span>
                      )
                    ) : (
                      <span className={styles.kpiDelta}>{card.delta}</span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        )}

        {/* ── MIDDLE ROW: Student Growth, Session Activity, System Status ── */}
        <div className={styles.middleRow}>
          <DashboardCharts data={data} stats={stats} />

          {/* Card 3: System Status */}
          <div className={styles.chartCard}>
            <div className={styles.cardHeader}>
              <div className={styles.cardTitleGroup}>
                <ShieldCheck size={18} className={styles.cardTitleIcon} />
                <h3 className={styles.cardTitle}>System Status</h3>
              </div>
              <button
                type="button"
                className={styles.viewAllLink}
                onClick={() => router.push('/institution/settings')}
              >
                View Details <ChevronRight size={13} />
              </button>
            </div>

            <div className={styles.systemStatusList}>
              {loading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className={styles.systemStatusRow} style={{ pointerEvents: 'none' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 9, flex: 1, minWidth: 0 }}>
                      <SkeletonBlock width="16px" height="16px" borderRadius="50%" />
                      <SkeletonBlock width="58%" height="13px" />
                    </div>
                    <SkeletonBlock width="68px" height="13px" />
                  </div>
                ))
              ) : (data?.system_status || []).map(item => {
                const isHealthy = item.healthy === true ||
                  item.status?.toLowerCase().includes('operational') ||
                  item.status?.toLowerCase().includes('healthy') ||
                  item.status?.toLowerCase() === 'configured';
                const isDisabled = !isHealthy && (
                  item.status?.toLowerCase().includes('disabled') ||
                  item.status?.toLowerCase().includes('not configured')
                );
                return (
                  <div
                    key={item.name}
                    role="button"
                    tabIndex={0}
                    className={`${styles.systemStatusRow} ${styles.systemStatusRowClickable}`}
                    onClick={() => router.push('/institution/settings')}
                    onKeyDown={onActivate('/institution/settings')}
                    title={item.detail || item.status}
                  >
                    <div className={styles.systemStatusLeft}>
                      {isHealthy ? (
                        <CheckCircle2 size={16} className={styles.statusCheckIcon} />
                      ) : isDisabled ? (
                        <Clock size={16} style={{ color: '#94a3b8', flexShrink: 0 }} />
                      ) : (
                        <AlertCircle size={16} style={{ color: '#d97706', flexShrink: 0 }} />
                      )}
                      <div className={styles.systemStatusText}>
                        <span>{item.name}</span>
                        {item.detail && <small className={styles.systemStatusDetail}>{item.detail}</small>}
                      </div>
                    </div>
                    <span
                      className={styles.systemStatusTag}
                      style={{
                        color: isHealthy ? '#047857' : isDisabled ? '#64748b' : '#b45309',
                      }}
                    >
                      {item.status}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* ── BOTTOM ROW: Quick Actions, Recent Activity, Upcoming Sessions ── */}
        <div className={styles.bottomRow}>
          {/* Column 1: Quick Actions */}
          <div className={styles.chartCard}>
            <div className={styles.cardHeader}>
              <div className={styles.cardTitleGroup}>
                <Sparkles size={18} className={styles.cardTitleIcon} />
                <h3 className={styles.cardTitle}>Quick Actions</h3>
              </div>
            </div>

            <div className={styles.quickActionsGrid}>
              {QUICK_ACTIONS.map(action => {
                const ActionIcon = action.Icon;
                return (
                  <button
                    key={action.label}
                    type="button"
                    className={styles.actionBtn}
                    onClick={() => router.push(action.href)}
                    title={action.label}
                  >
                    <div className={styles.actionBtnIcon} style={{ background: action.bg, color: action.color }}>
                      <ActionIcon size={18} strokeWidth={2} />
                    </div>
                    <span className={styles.actionBtnLabel}>{action.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Column 2: Recent Activity */}
          <div className={styles.chartCard}>
            <div className={styles.cardHeader}>
              <div className={styles.cardTitleGroup}>
                <Clock size={18} className={styles.cardTitleIcon} />
                <h3 className={styles.cardTitle}>Recent Activity</h3>
              </div>
              <button
                type="button"
                className={styles.viewAllLink}
                onClick={() => router.push('/institution/audit-log')}
              >
                View All <ChevronRight size={13} />
              </button>
            </div>

            <div className={styles.recentActivityList}>
              {loading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className={styles.activityItem}>
                    <SkeletonBlock width="30px" height="30px" borderRadius="8px" style={{ flexShrink: 0 }} />
                    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 5 }}>
                      <SkeletonBlock width="70%" height="12px" />
                      <SkeletonBlock width="48%" height="10px" />
                    </div>
                    <SkeletonBlock width="42px" height="10px" />
                  </div>
                ))
              ) : (data?.recent_activity || []).length === 0 ? (
                <div style={{ padding: '20px 12px', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
                  No recent audit activity recorded yet.
                </div>
              ) : (data?.recent_activity || []).slice(0, 5).map(act => {
                const href = activityHref(act.type);
                return (
                  <div
                    key={act.id}
                    role="button"
                    tabIndex={0}
                    className={`${styles.activityItem} ${styles.activityItemClickable}`}
                    onClick={() => router.push(href)}
                    onKeyDown={onActivate(href)}
                  >
                    <div
                      className={styles.activityIcon}
                      style={{
                        background: act.type === 'student' ? '#f5f3ff' : act.type === 'instructor' ? '#ecfdf5' : act.type === 'batch' ? '#eff6ff' : '#fffbeb',
                        color: act.type === 'student' ? '#7c3aed' : act.type === 'instructor' ? '#10b981' : act.type === 'batch' ? '#3b82f6' : '#f59e0b',
                      }}
                    >
                      {act.type === 'student' ? (
                        <GraduationCap size={15} />
                      ) : act.type === 'instructor' ? (
                        <Users size={15} />
                      ) : act.type === 'batch' ? (
                        <Layers size={15} />
                      ) : (
                        <BookOpen size={15} />
                      )}
                    </div>
                    <div className={styles.activityContent}>
                      <p className={styles.activityTitle}>{act.title}</p>
                      <p className={styles.activityDesc}>{act.description}</p>
                    </div>
                    <span className={styles.activityTime}>{act.time_ago}</span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Column 3: Upcoming Sessions */}
          <div className={styles.chartCard}>
            <div className={styles.cardHeader}>
              <div className={styles.cardTitleGroup}>
                <Calendar size={18} className={styles.cardTitleIcon} />
                <h3 className={styles.cardTitle}>Upcoming Sessions</h3>
              </div>
              <button
                type="button"
                className={styles.viewAllLink}
                onClick={() => router.push('/institution/sessions')}
              >
                View All <ChevronRight size={13} />
              </button>
            </div>

            <div className={styles.upcomingSessionsList}>
              {loading ? (
                Array.from({ length: 3 }).map((_, i) => (
                  <div key={i} className={styles.upcomingSessionItem} style={{ pointerEvents: 'none' }}>
                    <SkeletonBlock width="44px" height="44px" borderRadius="8px" style={{ flexShrink: 0 }} />
                    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 5 }}>
                      <SkeletonBlock width="68%" height="12px" />
                      <SkeletonBlock width="52%" height="10px" />
                    </div>
                  </div>
                ))
              ) : (data?.upcoming_sessions || []).length === 0 ? (
                <div style={{ padding: '20px 12px', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
                  No upcoming sessions scheduled yet.
                </div>
              ) : (data?.upcoming_sessions || []).slice(0, 4).map(sess => {
                const dateInfo = formatSessionDate(sess.scheduled_at);
                const timeStr = formatSessionTime(sess.scheduled_at, sess.duration_minutes, sess.instructor_name);
                const targetHref = `/institution/sessions?session=${encodeURIComponent(sess.id)}`;

                return (
                  <div
                    key={sess.id}
                    role="button"
                    tabIndex={0}
                    className={styles.upcomingSessionItem}
                    onClick={() => router.push(targetHref)}
                    onKeyDown={onActivate(targetHref)}
                  >
                    <div className={styles.dateBadge}>
                      <span className={styles.dateBadgeMonth}>{dateInfo.month}</span>
                      <span className={styles.dateBadgeDay}>{dateInfo.day}</span>
                    </div>
                    <div className={styles.sessionDetails}>
                      <p className={styles.sessionItemTitle}>{sess.title || sess.subject_name || 'Lab Session'}</p>
                      <p className={styles.sessionItemMeta}>{timeStr}</p>
                    </div>
                    <ChevronRight size={15} className={styles.sessionItemChevron} />
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* ── BOTTOM STRIP: Plan Banner + Storage & Usage ── */}
        <div className={styles.bottomStrip}>
          <div className={styles.planBanner}>
            <div className={styles.planLeft}>
              <div className={styles.planRocketIcon}>
                <Rocket size={20} />
              </div>
              <div>
                <h4 className={styles.planTitle}>{data?.plan ? `${data.plan.charAt(0).toUpperCase()}${data.plan.slice(1)} Plan` : 'Your Plan'}</h4>
                <p className={styles.planSubtitle}>
                  Manage your institution, track growth, and unlock more possibilities with NexLab.
                </p>
              </div>
            </div>
            <button
              type="button"
              className={styles.planButton}
              onClick={() => router.push('/institution/billing')}
            >
              Manage Plan <ArrowRight size={14} />
            </button>
          </div>

          {data?.storage_usage && (
          <div className={styles.storageCard}>
            <div className={styles.storageLeft}>
              <div className={styles.storageIcon}>
                <Database size={18} />
              </div>
              <div className={styles.storageInfo}>
                <div className={styles.storageTitleRow}>
                  <h4 className={styles.storageTitle}>Storage &amp; Usage</h4>
                  <span className={styles.storagePercent}>{data.storage_usage.percent}%</span>
                </div>
                <div className={styles.storageBar}>
                  <div
                    className={styles.storageFill}
                    style={{ width: `${data.storage_usage.percent}%` }}
                  />
                </div>
                <p className={styles.storageText}>
                  {data.storage_usage.used_gb} GB of {data.storage_usage.total_gb} GB used
                </p>
              </div>
            </div>
            <button
              type="button"
              className={styles.storageManageBtn}
              onClick={() => router.push('/institution/billing')}
            >
              Manage
            </button>
          </div>
          )}
        </div>
      </div>
    </InstitutionShell>
  );
}
