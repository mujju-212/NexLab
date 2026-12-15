'use client';

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  X,
  User,
  Award,
  BookOpen,
  Calendar,
  AlertTriangle,
  ShieldCheck,
  TrendingUp,
  Clock,
  Send,
  CheckCircle,
  FileText,
  ChevronRight,
  ExternalLink,
} from 'lucide-react';
import styles from './analytics.module.css';
import { analyticsService, Student360Profile } from '@/services/analytics.service';
import { RiskGauge } from './RiskGauge';
import { RiskBreakdownBar } from './RiskBreakdownBar';
import { MasteryRadar } from './MasteryRadar';
import { ForecastBand } from './ForecastBand';
import { riskBandLabel, riskColor } from '@/lib/analytics-utils';
import { getAvatarInitials } from '@/lib/name-utils';
import { useAuthStore } from '@/store/auth-store';

interface Student360DrawerProps {
  studentId: string | null;
  isOpen: boolean;
  onClose: () => void;
  onLogIntervention?: (student: { id: string; name: string }) => void;
}

export function Student360Drawer({
  studentId,
  isOpen,
  onClose,
  onLogIntervention,
}: Student360DrawerProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const userRole = useAuthStore((s) => s.user?.role);
  const [activeTab, setActiveTab] = useState<'overview' | 'trajectory' | 'integrity' | 'interventions'>('overview');

  // Intervention form state
  const [actionType, setActionType] = useState('1_on_1_review');
  const [note, setNote] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [formSuccess, setFormSuccess] = useState(false);

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  // Prevent background scroll when drawer is open
  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = 'hidden';
      document.body.setAttribute('data-drawer-open', 'true');
    } else {
      document.body.style.overflow = '';
      document.body.removeAttribute('data-drawer-open');
    }
    return () => {
      document.body.style.overflow = '';
      document.body.removeAttribute('data-drawer-open');
    };
  }, [isOpen]);

  // Queries
  const { data: profile, isLoading: loadingProfile } = useQuery<Student360Profile>({
    queryKey: ['student360', studentId],
    queryFn: () => analyticsService.getStudent360(studentId!),
    enabled: Boolean(studentId && isOpen),
  });

  const { data: forecast, isLoading: loadingForecast } = useQuery({
    queryKey: ['studentForecast', studentId],
    queryFn: () => analyticsService.getStudentForecast(studentId!),
    enabled: Boolean(studentId && isOpen),
  });

  const { data: integrityData } = useQuery({
    queryKey: ['studentIntegrity', studentId],
    queryFn: () => analyticsService.getStudentIntegrity(studentId!),
    enabled: Boolean(studentId && isOpen),
  });

  const { data: interventions = [] } = useQuery({
    queryKey: ['studentInterventions', studentId],
    queryFn: () => analyticsService.listInterventions(studentId!),
    enabled: Boolean(studentId && isOpen),
  });

  // Plagiarism Flag Review Mutation (instructor + institution_admin)
  const [reviewingFlagId, setReviewingFlagId] = useState<string | null>(null);
  const reviewFlagMutation = useMutation({
    mutationFn: ({ flagId, status }: { flagId: string; status: 'cleared' | 'actioned' }) =>
      analyticsService.reviewPlagiarismFlag(flagId, status),
    onMutate: ({ flagId }) => setReviewingFlagId(flagId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['studentIntegrity', studentId] });
      queryClient.invalidateQueries({ queryKey: ['student360', studentId] });
    },
    onSettled: () => setReviewingFlagId(null),
  });

  // Intervention Mutation
  const interventionMutation = useMutation({
    mutationFn: (payload: { student_id: string; action_type: string; note: string; target_date?: string }) =>
      analyticsService.createIntervention(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['studentInterventions', studentId] });
      queryClient.invalidateQueries({ queryKey: ['student360', studentId] });
      setNote('');
      setFormSuccess(true);
      setTimeout(() => setFormSuccess(false), 3000);
    },
  });

  const handleCreateIntervention = (e: React.FormEvent) => {
    e.preventDefault();
    if (!studentId || !actionType) return;
    interventionMutation.mutate({
      student_id: studentId,
      action_type: actionType,
      note,
      target_date: targetDate || undefined,
    });
  };

  if (!isOpen) return null;

  const student = profile?.student;
  const risk = profile?.risk;
  const grades = profile?.grades;
  const mastery = profile?.mastery;
  const attendance = profile?.attendance;
  const completion = profile?.completion;
  const ranks = profile?.ranks || {};
  const integrityHasEvidence = Boolean(integrityData && integrityData.confidence_band !== 'no_data');
  const integrityEvents = integrityData?.timeline || [];
  const proctorFlagCount = integrityHasEvidence
    ? Object.values(integrityData?.violation_counts || {}).reduce((sum, count) => sum + count, 0)
    : null;
  const plagiarismFlagCount = integrityHasEvidence ? (integrityData?.plagiarism_flags?.length ?? 0) : null;

  const studentName = student?.full_name || (student as any)?.name || '';
  const initials = studentName
    ? studentName
        .split(' ')
        .map((p: string) => p[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'ST';

  const riskBadge = riskBandLabel(risk?.risk_band);

  const totalConductFlags = (proctorFlagCount ?? 0) + (plagiarismFlagCount ?? 0);
  const focusMeasured = Boolean(risk?.components && (risk.components as any).focus && ((risk.components as any).focus.value ?? (risk.components as any).focus) != null);

  return (
    <div
      role="dialog"
      aria-modal="true"
      data-modal-overlay="true"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        display: 'flex',
        justifyContent: 'flex-end',
      }}
    >
      {/* Backdrop */}
      <div
        onClick={onClose}
        style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(17, 24, 39, 0.45)',
          backdropFilter: 'blur(3px)',
          animation: 'fadeIn 0.2s ease',
        }}
      />

      {/* Drawer Container */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          maxWidth: '680px',
          height: '100%',
          background: '#ffffff',
          boxShadow: '-8px 0 32px rgba(0, 0, 0, 0.15)',
          display: 'flex',
          flexDirection: 'column',
          zIndex: 10000,
          overflowY: 'auto',
          animation: 'slideInRight 0.25s cubic-bezier(0.16, 1, 0.3, 1)',
        }}
      >
        {/* Sticky Header */}
        <div
          style={{
            position: 'sticky',
            top: 0,
            background: '#ffffff',
            borderBottom: '1px solid #ede9fe',
            padding: '12px 20px',
            zIndex: 10,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div
              style={{
                width: 40,
                height: 40,
                borderRadius: '50%',
                background: 'linear-gradient(135deg, #7c3aed 0%, #a855f7 100%)',
                color: '#ffffff',
                fontWeight: 800,
                fontSize: '1.05rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                boxShadow: '0 4px 12px rgba(124, 58, 237, 0.25)',
              }}
            >
              {initials}
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <h2 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800, color: '#111827' }}>
                  {studentName || 'Loading Student...'}
                </h2>
                {/* Risk band badge shown prominently inside Unified Risk Index gauge below */}
              </div>
              <div style={{ fontSize: '0.775rem', color: '#6b7280', marginTop: 2 }}>
                {student?.roll_number ? `${student.roll_number} · ` : ''}
                {student?.email || 'Student 360 Diagnostic Profile'}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button
              type="button"
              title="Open full profile page"
              onClick={() => {
                onClose();
                if (userRole === 'instructor') {
                  router.push(`/instructor/analytics?tab=students&student=${studentId}`);
                } else {
                  router.push(`/institution/students/${studentId}`);
                }
              }}
              style={{
                border: '1px solid #ddd6fe',
                background: '#faf5ff',
                color: '#6d28d9',
                height: 32,
                padding: '0 10px',
                borderRadius: 8,
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: 5,
                fontSize: '0.74rem',
                fontWeight: 600,
              }}
            >
              <ExternalLink size={13} />
              <span>Full Profile</span>
            </button>
            <button
              type="button"
              onClick={onClose}
            style={{
              border: 'none',
              background: '#f3f4f6',
              color: '#4b5563',
              width: 32,
              height: 32,
              borderRadius: 8,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Drawer Sub-Tabs */}
        <div
          style={{
            display: 'flex',
            borderBottom: '1px solid #f3f4f6',
            padding: '0 24px',
            background: '#faf9fe',
            gap: 16,
          }}
        >
          {[
            { key: 'overview', label: 'Overview & Risk' },
            { key: 'trajectory', label: 'Trajectory & Forecast' },
            { key: 'integrity', label: integrityHasEvidence ? `Integrity & Conduct (${totalConductFlags})` : 'Integrity & Conduct' },
            { key: 'interventions', label: `Interventions (${interventions.length})` },
          ].map((t) => {
            const active = activeTab === t.key;
            return (
              <button
                key={t.key}
                type="button"
                onClick={() => setActiveTab(t.key as any)}
                style={{
                  padding: '9px 4px',
                  background: 'none',
                  border: 'none',
                  borderBottom: active ? '2px solid #7c3aed' : '2px solid transparent',
                  color: active ? '#7c3aed' : '#6b7280',
                  fontWeight: active ? 700 : 500,
                  fontSize: '0.825rem',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                {t.label}
              </button>
            );
          })}
        </div>

        {/* Drawer Body */}
        <div style={{ padding: '14px 20px', flex: 1 }}>
          {loadingProfile ? (
            <div style={{ textAlign: 'center', padding: '60px 0', color: '#9ca3af' }}>
              Loading comprehensive 360 profile...
            </div>
          ) : !profile ? (
            <div style={{ textAlign: 'center', padding: '60px 0', color: '#ef4444' }}>
              Unable to load student diagnostic profile.
            </div>
          ) : (
            <>
              {/* Quick Metrics Bar (Always visible) */}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(4, 1fr)',
                  gap: 8,
                  marginBottom: 10,
                }}
              >
                <div style={{ background: '#f8fafc', padding: '8px 10px', borderRadius: 10, textAlign: 'center' }}>
                  <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                    Mastery
                  </div>
                  <div style={{ fontSize: '1.12rem', fontWeight: 800, color: '#7c3aed', marginTop: 2 }}>
                    {mastery?.scope_avg == null ? '—' : `${Math.round(mastery.scope_avg)}%`}
                  </div>
                  {mastery?.scope_avg == null && (
                    <div style={{ fontSize: '0.62rem', color: '#94a3b8', fontWeight: 600, marginTop: 1 }}>
                      Unmapped
                    </div>
                  )}
                </div>
                <div style={{ background: '#f8fafc', padding: '8px 10px', borderRadius: 10, textAlign: 'center' }}>
                  <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                    Final Submissions
                  </div>
                  <div style={{ fontSize: '1.12rem', fontWeight: 800, color: '#06b6d4', marginTop: 2 }}>
                    {completion?.completed ?? 0}/{completion?.assigned ?? 0}
                  </div>
                </div>
                <div style={{ background: '#f8fafc', padding: '8px 10px', borderRadius: 10, textAlign: 'center' }}>
                  <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                    Attendance
                  </div>
                  <div style={{ fontSize: '1.12rem', fontWeight: 800, fontVariantNumeric: 'tabular-nums', color: attendance?.attendance_rate == null ? '#94a3b8' : attendance.attendance_rate >= 75 ? '#059669' : attendance.attendance_rate >= 50 ? '#d97706' : '#dc2626', marginTop: 2 }}>
                    {attendance?.attendance_rate == null ? '—' : `${Math.round(attendance.attendance_rate)}%`}
                  </div>
                </div>
                <div style={{ background: '#f8fafc', padding: '8px 10px', borderRadius: 10, textAlign: 'center' }}>
                  <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                    Avg Grade
                  </div>
                  <div style={{ fontSize: '1.12rem', fontWeight: 800, fontVariantNumeric: 'tabular-nums', color: grades?.average == null ? '#94a3b8' : grades.average >= 70 ? '#059669' : grades.average >= 50 ? '#d97706' : '#dc2626', marginTop: 2 }}>
                    {grades?.average == null ? '—' : `${Math.round(grades.average)}%`}
                  </div>
                </div>
              </div>

              {/* Multi-Scope Rank Pills */}
              {Object.keys(ranks).length > 0 && (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    marginBottom: 12,
                    padding: '7px 12px',
                    background: '#faf5ff',
                    border: '1px solid #ede9fe',
                    borderRadius: 10,
                    flexWrap: 'wrap',
                  }}
                >
                  <Award size={16} style={{ color: '#7c3aed' }} />
                  <span
                    style={{ fontSize: '0.74rem', fontWeight: 700, color: '#5b21b6' }}
                    title="Ranks compare enrolled peers in cohorts with ≥3 scheduled sessions (composite: mastery, engagement, effort, efficiency, consistency). Risk Index evaluates all recorded activity."
                  >
                    Cohort Standings:
                  </span>
                  {Object.entries(ranks).filter(([scope, r]) => {
                    if (scope === 'platform' && ranks.institution && r.position === ranks.institution.position && r.cohort_size === ranks.institution.cohort_size) return false;
                    if (scope === 'section' && ranks.department && r.position === ranks.department.position && r.cohort_size === ranks.department.cohort_size) return false;
                    return true;
                  }).map(([scope, r]) => (
                    <span
                      key={scope}
                      title="Mid-rank percentile: (students below + 0.5) / cohort size"
                      style={{
                        background: '#ffffff',
                        border: '1px solid #e2e8f0',
                        padding: '3px 8px',
                        borderRadius: 6,
                        fontSize: '0.725rem',
                        color: '#334155',
                        fontWeight: 600,
                      }}
                    >
                      <strong style={{ textTransform: 'capitalize' }}>{scope}:</strong> #{r.position} of {r.cohort_size}{' '}
                      {r.percentile == null ? '(n/a)' : (() => { const n = Math.round(r.percentile); const mod100 = n % 100; const suf = (mod100 >= 11 && mod100 <= 13) ? 'th' : (n % 10 === 1 ? 'st' : n % 10 === 2 ? 'nd' : n % 10 === 3 ? 'rd' : 'th'); return `(${n}${suf} %ile)`; })()}
                    </span>
                  ))}
                </div>
              )}

              {/* ── TAB 1: OVERVIEW ── */}
              {activeTab === 'overview' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {/* Unified Risk details */}
                  {risk && (
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
                      <RiskGauge
                        score={risk.unified_risk_score}
                        band={risk.risk_band}
                        primaryReason={risk.primary_reason}
                        title="Unified Risk Index"
                        size={140}
                      />
                      <div
                        className={styles.card}
                        style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 12 }}
                      >
                        <div>
                          <div style={{ fontSize: '0.7rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.03em' }}>
                            Recommended Action
                          </div>
                          <div style={{ fontSize: '0.92rem', fontWeight: 700, color: '#0f172a', marginTop: 6 }}>
                            {risk.risk_band === 'critical' || risk.risk_band === 'high' ? 'Schedule Advisor Check-In' : 'Monitor Next 2 Lab Sessions'}
                          </div>
                          <p style={{ fontSize: '0.76rem', color: '#475569', marginTop: 6, lineHeight: 1.45, marginBottom: 0 }}>
                            {risk.risk_band === 'critical' || risk.risk_band === 'high'
                              ? `Schedule an academic advisor check-in and review attendance gaps, low-scoring assessments${totalConductFlags > 0 ? `, and ${totalConductFlags} proctored conduct ${totalConductFlags === 1 ? 'flag' : 'flags'}` : ''}.`
                              : totalConductFlags > 0
                                ? `Monitor next 2 lab sessions and review ${totalConductFlags} proctored conduct ${totalConductFlags === 1 ? 'flag' : 'flags'}.`
                                : 'Monitor progress over the next 2 lab sessions; no immediate escalation required.'}
                          </p>
                        </div>
                        <div style={{ display: 'flex', gap: 6, flexWrap: 'nowrap', alignItems: 'center' }}>
                          <button
                            type="button"
                            onClick={() => setActiveTab('interventions')}
                            style={{
                              padding: '6px 10px',
                              borderRadius: 7,
                              border: 'none',
                              background: '#7c3aed',
                              color: '#ffffff',
                              fontSize: '0.72rem',
                              fontWeight: 600,
                              cursor: 'pointer',
                              whiteSpace: 'nowrap',
                            }}
                          >
                            Log Intervention
                          </button>
                          <button
                            type="button"
                            onClick={() => setActiveTab(totalConductFlags > 0 ? 'integrity' : 'trajectory')}
                            style={{
                              padding: '6px 9px',
                              borderRadius: 7,
                              border: '1px solid #e2e8f0',
                              background: '#ffffff',
                              color: '#334155',
                              fontSize: '0.72rem',
                              fontWeight: 600,
                              cursor: 'pointer',
                              whiteSpace: 'nowrap',
                            }}
                          >
                            {totalConductFlags > 0 ? `Conduct (${totalConductFlags})` : 'Trajectory'}
                          </button>
                          {student?.email && (
                            <a
                              href={`mailto:${student.email}?subject=Academic%20Advisor%20Check-In`}
                              style={{
                                padding: '6px 9px',
                                borderRadius: 7,
                                border: '1px solid #e2e8f0',
                                background: '#f8fafc',
                                color: '#334155',
                                fontSize: '0.72rem',
                                fontWeight: 600,
                                textDecoration: 'none',
                                display: 'inline-flex',
                                alignItems: 'center',
                                whiteSpace: 'nowrap',
                              }}
                            >
                              Email
                            </a>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Risk breakdown bar if components exist */}
                  {risk?.components && Object.keys(risk.components).length > 0 && (() => {
                    const CANONICAL_SIGNAL_LABELS: Record<string, string> = {
                      grade: 'Academic Grades',
                      grades: 'Academic Grades',
                      attendance: 'Session Attendance',
                      mastery: 'Concept Mastery',
                      focus: 'Focus Telemetry',
                      recency: 'Submission Recency',
                    };
                    const allEntries = Object.entries(risk.components).filter(([k]) => !['attendance_sample', 'attendance_thin', 'days_idle'].includes(k));
                    const measuredEntries = allEntries.filter(([, v]: [string, any]) => v != null && (typeof v !== 'object' || (v.value ?? null) != null));
                    const excludedNames = allEntries
                      .filter(([, v]: [string, any]) => v == null || (typeof v === 'object' && (v.value ?? null) == null))
                      .map(([k]) => {
                        const base = CANONICAL_SIGNAL_LABELS[k] || k.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                        if (k === 'focus') return `${base} (offline)`;
                        if (k === 'recency') return (completion?.completed ?? 0) === 0 ? `${base} (0 final submissions)` : `${base} (<3 records)`;
                        if (k === 'mastery') return `${base} (unmapped)`;
                        return base;
                      });
                    const rawList = measuredEntries.map(([k, v]: [string, any]) => {
                      const val = typeof v === 'number' ? v : (v?.value ?? 0);
                      const penalty = typeof v === 'object' && v?.penalty !== undefined
                        ? v.penalty
                        : ((risk as any).risk_contributions?.[k] ?? 0);
                      const weight = typeof v === 'object' && v?.contribution !== undefined
                        ? v.contribution
                        : ((risk as any).weights?.[k] ?? 0.2);
                      return { k, val, penalty, weight };
                    });
                    const activeWeightSum = rawList.reduce((acc, item) => acc + item.weight, 0);
                    return (
                      <RiskBreakdownBar
                        title="Risk Penalty Attribution"
                        subtitle={
                          excludedNames.length > 0
                            ? `Measured signals rescaled to 100% · Excluded: ${excludedNames.join(', ')}`
                            : 'Weighted point contributions to the Unified Risk Index'
                        }
                        components={rawList.map(({ k, val, penalty, weight }) => ({
                          name: k.replace(/_/g, ' '),
                          weight,
                          effectiveWeight: activeWeightSum > 0 && activeWeightSum < 0.99 ? weight / activeWeightSum : undefined,
                          value: val,
                          penalty,
                          contribution_pct: Math.round(((penalty || 0) / Math.max(1, risk.unified_risk_score || (risk as any).risk_score || 100)) * 100),
                        }))}
                      />
                    );
                  })()}

                  {/* Assessment & Attendance Diagnostic Breakdown */}
                  <div
                    className={styles.card}
                    style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 10 }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div>
                        <div style={{ fontSize: '0.84rem', fontWeight: 700, color: '#0f172a' }}>
                          Assessment &amp; Attendance Breakdown
                        </div>
                        <div style={{ fontSize: '0.72rem', color: '#64748b' }}>
                          Underlying lab records driving the current risk profile
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setActiveTab('trajectory')}
                        style={{
                          background: 'none',
                          border: 'none',
                          color: '#6d28d9',
                          fontSize: '0.73rem',
                          fontWeight: 600,
                          cursor: 'pointer',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        Full History →
                      </button>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                      <div style={{ padding: '9px 11px', borderRadius: 9, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                        <div style={{ fontSize: '0.67rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Attendance Gaps</div>
                        <div style={{ fontSize: '0.84rem', fontWeight: 700, color: (attendance?.attendance_rate ?? 0) < 75 ? '#dc2626' : '#059669', marginTop: 3, fontVariantNumeric: 'tabular-nums' }}>
                          {attendance?.attendance_rate == null ? 'No records' : `${Math.round(attendance.attendance_rate)}% attended`}
                        </div>
                        <div style={{ fontSize: '0.69rem', color: '#64748b', marginTop: 2 }}>
                          {(() => {
                            const p = Number((attendance as any)?.present ?? 0);
                            const a = Number((attendance as any)?.absent ?? 0);
                            const l = Number((attendance as any)?.late ?? 0);
                            const tot = Number((attendance as any)?.total_sessions ?? (attendance as any)?.total ?? 0) || (p + a + l);
                            return `${p} present · ${a} absent across ${tot} ${tot === 1 ? 'session' : 'sessions'}`;
                          })()}
                        </div>
                      </div>
                      <div style={{ padding: '9px 11px', borderRadius: 9, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                        <div style={{ fontSize: '0.67rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Graded Assessments</div>
                        <div style={{ fontSize: '0.84rem', fontWeight: 700, color: (grades?.average ?? 0) < 50 ? '#dc2626' : '#0f172a', marginTop: 3, fontVariantNumeric: 'tabular-nums' }}>
                          {grades?.average == null ? 'Not yet graded' : `${Math.round(grades.average)}% avg (Pass ≥ 50%)`}
                        </div>
                        <div style={{ fontSize: '0.69rem', color: '#64748b', marginTop: 2 }}>
                          {grades?.recent?.length ? `${grades.recent.length} recent graded ${grades.recent.length === 1 ? 'lab' : 'labs'} · ${completion?.completed ?? 0}/${completion?.assigned ?? 0} final submissions` : `${completion?.completed ?? 0}/${completion?.assigned ?? 0} final submissions recorded`}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Concept Mastery Radar */}
                  {mastery?.concepts && mastery.concepts.length > 0 && (
                    <MasteryRadar
                      title="Concept Mastery Fingerprint"
                      subtitle="Evaluated across all attempted curriculum concepts"
                      data={mastery.concepts}
                      height={260}
                    />
                  )}

                  {/* Weak concepts callout */}
                  {mastery?.weak_concepts && mastery.weak_concepts.length > 0 && (
                    <div
                      style={{
                        padding: '12px 16px',
                        background: '#fef2f2',
                        border: '1px solid #fee2e2',
                        borderRadius: 10,
                      }}
                    >
                      <div style={{ fontSize: '0.775rem', fontWeight: 700, color: '#b91c1c', marginBottom: 6 }}>
                        Identified Concept Knowledge Gaps:
                      </div>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {mastery.weak_concepts.map((wc) => (
                          <span
                            key={wc}
                            style={{
                              background: '#ffffff',
                              border: '1px solid #fecaca',
                              color: '#b91c1c',
                              fontSize: '0.72rem',
                              fontWeight: 600,
                              padding: '2px 8px',
                              borderRadius: 4,
                            }}
                          >
                            {wc}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* ── TAB 2: TRAJECTORY & FORECAST ── */}
              {activeTab === 'trajectory' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  {forecast ? (
                    <ForecastBand data={forecast} height={260} />
                  ) : loadingForecast ? (
                    <div style={{ padding: 40, textAlign: 'center', color: '#9ca3af' }}>
                      Computing predictive regression model...
                    </div>
                  ) : (
                    <div style={{ padding: 30, textAlign: 'center', color: '#6b7280' }}>
                      Insufficient submission history to construct 95% confidence interval forecast.
                    </div>
                  )}

                  {/* Recent experiment grades */}
                  <div className={styles.card}>
                    <h4 style={{ margin: '0 0 12px', fontSize: '0.9rem', fontWeight: 700, color: '#111827' }}>
                      Graded Submissions History
                    </h4>
                    {grades?.recent && grades.recent.length > 0 ? (
                      <table className={styles.dataTable}>
                        <thead>
                          <tr>
                            <th>Experiment</th>
                            <th style={{ textAlign: 'center' }}>Auto Grade</th>
                            <th style={{ textAlign: 'center' }}>Manual Grade</th>
                            <th style={{ textAlign: 'center' }}>Final Grade</th>
                            <th>Date</th>
                          </tr>
                        </thead>
                        <tbody>
                          {grades.recent.map((g, idx) => (
                            <tr key={idx}>
                              <td style={{ fontWeight: 600 }}>{g.experiment_title}</td>
                              <td style={{ textAlign: 'center', color: '#6b7280' }}>
                                {g.auto_grade != null ? `${g.auto_grade}%` : '—'}
                              </td>
                              <td style={{ textAlign: 'center', color: '#6b7280' }}>
                                {g.manual_grade != null ? `${g.manual_grade}%` : '—'}
                              </td>
                              <td
                                style={{
                                  textAlign: 'center',
                                  fontWeight: 800,
                                  color: g.final_grade >= 70 ? '#10b981' : g.final_grade >= 50 ? '#f59e0b' : '#ef4444',
                                }}
                              >
                                {g.final_grade}%
                              </td>
                              <td style={{ fontSize: '0.75rem', color: '#9ca3af' }}>
                                {g.created_at ? new Date(g.created_at).toLocaleDateString() : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <div style={{ fontSize: '0.8125rem', color: '#9ca3af', padding: '16px 0' }}>
                        No submissions recorded for this student yet.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* ── TAB 3: INTEGRITY & CONDUCT ── */}
              {activeTab === 'integrity' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(3, 1fr)',
                      gap: 10,
                    }}
                  >
                    <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, textAlign: 'center' }}>
                      <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                        Integrity Score
                      </div>
                      <div
                        style={{
                          fontSize: '1.4rem',
                          fontWeight: 800,
                          color:
                            integrityData?.integrity_confidence == null
                              ? '#64748b'
                              : integrityData.integrity_confidence >= 80
                              ? '#10b981'
                              : '#ef4444',
                          marginTop: 4,
                        }}
                      >
                        {integrityData?.integrity_confidence == null
                          ? '—'
                          : `${Math.round(integrityData.integrity_confidence)}%`}
                      </div>
                    </div>
                    <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, textAlign: 'center' }}>
                      <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                        Proctor Flags
                      </div>
                      <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#374151', marginTop: 4 }}>
                        {proctorFlagCount ?? '—'}
                      </div>
                    </div>
                    <div style={{ background: '#f8fafc', padding: 14, borderRadius: 10, textAlign: 'center' }}>
                      <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                        Plagiarism Flags
                      </div>
                      <div
                        style={{
                          fontSize: '1.4rem',
                          fontWeight: 800,
                          color: plagiarismFlagCount == null ? '#64748b' : plagiarismFlagCount > 0 ? '#ef4444' : '#10b981',
                          marginTop: 4,
                        }}
                      >
                        {plagiarismFlagCount ?? '—'}
                      </div>
                    </div>
                  </div>

                  {/* Plagiarism Flags detail & review list */}
                  {integrityData && (integrityData.plagiarism_flags?.length ?? 0) > 0 && (
                    <div className={styles.card} data-testid="student-plagiarism-flags-card">
                      <h4 style={{ margin: '0 0 12px', fontSize: '0.9rem', fontWeight: 700, color: '#111827' }}>
                        Plagiarism Flags ({integrityData.plagiarism_flags.length})
                      </h4>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                        {integrityData.plagiarism_flags.map((pf) => {
                          const statusLower = (pf.status || 'pending').toLowerCase();
                          const statusStyle =
                            statusLower === 'cleared'
                              ? { bg: '#ecfdf5', color: '#047857', label: 'CLEARED' }
                              : statusLower === 'actioned'
                              ? { bg: '#ffe4e6', color: '#be123c', label: 'ACTIONED' }
                              : { bg: '#fef3c7', color: '#b45309', label: 'PENDING' };
                          const isBusy = reviewingFlagId === pf.id;
                          return (
                            <div
                              key={pf.id}
                              data-testid="plagiarism-flag-row"
                              style={{
                                display: 'flex',
                                flexDirection: 'column',
                                gap: 8,
                                padding: '10px 12px',
                                border: '1px solid #fecdd3',
                                background: statusLower === 'cleared' ? '#f8fafc' : '#fff7f7',
                                borderRadius: 10,
                                fontSize: '0.785rem',
                              }}
                            >
                              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                                <div style={{ minWidth: 0 }}>
                                  <div style={{ fontWeight: 700, color: '#111827' }}>
                                    Matched with: {pf.counterpart_name || 'Peer Student'}
                                    {pf.counterpart_roll ? (
                                      <span style={{ fontWeight: 500, color: '#64748b', marginLeft: 6 }}>
                                        ({pf.counterpart_roll})
                                      </span>
                                    ) : null}
                                  </div>
                                  <div style={{ fontSize: '0.72rem', color: '#64748b', marginTop: 2 }}>
                                    {pf.experiment_title || 'Lab Experiment'}
                                    {pf.detected_at ? ` · ${new Date(pf.detected_at).toLocaleDateString()}` : ''}
                                  </div>
                                </div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                                  <span
                                    style={{
                                      background: '#fee2e2',
                                      color: '#b91c1c',
                                      fontSize: '0.72rem',
                                      fontWeight: 800,
                                      padding: '2px 7px',
                                      borderRadius: 6,
                                    }}
                                  >
                                    {Math.round(pf.similarity_pct * 10) / 10}% match
                                  </span>
                                  <span
                                    style={{
                                      background: statusStyle.bg,
                                      color: statusStyle.color,
                                      fontSize: '0.68rem',
                                      fontWeight: 700,
                                      padding: '2px 7px',
                                      borderRadius: 6,
                                    }}
                                  >
                                    {statusStyle.label}
                                  </span>
                                </div>
                              </div>
                              {pf.review_notes && (
                                <div style={{ fontSize: '0.72rem', color: '#475569', fontStyle: 'italic' }}>
                                  Note: {pf.review_notes}
                                </div>
                              )}
                              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 6 }}>
                                <button
                                  type="button"
                                  disabled={isBusy || statusLower === 'cleared'}
                                  onClick={() => reviewFlagMutation.mutate({ flagId: pf.id, status: 'cleared' })}
                                  data-testid="plagiarism-clear-btn"
                                  style={{
                                    padding: '4px 10px',
                                    borderRadius: 6,
                                    border: '1px solid #a7f3d0',
                                    background: statusLower === 'cleared' ? '#d1fae5' : '#ecfdf5',
                                    color: '#047857',
                                    fontSize: '0.72rem',
                                    fontWeight: 700,
                                    cursor: isBusy || statusLower === 'cleared' ? 'default' : 'pointer',
                                    opacity: isBusy || statusLower === 'cleared' ? 0.65 : 1,
                                  }}
                                >
                                  {statusLower === 'cleared' ? 'Cleared' : 'Clear Flag'}
                                </button>
                                <button
                                  type="button"
                                  disabled={isBusy || statusLower === 'actioned'}
                                  onClick={() => reviewFlagMutation.mutate({ flagId: pf.id, status: 'actioned' })}
                                  data-testid="plagiarism-action-btn"
                                  style={{
                                    padding: '4px 10px',
                                    borderRadius: 6,
                                    border: '1px solid #fecdd3',
                                    background: statusLower === 'actioned' ? '#fecdd3' : '#fff1f2',
                                    color: '#be123c',
                                    fontSize: '0.72rem',
                                    fontWeight: 700,
                                    cursor: isBusy || statusLower === 'actioned' ? 'default' : 'pointer',
                                    opacity: isBusy || statusLower === 'actioned' ? 0.65 : 1,
                                  }}
                                >
                                  {statusLower === 'actioned' ? 'Actioned' : 'Mark Actioned'}
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Proctor events list */}
                  <div className={styles.card}>
                    <h4 style={{ margin: '0 0 12px', fontSize: '0.9rem', fontWeight: 700, color: '#111827' }}>
                      Proctoring Violation Log
                    </h4>
                    {integrityEvents.length > 0 ? (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {integrityEvents.map((v, i) => (
                          <div
                            key={i}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                              padding: '8px 12px',
                              border: '1px solid #f3f4f6',
                              borderRadius: 8,
                              fontSize: '0.785rem',
                            }}
                          >
                            <span style={{ fontWeight: 600, color: '#1f2937' }}>{v.event_type}</span>
                            <span
                              style={{
                                background: v.severity === 'high' ? '#fee2e2' : '#fef3c7',
                                color: v.severity === 'high' ? '#b91c1c' : '#b45309',
                                fontSize: '0.7rem',
                                fontWeight: 700,
                                padding: '2px 6px',
                                borderRadius: 4,
                              }}
                            >
                              {v.severity.toUpperCase()}
                            </span>
                            <span style={{ color: '#9ca3af', fontSize: '0.72rem' }}>
                              {v.recorded_at ? new Date(v.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
                            </span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div style={{ color: '#10b981', fontSize: '0.8125rem' }}>
                        {!integrityData ? 'Loading integrity data…' : integrityData.confidence_band === 'no_data' ? 'No integrity evidence is available yet; this is not a clean-record result.' : 'No proctor flags recorded.'}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* ── TAB 4: INTERVENTIONS ── */}
              {activeTab === 'interventions' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  {/* Log new intervention form */}
                  <div className={styles.card} style={{ background: '#fbfbfe' }}>
                    <h4 style={{ margin: '0 0 10px', fontSize: '0.9rem', fontWeight: 700, color: '#111827' }}>
                      Record Targeted Intervention
                    </h4>
                    <form onSubmit={handleCreateIntervention} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      <div>
                        <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                          Action Type
                        </label>
                        <select
                          value={actionType}
                          onChange={(e) => setActionType(e.target.value)}
                          className={styles.filterSelect}
                          style={{ width: '100%' }}
                        >
                          <option value="1_on_1_review">1:1 Diagnostic & Concept Review</option>
                          <option value="practice_assignment">Assign Remedial Code Practice</option>
                          <option value="peer_tutoring">Pair with Peer Tutor / Teaching Assistant</option>
                          <option value="counseling">Academic Counseling Referral</option>
                          <option value="deadline_extension">Targeted Deadline Extension</option>
                        </select>
                      </div>

                      <div>
                        <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                          Notes / Prescribed Guidance
                        </label>
                        <textarea
                          rows={3}
                          value={note}
                          onChange={(e) => setNote(e.target.value)}
                          placeholder="Document student struggle points, specific concepts discussed, or agreed milestones..."
                          style={{
                            width: '100%',
                            padding: '8px 12px',
                            borderRadius: 8,
                            border: '1px solid #d1d5db',
                            fontSize: '0.8125rem',
                            outline: 'none',
                            fontFamily: 'inherit',
                          }}
                        />
                      </div>

                      <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                        <div style={{ flex: 1 }}>
                          <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 600, color: '#4b5563', marginBottom: 4 }}>
                            Follow-Up Target Date (Optional)
                          </label>
                          <input
                            type="date"
                            value={targetDate}
                            onChange={(e) => setTargetDate(e.target.value)}
                            style={{
                              width: '100%',
                              height: 36,
                              padding: '0 10px',
                              borderRadius: 8,
                              border: '1px solid #d1d5db',
                              fontSize: '0.8125rem',
                            }}
                          />
                        </div>

                        <button
                          type="submit"
                          disabled={interventionMutation.isPending}
                          className={`${styles.actionBtn} ${styles.primaryBtn}`}
                          style={{ marginTop: 20 }}
                        >
                          <Send size={14} /> Log Action
                        </button>
                      </div>

                      {formSuccess && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#10b981', fontSize: '0.785rem', fontWeight: 600 }}>
                          <CheckCircle size={15} /> Intervention successfully recorded with initial baseline risk score.
                        </div>
                      )}
                    </form>
                  </div>

                  {/* Past interventions list */}
                  <div className={styles.card}>
                    <h4 style={{ margin: '0 0 12px', fontSize: '0.9rem', fontWeight: 700, color: '#111827' }}>
                      Intervention History & Efficacy
                    </h4>
                    {interventions.length === 0 ? (
                      <div style={{ color: '#9ca3af', fontSize: '0.8125rem' }}>
                        No prior interventions logged for this student.
                      </div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                        {interventions.map((item) => (
                          <div
                            key={item.id}
                            style={{
                              padding: '12px 14px',
                              border: '1px solid #ede9fe',
                              borderRadius: 10,
                              background: '#ffffff',
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 }}>
                              <span style={{ fontWeight: 700, fontSize: '0.825rem', color: '#7c3aed' }}>
                                {item.action_type.replace(/_/g, ' ').toUpperCase()}
                              </span>
                              <span style={{ fontSize: '0.72rem', color: '#9ca3af' }}>
                                {new Date(item.created_at).toLocaleDateString()}
                              </span>
                            </div>
                            {item.note && (
                              <p style={{ margin: '4px 0 8px', fontSize: '0.8rem', color: '#374151', lineHeight: 1.4 }}>
                                {item.note}
                              </p>
                            )}
                            <div style={{ display: 'flex', alignItems: 'center', gap: 12, fontSize: '0.725rem' }}>
                              <span style={{ color: '#6b7280' }}>
                                Outcome: <strong style={{ color: item.outcome === 'improved' ? '#10b981' : '#374151' }}>{item.outcome}</strong>
                              </span>
                              {item.risk_delta != null && (
                                <span style={{ color: item.risk_delta < 0 ? '#10b981' : '#ef4444', fontWeight: 700 }}>
                                  Δ Risk: {item.risk_delta > 0 ? `+${item.risk_delta}` : item.risk_delta} pts
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
