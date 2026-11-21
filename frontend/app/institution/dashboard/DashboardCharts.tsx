'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid
} from 'recharts';
import { BarChart2, Activity } from 'lucide-react';
import type { InstitutionDashboard } from '@/services/institution.service';
import styles from './page.module.css';

export default function DashboardCharts({ data, stats }: {
  data: InstitutionDashboard | undefined;
  stats: InstitutionDashboard['stats'] | undefined;
}) {
  const router = useRouter();
  const [growthPeriod, setGrowthPeriod] = useState<'3m' | '6m'>('6m');
  const [sessionPeriod, setSessionPeriod] = useState<'3d' | 'week'>('week');
  const [showStudents, setShowStudents] = useState(true);
  const [showInstructors, setShowInstructors] = useState(true);
  const [showScheduled, setShowScheduled] = useState(true);
  const [showCompleted, setShowCompleted] = useState(true);
  const [showLive, setShowLive] = useState(true);

  const fullGrowth = data?.growth_chart || [];
  const visibleGrowth = growthPeriod === '3m' ? fullGrowth.slice(-3) : fullGrowth.slice(-6);
  const fullSession = data?.session_activity || [];
  const visibleSession = sessionPeriod === '3d' ? fullSession.slice(-3) : fullSession;
  const hasSessionData = visibleSession.some(
    d => (d.scheduled || 0) + (d.completed || 0) + (d.live || 0) > 0
  );

  return (
    <>
      {/* Card 1: Student & Instructor Growth */}
      <div className={styles.chartCard}>
        <div className={styles.cardHeader}>
          <div className={styles.cardTitleGroup}>
            <BarChart2 size={18} className={styles.cardTitleIcon} />
            <h3 className={styles.cardTitle}>Student &amp; Instructor Growth</h3>
          </div>
          <select
            aria-label="Growth timeframe"
            className={styles.cardSelect}
            value={growthPeriod}
            onChange={e => setGrowthPeriod(e.target.value as '3m' | '6m')}
          >
            <option value="6m">Last 6 Months</option>
            <option value="3m">Last 3 Months</option>
          </select>
        </div>

        <div className={styles.chartLegendRow}>
          <div className={styles.legendItems}>
            <button
              type="button"
              onClick={() => setShowStudents(v => (v && !showInstructors ? v : !v))}
              className={styles.legendToggle}
              data-active={showStudents}
              title="Toggle Students series"
            >
              <span className={styles.legendDot} style={{ background: '#4f46e5' }} />
              Students
            </button>
            <button
              type="button"
              onClick={() => setShowInstructors(v => (v && !showStudents ? v : !v))}
              className={styles.legendToggle}
              data-active={showInstructors}
              title="Toggle Instructors series"
            >
              <span className={styles.legendDot} style={{ background: '#64748b' }} />
              Instructors
            </button>
          </div>
          <div className={styles.legendCallout}>
            {stats?.students ?? 0} {stats?.students === 1 ? 'Student' : 'Students'} · {stats?.instructors ?? 0} {stats?.instructors === 1 ? 'Instructor' : 'Instructors'}
          </div>
        </div>

        <div className={styles.chartArea}>
          {visibleGrowth.length === 0 ? (
            <div className={styles.chartEmpty}>No enrollment history yet.</div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={visibleGrowth}
                margin={{ top: 10, right: 12, left: -16, bottom: 8 }}
                barGap={6}
                barCategoryGap="24%"
                onClick={() => router.push('/institution/users')}
                style={{ cursor: 'pointer' }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis
                  dataKey="month"
                  interval={0}
                  height={24}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: '#475569', fontSize: 11, fontWeight: 500 }}
                  dy={4}
                />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#64748b', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: '#ffffff', borderRadius: 10, border: '1px solid #e2e8f0', boxShadow: '0 4px 14px rgba(15,23,42,0.08)' }}
                  labelStyle={{ fontWeight: 700, color: '#0f172a' }}
                />
                {showStudents && <Bar dataKey="students" name="Students" fill="#4f46e5" radius={[5, 5, 0, 0]} barSize={20} maxBarSize={28} isAnimationActive={false} />}
                {showInstructors && <Bar dataKey="instructors" name="Instructors" fill="#64748b" radius={[5, 5, 0, 0]} barSize={20} maxBarSize={28} isAnimationActive={false} />}
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Card 2: Session Activity */}
      <div className={styles.chartCard}>
        <div className={styles.cardHeader}>
          <div className={styles.cardTitleGroup}>
            <Activity size={18} className={styles.cardTitleIcon} />
            <h3 className={styles.cardTitle}>Session Activity</h3>
          </div>
          <select
            aria-label="Session activity timeframe"
            className={styles.cardSelect}
            value={sessionPeriod}
            onChange={e => setSessionPeriod(e.target.value as '3d' | 'week')}
          >
            <option value="week">Last 7 Days</option>
            <option value="3d">Last 3 Days</option>
          </select>
        </div>

        <div className={styles.chartLegendRow}>
          <div className={styles.legendItems}>
            <button
              type="button"
              onClick={() => setShowScheduled(v => !v)}
              className={styles.legendToggle}
              data-active={showScheduled}
              title="Toggle Scheduled series"
            >
              <span className={styles.legendDot} style={{ background: '#c084fc' }} />
              Scheduled
            </button>
            <button
              type="button"
              onClick={() => setShowCompleted(v => !v)}
              className={styles.legendToggle}
              data-active={showCompleted}
              title="Toggle Completed series"
            >
              <span className={styles.legendDot} style={{ background: '#10b981' }} />
              Completed
            </button>
            <button
              type="button"
              onClick={() => setShowLive(v => !v)}
              className={styles.legendToggle}
              data-active={showLive}
              title="Toggle Live series"
            >
              <span className={styles.legendDot} style={{ background: '#6366f1' }} />
              Live
            </button>
          </div>
        </div>

        <div className={styles.chartArea}>
          {!hasSessionData ? (
            <div className={styles.chartEmpty}>
              <span>No lab sessions in this window.</span>
              <button
                type="button"
                className={styles.viewAllLink}
                onClick={() => router.push('/institution/sessions')}
              >
                Schedule a session
              </button>
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={visibleSession}
                margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
                barGap={2}
                onClick={() => router.push('/institution/sessions')}
                style={{ cursor: 'pointer' }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f3f4f6" />
                <XAxis dataKey="day" interval={0} tickLine={false} axisLine={false} tick={{ fill: '#6b7280', fontSize: 11 }} />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: '#ffffff', borderRadius: 10, border: '1px solid #ede9fe', boxShadow: '0 4px 14px rgba(0,0,0,0.06)' }}
                  labelStyle={{ fontWeight: 700, color: '#111827' }}
                />
                {showScheduled && <Bar dataKey="scheduled" name="Scheduled" fill="#c084fc" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />}
                {showCompleted && <Bar dataKey="completed" name="Completed" fill="#10b981" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />}
                {showLive && <Bar dataKey="live" name="Live" fill="#6366f1" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />}
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </>
  );
}
