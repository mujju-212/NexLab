'use client';

import { Suspense, useEffect, useMemo, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import InstructorShell from '@/components/layout/InstructorShell';
import DashboardSkeleton from './DashboardSkeleton';
import { useAuthStore } from '@/store/auth-store';
import { sessionService } from '@/services/session.service';
import { experienceService } from '@/services/experience.service';
import {
  Users, FlaskConical, PlayCircle, ClipboardCheck,
  Calendar, ArrowRight, Plus,
  Activity, BarChart2, Cloud, FileText,
  Zap, Video, FileEdit,
  CheckCircle2, AlertTriangle, UserCheck,
  ChevronLeft, ChevronRight, RefreshCw, Filter, AlertCircle, ShieldAlert, Radio
} from 'lucide-react';
import styles from './page.module.css';

interface SessionItem {
  id: string;
  status: 'scheduled' | 'active' | 'ended';
  title?: string;
  experiment_title: string;
  section_name: string | null;
  subject_name: string | null;
  student_count: number;
  scheduled_at: string;
  duration_minutes?: number;
}

interface SessionHealthItem {
  session_id: string;
  title?: string;
  avg_focus: number | null;
  checkpoint_pass_pct: number | null;
  proctor_alerts: number;
  not_joined_count: number;
  enrolled_count: number;
  joined_count?: number;
}

interface AttentionItem {
  signal: string;
  title: string;
  detail: string;
  severity: number;
  link: string;
}

interface ActivityEvent {
  type: 'final_submission' | 'plagiarism' | 'graded' | 'session_ended' | 'all_checkpoints_passed';
  title: string;
  detail: string;
  link: string;
  at: string | null;
}

interface ConceptItem {
  concept: string;
  score: number;
  student_count?: number;
  color: string;
}

interface StudentPerformance {
  total: number;
  graded_count?: number;
  enrolled_count?: number;
  excellent: number;
  good: number;
  needs_support: number;
  at_risk: number;
  performing_well_pct: number;
}

interface RecentSubmission {
  id: string;
  student_id: string;
  student_name: string;
  experiment_id: string;
  experiment_title: string;
  test_cases_passed: number;
  test_cases_total: number;
  submitted_at: string | null;
  is_graded: boolean;
  grade: number | null;
}

interface DashStats {
  experiment_count: number;
  student_count: number;
  active_session_count: number;
  active_session_id?: string | null;
  pending_grading_count: number;
  new_experiments_this_month?: number;
  new_pending_since_yesterday?: number;
  active_session_started_min_ago?: number | null;
  sections_taught?: number;
}

const fmtDateMonth = (iso: string) => {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-US', { month: 'short' }).toUpperCase();
};

const fmtDateDay = (iso: string) => {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  return d.getDate();
};

const fmtTimeRange = (iso: string, durationMin: number = 90) => {
  const start = new Date(iso);
  if (isNaN(start.getTime())) return 'Time TBD';
  const end = new Date(start.getTime() + durationMin * 60 * 1000);
  const startStr = start.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  const endStr = end.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  return `${startStr} – ${endStr}`;
};

const timeAgo = (iso: string | null) => {
  if (!iso) return 'just now';
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
};

function InstructorDashboardInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const user = useAuthStore((s) => s.user);

  const subjectId = searchParams.get('subject_id') || '';
  const handleSubjectChange = (nextSubjectId: string) => {
    const params = new URLSearchParams(searchParams.toString());
    if (nextSubjectId) params.set('subject_id', nextSubjectId);
    else params.delete('subject_id');
    const qs = params.toString();
    router.replace(qs ? `/instructor/dashboard?${qs}` : '/instructor/dashboard', { scroll: false });
  };

  const queryEnabled = !!user && !user.must_change_password;

  const { data, isLoading: loading, isFetching, isError, error, refetch } = useQuery({
    queryKey: ['instructor', 'dashboard', subjectId],
    queryFn: () => sessionService.getDashboard(subjectId || undefined),
    enabled: queryEnabled,
    staleTime: 60 * 1000,
    placeholderData: keepPreviousData,
  });

  const { data: attentionData, refetch: refetchAttention } = useQuery({
    queryKey: ['instructor', 'dashboard', 'attention'],
    queryFn: () => experienceService.dashboardAttention(),
    enabled: queryEnabled,
    staleTime: 60 * 1000,
  });

  const subjects: { id: string; name: string; code: string }[] = data?.subjects ?? [];
  const stats: DashStats = data?.stats ?? {
    experiment_count: 0,
    student_count: 0,
    active_session_count: 0,
    active_session_id: null,
    pending_grading_count: 0,
    new_experiments_this_month: 0,
    new_pending_since_yesterday: 0,
    active_session_started_min_ago: null,
    sections_taught: 0,
  };
  const upcomingSessions: SessionItem[] = data?.upcoming_sessions ?? [];
  const calendarSessions: SessionItem[] = data?.calendar_sessions ?? upcomingSessions;
  const recentActivity: ActivityEvent[] = data?.recent_activity ?? [];
  const conceptMastery: ConceptItem[] = data?.concept_mastery ?? [];
  const performance: StudentPerformance = data?.student_performance ?? {
    total: 0,
    graded_count: 0,
    enrolled_count: 0,
    excellent: 0,
    good: 0,
    needs_support: 0,
    at_risk: 0,
    performing_well_pct: 0,
  };
  const recentSubmissions: RecentSubmission[] = data?.recent_submissions ?? [];
  const sessionHealth: SessionHealthItem[] = data?.session_health ?? [];
  const primaryHealth = sessionHealth[0] || null;
  const attentionItems: AttentionItem[] = attentionData?.attention ?? [];

  const [selectedDate, setSelectedDate] = useState<Date>(() => new Date());
  const [weekOffset, setWeekOffset] = useState<number>(0);
  const [mobileTab, setMobileTab] = useState<'sessions' | 'feed' | 'analytics'>('sessions');
  const [greeting, setGreeting] = useState<string>('Welcome back,');

  useEffect(() => {
    const hour = new Date().getHours();
    if (hour < 12) setGreeting('Good morning,');
    else if (hour < 17) setGreeting('Good afternoon,');
    else setGreeting('Good evening,');
  }, []);

  useEffect(() => {
    if (error) {
      console.error('Failed to load instructor dashboard:', error);
    }
  }, [error]);

  const instructorName = user?.full_name || user?.email?.split('@')[0] || 'Instructor';

  const activeConductorPath = stats.active_session_id
    ? `/instructor/sessions/${stats.active_session_id}/live`
    : '/instructor/live-lab';

  const donutValues = useMemo(() => {
    const total = Math.max(performance.total, 1);
    const pExc = (performance.excellent / total) * 100;
    const pGood = (performance.good / total) * 100;
    const pNeeds = (performance.needs_support / total) * 100;
    const pRisk = (performance.at_risk / total) * 100;

    const c = 2 * Math.PI * 40;
    const lenExc = (pExc / 100) * c;
    const lenGood = (pGood / 100) * c;
    const lenNeeds = (pNeeds / 100) * c;
    const lenRisk = (pRisk / 100) * c;

    return {
      c,
      lenExc,
      lenGood,
      lenNeeds,
      lenRisk,
      offExc: 0,
      offGood: -lenExc,
      offNeeds: -(lenExc + lenGood),
      offRisk: -(lenExc + lenGood + lenNeeds),
    };
  }, [performance]);

  const sessionDaySet = useMemo(() => {
    const set = new Set<string>();
    for (const s of calendarSessions) {
      if (s.scheduled_at) {
        const d = new Date(s.scheduled_at);
        if (!isNaN(d.getTime())) set.add(d.toDateString());
      }
    }
    return set;
  }, [calendarSessions]);

  const calendarWeek = useMemo(() => {
    const today = new Date();
    const base = new Date(today);
    base.setDate(today.getDate() + weekOffset * 7);
    const sunday = new Date(base);
    sunday.setDate(base.getDate() - base.getDay());

    const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    return DAY_LABELS.map((label, idx) => {
      const d = new Date(sunday);
      d.setDate(sunday.getDate() + idx);
      return {
        day: label,
        date: d.getDate(),
        fullDate: d,
        isToday: d.toDateString() === today.toDateString(),
        isSelected: d.toDateString() === selectedDate.toDateString(),
        hasSession: sessionDaySet.has(d.toDateString()),
      };
    });
  }, [weekOffset, selectedDate, sessionDaySet]);

  const selectedDaySessions = useMemo(() => {
    const selStr = selectedDate.toDateString();
    return calendarSessions.filter((s) => {
      if (!s.scheduled_at) return false;
      return new Date(s.scheduled_at).toDateString() === selStr;
    });
  }, [calendarSessions, selectedDate]);

  const handleRefreshAll = () => {
    refetch();
    refetchAttention();
  };

  // Shared panel renderers (single source of truth for Desktop & Mobile)
  const renderCalendarPanel = (compact = false) => (
    <div className={styles.panelCard}>
      <div className={styles.calendarHeader}>
        <div className={styles.calendarTitleGroup}>
          <Calendar size={compact ? 16 : 18} className={styles.panelTitleIcon} />
          <h2 style={compact ? { fontSize: 14 } : undefined}>{compact ? 'Schedule Picker' : 'Calendar'}</h2>
        </div>
        <button
          type="button"
          className={styles.todayBtn}
          onClick={() => {
            setWeekOffset(0);
            setSelectedDate(new Date());
          }}
        >
          Today
        </button>
      </div>

      <div className={styles.calendarMonthRow}>
        <button
          type="button"
          className={styles.calNavBtn}
          aria-label="Previous Week"
          onClick={() => setWeekOffset((prev) => prev - 1)}
        >
          <ChevronLeft size={16} />
        </button>
        <span className={styles.monthLabel}>
          {calendarWeek[3]?.fullDate.toLocaleDateString('en-US', {
            month: compact ? 'short' : 'long',
            year: 'numeric',
          })}
        </span>
        <button
          type="button"
          className={styles.calNavBtn}
          aria-label="Next Week"
          onClick={() => setWeekOffset((prev) => prev + 1)}
        >
          <ChevronRight size={16} />
        </button>
      </div>

      <div className={styles.calDaysGrid}>
        {calendarWeek.map((item) => (
          <button
            type="button"
            key={item.day + item.date}
            className={`${styles.calDayCol} ${item.isSelected ? styles.calDayActive : ''}`}
            onClick={() => setSelectedDate(item.fullDate)}
            title={item.fullDate.toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })}
            style={{ border: 'none', background: item.isSelected ? undefined : 'transparent' }}
          >
            <span className={styles.calDayName}>{item.day}</span>
            <span className={styles.calDayNum}>{item.date}</span>
            {item.hasSession && <span className={styles.calSessionDot} aria-label="Has scheduled session" />}
          </button>
        ))}
      </div>

      <div className={styles.scheduleTimeline}>
        {selectedDaySessions.length > 0 ? (
          selectedDaySessions.map((s, idx) => {
            const colors = [styles.pillPurple, styles.pillBlue, styles.pillGreen];
            const colorClass = colors[idx % colors.length];
            const startTime = s.scheduled_at
              ? new Date(s.scheduled_at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
              : 'Time TBD';
            return (
              <button
                type="button"
                key={s.id || idx}
                className={`${styles.schedulePill} ${colorClass}`}
                style={{ cursor: 'pointer', border: 'none', width: '100%', textAlign: 'left' }}
                onClick={() => router.push(s.status === 'active' ? `/instructor/sessions/${s.id}/live` : '/instructor/sessions')}
                title={`${s.title || s.experiment_title || 'Lab Session'} — Click to open`}
              >
                <span className={styles.scheduleTime}>{startTime}</span>
                <span className={styles.scheduleName}>{s.title || s.experiment_title || s.subject_name || 'Lab Session'}</span>
              </button>
            );
          })
        ) : (
          <div style={{ padding: '12px 10px', background: '#f8fafc', borderRadius: 10, textAlign: 'center', border: '1px dashed #e2e8f0' }}>
            <p style={{ margin: 0, fontSize: 12, color: '#64748b' }}>No sessions on this day.</p>
            <button
              type="button"
              style={{ marginTop: 6, background: 'none', border: 'none', color: '#7c3aed', fontWeight: 600, fontSize: 12, cursor: 'pointer' }}
              onClick={() => router.push('/instructor/sessions/schedule')}
            >
              + Schedule a Session
            </button>
          </div>
        )}
      </div>
    </div>
  );

  const renderUpcomingSessionsPanel = (showNewBtn = true) => (
    <div className={styles.panelCard}>
      <div className={styles.panelHeader}>
        <div className={styles.panelTitleGroup}>
          <Calendar size={18} className={styles.panelTitleIcon} />
          <h2>Upcoming Sessions</h2>
        </div>
        <div className={styles.panelHeaderActions}>
          <button type="button" className={styles.viewAllBtn} onClick={() => router.push('/instructor/sessions')}>
            View all →
          </button>
          {showNewBtn && (
            <button type="button" className={styles.newSessionBtn} onClick={() => router.push('/instructor/sessions/schedule')}>
              <Plus size={14} /> Schedule
            </button>
          )}
        </div>
      </div>

      <div className={styles.sessionList}>
        {upcomingSessions.length === 0 && (
          <div className={styles.emptyNotice}>No scheduled sessions yet. Click Schedule to create one.</div>
        )}
        {upcomingSessions.slice(0, 4).map((session, idx) => (
          <button
            type="button"
            key={session.id || idx}
            className={styles.sessionItem}
            style={{ width: '100%', textAlign: 'left', border: '1px solid #f1f5f9', fontFamily: 'inherit' }}
            onClick={() => router.push(session.status === 'active' ? `/instructor/sessions/${session.id}/live` : '/instructor/sessions')}
          >
            <div className={styles.sessionDateBadge}>
              <span className={styles.dateBadgeMonth}>{fmtDateMonth(session.scheduled_at)}</span>
              <span className={styles.dateBadgeDay}>{fmtDateDay(session.scheduled_at)}</span>
            </div>

            <div className={styles.sessionDetails}>
              <h3 className={styles.sessionTitle}>{session.experiment_title || session.title || 'Interactive Lab'}</h3>
              <p className={styles.sessionMeta}>
                {fmtTimeRange(session.scheduled_at, session.duration_minutes)} · {session.student_count || 0} enrolled
              </p>
            </div>

            <div className={styles.sessionEnd}>
              <span
                className={styles.upcomingPill}
                style={session.status === 'active' ? { background: '#dcfce7', color: '#047857' } : undefined}
              >
                {session.status === 'active' ? 'Live' : 'Upcoming'}
              </span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );

  const renderRecentActivityPanel = () => (
    <div className={styles.panelCard}>
      <div className={styles.panelHeader}>
        <div className={styles.panelTitleGroup}>
          <Activity size={18} className={styles.panelTitleIcon} />
          <h2>Recent Activity</h2>
        </div>
        <button type="button" className={styles.viewAllBtn} onClick={() => router.push('/instructor/analytics')}>
          View all →
        </button>
      </div>

      <div className={styles.activityList}>
        {recentActivity.length === 0 && (
          <div className={styles.emptyNotice}>No recent events logged in the last 7 days.</div>
        )}
        {recentActivity.slice(0, 5).map((ev, idx) => {
          let iconBg = '#f3e8ff';
          let iconColor = '#7c3aed';
          let IconComp = Activity;

          if (ev.type === 'session_ended') { iconBg = '#f3e8ff'; iconColor = '#7c3aed'; IconComp = CheckCircle2; }
          else if (ev.type === 'plagiarism') { iconBg = '#fee2e2'; iconColor = '#ef4444'; IconComp = AlertTriangle; }
          else if (ev.type === 'final_submission') { iconBg = '#dcfce7'; iconColor = '#10b981'; IconComp = FileText; }
          else if (ev.type === 'all_checkpoints_passed') { iconBg = '#dbeafe'; iconColor = '#3b82f6'; IconComp = UserCheck; }
          else if (ev.type === 'graded') { iconBg = '#ede9fe'; iconColor = '#7c3aed'; IconComp = ClipboardCheck; }

          return (
            <button
              type="button"
              key={idx}
              className={styles.activityItem}
              style={{ width: '100%', textAlign: 'left', border: 'none', background: 'transparent', fontFamily: 'inherit' }}
              onClick={() => router.push(ev.link || '/instructor/dashboard')}
              title={`${ev.title} — ${ev.detail}`}
            >
              <div className={styles.activityIconWrap} style={{ background: iconBg, color: iconColor }}>
                <IconComp size={15} />
              </div>
              <div className={styles.activityBody}>
                <div className={styles.activityTitle}>{ev.title}</div>
                <div className={styles.activityDetail}>{ev.detail}</div>
              </div>
              <div className={styles.activityTime}>{timeAgo(ev.at)}</div>
            </button>
          );
        })}
      </div>
    </div>
  );

  const renderConceptMasteryPanel = () => (
    <div className={styles.panelCard}>
      <div className={styles.panelHeader}>
        <div className={styles.panelTitleGroup}>
          <BarChart2 size={18} className={styles.panelTitleIcon} />
          <h2>Concept Mastery</h2>
        </div>
        <button type="button" className={styles.viewAllBtn} onClick={() => router.push('/instructor/analytics?tab=mastery')}>
          Analytics →
        </button>
      </div>

      <div className={styles.conceptList}>
        {conceptMastery.length === 0 && (
          <div className={styles.emptyNotice}>No concept mastery recorded yet for this scope.</div>
        )}
        {conceptMastery.map((cm, idx) => (
          <button
            type="button"
            key={idx}
            className={styles.conceptRow}
            style={{ width: '100%', border: 'none', background: 'transparent', textAlign: 'left', fontFamily: 'inherit' }}
            onClick={() => router.push('/instructor/analytics?tab=mastery')}
            title={`${cm.concept}: ${Math.round(cm.score)}% average across ${cm.student_count ?? 0} students`}
          >
            <span className={styles.conceptName} title={cm.concept}>{cm.concept}</span>
            <div className={styles.conceptTrack}>
              <div
                className={styles.conceptFill}
                style={{
                  width: `${Math.min(cm.score, 100)}%`,
                  background: cm.color || 'linear-gradient(90deg, #7c3aed, #a855f7)',
                }}
              />
            </div>
            <span className={styles.conceptPct}>{Math.round(cm.score)}%</span>
          </button>
        ))}
      </div>
    </div>
  );

  const renderStudentPerformancePanel = (showInsight = true) => (
    <div className={styles.panelCard}>
      <div className={styles.panelHeader}>
        <div className={styles.panelTitleGroup}>
          <Cloud size={18} className={styles.panelTitleIcon} />
          <h2>Student Performance</h2>
        </div>
        <button type="button" className={styles.viewAllBtn} onClick={() => router.push('/instructor/analytics?tab=students')}>
          Cohort →
        </button>
      </div>

      <div className={styles.donutContent}>
        <button
          type="button"
          className={styles.donutChartWrap}
          style={{ border: 'none', background: 'transparent', padding: 0 }}
          onClick={() => router.push('/instructor/analytics?tab=students')}
          title="Click to view detailed student breakdown"
        >
          <svg className={styles.donutSvg} viewBox="0 0 100 100">
            <circle cx="50" cy="50" r="40" className={styles.donutTrack} />
            {donutValues.lenExc > 0 && (
              <circle cx="50" cy="50" r="40" className={styles.donutSegment} stroke="#10b981" strokeDasharray={`${donutValues.lenExc} ${donutValues.c}`} strokeDashoffset={donutValues.offExc} />
            )}
            {donutValues.lenGood > 0 && (
              <circle cx="50" cy="50" r="40" className={styles.donutSegment} stroke="#06b6d4" strokeDasharray={`${donutValues.lenGood} ${donutValues.c}`} strokeDashoffset={donutValues.offGood} />
            )}
            {donutValues.lenNeeds > 0 && (
              <circle cx="50" cy="50" r="40" className={styles.donutSegment} stroke="#f59e0b" strokeDasharray={`${donutValues.lenNeeds} ${donutValues.c}`} strokeDashoffset={donutValues.offNeeds} />
            )}
            {donutValues.lenRisk > 0 && (
              <circle cx="50" cy="50" r="40" className={styles.donutSegment} stroke="#ef4444" strokeDasharray={`${donutValues.lenRisk} ${donutValues.c}`} strokeDashoffset={donutValues.offRisk} />
            )}
          </svg>
          <div className={styles.donutCenter}>
            <span className={styles.donutNumber}>{performance.total}</span>
            <span className={styles.donutLabel}>
              {performance.enrolled_count && performance.enrolled_count !== performance.total
                ? `of ${performance.enrolled_count}`
                : 'Graded'}
            </span>
          </div>
        </button>

        <div className={styles.donutLegend}>
          <div className={styles.legendItem} onClick={() => router.push('/instructor/analytics?tab=students')}>
            <span className={styles.legendDot} style={{ background: '#10b981' }} />
            <span className={styles.legendLabel}>Excellent ({performance.excellent})</span>
          </div>
          <div className={styles.legendItem} onClick={() => router.push('/instructor/analytics?tab=students')}>
            <span className={styles.legendDot} style={{ background: '#06b6d4' }} />
            <span className={styles.legendLabel}>Good ({performance.good})</span>
          </div>
          <div className={styles.legendItem} onClick={() => router.push('/instructor/analytics?tab=students')}>
            <span className={styles.legendDot} style={{ background: '#f59e0b' }} />
            <span className={styles.legendLabel}>Needs Support ({performance.needs_support})</span>
          </div>
          <div className={styles.legendItem} onClick={() => router.push('/instructor/analytics?tab=students')}>
            <span className={styles.legendDot} style={{ background: '#ef4444' }} />
            <span className={styles.legendLabel}>At Risk ({performance.at_risk})</span>
          </div>
        </div>
      </div>

      {showInsight && (() => {
        const gradedCount = performance.graded_count ?? performance.total;
        const enrolledCount = performance.enrolled_count ?? gradedCount;
        const ungradedCount = Math.max(0, enrolledCount - gradedCount);
        const aboveCount = performance.excellent + performance.good;
        const pct = gradedCount > 0 ? performance.performing_well_pct : 0;
        const canAssessTrend = gradedCount >= 5 && gradedCount * 2 >= enrolledCount;
        return gradedCount > 0 ? (
          <div className={styles.insightCallout}>
            <div className={styles.insightText}>
              <strong>
                {aboveCount} of {gradedCount} graded student{gradedCount === 1 ? '' : 's'} ({pct}%) {aboveCount === 1 ? 'is' : 'are'} above benchmark
                {enrolledCount > 0 ? ` · ${ungradedCount} of ${enrolledCount} ungraded` : ''}
              </strong>
              <p>
                {performance.at_risk > 0 ? (
                  <>
                    <span>{performance.at_risk} student{performance.at_risk === 1 ? '' : 's'} flagged at risk. </span>
                    <button
                      type="button"
                      className={styles.insightActionBtn}
                      onClick={() => router.push('/instructor/analytics?tab=students')}
                    >
                      Review cohort →
                    </button>
                  </>
                ) : canAssessTrend ? (
                  'Cohort is progressing steadily across experiments.'
                ) : (
                  'Insufficient graded records to assess cohort trend.'
                )}
              </p>
            </div>
          </div>
        ) : (
          <div className={styles.insightCallout}>
            <div className={styles.insightText}>
              <strong>Awaiting graded submissions</strong>
              <p>Performance distribution populates once student work is graded in this subject.</p>
            </div>
          </div>
        );
      })()}
    </div>
  );

  const renderRecentSubmissionsPanel = () => (
    <div className={styles.panelCard}>
      <div className={styles.panelHeader}>
        <div className={styles.panelTitleGroup}>
          <FileText size={18} className={styles.panelTitleIcon} />
          <h2>Recent Submissions</h2>
        </div>
        <button type="button" className={styles.viewAllBtn} onClick={() => router.push('/instructor/grading')}>
          Grade Queue →
        </button>
      </div>

      <div className={styles.submissionList}>
        {recentSubmissions.length === 0 && (
          <div className={styles.emptyNotice}>No submissions logged yet.</div>
        )}
        {recentSubmissions.slice(0, 5).map((sub, idx) => (
          <button
            type="button"
            key={sub.id || idx}
            className={styles.submissionItem}
            style={{ width: '100%', textAlign: 'left', border: 'none', background: 'transparent', fontFamily: 'inherit' }}
            onClick={() =>
              router.push(
                `/instructor/grading?experiment=${encodeURIComponent(sub.experiment_id)}&student=${encodeURIComponent(sub.student_id)}`
              )
            }
          >
            <div className={styles.subIconWrap}>
              <FileText size={16} color="#7c3aed" />
            </div>
            <div className={styles.subDetails}>
              <h3 className={styles.subTitle}>{sub.experiment_title}</h3>
              <p className={styles.subStudent}>{sub.student_name}</p>
            </div>
            <div className={styles.subEnd}>
              {sub.test_cases_total > 0 && (
                <span className={`${styles.subScorePill} ${sub.test_cases_passed === sub.test_cases_total ? styles.scoreGreen : styles.scoreAmber}`}>
                  {sub.test_cases_passed}/{sub.test_cases_total}
                </span>
              )}
              {sub.is_graded && sub.grade !== null && (
                <span className={styles.subScorePill} style={{ background: '#ecfdf5', color: '#059669' }}>
                  {sub.grade} pts
                </span>
              )}
              <span className={styles.subTime}>{timeAgo(sub.submitted_at)}</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );

  return (
    <InstructorShell activePage="Dashboard">
      {loading && !data ? (
        <DashboardSkeleton />
      ) : (
        <div className={`${styles.dashboardContainer} ${isFetching && data ? styles.fetchingDim : ''}`}>
          {/* ── Left / Main Content Column ─────────────────────────────────── */}
          <div className={styles.mainContent}>
            {/* 1. Compact Greeting Banner */}
            <div className={styles.heroBanner}>
              <div className={styles.heroLeft}>
                <p className={styles.heroGreeting}>{greeting}</p>
                <h1 className={styles.heroTitle}>{instructorName}</h1>
                <p className={styles.heroTagline}>
                  {stats.sections_taught
                    ? `Teaching ${stats.sections_taught} section${stats.sections_taught === 1 ? '' : 's'} · ${stats.student_count} enrolled student${stats.student_count === 1 ? '' : 's'}`
                    : 'Real-time overview of your labs, sessions, and grading queue.'}
                </p>
              </div>

              <div className={styles.heroRight}>
                <div className={styles.heroGraphicWrap}>
                  <Image
                    src="/instructor_hero_3d.jpg"
                    alt="NexLab Instructor Workspace"
                    width={170}
                    height={112}
                    unoptimized
                    priority
                    className={styles.heroImage}
                  />
                </div>
              </div>
            </div>

            {/* 2. Live Lab Active & Session Health Banner (Desktop + Mobile) */}
            {stats.active_session_count > 0 && (
              <div className={styles.liveHealthBanner} role="region" aria-label="Live Lab Session Status">
                <div className={styles.liveHealthLeft}>
                  <span className={styles.livePulseDot} aria-hidden="true" />
                  <div style={{ minWidth: 0 }}>
                    <div className={styles.liveHealthTitle}>
                      <Radio size={14} />
                      <span>{primaryHealth?.title || 'Live Lab Session Active'}</span>
                      {stats.active_session_started_min_ago != null && (
                        <span className={styles.liveElapsedTag}>
                          Started {stats.active_session_started_min_ago}m ago
                        </span>
                      )}
                    </div>
                    <div className={styles.liveHealthMetrics}>
                      {primaryHealth ? (
                        <>
                          <span className={styles.liveMetricItem}>
                            Joined:{' '}
                            <span className={styles.liveMetricVal}>
                              {primaryHealth.joined_count ?? Math.max(0, primaryHealth.enrolled_count - primaryHealth.not_joined_count)}/{primaryHealth.enrolled_count}
                            </span>
                          </span>
                          {primaryHealth.avg_focus !== null && (
                            <span className={styles.liveMetricItem}>
                              Avg Focus: <span className={styles.liveMetricVal}>{primaryHealth.avg_focus}%</span>
                            </span>
                          )}
                          {primaryHealth.checkpoint_pass_pct !== null && (
                            <span className={styles.liveMetricItem}>
                              Checkpoints: <span className={styles.liveMetricVal}>{primaryHealth.checkpoint_pass_pct}%</span>
                            </span>
                          )}
                          <span className={styles.liveMetricItem}>
                            Alerts: <span className={styles.liveMetricVal}>{primaryHealth.proctor_alerts}</span>
                          </span>
                        </>
                      ) : (
                        <span>{stats.active_session_count} live lab session running now</span>
                      )}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  className={styles.liveConductorBtn}
                  onClick={() => router.push(activeConductorPath)}
                >
                  Open Conductor <ArrowRight size={14} />
                </button>
              </div>
            )}

            {/* 3. URL-Synced Subject Filter & Refresh Toolbar */}
            <div className={styles.toolbarRow}>
              <div className={styles.toolbarLeft}>
                <Filter size={15} className={styles.toolbarIcon} />
                <label htmlFor="instr-subject-filter" className={styles.toolbarLabel}>Subject:</label>
                <select
                  id="instr-subject-filter"
                  aria-label="Filter by subject"
                  className={styles.toolbarSelect}
                  value={subjectId}
                  onChange={(e) => handleSubjectChange(e.target.value)}
                >
                  <option value="">All Assigned Subjects ({subjects.length})</option>
                  {subjects.map((sub) => (
                    <option key={sub.id} value={sub.id}>
                      {sub.name} ({sub.code})
                    </option>
                  ))}
                </select>
                {subjectId && (
                  <button type="button" className={styles.clearFilterBtn} onClick={() => handleSubjectChange('')}>
                    Clear
                  </button>
                )}
              </div>
              <button
                type="button"
                className={styles.refreshBtn}
                onClick={handleRefreshAll}
                disabled={isFetching}
                title="Refresh dashboard metrics"
              >
                <RefreshCw size={14} className={isFetching ? styles.spinIcon : ''} />
                <span>{isFetching ? 'Syncing…' : 'Refresh'}</span>
              </button>
            </div>

            {isError && (
              <div className={styles.errorBanner} role="alert">
                <span className={styles.errorBannerText}>
                  <AlertCircle size={16} /> Could not load instructor dashboard metrics.
                </span>
                <button type="button" className={styles.retryBtn} onClick={handleRefreshAll}>
                  Retry
                </button>
              </div>
            )}

            {/* 4. Four-Column Accessible KPI Stat Strip */}
            <div className={styles.statCardsGrid}>
              <button
                type="button"
                className={styles.statCard}
                onClick={() => router.push('/instructor/analytics?tab=students')}
              >
                <div className={`${styles.statIcon} ${styles.statIconPurple}`}>
                  <Users size={20} color="#fff" />
                </div>
                <div className={styles.statBody}>
                  <span className={styles.statLabel}>My Students</span>
                  <div className={styles.statValue}>{stats.student_count}</div>
                  <span className={styles.statTrendPositive}>
                    {stats.sections_taught ? `${stats.sections_taught} section${stats.sections_taught === 1 ? '' : 's'} assigned` : 'Enrolled students'}
                  </span>
                </div>
              </button>

              <button
                type="button"
                className={styles.statCard}
                onClick={() => router.push('/instructor/experiments')}
              >
                <div className={`${styles.statIcon} ${styles.statIconGreen}`}>
                  <FlaskConical size={20} color="#fff" />
                </div>
                <div className={styles.statBody}>
                  <span className={styles.statLabel}>My Experiments</span>
                  <div className={styles.statValue}>{stats.experiment_count}</div>
                  <span className={styles.statTrendPositive}>
                    {stats.new_experiments_this_month ? `↑ ${stats.new_experiments_this_month} new this month` : 'Active lab modules'}
                  </span>
                </div>
              </button>

              <button
                type="button"
                className={styles.statCard}
                onClick={() => router.push(stats.active_session_count > 0 ? activeConductorPath : '/instructor/sessions')}
              >
                <div className={`${styles.statIcon} ${styles.statIconBlue}`}>
                  <PlayCircle size={20} color="#fff" />
                </div>
                <div className={styles.statBody}>
                  <span className={styles.statLabel}>Active Sessions</span>
                  <div className={styles.statValue}>{stats.active_session_count}</div>
                  <span className={styles.statTrendNeutral}>
                    {stats.active_session_count > 0
                      ? (stats.active_session_started_min_ago != null
                          ? `Live · ${stats.active_session_started_min_ago}m ago`
                          : `${stats.active_session_count} live now`)
                      : `${upcomingSessions.length} upcoming`}
                  </span>
                </div>
              </button>

              <button
                type="button"
                className={styles.statCard}
                onClick={() => router.push('/instructor/grading')}
              >
                <div className={`${styles.statIcon} ${styles.statIconAmber}`}>
                  <ClipboardCheck size={20} color="#fff" />
                </div>
                <div className={styles.statBody}>
                  <span className={styles.statLabel}>Pending Grading</span>
                  <div className={styles.statValue}>{stats.pending_grading_count}</div>
                  <span className={stats.pending_grading_count > 0 ? styles.statTrendWarning : styles.statTrendPositive}>
                    {stats.pending_grading_count > 0
                      ? (stats.new_pending_since_yesterday
                          ? `+${stats.new_pending_since_yesterday} in last 24h`
                          : `${stats.pending_grading_count} awaiting review`)
                      : 'All graded'}
                  </span>
                </div>
              </button>
            </div>

            {/* 5. Attention Needed Action Strip (Wired to /dashboard/attention) */}
            {attentionItems.length > 0 && (
              <div className={styles.attentionStrip} role="region" aria-label="Attention Needed">
                <div className={styles.attentionHeader}>
                  <h2 className={styles.attentionTitle}>
                    <ShieldAlert size={15} color="#dc2626" />
                    Attention Needed
                  </h2>
                  <span className={styles.attentionCountBadge}>
                    {attentionItems.length} signal{attentionItems.length === 1 ? '' : 's'}
                  </span>
                </div>
                <div className={styles.attentionGrid}>
                  {attentionItems.slice(0, 4).map((item, idx) => (
                    <button
                      type="button"
                      key={item.signal + idx}
                      className={`${styles.attentionChip} ${
                        item.severity === 3
                          ? styles.attentionSev3
                          : item.severity === 2
                            ? styles.attentionSev2
                            : styles.attentionSev1
                      }`}
                      onClick={() => router.push(item.link || '/instructor/dashboard')}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div className={styles.attentionChipTitle}>{item.title}</div>
                        <div className={styles.attentionChipDetail}>{item.detail}</div>
                      </div>
                      <ArrowRight size={14} color="#64748b" style={{ flexShrink: 0, marginTop: 2 }} />
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* ── Mobile Quick Actions + Segmented Tabs ── */}
            <div className={styles.mobileQuickActionRow}>
              <button type="button" className={styles.mobileQuickActionBtn} style={{ border: 'none' }} onClick={() => router.push(activeConductorPath)}>
                <div className={styles.mobileQuickIcon} style={{ background: '#f3e8ff', color: '#7c3aed' }}>
                  <Video size={18} />
                </div>
                <span className={styles.mobileQuickLabel}>Live Lab</span>
              </button>

              <button type="button" className={styles.mobileQuickActionBtn} style={{ border: 'none' }} onClick={() => router.push('/instructor/sessions/schedule')}>
                <div className={styles.mobileQuickIcon} style={{ background: '#e0f2fe', color: '#0284c7' }}>
                  <Calendar size={18} />
                </div>
                <span className={styles.mobileQuickLabel}>Schedule</span>
              </button>

              <button type="button" className={styles.mobileQuickActionBtn} style={{ border: 'none' }} onClick={() => router.push('/instructor/grading')}>
                <div className={styles.mobileQuickIcon} style={{ background: '#fef3c7', color: '#d97706' }}>
                  <ClipboardCheck size={18} />
                </div>
                {stats.pending_grading_count > 0 && (
                  <span className={styles.mobileQuickBadge}>{stats.pending_grading_count}</span>
                )}
                <span className={styles.mobileQuickLabel}>Grading</span>
              </button>

              <button type="button" className={styles.mobileQuickActionBtn} style={{ border: 'none' }} onClick={() => router.push('/instructor/reports')}>
                <div className={styles.mobileQuickIcon} style={{ background: '#dcfce7', color: '#16a34a' }}>
                  <BarChart2 size={18} />
                </div>
                <span className={styles.mobileQuickLabel}>Reports</span>
              </button>
            </div>

            <div className={styles.mobileSegmentedControl} role="tablist" aria-label="Dashboard sections">
              <button
                type="button"
                role="tab"
                aria-selected={mobileTab === 'sessions'}
                className={`${styles.mobileSegmentBtn} ${mobileTab === 'sessions' ? styles.mobileSegmentActive : ''}`}
                onClick={() => setMobileTab('sessions')}
              >
                <Calendar size={13} /> Sessions
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mobileTab === 'feed'}
                className={`${styles.mobileSegmentBtn} ${mobileTab === 'feed' ? styles.mobileSegmentActive : ''}`}
                onClick={() => setMobileTab('feed')}
              >
                <Activity size={13} /> Feed {stats.pending_grading_count > 0 ? `(${stats.pending_grading_count})` : ''}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mobileTab === 'analytics'}
                className={`${styles.mobileSegmentBtn} ${mobileTab === 'analytics' ? styles.mobileSegmentActive : ''}`}
                onClick={() => setMobileTab('analytics')}
              >
                <BarChart2 size={13} /> Analytics
              </button>
            </div>

            {/* ── MOBILE TAB VIEW (reuses single-source panel renderers) ── */}
            <div className={styles.mobileOnlyLayout}>
              {mobileTab === 'sessions' && (
                <>
                  {renderCalendarPanel(true)}
                  {renderUpcomingSessionsPanel(false)}
                </>
              )}
              {mobileTab === 'feed' && (
                <>
                  {renderRecentSubmissionsPanel()}
                  {renderRecentActivityPanel()}
                </>
              )}
              {mobileTab === 'analytics' && (
                <>
                  {renderStudentPerformancePanel(true)}
                  {renderConceptMasteryPanel()}
                </>
              )}
            </div>

            {/* ── DESKTOP MULTI-COLUMN VIEW ── */}
            <div className={styles.desktopOnlyLayout}>
              <div className={styles.middleGrid}>
                {renderUpcomingSessionsPanel(true)}
                {renderStudentPerformancePanel(true)}
              </div>
              {renderRecentSubmissionsPanel()}
            </div>
          </div>

          {/* ── Balanced Right Rail (Desktop Only) ─────────────────────────── */}
          <aside className={styles.rightRail} aria-label="Schedule and activity sidebar">
            {renderCalendarPanel(false)}

            <div className={styles.panelCard}>
              <div className={styles.panelHeader}>
                <div className={styles.panelTitleGroup}>
                  <Zap size={18} className={styles.panelTitleIcon} />
                  <h2>Quick Actions</h2>
                </div>
              </div>

              <div className={styles.quickGrid}>
                <button type="button" className={styles.quickTile} style={{ border: '1px solid #f1f5f9', fontFamily: 'inherit' }} onClick={() => router.push('/instructor/experiments/new')}>
                  <div className={styles.quickTileIconWrap}>
                    <Plus size={18} color="#7c3aed" />
                  </div>
                  <span className={styles.quickTileLabel}>New Experiment</span>
                </button>

                <button type="button" className={styles.quickTile} style={{ border: '1px solid #f1f5f9', fontFamily: 'inherit' }} onClick={() => router.push(activeConductorPath)}>
                  <div className={styles.quickTileIconWrap}>
                    <Video size={18} color="#2563eb" />
                  </div>
                  <span className={styles.quickTileLabel}>{stats.active_session_count > 0 ? 'Open Conductor' : 'Start Session'}</span>
                </button>

                <button type="button" className={styles.quickTile} style={{ border: '1px solid #f1f5f9', fontFamily: 'inherit', position: 'relative' }} onClick={() => router.push('/instructor/grading')}>
                  <div className={styles.quickTileIconWrap}>
                    <FileEdit size={18} color="#7c3aed" />
                  </div>
                  <span className={styles.quickTileLabel}>
                    Grade Queue{stats.pending_grading_count > 0 ? ` (${stats.pending_grading_count})` : ''}
                  </span>
                </button>

                <button type="button" className={styles.quickTile} style={{ border: '1px solid #f1f5f9', fontFamily: 'inherit' }} onClick={() => router.push('/instructor/reports')}>
                  <div className={styles.quickTileIconWrap}>
                    <BarChart2 size={18} color="#7c3aed" />
                  </div>
                  <span className={styles.quickTileLabel}>View Reports</span>
                </button>
              </div>
            </div>

            {renderConceptMasteryPanel()}
            {renderRecentActivityPanel()}
          </aside>
        </div>
      )}
    </InstructorShell>
  );
}

export default function InstructorDashboard() {
  return (
    <Suspense
      fallback={
        <InstructorShell activePage="Dashboard">
          <DashboardSkeleton />
        </InstructorShell>
      }
    >
      <InstructorDashboardInner />
    </Suspense>
  );
}
