'use client';
import { getAvatarInitials } from '@/lib/name-utils';

import React, { useState, useMemo } from 'react';
import {
  Users,
  TrendingUp,
  Zap,
  AlertTriangle,
  PieChart as PieIcon,
  BarChart3,
  Clock,
  MoreHorizontal,
  ChevronRight,
  Info,
  CheckSquare,
  Square,
  Sparkles,
  ExternalLink,
  X,
  Search,
  ArrowUpDown,
} from 'lucide-react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip as RechartsTooltip,
  AreaChart,
  Area,
} from 'recharts';
import Sparkline from '@/components/analytics/Sparkline';
import DeltaPill from '@/components/analytics/DeltaPill';
import { MetricValue } from '@/components/analytics/MetricValue';
import styles from './instructor-analytics.module.css';
import {
  analyticsService,
  type InstructorOverviewData,
  type NeedsAttentionStudent,
} from '@/services/analytics.service';

interface OverviewTabProps {
  data: InstructorOverviewData;
  onSelectStudent: (studentId: string) => void;
  onViewAllStudents?: () => void;
  onActionClick?: (action: string, student: NeedsAttentionStudent) => void;
}

function getAvatarColors(name: string, roll: string) {
  const colors = [
    { bg: '#dbeafe', text: '#1d4ed8' },
    { bg: '#ede9fe', text: '#6d28d9' },
    { bg: '#f3e8ff', text: '#7e22ce' },
    { bg: '#ffedd5', text: '#c2410c' },
    { bg: '#d1fae5', text: '#047857' },
  ];
  const key = (name || roll || 'S').trim();
  let hash = 0;
  for (let i = 0; i < key.length; i++) {
    hash = key.charCodeAt(i) + ((hash << 5) - hash);
  }
  return colors[Math.abs(hash) % colors.length];
}

function getInitials(name?: string | null): string {
  return getAvatarInitials(name, 'ST');
}

