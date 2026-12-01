'use client';

import React from 'react';
import type { UnifiedStudentOverview } from '@/services/student-analytics.service';
import { TopStandingsRow } from './TopStandingsRow';
import { MetricSummaryCards } from './MetricSummaryCards';
import { LearningTrendCard } from './LearningTrendCard';
import { StrongestWeakestCard } from './StrongestWeakestCard';
import { RecentActivityCard } from './RecentActivityCard';
import { UpcomingGoalsCard } from './UpcomingGoalsCard';
import { AchievementsCard } from './AchievementsCard';
import styles from './growth-overview.module.css';

interface OverviewTabProps {
  overview: UnifiedStudentOverview | null;
  onNavigateTab: (tab: string) => void;
  studentName?: string;
  rollNumber?: string | null;
  department?: string | null;
  dateRange?: string;
  subjectCount?: number | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({
  overview,
  onNavigateTab,
  studentName,
  rollNumber,
  department,
  dateRange,
  subjectCount,
  loading = false,
  error,
  onRetry,
}) => {
  if (loading) return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
        {[0, 1, 2].map((i) => (
          <div key={i} style={{ height: 112, borderRadius: 16, background: '#f1f5f9', border: '1px solid #e2e8f0' }} />
        ))}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} style={{ height: 92, borderRadius: 14, background: '#f8fafc', border: '1px solid #e2e8f0' }} />
        ))}
      </div>
    </div>
  );
  if (error) return (
    <div role="alert" style={{ padding: '1.75rem', border: '1px solid #fecaca', borderRadius: 16, color: '#991b1b', background: '#fef2f2', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, textAlign: 'center' }}>
      <p style={{ margin: 0, fontWeight: 600, fontSize: 15 }}>Could not load your analytics right now.</p>
      <p style={{ margin: 0, fontSize: 13, color: '#7f1d1d' }}>Please retry to fetch your live academic and practice records.</p>
      <button onClick={onRetry} style={{ marginTop: 4, padding: '8px 18px', borderRadius: 10, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 600, fontSize: 13, cursor: 'pointer' }}>Retry</button>
    </div>
  );
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── Row 1: Profile & Standings (3 Cards) ── */}
      <TopStandingsRow
        overview={overview}
        studentName={studentName}
        rollNumber={rollNumber}
        department={department}
        subjectCount={subjectCount}
      />

      {/* ── Row 2: 4 Metric Summary Cards ── */}
      <MetricSummaryCards overview={overview} />

      {/* ── Row 3: Learning Trend (Left) & Strongest/Weakest Areas (Right) ── */}
      <div className={styles.middleGrid}>
        <LearningTrendCard overview={overview} />
        <StrongestWeakestCard
          overview={overview}
          onNavigateTab={onNavigateTab}
        />
      </div>

      {/* ── Row 4: Recent Activity, Upcoming Goals, Achievements (3 Columns) ── */}
      <div className={styles.bottomGrid}>
        <RecentActivityCard overview={overview} />
        <UpcomingGoalsCard overview={overview} />
        <AchievementsCard overview={overview} />
      </div>
    </div>
  );
};
