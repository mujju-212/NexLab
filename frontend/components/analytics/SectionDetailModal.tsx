'use client';

import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { useQuery } from '@tanstack/react-query';
import {
  X,
  Users,
  Award,
  UserCheck,
  AlertTriangle,
  BookOpen,
  ExternalLink,
  Layers,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
} from 'recharts';
import { institutionService } from '@/services/institution.service';
import { riskColor, riskBandLabel, fmt } from '@/lib/analytics-utils';

interface SectionDetailModalProps {
  sectionId: string | null;
  days: number;
  academicYearId?: string;
  onClose: () => void;
  onSelectStudent: (studentId: string) => void;
}

export function SectionDetailModal({
  sectionId,
  days,
  academicYearId,
  onClose,
  onSelectStudent,
}: SectionDetailModalProps) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!sectionId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sectionId, onClose]);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['institution', 'analytics', 'section-detail', sectionId, days, academicYearId],
    queryFn: () => institutionService.getSectionDetail(sectionId!, { days, academic_year_id: academicYearId || undefined }),
    enabled: Boolean(sectionId),
    staleTime: 60 * 1000,
  });

  if (!mounted || !sectionId) return null;

  const subjectChartData = (data?.subjects ?? []).map(s => ({
    name: s.code || s.name.slice(0, 16),
    fullName: s.name,
    avg_score: s.avg_score ?? 0,
    avg_score_raw: s.avg_score,
    pass_rate: s.pass_rate ?? 0,
    instructor: s.instructor_name,
    graded_count: s.graded_count,
  }));

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Section Analytics Drilldown"
      onClick={e => {
        if (e.target === e.currentTarget) onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(15, 23, 42, 0.55)',
        backdropFilter: 'blur(6px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
    >
      <div
        style={{
          width: '100%',
          maxWidth: 880,
          maxHeight: '90vh',
          background: '#ffffff',
          borderRadius: 18,
          border: '1px solid #ede9fe',
          boxShadow: '0 24px 60px rgba(15, 23, 42, 0.22)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
        }}
      >
        {/* Header */}
        <div
          style={{
            padding: '18px 22px',
            borderBottom: '1px solid #f1f5f9',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            background: 'linear-gradient(135deg, #faf5ff 0%, #ffffff 100%)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: 11,
                background: 'rgba(124, 58, 237, 0.12)',
                color: '#7c3aed',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Layers size={19} />
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 800, color: '#0f172a' }}>
                {data?.section?.name ? `Section ${data.section.name} — Drilldown` : 'Section Analytics Drilldown'}
              </h2>
              <p style={{ margin: '2px 0 0', fontSize: '0.78rem', color: '#64748b' }}>
                {[data?.section?.department_name, data?.section?.batch_name]
                  .filter(Boolean)
                  .join(' • ') || `Last ${days} days real telemetry`}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close section detail"
            style={{
              width: 34,
              height: 34,
              borderRadius: 10,
              border: '1px solid #e2e8f0',
              background: '#ffffff',
              color: '#475569',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Body */}
        <div style={{ padding: 22, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 20 }}>
          {isLoading ? (
            <div style={{ padding: 48, textAlign: 'center', color: '#64748b', fontSize: '0.88rem' }}>
              Loading section telemetry...
            </div>
          ) : isError || !data ? (
            <div style={{ padding: 36, textAlign: 'center', color: '#dc2626', fontSize: '0.88rem' }}>
              Failed to load section details.{' '}
              <button
                type="button"
                onClick={() => refetch()}
                style={{ color: '#7c3aed', fontWeight: 700, background: 'none', border: 'none', cursor: 'pointer' }}
              >
                Retry
              </button>
            </div>
          ) : (
            <>
              {/* 4 KPI Summary Cards */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: 12 }}>
                <div style={{ padding: '14px 16px', borderRadius: 12, border: '1px solid #ede9fe', background: '#faf5ff' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.73rem', fontWeight: 600, color: '#64748b' }}>
                    <Users size={13} style={{ color: '#7c3aed' }} /> Enrolled Students
                  </div>
                  <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#0f172a', marginTop: 4 }}>
                    {data.section.student_count}
                  </div>
                  <div style={{ fontSize: '0.71rem', color: '#64748b', marginTop: 2 }}>
                    {data.kpis.at_risk_count} at-risk (High/Critical)
                  </div>
                </div>

                <div style={{ padding: '14px 16px', borderRadius: 12, border: '1px solid #d1fae5', background: '#ecfdf5' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.73rem', fontWeight: 600, color: '#64748b' }}>
                    <Award size={13} style={{ color: '#10b981' }} /> Avg Score (Lab / Exam)
                  </div>
                  <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#0f172a', marginTop: 4 }}>
                    {data.kpis.avg_score != null ? `${fmt(data.kpis.avg_score)}%` : '—'}
                  </div>
                  <div style={{ fontSize: '0.71rem', color: '#475569', marginTop: 2 }}>
                    Lab: {data.kpis.lab_avg != null ? `${fmt(data.kpis.lab_avg)}%` : '—'} • Exam:{' '}
                    {data.kpis.exam_avg != null ? `${fmt(data.kpis.exam_avg)}%` : '—'}
                  </div>
                </div>

                <div style={{ padding: '14px 16px', borderRadius: 12, border: '1px solid #e0f2fe', background: '#f0f9ff' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.73rem', fontWeight: 600, color: '#64748b' }}>
                    <UserCheck size={13} style={{ color: '#0284c7' }} /> Attendance Rate
                  </div>
                  <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#0f172a', marginTop: 4 }}>
                    {data.kpis.attendance_rate != null ? `${fmt(data.kpis.attendance_rate)}%` : '—'}
                  </div>
                  <div style={{ fontSize: '0.71rem', color: '#475569', marginTop: 2 }}>
                    Canonical credit-weighted
                  </div>
                </div>

                <div style={{ padding: '14px 16px', borderRadius: 12, border: '1px solid #fef3c7', background: '#fffbeb' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.73rem', fontWeight: 600, color: '#64748b' }}>
                    <AlertTriangle size={13} style={{ color: '#d97706' }} /> Pass Rate (≥{data.kpis.pass_threshold}%)
                  </div>
                  <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#0f172a', marginTop: 4 }}>
                    {data.kpis.pass_rate != null ? `${fmt(data.kpis.pass_rate)}%` : '—'}
                  </div>
                  <div style={{ fontSize: '0.71rem', color: '#475569', marginTop: 2 }}>
                    {data.kpis.lab_count + data.kpis.exam_count} graded submissions
                  </div>
                </div>
              </div>

              {/* Subject Breakdown Chart */}
              {subjectChartData.length > 0 && (
                <div style={{ border: '1px solid #f1f5f9', borderRadius: 14, padding: 16, background: '#fafafb' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
                    <BookOpen size={15} style={{ color: '#7c3aed' }} />
                    <h4 style={{ margin: 0, fontSize: '0.88rem', fontWeight: 700, color: '#0f172a' }}>
                      Subject Performance Breakdown
                    </h4>
                  </div>
                  <div style={{ width: '100%', height: Math.max(150, subjectChartData.length * 42) }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={subjectChartData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                        <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={v => `${v}%`} />
                        <YAxis type="category" dataKey="name" width={90} tick={{ fontSize: 11, fill: '#334155', fontWeight: 600 }} />
                        <Tooltip
                          cursor={{ fill: 'rgba(124, 58, 237, 0.06)' }}
                          contentStyle={{ borderRadius: 10, border: '1px solid #ede9fe', fontSize: '0.77rem' }}
                          formatter={(val: any, _n: any, item: any) => [
                            item?.payload?.avg_score_raw == null ? 'No grades' : `${val}% (Pass: ${item.payload.pass_rate}%)`,
                            `${item?.payload?.fullName} • ${item?.payload?.instructor}`,
                          ]}
                        />
                        <Bar dataKey="avg_score" radius={[0, 6, 6, 0]} maxBarSize={24}>
                          {subjectChartData.map((entry, idx) => (
                            <Cell
                              key={idx}
                              fill={entry.avg_score >= 75 ? '#10b981' : entry.avg_score >= 50 ? '#7c3aed' : '#ef4444'}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}

              {/* Student Roster */}
              <div>
                <h4 style={{ margin: '0 0 10px', fontSize: '0.88rem', fontWeight: 700, color: '#0f172a' }}>
                  Section Student Roster ({data.students.length}) — Click any student for Student 360
                </h4>
                <div style={{ overflowX: 'auto', border: '1px solid #e2e8f0', borderRadius: 12 }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                    <thead>
                      <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left' }}>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700 }}>Student</th>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700 }}>Roll No.</th>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700 }}>Grade Avg</th>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700 }}>Attendance</th>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700 }}>Risk</th>
                        <th style={{ padding: '10px 12px', color: '#475569', fontWeight: 700, textAlign: 'right' }}>360°</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.students.map(st => (
                        <tr
                          key={st.student_id}
                          onClick={() => {
                            onClose();
                            onSelectStudent(st.student_id);
                          }}
                          style={{
                            borderBottom: '1px solid #f1f5f9',
                            cursor: 'pointer',
                            transition: 'background 0.12s',
                          }}
                        >
                          <td style={{ padding: '10px 12px', fontWeight: 600, color: '#0f172a' }}>{st.full_name}</td>
                          <td style={{ padding: '10px 12px', color: '#64748b' }}>{st.roll_number}</td>
                          <td style={{ padding: '10px 12px', fontWeight: 600 }}>
                            {st.grade_avg != null ? `${fmt(st.grade_avg)}%` : '—'}
                          </td>
                          <td style={{ padding: '10px 12px' }}>
                            {st.attendance_rate != null ? `${fmt(st.attendance_rate)}%` : '—'}
                          </td>
                          <td style={{ padding: '10px 12px' }}>
                            <span
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: 5,
                                padding: '2px 8px',
                                borderRadius: 9999,
                                fontSize: '0.72rem',
                                fontWeight: 700,
                                background: riskBandLabel(st.risk_band).bg,
                                color: riskBandLabel(st.risk_band).color,
                              }}
                            >
                              {riskBandLabel(st.risk_band).label}
                              {st.risk_score != null ? ` (${fmt(st.risk_score, 0)})` : ''}
                            </span>
                          </td>
                          <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                            <span style={{ color: '#7c3aed', display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600, fontSize: '0.74rem' }}>
                              Inspect <ExternalLink size={12} />
                            </span>
                          </td>
                        </tr>
                      ))}
                      {data.students.length === 0 && (
                        <tr>
                          <td colSpan={6} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>
                            No students enrolled in this section.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