// Mini SVG sparkline for table
function TableSparkline({ trend }: { trend: 'deteriorating' | 'improving' | 'stable' }) {
  const isUp = trend === 'improving';
  const strokeColor = isUp ? '#10b981' : '#ef4444';
  const d = isUp
    ? 'M 2 18 Q 12 20, 22 14 T 42 6 T 60 4'
    : 'M 2 4 Q 14 6, 24 12 T 44 16 T 60 20';

  return (
    <svg width="60" height="22" viewBox="0 0 64 24" style={{ overflow: 'visible' }}>
      <path
        d={d}
        fill="none"
        stroke={strokeColor}
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// Custom interactive tooltip for Risk Trend chart
function CustomTrendTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((acc: number, p: any) => acc + (p.value || 0), 0);
  return (
    <div
      style={{
        background: '#0f172a',
        color: '#ffffff',
        padding: '8px 12px',
        borderRadius: 8,
        fontSize: '0.725rem',
        boxShadow: '0 8px 24px rgba(0,0,0,0.3)',
        border: '1px solid #334155',
        minWidth: 120,
      }}
    >
      <div style={{ fontWeight: 700, marginBottom: 4, borderBottom: '1px solid #334155', paddingBottom: 3 }}>
        {label} 2026
      </div>
      {payload.map((p: any) => (
        <div
          key={p.dataKey}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            margin: '3px 0',
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <span style={{ width: 6, height: 6, borderRadius: '50%', background: p.color }} />
            <span style={{ textTransform: 'capitalize' }}>{p.dataKey}:</span>
          </span>
          <strong style={{ color: '#fff' }}>{p.value}</strong>
        </div>
      ))}
      <div
        style={{
          borderTop: '1px solid #334155',
          marginTop: 4,
          paddingTop: 3,
          display: 'flex',
          justifyContent: 'space-between',
          color: '#cbd5e1',
        }}
      >
        <span>Total At-Risk:</span>
        <strong style={{ color: '#f59e0b' }}>{total}</strong>
      </div>
    </div>
  );
}

export function OverviewTab({
  data,
  onSelectStudent,
  onViewAllStudents,
  onActionClick,
}: OverviewTabProps) {
  // ── State for Interactive Features ──
  const [activeRiskFilter, setActiveRiskFilter] = useState<'all' | 'critical' | 'high' | 'watch'>('all');
  const [selectedStudentIds, setSelectedStudentIds] = useState<Record<string, boolean>>({});
  const [bulkStatusMsg, setBulkStatusMsg] = useState<string | null>(null);
  const [hoveredRiskBand, setHoveredRiskBand] = useState<string | null>(null);
  const [hoveredQualityGrade, setHoveredQualityGrade] = useState<string | null>(null);
  const [selectedQuadrant, setSelectedQuadrant] = useState<string | null>(null);
  const [hoveredStudentId, setHoveredStudentId] = useState<string | null>(null);
  const [hoveredScatterStudent, setHoveredScatterStudent] = useState<any | null>(null);
  const [trendVisibility, setTrendVisibility] = useState({ critical: true, high: true, watch: true });
  const [selectedQualityGrade, setSelectedQualityGrade] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortKey, setSortKey] = useState<'student_name' | 'risk_band' | 'score'>('score');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const handleSort = (key: 'student_name' | 'risk_band' | 'score') => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'student_name' ? 'asc' : 'desc');
    }
  };

  // Honest empty state: zeros until the API answers. Never invented numbers.
  const kpis = data?.kpis || {
    active_students: { value: null, total_enrolled: null, delta: null, label: 'enrolled', sparkline: [] },
    class_avg_grade: { value: null, delta: null, label: 'class average score', sparkline: [] },
    focus_engagement: { value: null, delta: null, label: 'active participation', sparkline: [] },
    needs_attention: { value: null, total_at_risk: null, delta: null, label: 'students at risk', sparkline: [] },
  };

  // Delta badge: reflects the API's real delta, neutral when there's no movement.
  const renderDelta = (kpi: { delta?: number; delta_direction?: string }) => {
    const d = Number(kpi?.delta ?? 0);
    if (!d) return <span className={styles.kpiBadgeNeutral}>—</span>;
    const up = (kpi?.delta_direction || 'up') === 'up';
    return (
      <span className={up ? styles.kpiBadgeGreen : styles.kpiBadgeRed}>
        {up ? '↑' : '↓'} {Math.abs(d)}%
      </span>
    );
  };

  const studentsList = data?.needs_attention_students || [];

  // Filter & sort students based on risk band pills, search query, and sort column
  const filteredStudents = useMemo(() => {
    const bandRank: Record<string, number> = { critical: 3, high: 2, watch: 1, ok: 0 };
    let list = studentsList;
    if (activeRiskFilter !== 'all') {
      list = list.filter((s) => s.risk_band === activeRiskFilter);
    }
    const q = searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (s) =>
          (s.student_name || '').toLowerCase().includes(q) ||
          (s.roll_number || '').toLowerCase().includes(q) ||
          (s.primary_warning_driver || '').toLowerCase().includes(q),
      );
    }
    return [...list].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'student_name') {
        cmp = (a.student_name || '').localeCompare(b.student_name || '');
      } else if (sortKey === 'risk_band') {
        cmp = (bandRank[a.risk_band] ?? 0) - (bandRank[b.risk_band] ?? 0);
      } else {
        cmp = (a.score ?? a.risk_score ?? 0) - (b.score ?? b.risk_score ?? 0);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [studentsList, activeRiskFilter, searchQuery, sortKey, sortDir]);

  // Client-side pagination state (10 to 15 students per page)
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(10);

  // Reset page when active filter/search/sort changes
  React.useEffect(() => {
    setCurrentPage(1);
  }, [activeRiskFilter, searchQuery, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filteredStudents.length / pageSize));
  const startIndex = (currentPage - 1) * pageSize;
  const endIndex = Math.min(startIndex + pageSize, filteredStudents.length);
  const paginatedStudents = useMemo(() => {
    return filteredStudents.slice(startIndex, endIndex);
  }, [filteredStudents, startIndex, endIndex]);

  const critCount = studentsList.filter((s) => s.risk_band === 'critical').length;
  const highCount = studentsList.filter((s) => s.risk_band === 'high').length;
  const watchCount = studentsList.filter((s) => s.risk_band === 'watch').length;

  const toggleSelectStudent = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setSelectedStudentIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const toggleSelectAll = () => {
    const allSelected =
      paginatedStudents.length > 0 &&
      paginatedStudents.every((s) => selectedStudentIds[s.student_id]);
    const next: Record<string, boolean> = { ...selectedStudentIds };
    if (allSelected) {
      paginatedStudents.forEach((s) => {
        delete next[s.student_id];
      });
    } else {
      paginatedStudents.forEach((s) => {
        next[s.student_id] = true;
      });
    }
    setSelectedStudentIds(next);
  };

  const selectedCount = Object.values(selectedStudentIds).filter(Boolean).length;

  // Risk Distribution Data
  const baseRiskDistBands = data?.risk_distribution?.bands || [
    { name: 'Critical', count: 0, percentage: 0, color: '#ef4444' },
    { name: 'High',     count: 0, percentage: 0, color: '#f97316' },
    { name: 'Watch',    count: 0, percentage: 0, color: '#f59e0b' },
    { name: 'On Track', count: 0, percentage: 0, color: '#10b981' },
  ];
  const riskDistTotal = data?.risk_distribution?.total_students || 0;
  const riskAssessedSum = baseRiskDistBands.reduce((acc, b) => acc + (b.count || 0), 0);
  const hasUnassessedSlice = baseRiskDistBands.some((b) => /unassessed|unmeasured/i.test(String(b.name)));
  const unassessedCount = Math.max(
    0,
    (data?.risk_distribution as { unmeasured_students?: number } | undefined)?.unmeasured_students ??
      (riskDistTotal - riskAssessedSum),
  );
  const riskDistBands = unassessedCount > 0 && !hasUnassessedSlice
    ? [
        ...baseRiskDistBands,
        {
          name: 'Unassessed',
          count: unassessedCount,
          percentage: riskDistTotal > 0 ? Number(((unassessedCount / riskDistTotal) * 100).toFixed(1)) : 0,
          color: '#cbd5e1',
        },
      ]
    : baseRiskDistBands;

  // Active risk slice details for dynamic center display
  const activeRiskDetails = useMemo(() => {
    if (!hoveredRiskBand) {
      return {
        value: data?.risk_distribution?.total_students || 0,
        label: 'Students',
      };
    }
    const band = riskDistBands.find((b) => b.name === hoveredRiskBand);
    if (!band) return { value: data?.risk_distribution?.total_students || 0, label: 'Students' };
    return {
      value: `${band.count} (${band.percentage}%)`,
      label: band.name,
    };
  }, [hoveredRiskBand, data, riskDistBands]);

  // Risk Trend Data
  // Real snapshot history from the backend; no synthetic points.
  const riskTrendData = data?.risk_trend || [];

  // Axis scale derived from the data we actually have (no fixed 0-15 scale).
  const trendPeak = useMemo(
    () =>
      riskTrendData.reduce(
        (m, d) => Math.max(m, d.critical || 0, d.high || 0, d.watch || 0),
        0,
      ),
    [riskTrendData],
  );
  const trendTop = Math.max(4, trendPeak + 1);

  // Quality Distribution Data
  const qualityBreakdown = data?.quality_distribution?.breakdown || [
    { grade: 'A (≥ 80%)', count: 0, percentage: 0, color: '#8b5cf6' },
    { grade: 'B (60 – 79%)', count: 0, percentage: 0, color: '#0284c7' },
    { grade: 'C (40 – 59%)', count: 0, percentage: 0, color: '#f59e0b' },
    { grade: 'D (< 40%)', count: 0, percentage: 0, color: '#10b981' },
  ];
  const totalSubmissions = data?.quality_distribution?.total_submissions || 0;

  // Active quality slice details for dynamic center display
  const activeQualityDetails = useMemo(() => {
    if (!hoveredQualityGrade) {
      return {
        value: totalSubmissions,
        label: 'Submissions',
      };
    }
    const q = qualityBreakdown.find((b) => b.grade.startsWith(hoveredQualityGrade));
    if (!q) return { value: totalSubmissions, label: 'Submissions' };
    return {
      value: q.count,
      label: `${q.grade.split(' ')[0]} (${q.percentage}%)`,
    };
  }, [hoveredQualityGrade, totalSubmissions, qualityBreakdown]);

  // Struggle Quadrant Data
  const quadrantStudents = data?.struggle_quadrant?.students || [];

  // Quadrant student counts for interactive headers
  const quadrantCounts = useMemo(() => {
    const counts = { thriving: 0, grinding: 0, disengaged: 0, coasting: 0 };
    quadrantStudents.forEach((s) => {
      const q = (s.quadrant || 'disengaged') as keyof typeof counts;
      if (counts[q] !== undefined) counts[q]++;
    });
    return counts;
  }, [quadrantStudents]);

  return (
    <div className={styles.pageContainer}>
      {/* ── 4 KPI CARDS ROW (Interactive Elevation) ── */}
      <div className={styles.kpiGrid}>
        {/* KPI 1: Active Students */}
        <div
          className={styles.kpiCard}
          title="Number of distinct students with recorded lab activity in the selected timeframe."
        >
          <div>
            <div className={styles.kpiTopRow}>
              <div className={styles.kpiIconWrapper} style={{ background: '#f5f3ff', color: '#8b5cf6' }}>
                <Users size={20} />
              </div>
              {renderDelta(kpis.active_students)}
            </div>
            <div className={styles.kpiLabel}>Active Students</div>
          </div>
          <div className={styles.kpiBottomRow}>
            <div>
              <div className={styles.kpiNumber}>
                <MetricValue value={kpis.active_students.value} />
              </div>
              <div className={styles.kpiSubtext}>
                of <MetricValue value={kpis.active_students.total_enrolled} /> enrolled
              </div>
            </div>
            <div className={styles.kpiSparkline}>
              <Sparkline points={kpis.active_students.sparkline} color="#8b5cf6" width={80} height={26} />
            </div>
          </div>
        </div>

        {/* KPI 2: Class Avg Grade */}
        <div
          className={styles.kpiCard}
          title="Mean aggregated final grade across graded submissions."
        >
          <div>
            <div className={styles.kpiTopRow}>
              <div className={styles.kpiIconWrapper} style={{ background: '#eff6ff', color: '#3b82f6' }}>
                <TrendingUp size={20} />
              </div>
              {renderDelta(kpis.class_avg_grade)}
            </div>
            <div className={styles.kpiLabel}>Class Avg Grade</div>
          </div>
          <div className={styles.kpiBottomRow}>
            <div>
              <div className={styles.kpiNumber}>
                {kpis.class_avg_grade.value ?? <MetricValue value={null} />}
              </div>
              <div className={styles.kpiSubtext}>vs previous 30 days</div>
            </div>
            <div className={styles.kpiSparkline}>
              <Sparkline points={kpis.class_avg_grade.sparkline} color="#3b82f6" width={80} height={26} />
            </div>
          </div>
        </div>

        {/* KPI 3: Focus Engagement */}
        <div
          className={styles.kpiCard}
          title="Active telemetry participation score based on IDE interaction and time on task."
        >
          <div>
            <div className={styles.kpiTopRow}>
              <div className={styles.kpiIconWrapper} style={{ background: '#ecfdf5', color: '#10b981' }}>
                <Zap size={20} />
              </div>
              {renderDelta(kpis.focus_engagement)}
            </div>
            <div className={styles.kpiLabel}>Focus Engagement</div>
          </div>
          <div className={styles.kpiBottomRow}>
            <div>
              <div className={styles.kpiNumber}>
                {kpis.focus_engagement.value ?? <MetricValue value={null} />}
              </div>
              <div className={styles.kpiSubtext}>active participation</div>
            </div>
            <div className={styles.kpiSparkline}>
              <Sparkline points={kpis.focus_engagement.sparkline} color="#10b981" width={80} height={26} />
            </div>
          </div>
        </div>

        {/* KPI 4: Needs Attention */}
        <div
          className={styles.kpiCard}
          onClick={() => setActiveRiskFilter(activeRiskFilter === 'all' ? 'watch' : 'all')}
          title="Click to filter at-risk students."
          style={{ cursor: 'pointer' }}
        >
          <div>
            <div className={styles.kpiTopRow}>
              <div className={styles.kpiIconWrapper} style={{ background: '#fef2f2', color: '#ef4444' }}>
                <AlertTriangle size={20} />
              </div>
              {renderDelta(kpis.needs_attention)}
            </div>
            <div className={styles.kpiLabel}>Needs Attention</div>
          </div>
          <div className={styles.kpiBottomRow}>
            <div>
              <div className={styles.kpiNumber}>
                <MetricValue value={Math.max(Number(kpis.needs_attention.value ?? 0), critCount + highCount + watchCount)} />
              </div>
              <div className={styles.kpiSubtext}>
                {critCount} critical · {highCount} high · {watchCount} watch
              </div>
            </div>
            <div className={styles.kpiSparkline}>
              <Sparkline points={kpis.needs_attention.sparkline} color="#ef4444" width={80} height={26} />
            </div>
          </div>
        </div>
      </div>
      {/* ── TOP SECTION: 4 Visual Cards in a 2x2 Grid ── */}
      <div className={styles.overviewVisualGrid}>
{/* Card 1: Risk Distribution (Interactive Donut) */}
          <div className={styles.panelCard}>
            <div className={styles.cardHeader} style={{ marginBottom: 10 }}>
              <div className={styles.cardHeaderLeft}>
                <div className={styles.cardIconBox} style={{ background: '#f5f3ff', color: '#8b5cf6' }}>
                  <Clock size={18} />
                </div>
                <div>
                  <h2 className={styles.cardTitle}>Risk Distribution</h2>
                  <div className={styles.cardSubtitle}>Students by unified risk score band</div>
                </div>
              </div>
            </div>

            <div className={styles.donutWithLegend}>
              {/* Donut Chart */}
              <div className={styles.donutWrapper} style={{ width: 120, height: 120 }}>
                <div inert aria-hidden="true" style={{ width: "100%", height: "100%" }}><ResponsiveContainer width="100%" height="100%">
                  <PieChart accessibilityLayer={false}>
                    <Pie
                      data={riskDistBands}
                      innerRadius={38}
                      outerRadius={56}
                      paddingAngle={3}
                      dataKey="count"
                      onMouseEnter={(entry) => setHoveredRiskBand(entry.name)}
                      onMouseLeave={() => setHoveredRiskBand(null)}
                      onClick={(entry) => {
                        const target = entry.name.toLowerCase() as any;
                        setActiveRiskFilter((prev) => (prev === target ? 'all' : target));
                      }}
                      style={{ cursor: 'pointer' }}
                    >
                      {riskDistBands.map((entry, index) => {
                        const isHovered = hoveredRiskBand === entry.name;
                        return (
                          <Cell
                            key={`cell-${index}`}
                            fill={entry.color}
                            stroke={isHovered ? '#0f172a' : 'transparent'}
                            strokeWidth={isHovered ? 2 : 0}
                            style={{
                              transform: isHovered ? 'scale(1.05)' : 'scale(1)',
                              transformOrigin: 'center center',
                              transition: 'transform 0.15s ease',
                            }}
                          />
                        );
                      })}
                    </Pie>
                  </PieChart>
                </ResponsiveContainer></div>
                {/* Center Dynamic Label */}
                <div className={styles.donutCenterLabel}>
                  <span className={styles.donutCenterValue} style={{ fontSize: '1.05rem' }}>
                    {activeRiskDetails.value}
                  </span>
                  <span className={styles.donutCenterSub} style={{ fontSize: '0.675rem' }}>
                    {activeRiskDetails.label}
                  </span>
                </div>
              </div>

              {/* Interactive Legend with Click-to-Filter */}
              <div className={styles.donutLegend}>
                {riskDistBands.map((b) => {
                  const isHovered = hoveredRiskBand === b.name;
                  const isActiveFilter = activeRiskFilter === b.name.toLowerCase();
                  return (
                    <div
                      key={b.name}
                      onMouseEnter={() => setHoveredRiskBand(b.name)}
                      onMouseLeave={() => setHoveredRiskBand(null)}
                      onClick={() => {
                        const target = b.name.toLowerCase() as any;
                        setActiveRiskFilter((prev) => (prev === target ? 'all' : target));
                      }}
                      className={`${styles.legendRowInteractive} ${
                        isActiveFilter ? styles.legendRowInteractiveActive : ''
                      }`}
                      style={{
                        background: isHovered ? '#f1f5f9' : undefined,
                      }}
                      title={`Click to filter table by ${b.name} students`}
                    >
                      <div className={styles.legendNameDot}>
                        <span className={styles.legendDot} style={{ background: b.color }} />
                        <span style={{ fontWeight: isActiveFilter ? 700 : 500 }}>{b.name}</span>
                      </div>
                      <span className={styles.legendValue}>
                        {b.count} ({b.percentage}%)
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Card 2: Risk Trend (Interactive Area Chart with Legend Toggles) */}
          <div className={styles.panelCard}>
            <div className={styles.cardHeader} style={{ marginBottom: 6 }}>
              <div className={styles.cardHeaderLeft}>
                <div className={styles.cardIconBox} style={{ background: '#f5f3ff', color: '#8b5cf6' }}>
                  <BarChart3 size={18} />
                </div>
                <div>
                  <h2 className={styles.cardTitle}>Risk Trend</h2>
                  <div className={styles.cardSubtitle}>Count of at-risk students over time</div>
                </div>
              </div>

              {/* Interactive Legend Pills with Click-to-Toggle */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <button
                  type="button"
                  onClick={() => setTrendVisibility((p) => ({ ...p, critical: !p.critical }))}
                  className={`${styles.trendLegendBtn} ${
                    !trendVisibility.critical ? styles.trendLegendBtnInactive : ''
                  }`}
                  title="Toggle Critical risk area"
                >
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#ef4444' }} />
                  Critical
                </button>
                <button
                  type="button"
                  onClick={() => setTrendVisibility((p) => ({ ...p, high: !p.high }))}
                  className={`${styles.trendLegendBtn} ${
                    !trendVisibility.high ? styles.trendLegendBtnInactive : ''
                  }`}
                  title="Toggle High risk area"
                >
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#f97316' }} />
                  High
                </button>
                <button
                  type="button"
                  onClick={() => setTrendVisibility((p) => ({ ...p, watch: !p.watch }))}
                  className={`${styles.trendLegendBtn} ${
                    !trendVisibility.watch ? styles.trendLegendBtnInactive : ''
                  }`}
                  title="Toggle Watch risk area"
                >
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#f59e0b' }} />
                  Watch
                </button>
              </div>
            </div>

            {/* Recharts Area Chart */}
            <div style={{ width: '100%', height: 155, marginTop: 4 }}>
              {riskTrendData.length < 2 ? (
                <div
                  style={{
                    height: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 11,
                    color: '#94a3b8',
                    textAlign: 'center',
                    lineHeight: 1.5,
                  }}
                >
                  {riskTrendData.length === 1
                    ? `1 snapshot recorded (${riskTrendData[0].date}).`
                    : 'No risk snapshots recorded yet.'}
                  <br />
                  Trend line appears once 2+ daily snapshots exist.
                </div>
              ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={riskTrendData} margin={{ top: 8, right: 6, left: -26, bottom: 0 }}>
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 10, fill: '#64748b' }}
                    axisLine={{ stroke: '#e2e8f0' }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, trendTop]}
                    ticks={[0, Math.round(trendTop / 2), trendTop]}
                    tick={{ fontSize: 10, fill: '#64748b' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <RechartsTooltip
                    content={<CustomTrendTooltip />}
                    cursor={{ stroke: '#cbd5e1', strokeWidth: 1, strokeDasharray: '3 3' }}
                  />
                  {trendVisibility.watch && (
                    <Area
                      type="monotone"
                      dataKey="watch"
                      stackId="1"
                      stroke="#f59e0b"
                      fill="#fef9c3"
                      strokeWidth={1.8}
                      activeDot={{ r: 4, strokeWidth: 1, fill: '#f59e0b' }}
                    />
                  )}
                  {trendVisibility.high && (
                    <Area
                      type="monotone"
                      dataKey="high"
                      stackId="2"
                      stroke="#f97316"
                      fill="#ffedd5"
                      strokeWidth={1.8}
                      activeDot={{ r: 4, strokeWidth: 1, fill: '#f97316' }}
                    />
                  )}
                  {trendVisibility.critical && (
                    <Area
                      type="monotone"
                      dataKey="critical"
                      stackId="3"
                      stroke="#ef4444"
                      fill="#fee2e2"
                      strokeWidth={1.8}
                      activeDot={{ r: 4, strokeWidth: 1, fill: '#ef4444' }}
                    />
                  )}
                </AreaChart>
              </ResponsiveContainer>
              )}
            </div>
          </div>

{/* Left: Struggle Quadrant (Interactive 2D Scatter) */}
        <div className={styles.panelCard}>
          <div className={styles.cardHeader}>
            <div className={styles.cardHeaderLeft}>
              <div className={styles.cardIconBox} style={{ background: '#f5f3ff', color: '#8b5cf6' }}>
                <TrendingUp size={18} />
              </div>
              <div>
                <h2 className={styles.cardTitle}>Effort vs. Outcome (Struggle Quadrant)</h2>
                <div className={styles.cardSubtitle}>
                  Cohort median split: identify Thriving, Grinding, Struggling, and Disengaged
                </div>
              </div>
            </div>

            {selectedQuadrant && (
              <button
                type="button"
                onClick={() => setSelectedQuadrant(null)}
                className={styles.pillBtn}
                style={{ background: '#f1f5f9', display: 'inline-flex', alignItems: 'center', gap: 4 }}
              >
                Clear Filter <X size={14} />
              </button>
            )}
          </div>

          {/* Interactive 2D Quadrant Scatter Plot */}
          <div className={styles.quadrantContainer}>
            {/* Top-Left: Coasting (High Outcome, Low Effort) */}
            <div
              className={`${styles.quadrantBoxInteractive} ${styles.quadrantBoxTL} ${
                selectedQuadrant === 'coasting' ? styles.quadrantBoxInteractiveActive : ''
              }`}
              onClick={() => setSelectedQuadrant(selectedQuadrant === 'coasting' ? null : 'coasting')}
              title="Click to highlight Coasting students (High Outcome, Low Effort)"
            >
              <div className={styles.quadrantTitle} style={{ color: '#2563eb' }}>
                Coasting
                <span className={styles.quadrantBadge}>{quadrantCounts.coasting}</span>
              </div>
              <div className={styles.quadrantDesc}>High Outcome, Low Effort</div>
            </div>

            {/* Top-Right: Thriving (High Outcome, High Effort) */}
            <div
              className={`${styles.quadrantBoxInteractive} ${styles.quadrantBoxTR} ${
                selectedQuadrant === 'thriving' ? styles.quadrantBoxInteractiveActive : ''
              }`}
              onClick={() => setSelectedQuadrant(selectedQuadrant === 'thriving' ? null : 'thriving')}
              title="Click to highlight Thriving students (High Outcome, High Effort)"
            >
              <div className={styles.quadrantTitle} style={{ color: '#16a34a' }}>
                Thriving
                <span className={styles.quadrantBadge}>{quadrantCounts.thriving}</span>
              </div>
              <div className={styles.quadrantDesc}>High Outcome, High Effort</div>
            </div>

            {/* Bottom-Left: Disengaged (Low Outcome, Low Effort) */}
            <div
              className={`${styles.quadrantBoxInteractive} ${styles.quadrantBoxBL} ${
                selectedQuadrant === 'disengaged' ? styles.quadrantBoxInteractiveActive : ''
              }`}
              onClick={() => setSelectedQuadrant(selectedQuadrant === 'disengaged' ? null : 'disengaged')}
              title="Click to highlight Disengaged students (Low Outcome, Low Effort)"
            >
              <div className={styles.quadrantTitle} style={{ color: '#dc2626' }}>
                Disengaged
                <span className={styles.quadrantBadge}>{quadrantCounts.disengaged}</span>
              </div>
              <div className={styles.quadrantDesc}>Low Outcome, Low Effort</div>
            </div>

            {/* Bottom-Right: Grinding (Low Outcome, High Effort) */}
            <div
              className={`${styles.quadrantBoxInteractive} ${styles.quadrantBoxBR} ${
                selectedQuadrant === 'grinding' ? styles.quadrantBoxInteractiveActive : ''
              }`}
              onClick={() => setSelectedQuadrant(selectedQuadrant === 'grinding' ? null : 'grinding')}
              title="Click to highlight Grinding students (Low Outcome, High Effort)"
            >
              <div className={styles.quadrantTitle} style={{ color: '#d97706' }}>
                Grinding
                <span className={styles.quadrantBadge}>{quadrantCounts.grinding}</span>
              </div>
              <div className={styles.quadrantDesc}>Low Outcome, High Effort</div>
            </div>

            {/* Axis Labels */}
            <div className={styles.axisLabelY}>Outcome (Final Grade) ↑</div>
            <div className={styles.axisLabelX}>Effort (Time on Task, Attempts, Practice) →</div>

            {/* Grid percentage markers */}
            <div style={{ position: 'absolute', left: 4, bottom: 4, fontSize: '0.65rem', color: '#94a3b8' }}>0%</div>
            <div style={{ position: 'absolute', left: '25%', bottom: 4, fontSize: '0.65rem', color: '#94a3b8' }}>25%</div>
            <div style={{ position: 'absolute', left: '50%', bottom: 4, fontSize: '0.65rem', color: '#94a3b8' }}>50%</div>
            <div style={{ position: 'absolute', left: '75%', bottom: 4, fontSize: '0.65rem', color: '#94a3b8' }}>75%</div>
            <div style={{ position: 'absolute', right: 4, bottom: 4, fontSize: '0.65rem', color: '#94a3b8' }}>100%</div>

            <div style={{ position: 'absolute', left: 4, bottom: '25%', fontSize: '0.65rem', color: '#94a3b8' }}>25%</div>
            <div style={{ position: 'absolute', left: 4, bottom: '50%', fontSize: '0.65rem', color: '#94a3b8' }}>50%</div>
            <div style={{ position: 'absolute', left: 4, bottom: '75%', fontSize: '0.65rem', color: '#94a3b8' }}>75%</div>
            <div style={{ position: 'absolute', left: 4, top: 4, fontSize: '0.65rem', color: '#94a3b8' }}>100%</div>

            {/* Interactive Student Dots */}
            {quadrantStudents.map((s, idx) => {
              const xPct = Math.max(12, Math.min(91, s.effort));
              const rawY = Math.max(18, Math.min(86, 100 - s.outcome));
              const yPct = rawY >= 50 && rawY < 68 ? 68 : rawY;
              const dotColor =
                s.quadrant === 'thriving'
                  ? '#10b981'
                  : s.quadrant === 'grinding'
                  ? '#f59e0b'
                  : s.quadrant === 'disengaged'
                  ? '#ef4444'
                  : '#3b82f6';

              const isMatchHover = hoveredStudentId === s.student_id;
              const isMatchQuadrant = !selectedQuadrant || s.quadrant === selectedQuadrant;

              return (
                <div
                  key={s.student_id || idx}
                  className={`${styles.scatterDotInteractive} ${
                    isMatchHover ? styles.scatterDotHighlighted : ''
                  }`}
                  style={{
                    left: `${xPct}%`,
                    top: `${yPct}%`,
                    background: dotColor,
                    opacity: isMatchQuadrant ? 1 : 0.25,
                    border: '1.5px solid #ffffff',
                  }}
                  onMouseEnter={() => {
                    setHoveredScatterStudent(s);
                    setHoveredStudentId(s.student_id);
                  }}
                  onMouseLeave={() => {
                    setHoveredScatterStudent(null);
                    setHoveredStudentId(null);
                  }}
                  onClick={() => onSelectStudent(s.student_id)}
                />
              );
            })}

            {/* Floating Student Hover Tooltip Card */}
            {hoveredScatterStudent && (
              <div
                className={styles.scatterTooltipCard}
                style={{
                  left: `${Math.max(12, Math.min(88, hoveredScatterStudent.effort))}%`,
                  top: `${Math.max(18, Math.min(80, 100 - hoveredScatterStudent.outcome))}%`,
                  transform: 'translate(-50%, -120%)',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: '0.8rem', color: '#ffffff' }}>
                  {hoveredScatterStudent.student_name}
                </div>
                <div style={{ color: '#94a3b8', fontSize: '0.675rem' }}>
                  Roll: {hoveredScatterStudent.roll_number}
                </div>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    margin: '4px 0',
                    borderTop: '1px solid #334155',
                    paddingTop: 4,
                  }}
                >
                  <span>Effort: <strong style={{ color: '#38bdf8' }}>{hoveredScatterStudent.effort}%</strong></span>
                  <span>Outcome: <strong style={{ color: '#a78bfa' }}>{hoveredScatterStudent.outcome}%</strong></span>
                </div>
                <div style={{ textTransform: 'capitalize', color: '#10b981', fontWeight: 600 }}>
                  Quadrant: {hoveredScatterStudent.quadrant}
                </div>
                <div style={{ marginTop: 2, fontSize: '0.625rem', color: '#cbd5e1', fontStyle: 'italic' }}>
                  Click point to open Student 360 profile ↗
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Class Quality Distribution (Interactive Donut & Breakdown Table) */}
        <div className={styles.panelCard}>
          <div className={styles.cardHeader}>
            <div className={styles.cardHeaderLeft}>
              <div className={styles.cardIconBox} style={{ background: '#f5f3ff', color: '#8b5cf6' }}>
                <PieIcon size={18} />
              </div>
              <div>
                <h2 className={styles.cardTitle}>Class Quality Distribution</h2>
                <div className={styles.cardSubtitle}>Aggregated submissions across active experiments</div>
              </div>
            </div>
          </div>

          <div className={styles.qualityTableWrapper} style={{ marginTop: 12 }}>
            {/* Interactive Donut */}
            <div className={styles.donutWrapper} style={{ width: 130, height: 130 }}>
              <div inert aria-hidden="true" style={{ width: "100%", height: "100%" }}><ResponsiveContainer width="100%" height="100%">
                <PieChart accessibilityLayer={false}>
                  <Pie
                    data={qualityBreakdown}
                    innerRadius={42}
                    outerRadius={62}
                    paddingAngle={3}
                    dataKey="count"
                    onMouseEnter={(entry) => setHoveredQualityGrade(entry.grade.split(' ')[0])}
                    onMouseLeave={() => setHoveredQualityGrade(null)}
                    style={{ cursor: 'pointer' }}
                  >
                    {qualityBreakdown.map((entry, index) => {
                      const isHovered = hoveredQualityGrade === entry.grade.split(' ')[0];
                      return (
                        <Cell
                          key={`quality-cell-${index}`}
                          fill={entry.color}
                          stroke={isHovered ? '#0f172a' : 'transparent'}
                          strokeWidth={isHovered ? 2 : 0}
                          style={{
                            transform: isHovered ? 'scale(1.06)' : 'scale(1)',
                            transformOrigin: 'center center',
                            transition: 'transform 0.15s ease',
                          }}
                        />
                      );
                    })}
                  </Pie>
                </PieChart>
              </ResponsiveContainer></div>
              {/* Dynamic Center Label */}
              <div className={styles.donutCenterLabel}>
                <span className={styles.donutCenterValue} style={{ fontSize: '1.2rem' }}>
                  {activeQualityDetails.value}
                </span>
                <span className={styles.donutCenterSub}>{activeQualityDetails.label}</span>
              </div>
            </div>

            {/* Breakdown Table with Hover & Click Interactions */}
            <div className={styles.qualityTable}>
              {qualityBreakdown.map((row) => {
                const gradeLetter = row.grade.split(' ')[0];
                const isHovered = hoveredQualityGrade === gradeLetter;
                const isSelected = selectedQualityGrade === gradeLetter;
                return (
                  <div
                    key={row.grade}
                    onMouseEnter={() => setHoveredQualityGrade(gradeLetter)}
                    onMouseLeave={() => setHoveredQualityGrade(null)}
                    onClick={() =>
                      setSelectedQualityGrade((prev) => (prev === gradeLetter ? null : gradeLetter))
                    }
                    className={`${styles.qualityRowInteractive} ${
                      isSelected ? styles.qualityRowInteractiveActive : ''
                    }`}
                    style={{
                      background: isHovered ? '#f1f5f9' : undefined,
                    }}
                    title={`Click to inspect ${row.grade} submissions`}
                  >
                    <div className={styles.qualityRowLabel}>
                      <span className={styles.legendDot} style={{ background: row.color }} />
                      <span style={{ fontWeight: isSelected ? 700 : 500 }}>{row.grade}</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                      <span className={styles.qualityCount}>{row.count}</span>
                      <span className={styles.qualityPct}>{row.percentage}%</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className={styles.cardFooterNote}>
            Live cohort telemetry • Metrics with limited samples are marked ⓘ
          </div>
        </div>
      </div>

      {/* ── FULL-WIDTH NEEDS-ATTENTION STUDENTS TABLE ── */}
{/* Left Card: Needs-Attention Students Worklist Table */}
        <div className={styles.panelCard} style={{ width: '100%' }}>
          {/* Header */}
          <div className={styles.cardHeader}>
            <div className={styles.cardHeaderLeft}>
              <div className={styles.cardIconBox} style={{ background: '#fef2f2', color: '#ef4444' }}>
                <AlertTriangle size={18} />
              </div>
              <div>
                <h2 className={styles.cardTitle}>Needs-Attention Students</h2>
                <div className={styles.cardSubtitle}>
                  Prioritized by risk score, recent performance, and key warning signals
                </div>
              </div>
            </div>

            {/* Filter Pills & Search */}
            <div className={styles.filterPillsGroup} style={{ flexWrap: 'wrap', gap: 8 }}>
              <div
                style={{
                  position: 'relative',
                  display: 'inline-flex',
                  alignItems: 'center',
                }}
              >
                <Search
                  size={13}
                  style={{ position: 'absolute', left: 9, color: '#94a3b8', pointerEvents: 'none' }}
                />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search student, roll, driver..."
                  aria-label="Search needs-attention students"
                  style={{
                    height: 30,
                    padding: '0 10px 0 28px',
                    borderRadius: 8,
                    border: '1px solid #e2e8f0',
                    fontSize: '0.76rem',
                    color: '#0f172a',
                    background: '#f8fafc',
                    minWidth: 190,
                    outline: 'none',
                  }}
                />
              </div>
              <button
                type="button"
                onClick={() => setActiveRiskFilter('all')}
                className={`${styles.pillBtn} ${activeRiskFilter === 'all' ? styles.pillBtnActive : ''}`}
              >
                All ({studentsList.length})
              </button>
              <button
                type="button"
                onClick={() => setActiveRiskFilter('critical')}
                className={`${styles.pillBtn} ${styles.pillBtnCritical} ${
                  activeRiskFilter === 'critical' ? styles.pillBtnActive : ''
                }`}
              >
                Critical ({critCount})
              </button>
              <button
                type="button"
                onClick={() => setActiveRiskFilter('high')}
                className={`${styles.pillBtn} ${styles.pillBtnHigh} ${
                  activeRiskFilter === 'high' ? styles.pillBtnActive : ''
                }`}
              >
                High ({highCount})
              </button>
              <button
                type="button"
                onClick={() => setActiveRiskFilter('watch')}
                className={`${styles.pillBtn} ${styles.pillBtnWatch} ${
                  activeRiskFilter === 'watch' ? styles.pillBtnActive : ''
                }`}
              >
                Watch ({watchCount})
              </button>
              {onViewAllStudents && (
                <button
                  type="button"
                  onClick={onViewAllStudents}
                  className={styles.viewAllLink}
                  title="View full student cohort matrix"
                >
                  View All <ChevronRight size={14} />
                </button>
              )}
            </div>
          </div>

          {/* Table Container */}
          <div className={`${styles.tableContainer} ${styles.worklistTableWrap}`}>
            <table className={styles.worklistTable}>
              <thead>
                <tr>
                  <th style={{ width: 36, textAlign: 'center' }}>
                    <input
                      type="checkbox"
                      checked={
                        paginatedStudents.length > 0 &&
                        paginatedStudents.every((s) => selectedStudentIds[s.student_id])
                      }
                      onChange={toggleSelectAll}
                      style={{ cursor: 'pointer' }}
                      title="Select all students on current page"
                    />
                  </th>
                  <th
                    style={{ minWidth: 160, cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => handleSort('student_name')}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      Student <ArrowUpDown size={11} style={{ opacity: sortKey === 'student_name' ? 1 : 0.4 }} />
                    </span>
                  </th>
                  <th
                    style={{ minWidth: 84, cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => handleSort('risk_band')}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      Risk <ArrowUpDown size={11} style={{ opacity: sortKey === 'risk_band' ? 1 : 0.4 }} />
                    </span>
                  </th>
                  <th
                    style={{ minWidth: 70, cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => handleSort('score')}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      Score <ArrowUpDown size={11} style={{ opacity: sortKey === 'score' ? 1 : 0.4 }} />
                    </span>
                  </th>
                  <th style={{ minWidth: 80 }}>Trend (30d)</th>
                  <th style={{ minWidth: 180 }}>Primary Warning Driver</th>
                  <th style={{ minWidth: 140 }}>Suggested Action</th>
                  <th style={{ width: 72, minWidth: 72, textAlign: 'center', paddingRight: 14 }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {paginatedStudents.length === 0 ? (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: '32px 0', color: '#64748b' }}>
                      No students in this risk band. All students are on track!
                    </td>
                  </tr>
                ) : (
                  paginatedStudents.map((st) => {
                    const avatar = getAvatarColors(st.student_name, st.roll_number);
                    const initials = getInitials(st.student_name);
                    const isSelected = Boolean(selectedStudentIds[st.student_id]);
                    const isHovered = hoveredStudentId === st.student_id;
                    const score = st.score ?? st.risk_score ?? 50;

                    const scoreFillColor =
                      st.risk_band === 'critical'
                        ? '#ef4444'
                        : st.risk_band === 'high'
                        ? '#f97316'
                        : '#f59e0b';

                    return (
                      <tr
                        key={st.student_id}
                        onClick={() => onSelectStudent(st.student_id)}
                        onMouseEnter={() => setHoveredStudentId(st.student_id)}
                        onMouseLeave={() => setHoveredStudentId(null)}
                        className={styles.worklistRow}
                        style={{
                          background: isHovered
                            ? '#f8fafc'
                            : isSelected
                            ? '#f5f3ff'
                            : undefined,
                        }}
                        title="Click to view Student 360 diagnostic profile"
                      >
                        {/* Checkbox */}
                        <td
                          style={{ textAlign: 'center' }}
                          onClick={(e) => toggleSelectStudent(st.student_id, e)}
                        >
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => {}}
                            style={{ cursor: 'pointer' }}
                          />
                        </td>

                        {/* Student Name & Avatar */}
                        <td>
                          <div className={styles.studentCell}>
                            <div
                              className={styles.studentAvatar}
                              style={{ background: avatar.bg, color: avatar.text }}
                            >
                              {initials}
                            </div>
                            <div>
                              <div className={styles.studentName}>{st.student_name}</div>
                              <div className={styles.studentRoll}>{st.roll_number}</div>
                            </div>
                          </div>
                        </td>

                        {/* Risk Band Badge */}
                        <td>
                          {st.risk_band === 'critical' && (
                            <span className={styles.riskBadgeCritical}>Critical</span>
                          )}
                          {st.risk_band === 'high' && (
                            <span className={styles.riskBadgeHigh}>High</span>
                          )}
                          {st.risk_band === 'watch' && (
                            <span className={styles.riskBadgeWatch}>Watch</span>
                          )}
                          {st.risk_band === 'ok' && (
                            <span className={styles.riskBadgeOk}>On Track</span>
                          )}
                        </td>

                        {/* Score & Progress Bar */}
                        <td>
                          <div style={{ width: 56 }}>
                            <div className={styles.scoreNumber}>{score}</div>
                            <div className={styles.scoreBarTrack}>
                              <div
                                className={styles.scoreBarFill}
                                style={{
                                  width: `${Math.min(100, Math.max(10, score))}%`,
                                  background: scoreFillColor,
                                }}
                              />
                            </div>
                          </div>
                        </td>

                        {/* 30-Day Trend Sparkline */}
                        <td>
                          <TableSparkline trend={st.trend} />
                        </td>

                        {/* Primary Warning Driver */}
                        <td>
                          <div className={styles.warningDriverText} title={st.primary_warning_driver}>
                            {st.primary_warning_driver}
                          </div>
                        </td>

                        {/* Suggested Action */}
                        <td>
                          <button
                            type="button"
                            className={styles.actionBtn}
                            onClick={(e) => {
                              e.stopPropagation();
                              if (onActionClick) {
                                onActionClick(st.suggested_action, st);
                              } else {
                                onSelectStudent(st.student_id);
                              }
                            }}
                            title={`Execute: ${st.suggested_action}`}
                          >
                            {st.suggested_action}
                          </button>
                        </td>

                        {/* Actions menu */}
                        <td style={{ textAlign: 'center' }}>
                          <button
                            type="button"
                            className={styles.moreBtn}
                            title="Open Student 360 Drawer"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectStudent(st.student_id);
                            }}
                          >
                            <MoreHorizontal size={16} />
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Native Mobile Worklist Cards (≤768px only) */}
          <div className={styles.worklistMobileCards}>
            {paginatedStudents.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '28px 0', color: '#64748b', fontSize: 13 }}>
                No students in this risk band. All students are on track!
              </div>
            ) : (
              paginatedStudents.map((st) => {
                const avatar = getAvatarColors(st.student_name, st.roll_number);
                const initials = getInitials(st.student_name);
                const isSelected = Boolean(selectedStudentIds[st.student_id]);
                const score = st.score ?? st.risk_score ?? 50;
                const scoreFillColor =
                  st.risk_band === 'critical'
                    ? '#ef4444'
                    : st.risk_band === 'high'
                    ? '#f97316'
                    : '#f59e0b';
                return (
                  <div
                    key={st.student_id}
                    className={styles.worklistCard}
                    onClick={() => onSelectStudent(st.student_id)}
                    style={{ background: isSelected ? '#f5f3ff' : undefined }}
                  >
                    <div className={styles.worklistCardTop}>
                      <div
                        className={styles.studentAvatar}
                        style={{ background: avatar.bg, color: avatar.text, width: 38, height: 38, fontSize: 13 }}
                      >
                        {initials}
                      </div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: 14.5, color: '#0f172a', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {st.student_name}
                        </div>
                        <div style={{ fontSize: 11.5, color: '#94a3b8' }}>{st.roll_number}</div>
                      </div>
                      <div>
                        {st.risk_band === 'critical' && <span className={styles.riskBadgeCritical}>Critical</span>}
                        {st.risk_band === 'high' && <span className={styles.riskBadgeHigh}>High</span>}
                        {st.risk_band === 'watch' && <span className={styles.riskBadgeWatch}>Watch</span>}
                        {st.risk_band === 'ok' && <span className={styles.riskBadgeOk}>On Track</span>}
                      </div>
                    </div>
                    <div className={styles.worklistCardBody}>
                      <div className={styles.worklistCardRow}>
                        <span className={styles.worklistCardLabel}>Risk Score</span>
                        <span style={{ fontWeight: 700, color: '#0f172a' }}>{score}</span>
                      </div>
                      <div className={styles.worklistCardScore}>
                        <div
                          style={{
                            height: '100%',
                            width: `${Math.min(100, Math.max(10, score))}%`,
                            background: scoreFillColor,
                            borderRadius: 9999,
                          }}
                        />
                      </div>
                      {st.primary_warning_driver && (
                        <div className={styles.worklistCardRow}>
                          <span className={styles.worklistCardLabel}>Driver</span>
                          <span className={styles.worklistCardWarning}>{st.primary_warning_driver}</span>
                        </div>
                      )}
                      {st.suggested_action && (
                        <div className={styles.worklistCardActions}>
                          <button
                            type="button"
                            className={styles.actionBtn}
                            onClick={(e) => {
                              e.stopPropagation();
                              if (onActionClick) onActionClick(st.suggested_action, st);
                              else onSelectStudent(st.student_id);
                            }}
                            title={`Execute: ${st.suggested_action}`}
                          >
                            {st.suggested_action}
                          </button>
                          <button
                            type="button"
                            className={styles.moreBtn}
                            title="Open Student 360 Drawer"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectStudent(st.student_id);
                            }}
                            style={{ flex: 0, minWidth: 52 }}
                          >
                            <MoreHorizontal size={16} />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Pagination Controls Bar */}
          <div className={styles.paginationRow}>
            <div className={styles.paginationText}>
              <span>
                Showing {filteredStudents.length === 0 ? 0 : startIndex + 1}–{endIndex} of {filteredStudents.length} students
              </span>
              <span style={{ margin: '0 4px', color: '#cbd5e1' }}>|</span>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <span>Per page:</span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setCurrentPage(1);
                  }}
                  className={styles.paginationSelect}
                >
                  <option value={10}>10</option>
                  <option value={15}>15</option>
                  <option value={25}>25</option>
                </select>
              </label>
            </div>

            <div className={styles.paginationButtons}>
              <button
                type="button"
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                disabled={currentPage <= 1}
                className={`${styles.pageBtn} ${currentPage <= 1 ? styles.pageBtnDisabled : ''}`}
              >
                Prev
              </button>
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((pageNum) => (
                <button
                  key={pageNum}
                  type="button"
                  onClick={() => setCurrentPage(pageNum)}
                  className={`${styles.pageBtn} ${currentPage === pageNum ? styles.pageBtnActive : ''}`}
                >
                  {pageNum}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                disabled={currentPage >= totalPages}
                className={`${styles.pageBtn} ${currentPage >= totalPages ? styles.pageBtnDisabled : ''}`}
              >
                Next
              </button>
            </div>
          </div>

          {bulkStatusMsg && (
            <div style={{ marginTop: 10, padding: '8px 14px', borderRadius: 8, background: 'var(--primary-tint, #f5f3ff)', color: 'var(--primary, #7c3aed)', fontSize: '0.8rem', fontWeight: 600 }}>
              {bulkStatusMsg}
            </div>
          )}
          {/* Bulk Selection Floating Action Bar */}
          {selectedCount > 0 && (
            <div className={styles.bulkActionBar}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckSquare size={16} style={{ color: '#a78bfa' }} />
                <span>
                  <strong>{selectedCount}</strong> student{selectedCount > 1 ? 's' : ''} selected
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <button
                  type="button"
                  className={styles.bulkActionBtn}
                  onClick={async () => {
                    const ids = Object.entries(selectedStudentIds).filter(([, v]) => v).map(([id]) => id);
                    if (!ids.length) return;
                    const results = await Promise.allSettled(
                      ids.map((student_id) =>
                        analyticsService.createIntervention({
                          student_id,
                          action_type: 'tutoring',
                          note: 'Scheduled group catch-up session from analytics overview.',
                        })
                      )
                    );
                    const ok = results.filter((r) => r.status === 'fulfilled').length;
                    setSelectedStudentIds({});
                    setBulkStatusMsg(
                      ok > 0
                        ? `Scheduled group catch-up for ${ok} student${ok > 1 ? 's' : ''}.`
                        : 'Could not schedule catch-up. Please retry.'
                    );
                    setTimeout(() => setBulkStatusMsg(null), 4000);
                  }}
                >
                  <Sparkles size={12} /> Schedule Group Catch-Up
                </button>
                <button
                  type="button"
                  className={styles.bulkActionBtn}
                  style={{ background: '#334155', color: '#fff' }}
                  onClick={() => setSelectedStudentIds({})}
                >
                  Clear
                </button>
              </div>
            </div>
          )}
        </div>

    </div>
  );
}
