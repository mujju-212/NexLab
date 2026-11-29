'use client';

import React, { useState, useMemo } from 'react';
import { Search, Download, ArrowUpDown, ArrowRight } from 'lucide-react';
import styles from '../class-management.module.css';

interface StudentsTabProps {
  students: any[];
  onSelectStudent: (studentId: string) => void;
  onLogIntervention?: (studentId: string) => void;
  onGrantRelief?: (studentId: string) => void;
}

type SortKey = 'name' | 'score_desc' | 'score_asc' | 'attendance_asc' | 'progress_desc';

export const StudentsTab: React.FC<StudentsTabProps> = ({
  students,
  onSelectStudent,
  onLogIntervention,
  onGrantRelief,
}) => {
  const [search, setSearch] = useState<string>('');
  const [filterSegment, setFilterSegment] = useState<'all' | 'at_risk' | 'attention' | 'good'>('all');
  const [sortBy, setSortBy] = useState<SortKey>('name');

  // Counts for segment pills
  const counts = useMemo(() => {
    let atRisk = 0;
    let attention = 0;
    let good = 0;
    students.forEach((s) => {
      const b = (s.risk_band || s.status_band || 'ok').toLowerCase();
      if (b === 'critical' || b === 'high') atRisk++;
      else if (b === 'watch') attention++;
      else good++;
    });
    return {
      all: students.length,
      atRisk,
      attention,
      good,
    };
  }, [students]);

  // Filtered & sorted students
  const filtered = useMemo(() => {
    const list = students.filter((s) => {
      const q = search.toLowerCase().trim();
      if (q) {
        const nameMatch = (s.student_name || s.full_name || '').toLowerCase().includes(q);
        const rollMatch = (s.roll_number || '').toLowerCase().includes(q);
        const emailMatch = (s.email || '').toLowerCase().includes(q);
        if (!nameMatch && !rollMatch && !emailMatch) return false;
      }

      const b = (s.risk_band || s.status_band || 'ok').toLowerCase();
      if (filterSegment === 'at_risk') return b === 'critical' || b === 'high';
      if (filterSegment === 'attention') return b === 'watch';
      if (filterSegment === 'good') return b === 'ok' || b === 'low';
      return true;
    });

    return [...list].sort((a, b) => {
      const scoreA = a.grade_avg ?? a.avg_score ?? -1;
      const scoreB = b.grade_avg ?? b.avg_score ?? -1;
      const attA = a.attendance_rate ?? a.attendance_pct ?? 999;
      const attB = b.attendance_rate ?? b.attendance_pct ?? 999;
      const progA = a.completion?.completion_pct ?? a.mastery_pct ?? a.progress ?? 0;
      const progB = b.completion?.completion_pct ?? b.mastery_pct ?? b.progress ?? 0;

      switch (sortBy) {
        case 'score_desc':
          return Number(scoreB) - Number(scoreA);
        case 'score_asc':
          return Number(scoreA) - Number(scoreB);
        case 'attendance_asc':
          return Number(attA) - Number(attB);
        case 'progress_desc':
          return Number(progB) - Number(progA);
        default:
          return String(a.student_name || a.full_name || '').localeCompare(String(b.student_name || b.full_name || ''));
      }
    });
  }, [students, search, filterSegment, sortBy]);

  const handleExportCsv = () => {
    if (!filtered.length) return;
    const headers = ['Name', 'Roll Number', 'Risk Band', 'Progress %', 'Attendance %', 'Avg Score %', 'Last Active'];
    const rows = filtered.map((s) => {
      const progressPct = s.completion?.completion_pct ?? s.mastery_pct ?? Math.round(s.progress || 0);
      const score = s.grade_avg != null ? Math.round(s.grade_avg) : (s.avg_score != null ? Math.round(s.avg_score) : '');
      const attRate = s.attendance_rate != null ? Math.round(s.attendance_rate) : (s.attendance_pct != null ? Math.round(s.attendance_pct) : '');
      return [
        s.student_name || s.full_name || 'Student',
        s.roll_number || '',
        s.risk_band || s.status_band || 'ok',
        progressPct,
        attRate,
        score,
        s.last_active_at ? new Date(s.last_active_at).toLocaleDateString() : '',
      ];
    });
    const csv = [headers, ...rows]
      .map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'class-students.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const getRiskBadgeClass = (band: string) => {
    switch (band?.toLowerCase()) {
      case 'critical':
        return styles.riskCritical;
      case 'high':
        return styles.riskHigh;
      case 'watch':
        return styles.riskWatch;
      case 'ok':
      case 'on track':
        return styles.riskOk;
      default:
        return styles.riskUnknown;
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── SEARCH & CONTROLS ROW ────────────────────────────────────── */}
      <div className={styles.filterPillsRow}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div className={styles.searchBox}>
            <Search size={15} color="#94a3b8" />
            <input
              type="text"
              placeholder="Search by name, roll number or email..."
              className={styles.searchInput}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {/* Segment Pills */}
          <div className={styles.pillsGroup}>
            <button
              type="button"
              className={`${styles.pillBtn} ${filterSegment === 'all' ? styles.pillBtnActive : ''}`}
              onClick={() => setFilterSegment('all')}
            >
              All ({counts.all})
            </button>
            <button
              type="button"
              className={`${styles.pillBtn} ${filterSegment === 'at_risk' ? styles.pillBtnActive : ''}`}
              onClick={() => setFilterSegment('at_risk')}
            >
              At Risk ({counts.atRisk})
            </button>
            <button
              type="button"
              className={`${styles.pillBtn} ${filterSegment === 'attention' ? styles.pillBtnActive : ''}`}
              onClick={() => setFilterSegment('attention')}
            >
              Needs Attention ({counts.attention})
            </button>
            <button
              type="button"
              className={`${styles.pillBtn} ${filterSegment === 'good' ? styles.pillBtnActive : ''}`}
              onClick={() => setFilterSegment('good')}
            >
              Performing Well ({counts.good})
            </button>
          </div>
        </div>

        {/* Functional Sort & Export Controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <ArrowUpDown size={13} color="#64748b" />
            <select
              aria-label="Sort students"
              className={styles.filterSelect}
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
            >
              <option value="name">Sort: Name (A–Z)</option>
              <option value="score_desc">Sort: Highest Score</option>
              <option value="score_asc">Sort: Lowest Score</option>
              <option value="attendance_asc">Sort: Lowest Attendance</option>
              <option value="progress_desc">Sort: Highest Progress</option>
            </select>
          </div>
          <button
            type="button"
            className={styles.btnSecondary}
            onClick={handleExportCsv}
            disabled={filtered.length === 0}
          >
            <Download size={13} /> Export CSV
          </button>
        </div>
      </div>

      {/* ── DESKTOP STUDENTS DATA TABLE (Hidden on mobile) ──────────────── */}
      <div className={`${styles.tableWrapper} ${styles.desktopTableView}`}>
        <table className={styles.dataTable}>
          <thead>
            <tr>
              <th style={{ width: 44, textAlign: 'center' }}>#</th>
              <th>Student</th>
              <th>Risk</th>
              <th>Overall Progress</th>
              <th>Attendance</th>
              <th>Avg. Score</th>
              <th>Last Active</th>
              <th style={{ textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: '3rem 0', color: '#94a3b8' }}>
                  No students found matching current filters.
                </td>
              </tr>
            ) : (
              filtered.map((s, idx) => {
                const band = s.risk_band || s.status_band || 'ok';
                const progressPct = s.completion?.completion_pct ?? s.mastery_pct ?? Math.round(s.progress || 0);
                const score = s.grade_avg != null ? Math.round(s.grade_avg) : (s.avg_score != null ? Math.round(s.avg_score) : null);
                const attRate = s.attendance_rate != null ? Math.round(s.attendance_rate) : (s.attendance_pct != null ? Math.round(s.attendance_pct) : null);

                return (
                  <tr key={s.student_id || idx}>
                    <td style={{ textAlign: 'center', color: '#94a3b8', fontSize: '0.78rem' }}>
                      {idx + 1}
                    </td>

                    {/* Student Avatar + Meta */}
                    <td>
                      <div className={styles.studentCell}>
                        <div className={styles.studentAvatar}>
                          {(s.initials || (s.student_name || s.full_name || 'S').slice(0, 2)).toUpperCase()}
                        </div>
                        <div className={styles.studentMeta}>
                          <button
                            type="button"
                            className={styles.studentName}
                            style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', textAlign: 'left' }}
                            onClick={() => onSelectStudent(s.student_id)}
                          >
                            {s.student_name || s.full_name || 'Student'}
                          </button>
                          <span className={styles.studentRoll}>
                            {s.roll_number || s.email || '—'}
                          </span>
                        </div>
                      </div>
                    </td>

                    {/* Risk Badge */}
                    <td>
                      <span className={`${styles.riskPill} ${getRiskBadgeClass(band)}`}>
                        {band}
                      </span>
                    </td>

                    {/* Overall Progress */}
                    <td>
                      <div className={styles.progressCell}>
                        <div className={styles.progressBarBg}>
                          <div
                            className={styles.progressBarFill}
                            style={{ width: `${Math.min(100, progressPct)}%` }}
                          />
                        </div>
                        <span className={styles.progressLabel}>
                          {progressPct}%
                        </span>
                      </div>
                    </td>

                    {/* Attendance */}
                    <td>
                      <span style={{ fontWeight: 600, color: '#334155' }}>
                        {attRate != null ? `${attRate}%` : '—'}
                      </span>
                    </td>

                    {/* Avg Score */}
                    <td>
                      <span style={{ fontWeight: 600, color: '#334155' }}>
                        {score != null ? `${score}%` : '—'}
                      </span>
                    </td>

                    {/* Last Active */}
                    <td>
                      <span style={{ fontSize: '0.76rem', color: '#64748b' }}>
                        {s.last_active_at ? new Date(s.last_active_at).toLocaleDateString() : 'Active recently'}
                      </span>
                    </td>

                    {/* Quick Actions */}
                    <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                        {onLogIntervention && s.student_id && (
                          <button
                            type="button"
                            className={styles.btnActionView}
                            onClick={() => onLogIntervention(s.student_id)}
                          >
                            Intervene
                          </button>
                        )}
                        {onGrantRelief && s.student_id && (
                          <button
                            type="button"
                            className={styles.btnActionView}
                            onClick={() => onGrantRelief(s.student_id)}
                          >
                            Relief
                          </button>
                        )}
                        <button
                          type="button"
                          className={styles.btnActionView}
                          onClick={() => onSelectStudent(s.student_id)}
                        >
                          View
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* ── NATIVE MOBILE STUDENT CARDS (Shown on mobile only) ───────────── */}
      <div className={styles.mobileStudentCards}>
        {filtered.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: '#fff', borderRadius: 14, color: '#94a3b8' }}>
            No students found matching current filters.
          </div>
        ) : (
          filtered.map((s, idx) => {
            const band = s.risk_band || s.status_band || 'ok';
            const progressPct = s.completion?.completion_pct ?? s.mastery_pct ?? Math.round(s.progress || 0);
            const score = s.grade_avg != null ? Math.round(s.grade_avg) : (s.avg_score != null ? Math.round(s.avg_score) : null);
            const attRate = s.attendance_rate != null ? Math.round(s.attendance_rate) : (s.attendance_pct != null ? Math.round(s.attendance_pct) : null);

            return (
              <div
                key={s.student_id || idx}
                className={styles.mobileStudentCard}
                onClick={() => onSelectStudent(s.student_id)}
              >
                <div className={styles.mobileCardTop}>
                  <div className={styles.studentCell}>
                    <div className={styles.studentAvatar}>
                      {(s.initials || (s.student_name || s.full_name || 'S').slice(0, 2)).toUpperCase()}
                    </div>
                    <div className={styles.studentMeta}>
                      <span className={styles.studentName}>
                        {s.student_name || s.full_name || 'Student'}
                      </span>
                      <span className={styles.studentRoll}>
                        {s.roll_number || s.email || '—'}
                      </span>
                    </div>
                  </div>
                  <span className={`${styles.riskPill} ${getRiskBadgeClass(band)}`}>
                    {band}
                  </span>
                </div>

                <div className={styles.mobileCardMetrics}>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Progress</span>
                    <span className={styles.mobileMetricVal}>{progressPct}%</span>
                  </div>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Attendance</span>
                    <span className={styles.mobileMetricVal}>{attRate != null ? `${attRate}%` : '—'}</span>
                  </div>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Avg. Score</span>
                    <span className={styles.mobileMetricVal}>{score != null ? `${score}%` : '—'}</span>
                  </div>
                </div>

                <div className={styles.mobileCardFooter}>
                  <span className={styles.mobileCardLastActive}>
                    {s.last_active_at ? `Active ${new Date(s.last_active_at).toLocaleDateString()}` : 'Active recently'}
                  </span>
                  <button
                    type="button"
                    className={styles.mobileCardActionBtn}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectStudent(s.student_id);
                    }}
                  >
                    Dossier 360° <ArrowRight size={12} />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
