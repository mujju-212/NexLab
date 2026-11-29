'use client';

import React, { useMemo } from 'react';
import { AlertTriangle, ArrowRight } from 'lucide-react';
import styles from '../class-management.module.css';

interface EarlyWarningsTabProps {
  cohortData: any;
  earlyWarningsData: any;
  onSelectStudent: (studentId: string) => void;
  onLogIntervention?: (studentId: string) => void;
  onGrantRelief?: (studentId: string) => void;
}

// Mini SVG Sparkline Component
const Sparkline: React.FC<{ points: number[]; color?: string }> = ({
  points,
  color = '#ef4444',
}) => {
  if (!points || points.length < 2) {
    return <span style={{ color: '#cbd5e1', fontSize: '0.72rem' }}>—</span>;
  }

  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const width = 80;
  const height = 24;

  const coords = points.map((val, idx) => {
    const x = (idx / (points.length - 1)) * (width - 8) + 4;
    const y = height - 4 - ((val - min) / range) * (height - 8);
    return `${x},${y}`;
  });

  const polylineStr = coords.join(' ');
  const lastPoint = coords[coords.length - 1].split(',');

  return (
    <svg width={width} height={height} style={{ overflow: 'visible' }}>
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={polylineStr}
      />
      <circle
        cx={lastPoint[0]}
        cy={lastPoint[1]}
        r="3"
        fill={color}
      />
    </svg>
  );
};

