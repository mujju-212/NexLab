'use client';

import { useState } from 'react';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid
} from 'recharts';
import { BarChart2, Activity } from 'lucide-react';
import type { InstitutionDashboard } from '@/services/institution.service';
import styles from './page.module.css';

// Split out of dashboard/page.tsx and loaded via next/dynamic so the whole
// recharts bundle stays out of the dashboard's first-load JS — the KPIs and
// the shell paint immediately, the charts stream in right after.
export default function DashboardCharts({ data, stats }: {
  data: InstitutionDashboard | undefined;
  stats: InstitutionDashboard['stats'] | undefined;
}) {
  const [growthPeriod, setGrowthPeriod] = useState<'3m' | '6m'>('6m');
  const [sessionPeriod, setSessionPeriod] = useState<'3d' | 'week'>('week');
  const fullGrowth = data?.growth_chart || [];
  const visibleGrowth = growthPeriod === '3m' ? fullGrowth.slice(-3) : fullGrowth.slice(-6);
  const fullSession = data?.session_activity || [];
  const visibleSession = sessionPeriod === '3d' ? fullSession.slice(-3) : fullSession;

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
            <span className={styles.legendItem}>
              <span className={styles.legendDot} style={{ background: '#7c3aed' }} />
              Students
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} style={{ background: '#c084fc' }} />
              Instructors
            </span>
          </div>
          <div className={styles.legendCallout}>
            Current: {stats?.students ?? 0} {stats?.students === 1 ? 'Student' : 'Students'} · {stats?.instructors ?? 0} {stats?.instructors === 1 ? 'Instructor' : 'Instructors'}
          </div>
        </div>

        <div className={styles.chartArea}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={visibleGrowth}
              margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
              barGap={4}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f3f4f6" />
              <XAxis dataKey="month" tickLine={false} axisLine={false} tick={{ fill: '#6b7280', fontSize: 11 }} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#9ca3af', fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: '#ffffff', borderRadius: 10, border: '1px solid #ede9fe', boxShadow: '0 4px 14px rgba(0,0,0,0.06)' }}
                labelStyle={{ fontWeight: 700, color: '#111827' }}
              />
              <Bar dataKey="students" fill="#7c3aed" radius={[5, 5, 0, 0]} maxBarSize={22} isAnimationActive={false} />
              <Bar dataKey="instructors" fill="#c084fc" radius={[5, 5, 0, 0]} maxBarSize={22} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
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
            <span className={styles.legendItem}>
              <span className={styles.legendDot} style={{ background: '#c084fc' }} />
              Scheduled
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} style={{ background: '#10b981' }} />
              Completed
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} style={{ background: '#6366f1' }} />
              Live
            </span>
          </div>
        </div>

        <div className={styles.chartArea}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={visibleSession}
              margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
              barGap={2}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f3f4f6" />
              <XAxis dataKey="day" interval={0} tickLine={false} axisLine={false} tick={{ fill: '#6b7280', fontSize: 11 }} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#9ca3af', fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: '#ffffff', borderRadius: 10, border: '1px solid #ede9fe', boxShadow: '0 4px 14px rgba(0,0,0,0.06)' }}
                labelStyle={{ fontWeight: 700, color: '#111827' }}
              />
              <Bar dataKey="scheduled" fill="#c084fc" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />
              <Bar dataKey="completed" fill="#10b981" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />
              <Bar dataKey="live" fill="#6366f1" radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </>
  );
}
