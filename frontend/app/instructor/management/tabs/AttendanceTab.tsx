'use client';

import React from 'react';
import { UserCheck, Download, ArrowRight } from 'lucide-react';
import { ResponsiveContainer, PieChart, Pie, Cell, Tooltip } from 'recharts';
import styles from '../class-management.module.css';

interface AttendanceTabProps {
  cohortAttendance: any;
  onSelectStudent: (studentId: string) => void;
}

export const AttendanceTab: React.FC<AttendanceTabProps> = ({
  cohortAttendance,
  onSelectStudent,
}) => {
  const overallRate: number | null = cohortAttendance?.overall_attendance ?? null;
  const totalStudents = cohortAttendance?.total_students ?? 0;
  const donutBands = cohortAttendance?.donut_bands ?? [];
  const studentList = cohortAttendance?.students ?? [];

  const handleExportCsv = () => {
    if (!studentList.length) return;
    const headers = ['Student Name', 'Roll Number', 'Attendance %', 'Present', 'Absent', 'Late', 'Excused', 'Unrecorded'];
    const rows = studentList.map((st: any) => [
      st.student_name || 'Student',
      st.roll_number || '',
      st.attendance_rate != null ? Math.round(st.attendance_rate) : '',
      st.present_count ?? 0,
      st.absent_count ?? 0,
      st.late_count ?? 0,
      st.excused_count ?? 0,
      st.unrecorded_count ?? 0,
    ]);
    const csv = [headers, ...rows]
      .map((r) => r.map((v: any) => `"${String(v).replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cohort-attendance.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── TOP VISUAL SUMMARY (2 Cards) ─────────────────────────────── */}
      <div className={styles.attendanceVisualGrid}>
        {/* Left: Overall Attendance Card */}
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <span className={styles.cardTitle}>Overall Attendance</span>
            <div className={styles.kpiIconWrap} style={{ background: '#ecfdf5', color: '#059669' }}>
              <UserCheck size={18} />
            </div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
            <span className={styles.kpiValue} style={{ fontSize: '2.5rem' }}>
              {overallRate != null ? `${overallRate}%` : '—'}
            </span>
            <p className={styles.kpiSubText}>
              Mean attendance rate across active curriculum sessions
            </p>
          </div>
          <div style={{ height: 6, background: '#e2e8f0', borderRadius: 4, overflow: 'hidden', marginTop: '0.5rem' }}>
            <div style={{ width: overallRate != null ? `${Math.min(100, overallRate)}%` : '0%', height: '100%', background: overallRate != null ? '#10b981' : '#cbd5e1', borderRadius: 4 }} />
          </div>
        </div>

        {/* Right: Attendance Donut Breakdown Card */}
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <span className={styles.cardTitle}>Attendance Status Distribution</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span style={{ fontSize: '0.74rem', color: '#64748b' }}>
                Total Evaluated Records
              </span>
              {studentList.length > 0 && (
                <button type="button" className={styles.btnSecondary} onClick={handleExportCsv}>
                  <Download size={13} /> Export CSV
                </button>
              )}
            </div>
          </div>

          <div className={styles.attendanceDonutGrid}>
            <div className={styles.donutWrapper} style={{ height: 160 }}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={donutBands}
                    cx="50%"
                    cy="50%"
                    innerRadius={48}
                    outerRadius={68}
                    paddingAngle={3}
                    dataKey="count"
                  >
                    {donutBands.map((entry: any, index: number) => (
                      <Cell key={`cell-${index}`} fill={entry.name === 'Excused' ? '#7c3aed' : entry.color} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className={styles.donutCenterLabel}>
                <div className={styles.donutCenterNumber}>{totalStudents}</div>
                <div className={styles.donutCenterText}>Students</div>
              </div>
            </div>

            {/* Breakdown Legend Grid */}
            <div className={styles.attendanceLegendGrid}>
              {donutBands.map((b: any) => (
                <div
                  key={b.name}
                  style={{
                    background: '#f8fafc',
                    border: '1px solid #f1f5f9',
                    borderRadius: 10,
                    padding: '0.65rem 0.85rem',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span style={{ width: 10, height: 10, borderRadius: '50%', background: b.name === 'Excused' ? '#7c3aed' : b.color }} />
                    <span style={{ fontSize: '0.8rem', fontWeight: 600, color: '#334155' }}>
                      {b.name}
                    </span>
                  </div>
                  <span style={{ fontSize: '0.84rem', fontWeight: 700, color: '#0f172a' }}>
                    {b.count} <span style={{ fontSize: '0.72rem', fontWeight: 500, color: '#64748b' }}>({b.pct}%)</span>
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* ── ATTENDANCE DATA TABLE (Desktop) ───────────────────────── */}
      <div className={styles.desktopTableView}>
        <div className={styles.tableWrapper}>
          <table className={styles.dataTable}>
          <thead>
            <tr>
              <th style={{ width: 44, textAlign: 'center' }}>#</th>
              <th>Student</th>
              <th>Attendance %</th>
              <th style={{ textAlign: 'center' }}>Present</th>
              <th style={{ textAlign: 'center' }}>Absent</th>
              <th style={{ textAlign: 'center' }}>Excused</th>
              <th style={{ textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {studentList.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', padding: '2.5rem 0', color: '#94a3b8' }}>
                  No attendance records found for the selected class scope.
                </td>
              </tr>
            ) : (
              studentList.map((st: any, idx: number) => {
                const rate = st.attendance_rate != null ? Math.round(st.attendance_rate) : null;
                return (
                  <tr key={st.student_id || idx}>
                    <td style={{ textAlign: 'center', color: '#94a3b8', fontSize: '0.78rem' }}>
                      {idx + 1}
                    </td>

                    <td>
                      <div className={styles.studentCell}>
                        <div className={styles.studentAvatar}>
                          {(st.student_name || 'S').slice(0, 2).toUpperCase()}
                        </div>
                        <div className={styles.studentMeta}>
                          <button
                            type="button"
                            className={styles.studentName}
                            style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', textAlign: 'left' }}
                            onClick={() => st.student_id && onSelectStudent(st.student_id)}
                          >
                            {st.student_name || 'Student'}
                          </button>
                          <span className={styles.studentRoll}>
                            {st.roll_number || '—'}
                          </span>
                        </div>
                      </div>
                    </td>

                    <td>
                      <div className={styles.progressCell}>
                        <div className={styles.progressBarBg}>
                          <div
                            className={styles.progressBarFill}
                            style={{
                              width: rate != null ? `${Math.min(100, rate)}%` : '0%',
                              background: rate == null ? '#cbd5e1' : rate >= 75 ? '#10b981' : (rate >= 60 ? '#f59e0b' : '#ef4444'),
                            }}
                          />
                        </div>
                        <span className={styles.progressLabel}>
                          {rate != null ? `${rate}%` : '—'}
                        </span>
                      </div>
                    </td>

                    <td style={{ textAlign: 'center', fontWeight: 600, color: '#16a34a' }}>
                      {st.present_count ?? '—'}
                    </td>

                    <td style={{ textAlign: 'center', fontWeight: 600, color: '#dc2626' }}>
                      {st.absent_count ?? '—'}
                    </td>

                    <td style={{ textAlign: 'center', fontWeight: 600, color: '#7c3aed' }}>
                      {st.excused_count ?? '—'}
                    </td>

                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        className={styles.btnActionView}
                        onClick={() => st.student_id && onSelectStudent(st.student_id)}
                      >
                        View
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
        </div>
      </div>

      {/* ── MOBILE ATTENDANCE CARDS (≤768px native mobile ergonomics) ── */}
      <div className={styles.mobileStudentCards}>
        {studentList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: '#fff', borderRadius: 14, color: '#94a3b8' }}>
            No attendance records found for the selected class scope.
          </div>
        ) : (
          studentList.map((st: any, idx: number) => {
            const rate = st.attendance_rate != null ? Math.round(st.attendance_rate) : null;

            return (
              <div key={st.student_id || idx} className={styles.mobileStudentCard}>
                <div className={styles.mobileCardTop}>
                  <div className={styles.studentCell}>
                    <div className={styles.studentAvatar}>
                      {(st.student_name || 'S').slice(0, 2).toUpperCase()}
                    </div>
                    <div className={styles.studentMeta}>
                      <span className={styles.studentName}>
                        {st.student_name || 'Student'}
                      </span>
                      <span className={styles.studentRoll}>{st.roll_number || '—'}</span>
                    </div>
                  </div>
                  <span
                    className={`${styles.riskPill} ${
                      rate == null ? '' : rate >= 75 ? styles.riskOk : (rate >= 60 ? styles.riskWatch : styles.riskCritical)
                    }`}
                    style={rate == null ? { background: '#f1f5f9', color: '#64748b' } : undefined}
                  >
                    {rate != null ? `${rate}% Attendance` : 'No sessions'}
                  </span>
                </div>

                {/* Progress bar */}
                <div style={{ height: 6, background: '#e2e8f0', borderRadius: 4, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: rate != null ? `${Math.min(100, rate)}%` : '0%',
                      height: '100%',
                      background: rate == null ? '#cbd5e1' : rate >= 75 ? '#10b981' : (rate >= 60 ? '#f59e0b' : '#ef4444'),
                      borderRadius: 4,
                    }}
                  />
                </div>

                {/* 3 Metric counters */}
                <div className={styles.mobileCardMetrics}>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Present</span>
                    <span className={styles.mobileMetricVal} style={{ color: '#16a34a' }}>
                      {st.present_count ?? '—'}
                    </span>
                  </div>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Absent</span>
                    <span className={styles.mobileMetricVal} style={{ color: '#dc2626' }}>
                      {st.absent_count ?? '—'}
                    </span>
                  </div>
                  <div className={styles.mobileMetricItem}>
                    <span className={styles.mobileMetricLabel}>Excused</span>
                    <span className={styles.mobileMetricVal} style={{ color: '#7c3aed' }}>
                      {st.excused_count ?? '—'}
                    </span>
                  </div>
                </div>

                <div className={styles.mobileCardFooter}>
                  <button
                    type="button"
                    className={styles.mobileCardActionBtn}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                    onClick={() => st.student_id && onSelectStudent(st.student_id)}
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