export const EarlyWarningsTab: React.FC<EarlyWarningsTabProps> = ({
  cohortData,
  earlyWarningsData,
  onSelectStudent,
  onLogIntervention,
  onGrantRelief,
}) => {
  const bands = cohortData?.risk_distribution?.bands || [];
  const critCount = bands.find((b: any) => b.name?.toLowerCase() === 'critical')?.count ?? 0;
  const highCount = bands.find((b: any) => b.name?.toLowerCase() === 'high')?.count ?? 0;
  const watchCount = bands.find((b: any) => b.name?.toLowerCase() === 'watch')?.count ?? 0;
  const atRiskTotal = critCount + highCount + watchCount;
  const needsAttention = critCount + highCount;

  // Map earlyWarningsData records by student_id for real signals/reasons
  const warningByStudent = useMemo(() => {
    const map = new Map<string, any>();
    const list = earlyWarningsData?.students || earlyWarningsData?.warnings || earlyWarningsData?.alerts || [];
    if (Array.isArray(list)) {
      list.forEach((w: any) => {
        if (w?.student_id) map.set(w.student_id, w);
      });
    }
    return map;
  }, [earlyWarningsData]);

  // Student rows (real cohort data merged with real early-warning signals)
  const displayList = useMemo(() => {
    const students = cohortData?.students || [];
    return students
      .filter((s: any) => {
        const b = (s.risk_band || s.status_band || 'ok').toLowerCase();
        return b === 'critical' || b === 'high' || b === 'watch' || warningByStudent.has(s.student_id);
      })
      .map((s: any) => {
        const w = warningByStudent.get(s.student_id);
        return w ? { ...s, ...w, student_name: s.student_name || w.student_name || w.full_name } : s;
      });
  }, [cohortData, warningByStudent]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── TOP 5 RISK METRIC BANNERS ─────────────────────────────────── */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.85rem' }}>
        {/* At Risk Total */}
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 12, padding: '1rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#fee2e2', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#dc2626' }}>
            <AlertTriangle size={18} />
          </div>
          <div>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, color: '#dc2626', lineHeight: 1.1 }}>
              {atRiskTotal}
            </div>
            <div style={{ fontSize: '0.74rem', fontWeight: 600, color: '#991b1b' }}>
              At Risk Students
            </div>
          </div>
        </div>

        {/* Critical */}
        <div style={{ background: '#ffffff', border: '1px solid #fecaca', borderRadius: 12, padding: '1rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#fef2f2', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#dc2626', fontWeight: 700 }}>
            {critCount}
          </div>
          <div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#dc2626' }}>
              Critical Risk
            </div>
            <div style={{ fontSize: '0.72rem', color: '#64748b' }}>Immediate review needed</div>
          </div>
        </div>

        {/* High */}
        <div style={{ background: '#ffffff', border: '1px solid #fed7aa', borderRadius: 12, padding: '1rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#fff7ed', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ea580c', fontWeight: 700 }}>
            {highCount}
          </div>
          <div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#ea580c' }}>
              High Risk
            </div>
            <div style={{ fontSize: '0.72rem', color: '#64748b' }}>Declining performance</div>
          </div>
        </div>

        {/* Watch */}
        <div style={{ background: '#ffffff', border: '1px solid #fef08a', borderRadius: 12, padding: '1rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#fefce8', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ca8a04', fontWeight: 700 }}>
            {watchCount}
          </div>
          <div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#ca8a04' }}>
              Watch
            </div>
            <div style={{ fontSize: '0.72rem', color: '#64748b' }}>Early subtle triggers</div>
          </div>
        </div>

        {/* Needs Attention */}
        <div style={{ background: '#f5f3ff', border: '1px solid #ddd6fe', borderRadius: 12, padding: '1rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#ede9fe', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#7c3aed', fontWeight: 700 }}>
            {needsAttention}
          </div>
          <div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#7c3aed' }}>
              Needs Attention
            </div>
            <div style={{ fontSize: '0.72rem', color: '#64748b' }}>Actionable student cohort</div>
          </div>
        </div>
      </div>

      {/* ── EARLY WARNINGS DATA TABLE (Desktop) ─────────────────────────── */}
      <div className={styles.desktopTableView}>
        <div className={styles.tableWrapper}>
          <table className={styles.dataTable}>
            <thead>
              <tr>
                <th style={{ width: 44, textAlign: 'center' }}>#</th>
                <th>Student</th>
                <th>Risk</th>
                <th>Warning Signals</th>
                <th>Details</th>
                <th>Trend</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {displayList.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: 'center', padding: '2.5rem 0', color: '#94a3b8' }}>
                    No students are currently flagged as at risk in this scope.
                  </td>
                </tr>
              ) : (
                displayList.map((s: any, idx: number) => {
                  const band = s.risk_band || s.status_band || 'High';
                  const signals: string[] = Array.isArray(s.signals) && s.signals.length > 0
                    ? s.signals
                    : (Array.isArray(s.reasons) && s.reasons.length > 0
                        ? s.reasons
                        : [s.primary_reason || 'Flagged for review']);
                  const details = s.details || (s.primary_reason ? `Risk driver: ${s.primary_reason}` : 'Monitor recent lab activity.');
                  const trendPoints: number[] = Array.isArray(s.trend)
                    ? s.trend.filter((p: any) => typeof p === 'number')
                    : (Array.isArray(s.trend_points) ? s.trend_points.filter((p: any) => typeof p === 'number') : []);

                  return (
                    <tr key={s.student_id || idx}>
                      <td style={{ textAlign: 'center', color: '#94a3b8', fontSize: '0.78rem' }}>
                        {idx + 1}
                      </td>

                      {/* Student Cell */}
                      <td>
                        <div className={styles.studentCell}>
                          <div className={styles.studentAvatar}>
                            {(s.student_name || s.full_name || 'S').slice(0, 2).toUpperCase()}
                          </div>
                          <div className={styles.studentMeta}>
                            <button
                              type="button"
                              className={styles.studentName}
                              style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', textAlign: 'left' }}
                              onClick={() => s.student_id && onSelectStudent(s.student_id)}
                            >
                              {s.student_name || s.full_name || 'Student'}
                            </button>
                            <span className={styles.studentRoll}>
                              {s.roll_number || '—'}
                            </span>
                          </div>
                        </div>
                      </td>

                      {/* Risk Badge */}
                      <td>
                        <span
                          className={`${styles.riskPill} ${
                            band.toLowerCase() === 'critical'
                              ? styles.riskCritical
                              : (band.toLowerCase() === 'high' ? styles.riskHigh : styles.riskWatch)
                          }`}
                        >
                          {band}
                        </span>
                      </td>

                      {/* Warning Signals (Tags) */}
                      <td>
                        <div className={styles.signalTagList}>
                          {signals.map((sig: string, sIdx: number) => (
                            <span
                              key={sIdx}
                              className={`${styles.signalTag} ${
                                sig.toLowerCase().includes('quiz') || sig.toLowerCase().includes('lab')
                                  ? styles.signalTagWarning
                                  : ''
                              }`}
                            >
                              {sig}
                            </span>
                          ))}
                        </div>
                      </td>

                      {/* Details */}
                      <td>
                        <span style={{ fontSize: '0.76rem', color: '#475569' }}>
                          {details}
                        </span>
                      </td>

                      {/* Trend Sparkline */}
                      <td>
                        <Sparkline
                          points={trendPoints}
                          color={band.toLowerCase() === 'critical' ? '#dc2626' : (band.toLowerCase() === 'high' ? '#ea580c' : '#ca8a04')}
                        />
                      </td>

                      {/* Actions */}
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
                            onClick={() => s.student_id && onSelectStudent(s.student_id)}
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
      </div>

      {/* ── MOBILE EARLY WARNING CARDS (≤768px native mobile ergonomics) ── */}
      <div className={styles.mobileStudentCards}>
        {displayList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: '#fff', borderRadius: 14, color: '#94a3b8' }}>
            No students are currently flagged as at risk in this scope.
          </div>
        ) : (
          displayList.map((s: any, idx: number) => {
            const band = s.risk_band || s.status_band || 'High';
            const signals: string[] = Array.isArray(s.signals) && s.signals.length > 0
              ? s.signals
              : (Array.isArray(s.reasons) && s.reasons.length > 0
                  ? s.reasons
                  : [s.primary_reason || 'Flagged for review']);
            const details = s.details || (s.primary_reason ? `Risk driver: ${s.primary_reason}` : 'Monitor recent lab activity.');
            const trendPoints: number[] = Array.isArray(s.trend)
              ? s.trend.filter((p: any) => typeof p === 'number')
              : (Array.isArray(s.trend_points) ? s.trend_points.filter((p: any) => typeof p === 'number') : []);

            return (
              <div key={s.student_id || idx} className={styles.mobileStudentCard}>
                <div className={styles.mobileCardTop}>
                  <div className={styles.studentCell}>
                    <div className={styles.studentAvatar}>
                      {(s.student_name || s.full_name || 'S').slice(0, 2).toUpperCase()}
                    </div>
                    <div className={styles.studentMeta}>
                      <span className={styles.studentName}>
                        {s.student_name || s.full_name || 'Student'}
                      </span>
                      <span className={styles.studentRoll}>{s.roll_number || '—'}</span>
                    </div>
                  </div>
                  <span
                    className={`${styles.riskPill} ${
                      band.toLowerCase() === 'critical'
                        ? styles.riskCritical
                        : (band.toLowerCase() === 'high' ? styles.riskHigh : styles.riskWatch)
                    }`}
                  >
                    {band}
                  </span>
                </div>

                {/* Signals */}
                <div className={styles.signalTagList}>
                  {signals.map((sig: string, sIdx: number) => (
                    <span
                      key={sIdx}
                      className={`${styles.signalTag} ${
                        sig.toLowerCase().includes('quiz') || sig.toLowerCase().includes('lab')
                          ? styles.signalTagWarning
                          : ''
                      }`}
                    >
                      {sig}
                    </span>
                  ))}
                </div>

                {/* Details & Trend */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, background: '#f8fafc', padding: '8px 10px', borderRadius: 10 }}>
                  <span style={{ fontSize: '0.74rem', color: '#475569', flex: 1 }}>{details}</span>
                  <Sparkline
                    points={trendPoints}
                    color={band.toLowerCase() === 'critical' ? '#dc2626' : (band.toLowerCase() === 'high' ? '#ea580c' : '#ca8a04')}
                  />
                </div>

                <div className={styles.mobileCardFooter} style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
                  {onLogIntervention && s.student_id && (
                    <button
                      type="button"
                      className={styles.mobileCardActionBtn}
                      onClick={() => onLogIntervention(s.student_id)}
                    >
                      Log Intervention
                    </button>
                  )}
                  <button
                    type="button"
                    className={styles.mobileCardActionBtn}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                    onClick={() => s.student_id && onSelectStudent(s.student_id)}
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
