'use client';

import React from 'react';
import { Download } from 'lucide-react';
import hub from '@/app/instructor/grading/hub.module.css';

interface AnalyticsViewProps {
  stats: any;
  classAvg: string;
  totalStudents: number;
  onExportCSV: () => void;
}

export default function AnalyticsView({
  stats,
  classAvg,
  totalStudents,
  onExportCSV,
}: AnalyticsViewProps) {
  const atRiskCount = stats?.at_risk_count ?? 0;
  const assessedCount = stats?.assessed_student_count ?? totalStudents;
  const atRiskPct = assessedCount ? Math.round((atRiskCount / assessedCount) * 100) : 0;
  const hasStats = stats?.class_average != null;
  const distribution = stats?.distribution ?? {};
  const distBars = [
    { label: '0-40', count: distribution['0-40'] ?? 0, highlight: false },
    { label: '40-60', count: distribution['40-60'] ?? 0, highlight: false },
    { label: '60-75', count: distribution['60-75'] ?? 0, highlight: false },
    { label: '75-90', count: distribution['75-90'] ?? 0, highlight: false },
    { label: '90-100', count: distribution['90-100'] ?? 0, highlight: false },
  ];
  const distMax = Math.max(...distBars.map(b => b.count), 1);

  return (
    <div className={hub.viewContainer}>
      {/* Top 5 KPI Stat Cards + Export CSV */}
      <div className={hub.analyticsTopGrid}>
        {/* Card 1: Class average */}
        <div className={hub.kpiCardV2}>
          <span className={hub.kpiCardTitle}>Class average</span>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
            <span className={hub.kpiCardNumber}>
              {stats?.class_average != null ? stats.class_average : '—'}
            </span>
          </div>
        </div>

        {/* Card 2: Median score */}
        <div className={hub.kpiCardV2}>
          <span className={hub.kpiCardTitle}>Median score</span>
          <span className={hub.kpiCardNumber}>
            {stats?.median_score != null ? stats.median_score : '—'}
          </span>
        </div>

        {/* Card 3: Pass rate */}
        <div className={hub.kpiCardV2}>
          <span className={hub.kpiCardTitle}>Pass rate (&gt;=50)</span>
          <span className={hub.kpiCardNumber}>
            {stats?.pass_rate != null ? `${stats.pass_rate}%` : '—'}
          </span>
        </div>

        {/* Card 4: Top performers */}
        <div className={hub.kpiCardV2}>
          <span className={hub.kpiCardTitle}>Top performers</span>
          <span className={hub.kpiCardNumber}>
            {stats?.top_performers_count ?? 0}
            <span className={hub.kpiCardUnit}> (&gt;=90)</span>
          </span>
        </div>

        {/* Card 5: At-risk */}
        <div className={hub.kpiCardV2}>
          <span className={hub.kpiCardTitle}>At-Risk</span>
          <span className={hub.kpiCardNumber} style={{ color: '#dc2626' }}>
            {atRiskCount}
            <span className={hub.kpiCardUnit}> ({atRiskPct}%)</span>
          </span>
        </div>

        {/* Export CSV button */}
        <button
          type="button"
          className={hub.iconBtn}
          style={{ height: 42, padding: '0 16px' }}
          onClick={onExportCSV}
        >
          <Download size={14} /> Export CSV
        </button>
      </div>

      {/* 3 Visualizations Grid */}
      <div className={hub.analyticsVizGrid}>
        {/* Card 1: Grade distribution */}
        <div className={hub.whiteCard}>
          <div className={hub.cardHeading}>Grade distribution</div>
          <div className={hub.histogramBox} style={{ height: 160 }}>
            {distBars.map(b => (
              <div key={b.label} className={hub.histogramCol}>
                <span className={hub.histogramValue}>{b.count}</span>
                <div
                  className={`${hub.histogramBar} ${b.highlight ? hub.histogramBarHighlight : ''}`}
                  style={{ height: `${Math.max(4, Math.round((b.count / distMax) * 100))}%` }}
                />
                <span className={hub.histogramLabel}>{b.label}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Card 2: Submission & Grading Coverage (Real Stats) */}
        <div className={hub.whiteCard}>
          <div className={hub.cardHeading}>Submission &amp; Grading Coverage</div>
          {hasStats ? (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12, marginTop: 12 }}>
              <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Graded Submissions</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#0f172a', marginTop: 4 }}>{stats?.graded_submissions ?? 0}</div>
                <div style={{ fontSize: 11.5, color: '#64748b' }}>of {stats?.total_submissions ?? 0} submitted</div>
              </div>
              <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Pending Review</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#d97706', marginTop: 4 }}>{stats?.pending_submissions ?? 0}</div>
                <div style={{ fontSize: 11.5, color: '#64748b' }}>awaiting sign-off</div>
              </div>
              <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Pass Rate</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#059669', marginTop: 4 }}>{stats?.pass_rate != null ? `${stats.pass_rate}%` : '—'}</div>
                <div style={{ fontSize: 11.5, color: '#64748b' }}>Median: {stats?.median_score != null ? stats.median_score : '—'}</div>
              </div>
              <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Top Performers (90+)</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: '#7c3aed', marginTop: 4 }}>{stats?.top_performers_count ?? 0}</div>
                <div style={{ fontSize: 11.5, color: '#64748b' }}>Integrity flags: {stats?.flag_count ?? 0}</div>
              </div>
            </div>
          ) : (
            <div style={{ padding: '28px 12px', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
              No graded submissions yet for this scope.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
