'use client';

import React, { useMemo } from 'react';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';
import { getAvatarInitials } from '@/lib/name-utils';
import { institutionService } from '@/services/institution.service';
import {
  TrendChart,
  MasteryRadar,
  RiskBreakdownBar,
  DataTable,
  LoadingSkeleton,
  ErrorState,
} from '@/components/analytics';
import {
  ArrowLeft,
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  ClipboardCheck,
  Code2,
  Download,
  Flame,
  GraduationCap,
  History,
  LayoutDashboard,
  Printer,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
  Trophy,
} from 'lucide-react';
import { scoreColor, riskBandLabel, fmt, exportCSV } from '@/lib/analytics-utils';
import s from './student360.module.css';

type TabKey = 'overview' | 'history' | 'subjects' | 'assessments' | 'practice' | 'attendance';

function getInitials(name: string): string {
  return getAvatarInitials(name, '?');
}

function humanizeLabel(raw?: string | null): string {
  if (!raw) return '—';
  return raw
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export default function Student360Page() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawTab = (searchParams.get('tab') || 'overview') as TabKey;
  const activeTab: TabKey = ['overview', 'history', 'subjects', 'assessments', 'practice', 'attendance'].includes(rawTab)
    ? rawTab
    : 'overview';

  const setTab = (tab: TabKey) => {
    const params = new URLSearchParams(searchParams.toString());
    if (tab === 'overview') params.delete('tab');
    else params.set('tab', tab);
    const qs = params.toString();
    router.replace(qs ? `/institution/students/${id}?${qs}` : `/institution/students/${id}`, { scroll: false });
  };

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['institution', 'analytics', 'student-360', id],
    queryFn: () => institutionService.getStudent360(id),
    staleTime: 60 * 1000,
  });

  const riskBreakdownItems = useMemo(() => {
    if (!data?.risk) return [];
    const { risk } = data;
    const totalRisk = Math.max(1, risk.risk_score ?? 1);
    return Object.entries(risk.risk_contributions ?? {})
      .filter(([k, v]) => v != null && !['attendance_sample', 'attendance_thin'].includes(k))
      .map(([k, penalty]) => ({
        name: humanizeLabel(k),
        weight: (risk.weights ?? {})[k] ?? 0,
        value: (risk.components ?? {})[k] ?? 0,
        penalty: Number(penalty),
        contribution_pct: Math.round((Number(penalty) / totalRisk) * 100),
      }));
  }, [data]);

  const subjectsPg = usePagination(data?.subjects ?? [], 10);
  const examsPg = usePagination(data?.exams ?? [], 10);
  const attendancePg = usePagination(data?.attendance?.records ?? [], 10);

  if (isLoading) {
    return (
      <InstitutionShell activePage="Analytics" title="Student 360" subtitle="Loading academic dossier..." activeSubPageLabel="Loading profile">
        <div style={{ padding: '20px 0' }}>
          <LoadingSkeleton cards={4} height={360} message="Loading student profile…" />
        </div>
      </InstitutionShell>
    );
  }

  if (isError || !data) {
    return (
      <InstitutionShell activePage="Analytics" title="Student 360" subtitle="Profile unavailable" activeSubPageLabel="Student 360">
        <div style={{ padding: '12px 0 20px' }}>
          <div style={{ marginBottom: 14 }}>
            <button
              type="button"
              onClick={() => router.push('/institution/users')}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', color: '#334155', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
            >
              ← Back to Users
            </button>
          </div>
          <ErrorState
            title="Could not load Student 360 dossier"
            message="The student record could not be retrieved from the analytics service."
            onRetry={() => refetch()}
          />
        </div>
      </InstitutionShell>
    );
  }

  const {
    student,
    kpis,
    risk,
    radar,
    grades,
    attendance,
    integrity,
    trends,
    exams = [],
    subjects = [],
    academic_history = [],
    practice,
  } = data;

  const hasRiskScore = risk.risk_score != null;
  const band = riskBandLabel(risk.risk_band);
  const headerAccent = !hasRiskScore ? '#7c3aed' : risk.risk_band === 'ok' ? '#059669' : band.color;

  const yearSemText = [
    student.year_of_study ? `Year ${student.year_of_study}` : null,
    student.semester ? `Semester ${student.semester}` : null,
  ]
    .filter(Boolean)
    .join(', ');

  const handleExportGrades = () => {
    if (!grades.length) return;
    exportCSV(
      grades.map((g) => ({
        Assessment: g.title,
        Subject: g.subject_name || '—',
        Type: humanizeLabel(g.type),
        'Final Grade (%)': g.final_grade != null ? fmt(g.final_grade) : '',
        'Auto Grade': g.auto_grade != null ? fmt(g.auto_grade) : '',
        'Viva Score': g.viva_score != null ? fmt(g.viva_score) : '',
        Status: g.is_passing ? 'Passed' : 'Needs Review',
        'Graded Date': formatDate(g.graded_at),
      })),
      `student-${student.roll_number || student.id}-dossier-grades`
    );
  };

  const tabs: Array<{ key: TabKey; label: string; icon: React.ReactNode; count?: number }> = [
    { key: 'overview', label: 'Overview', icon: <LayoutDashboard size={15} /> },
    { key: 'history', label: 'Academic History', icon: <History size={15} />, count: academic_history.length || undefined },
    { key: 'subjects', label: 'Subjects', icon: <BookOpen size={15} />, count: subjects.length || undefined },
    { key: 'assessments', label: 'Assessments', icon: <ClipboardCheck size={15} />, count: (grades.length + exams.length) || undefined },
    { key: 'practice', label: 'Practice', icon: <Code2 size={15} />, count: practice?.courses?.length || undefined },
    { key: 'attendance', label: 'Attendance & Integrity', icon: <Calendar size={15} />, count: attendance.total_count || undefined },
  ];

  const totalPracticeSolved = practice ? (practice.easy_solved + practice.medium_solved + practice.hard_solved) : 0;

  return (
    <InstitutionShell
      activePage="Analytics"
      activeSubPageLabel={student.full_name}
      title={student.full_name}
      subtitle={`Student 360 Dossier · ${student.department_name}`}
    >
      <div className={s.page}>
        {/* Top Utility Bar */}
        <div className={s.topBar}>
          <button type="button" onClick={() => router.back()} className={s.backBtn}>
            <ArrowLeft size={14} />
            <span>Back</span>
          </button>

          <div className={s.topActions}>
            {grades.length > 0 && (
              <button type="button" onClick={handleExportGrades} className={s.actionBtn}>
                <Download size={14} />
                <span>Export grades CSV</span>
              </button>
            )}
            <button type="button" onClick={() => window.print()} className={`${s.actionBtn} ${s.actionBtnPrimary}`}>
              <Printer size={14} />
              <span>Print dossier</span>
            </button>
          </div>
        </div>

        {/* Executive Dossier Header */}
        <section className={s.dossierHeader} style={{ ['--header-accent' as any]: headerAccent }}>
          <div className={s.headerMain}>
            <div className={s.identityLeft}>
              <div className={s.avatar}>
                {student.profile_pic_url ? (
                  <img src={student.profile_pic_url} alt={student.full_name} className={s.avatarImg} />
                ) : (
                  getInitials(student.full_name)
                )}
              </div>
              <div className={s.identityText}>
                <div className={s.nameRow}>
                  <h1 className={s.studentName}>{student.full_name}</h1>
                  <span className={`${s.statusPill} ${student.is_active ? s.statusActive : s.statusInactive}`}>
                    {student.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>
                <div className={s.emailLine}>{student.email}</div>
              </div>
            </div>

            <div className={s.standingBox}>
              <div className={s.standingMeta}>
                <div className={s.standingTitleRow}>
                  <span className={s.standingLabel}>Academic standing</span>
                  <span
                    className={s.statusPill}
                    style={{
                      background: hasRiskScore ? band.bg : '#f1f5f9',
                      color: hasRiskScore ? band.color : '#475569',
                    }}
                  >
                    {hasRiskScore ? band.label : 'Insufficient data'}
                  </span>
                </div>
                <div className={s.standingReason}>
                  {hasRiskScore ? (risk.risk_band === 'ok' && risk.primary_reason?.toLowerCase() === 'on track' ? 'All tracked signals healthy' : risk.primary_reason) : 'Awaiting graded labs or sessions'}
                </div>
                <div className={s.standingSub}>
                  {risk.coverage != null && <span>{Math.round(risk.coverage * 100)}% signals tracked</span>}
                  {risk.risk_delta != null && risk.risk_delta !== 0 && (
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3, color: risk.risk_delta > 0 ? '#dc2626' : '#059669', fontWeight: 600 }}>
                      {risk.risk_delta > 0 ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
                      {risk.risk_delta > 0 ? `+${fmt(risk.risk_delta)}` : fmt(risk.risk_delta)} pts
                    </span>
                  )}
                </div>
              </div>

              <div
                className={s.riskDial}
                style={{
                  borderColor: hasRiskScore ? band.color : '#cbd5e1',
                  background: hasRiskScore ? band.bg : '#ffffff',
                }}
              >
                <span className={s.riskNumber} style={{ color: hasRiskScore ? band.color : '#64748b' }}>
                  {hasRiskScore ? Math.round(risk.risk_score as number) : '—'}
                </span>
                <span className={s.riskCaption}>Risk</span>
              </div>
            </div>
          </div>

          <div className={s.metaStrip}>
            <div className={s.metaCell}>
              <span className={s.metaKey}>Roll number</span>
              <span className={s.metaVal}>{student.roll_number || '—'}</span>
            </div>
            <div className={s.metaCell}>
              <span className={s.metaKey}>Department</span>
              <span className={s.metaVal}>{student.department_name || '—'}</span>
            </div>
            <div className={s.metaCell}>
              <span className={s.metaKey}>Current section &amp; batch</span>
              <span className={s.metaVal}>
                {student.section_name && student.section_name !== '—'
                  ? `${student.section_name}${student.batch_name ? ` (${student.batch_name})` : ''}`
                  : 'Unassigned'}
              </span>
            </div>
            <div className={s.metaCell}>
              <span className={s.metaKey}>Academic year &amp; term</span>
              <span className={s.metaVal}>
                {student.academic_year || '—'}{yearSemText ? ` · ${yearSemText}` : ''}
              </span>
            </div>
          </div>
        </section>

        {/* Underline Tab Bar */}
        <nav className={s.tabBarWrap} aria-label="Student 360 sections">
          <div className={s.tabBar}>
            {tabs.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => setTab(t.key)}
                className={`${s.tabBtn} ${activeTab === t.key ? s.tabBtnActive : ''}`}
              >
                {t.icon}
                <span>{t.label}</span>
                {t.count != null && <span className={s.tabCount}>{t.count}</span>}
              </button>
            ))}
          </div>
        </nav>

        {/* ── TAB 1: OVERVIEW ── */}
        {activeTab === 'overview' && (
          <>
            <div className={s.kpiGrid}>
              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Weighted grade avg</span>
                  <span className={s.kpiIcon} style={{ background: '#f5f3ff', color: '#7c3aed' }}>
                    <GraduationCap size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>
                  {kpis.grade_avg != null ? `${fmt(kpis.grade_avg)}%` : '—'}
                </div>
                <div className={s.kpiFoot}>
                  {(() => {
                    const gradedCount = grades.filter((g) => g.final_grade != null && kpis.grade_avg != null).length;
                    return gradedCount > 0
                      ? `Across ${gradedCount} graded item${gradedCount === 1 ? '' : 's'}`
                      : 'No finalized grades yet';
                  })()}
                </div>
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Campus standing</span>
                  <span className={s.kpiIcon} style={{ background: '#ecfeff', color: '#0891b2' }}>
                    <Award size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>
                  {kpis.institution_rank != null ? `#${kpis.institution_rank}` : 'Unranked'}
                </div>
                <div className={s.kpiFoot}>
                  {kpis.institution_rank != null
                    ? `Of ${kpis.total_institution_students} active · Global #${kpis.platform_rank ?? '—'}`
                    : 'Needs graded activity to rank'}
                </div>
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Lab completion</span>
                  <span className={s.kpiIcon} style={{ background: '#ecfdf5', color: '#059669' }}>
                    <CheckCircle2 size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>{fmt(kpis.completion_pct)}%</div>
                <div className={s.kpiFoot}>
                  {kpis.completed_count} of {kpis.total_assigned} enrolled labs graded
                </div>
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Attendance rate</span>
                  <span className={s.kpiIcon} style={{ background: '#eff6ff', color: '#2563eb' }}>
                    <Calendar size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>
                  {kpis.attendance_rate != null ? `${fmt(kpis.attendance_rate)}%` : '—'}
                </div>
                <div className={s.kpiFoot}>
                  {attendance.total_count > 0
                    ? (() => {
                        const parts = [`${attendance.present_count} present`];
                        if ((attendance.late_count ?? 0) > 0) parts.push(`${attendance.late_count} late`);
                        if ((attendance.partial_count ?? 0) > 0) parts.push(`${attendance.partial_count} partial`);
                        return `${parts.join(' · ')} of ${attendance.total_count} sessions${kpis.focus_avg != null ? ` · Focus ${fmt(kpis.focus_avg)}%` : ''}`;
                      })()
                    : 'No sessions recorded yet'}
                </div>
              </div>
            </div>

            <div className={s.twoCol}>
              {!radar || radar.length === 0 ? (
                <div className={s.panel}>
                  <div className={s.panelHeader}>
                    <div>
                      <h2 className={s.panelTitle}>
                        <Target size={16} style={{ color: '#7c3aed' }} />
                        <span>Concept mastery map</span>
                      </h2>
                      <p className={s.panelSubtitle}>Proficiency across evaluated curriculum concepts</p>
                    </div>
                  </div>
                  <div
                    className={s.emptyState}
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 8,
                      minHeight: 220,
                      textAlign: 'center',
                    }}
                  >
                    <div
                      style={{
                        width: 44,
                        height: 44,
                        borderRadius: 12,
                        background: '#f1f5f9',
                        color: '#64748b',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Target size={20} />
                    </div>
                    <div className={s.emptyTitle}>No concept mastery data recorded yet</div>
                    <span style={{ maxWidth: 320, fontSize: '0.82rem', color: '#64748b', lineHeight: 1.5 }}>
                      Mastery scores appear here once the student completes concept-tagged labs or assessments.
                    </span>
                  </div>
                </div>
              ) : (
                <MasteryRadar
                  title="Concept mastery map"
                  subtitle="Proficiency across evaluated curriculum concepts"
                  data={radar}
                />
              )}
              <RiskBreakdownBar
                title="Risk factor breakdown"
                subtitle="Weighted component penalties driving academic standing"
                components={riskBreakdownItems}
              />
            </div>

            {trends && trends.length > 0 && (
              <TrendChart
                title="Performance trajectory"
                subtitle="Latest 30 recorded snapshots of grade average, mastery, attendance, and risk"
                data={trends}
                xKey="date"
                yDomain={[0, 100]}
                series={[
                  { key: 'grade_avg', name: 'Grade avg', color: '#7c3aed' },
                  { key: 'mastery_avg', name: 'Mastery', color: '#10b981' },
                  { key: 'attendance_rate', name: 'Attendance', color: '#3b82f6' },
                  { key: 'risk_score', name: 'Risk score', color: '#ef4444' },
                ]}
              />
            )}

            {/* Compact Holistic Snapshot: Enrolled Subjects + Self-Paced Practice */}
            <div className={s.twoCol}>
              <div className={s.panel}>
                <div className={s.panelHeader}>
                  <div>
                    <h2 className={s.panelTitle}>
                      <BookOpen size={16} style={{ color: '#7c3aed' }} />
                      <span>Active &amp; past subjects</span>
                    </h2>
                    <p className={s.panelSubtitle}>Subject-level lab completion and average scores</p>
                  </div>
                  {subjects.length > 0 && (
                    <button type="button" className={s.linkBtn} onClick={() => setTab('subjects')}>
                      View all ({subjects.length})
                    </button>
                  )}
                </div>
                {subjects.length === 0 ? (
                  <div className={s.emptyState}>No enrolled subjects found for this student.</div>
                ) : (
                  <div className={s.snapshotList}>
                    {subjects.slice(0, 4).map((subj) => (
                      <div key={`${subj.subject_id}-${subj.section_id}`} className={s.snapshotRow}>
                        <div style={{ minWidth: 0 }}>
                          <div className={s.snapshotName}>
                            {subj.subject_code} · {subj.subject_name}
                          </div>
                          <div className={s.snapshotSub}>
                            {subj.section_name}{subj.academic_year ? ` (${subj.academic_year})` : ''} · {subj.completed_count}/{subj.total_assigned} labs
                          </div>
                        </div>
                        <div style={{ textAlign: 'right', flexShrink: 0 }}>
                          <div style={{ fontWeight: 700, color: subj.avg_grade != null ? scoreColor(subj.avg_grade) : '#64748b' }}>
                            {subj.avg_grade != null ? `${fmt(subj.avg_grade)}%` : '—'}
                          </div>
                          <div className={s.snapshotSub}>Lab avg</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className={s.panel}>
                <div className={s.panelHeader}>
                  <div>
                    <h2 className={s.panelTitle}>
                      <Code2 size={16} style={{ color: '#7c3aed' }} />
                      <span>Individual practice &amp; courses</span>
                    </h2>
                    <p className={s.panelSubtitle}>Self-paced platform learning outside institutional labs</p>
                  </div>
                  <button type="button" className={s.linkBtn} onClick={() => setTab('practice')}>
                    Full profile
                  </button>
                </div>
                {!practice || (practice.total_xp === 0 && practice.courses.length === 0 && practice.problems_solved === 0) ? (
                  <div className={s.emptyState}>No self-paced practice activity recorded yet.</div>
                ) : (
                  <div className={s.snapshotList}>
                    <div className={s.snapshotRow}>
                      <div>
                        <div className={s.snapshotName}>
                          Level {practice.level} · {practice.level_name}
                        </div>
                        <div className={s.snapshotSub}>
                          {practice.total_xp.toLocaleString()} XP · {practice.streak_days}-day streak
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontWeight: 700, color: '#6d28d9' }}>{practice.problems_solved} solved</div>
                        <div className={s.snapshotSub}>
                          {practice.rating ? `Rating ${Math.round(practice.rating.rating)}` : 'Practice arena'}
                        </div>
                      </div>
                    </div>
                    {practice.courses.slice(0, 3).map((c) => (
                      <div key={c.course_id} className={s.snapshotRow}>
                        <div style={{ minWidth: 0 }}>
                          <div className={s.snapshotName}>{c.title}</div>
                          <div className={s.snapshotSub}>
                            {c.solved_count}/{c.total_exercises} exercises · {humanizeLabel(c.language)}
                          </div>
                        </div>
                        <div style={{ fontWeight: 700, color: '#059669', flexShrink: 0 }}>
                          {fmt(c.completion_pct)}%
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}

        {/* ── TAB 2: ACADEMIC HISTORY ── */}
        {activeTab === 'history' && (
          <div className={s.panel}>
            <div className={s.panelHeader}>
              <div>
                <h2 className={s.panelTitle}>
                  <History size={16} style={{ color: '#7c3aed' }} />
                  <span>Enrollment &amp; academic year timeline</span>
                </h2>
                <p className={s.panelSubtitle}>
                  Complete chronological record of sections, batches, academic years, and assigned subjects
                </p>
              </div>
            </div>

            {academic_history.length === 0 ? (
              <div className={s.emptyState}>
                <div className={s.emptyTitle}>No section enrollments recorded</div>
                <span>Assign this student to an academic section to track multi-year history.</span>
              </div>
            ) : (
              <div className={s.timeline}>
                {academic_history.map((item) => (
                  <div
                    key={item.section_id}
                    className={`${s.timelineItem} ${item.is_current ? s.timelineItemCurrent : ''}`}
                  >
                    <div className={s.timelineDotCol}>
                      <span className={`${s.timelineDot} ${item.is_current ? s.timelineDotCurrent : ''}`} />
                    </div>
                    <div className={s.timelineBody}>
                      <div className={s.timelineHead}>
                        <span className={s.timelineTitle}>
                          {item.academic_year || 'Academic Term'} · Section {item.section_name}
                        </span>
                        <span className={`${s.termPill} ${item.is_current ? s.termCurrent : s.termPast}`}>
                          {item.is_current ? 'Current enrollment' : 'Previous term'}
                        </span>
                      </div>
                      <div className={s.timelineMeta}>
                        {[
                          item.batch_name ? `Batch: ${item.batch_name}` : null,
                          item.program ? `Program: ${item.program}` : null,
                          item.enrolled_at ? `Enrolled ${formatDate(item.enrolled_at)}` : null,
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </div>
                      {item.subjects.length > 0 && (
                        <div className={s.subjectChips}>
                          {item.subjects.map((sub) => (
                            <span key={sub.subject_id} className={s.subjectChip}>
                              <span className={s.subjectCode}>{sub.subject_code}</span>
                              <span>{sub.subject_name}</span>
                              {sub.instructor_name && (
                                <span style={{ color: '#64748b' }}>({sub.instructor_name})</span>
                              )}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ── TAB 3: SUBJECTS ── */}
        {activeTab === 'subjects' && (
          <div className={s.panel}>
            <div className={s.panelHeader}>
              <div>
                <h2 className={s.panelTitle}>
                  <BookOpen size={16} style={{ color: '#7c3aed' }} />
                  <span>Per-subject performance matrix</span>
                </h2>
                <p className={s.panelSubtitle}>
                  Scoped lab completion, weighted lab averages, exam scores, and attendance per enrolled subject
                </p>
              </div>
            </div>

            {subjects.length === 0 ? (
              <div className={s.emptyState}>
                <div className={s.emptyTitle}>No enrolled subjects</div>
                <span>Subjects appear here once the student is enrolled in a section with assigned subjects.</span>
              </div>
            ) : (
                <>
                  <div className={s.tableScroll}>
                    <table className={s.cleanTable}>
                      <thead>
                        <tr>
                          <th>Subject</th>
                          <th>Term &amp; section</th>
                          <th>Instructor</th>
                          <th>Lab progress</th>
                          <th style={{ textAlign: 'right' }}>Lab avg</th>
                          <th style={{ textAlign: 'right' }}>Exam avg</th>
                          <th style={{ textAlign: 'right' }}>Attendance</th>
                        </tr>
                      </thead>
                      <tbody>
                        {subjectsPg.pageItems.map((subj) => (
                          <tr key={`${subj.subject_id}-${subj.section_id}`}>
                            <td>
                              <div style={{ fontWeight: 700, color: '#0f172a' }}>{subj.subject_name}</div>
                              <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{subj.subject_code}</div>
                            </td>
                            <td>
                              <div style={{ fontWeight: 600 }}>{subj.section_name}</div>
                              <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                                {subj.academic_year || '—'} · {subj.is_current ? 'Current' : 'Past'}
                              </div>
                            </td>
                            <td>{subj.instructor_name || '—'}</td>
                            <td style={{ minWidth: 140 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', marginBottom: 4 }}>
                                <span style={{ fontWeight: 600 }}>{subj.completed_count}/{subj.total_assigned}</span>
                                <span style={{ color: '#64748b' }}>{subj.completion_pct != null ? `${fmt(subj.completion_pct)}%` : '—'}</span>
                              </div>
                              <div className={s.progressTrack}>
                                <div
                                  className={s.progressFill}
                                  style={{ width: `${Math.min(100, subj.completion_pct ?? 0)}%` }}
                                />
                              </div>
                            </td>
                            <td style={{ textAlign: 'right', fontWeight: 700, color: subj.avg_grade != null ? scoreColor(subj.avg_grade) : '#94a3b8' }}>
                              {subj.avg_grade != null ? `${fmt(subj.avg_grade)}%` : '—'}
                            </td>
                            <td style={{ textAlign: 'right', fontWeight: 700, color: subj.exam_avg != null ? scoreColor(subj.exam_avg) : '#94a3b8' }}>
                              {subj.exam_avg != null ? `${fmt(subj.exam_avg)}%` : '—'}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {subj.attendance_rate != null ? (
                                <div>
                                  <div style={{ fontWeight: 700, color: scoreColor(subj.attendance_rate) }}>
                                    {fmt(subj.attendance_rate)}%
                                  </div>
                                  <div style={{ fontSize: '0.72rem', color: '#64748b' }}>
                                    {subj.sessions_attended}/{subj.sessions_total}
                                  </div>
                                </div>
                              ) : (
                                <span style={{ color: '#94a3b8' }}>—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <TablePagination
                    page={subjectsPg.page}
                    totalItems={subjectsPg.totalItems}
                    pageSize={subjectsPg.pageSize}
                    onPageChange={subjectsPg.setPage}
                    onPageSizeChange={subjectsPg.setPageSize}
                    itemLabel="subjects"
                  />
                </>
            )}
          </div>
        )}

        {/* ── TAB 4: ASSESSMENTS & EXAMS ── */}
        {activeTab === 'assessments' && (
          <>
            <DataTable
              title="Curriculum lab & assessment grades"
              subtitle="All graded institutional experiments and assessments on a normalized 0–100% scale"
              data={grades}
              exportFilename={`student-${student.roll_number || student.id}-grades`}
              searchPlaceholder="Filter by title or subject..."
              columns={[
                {
                  key: 'title',
                  header: 'Assessment',
                  render: (row) => (
                    <div>
                      <div style={{ fontWeight: 600, color: '#0f172a' }}>{row.title}</div>
                      {row.subject_name && (
                        <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{row.subject_name}</div>
                      )}
                    </div>
                  ),
                },
                {
                  key: 'type',
                  header: 'Type',
                  render: (row) => (
                    <span className={s.diffPill}>{humanizeLabel(row.type)}</span>
                  ),
                },
                {
                  key: 'final_grade',
                  header: 'Final score',
                  align: 'right',
                  render: (row) => (
                    <span style={{ fontWeight: 700, color: scoreColor(row.final_grade) }}>
                      {fmt(row.final_grade)}%
                    </span>
                  ),
                },
                {
                  key: 'auto_grade',
                  header: 'Auto',
                  align: 'right',
                  render: (row) => (row.auto_grade != null ? `${fmt(row.auto_grade)}%` : '—'),
                },
                {
                  key: 'viva_score',
                  header: 'Viva',
                  align: 'right',
                  render: (row) => (row.viva_score != null ? `${fmt(row.viva_score)}%` : '—'),
                },
                {
                  key: 'is_passing',
                  header: 'Result',
                  align: 'center',
                  render: (row) => (
                    <span
                      className={s.statusPill}
                      style={{
                        background: row.is_passing ? '#ecfdf5' : '#fef2f2',
                        color: row.is_passing ? '#047857' : '#b91c1c',
                      }}
                    >
                      {row.is_passing ? 'Passed' : 'Needs review'}
                    </span>
                  ),
                },
                {
                  key: 'graded_at',
                  header: 'Graded',
                  align: 'right',
                  render: (row) => formatDate(row.graded_at),
                },
              ]}
            />

            <div className={s.panel}>
              <div className={s.panelHeader}>
                <div>
                  <h2 className={s.panelTitle}>
                    <ClipboardCheck size={16} style={{ color: '#7c3aed' }} />
                    <span>Standalone timed exams</span>
                  </h2>
                  <p className={s.panelSubtitle}>Submitted exam attempts with pass thresholds and point totals</p>
                </div>
              </div>

              {exams.length === 0 ? (
                <div className={s.emptyState}>No standalone exam attempts recorded yet.</div>
              ) : (
                <>
                  <div className={s.tableScroll}>
                    <table className={s.cleanTable}>
                      <thead>
                        <tr>
                          <th>Exam</th>
                          <th>Type</th>
                          <th style={{ textAlign: 'right' }}>Score</th>
                          <th style={{ textAlign: 'right' }}>Points</th>
                          <th style={{ textAlign: 'center' }}>Outcome</th>
                          <th style={{ textAlign: 'right' }}>Submitted</th>
                        </tr>
                      </thead>
                      <tbody>
                        {examsPg.pageItems.map((ex) => (
                          <tr key={ex.id}>
                            <td>
                              <div style={{ fontWeight: 600, color: '#0f172a' }}>{ex.title}</div>
                              {ex.subject_name && (
                                <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{ex.subject_name}</div>
                              )}
                            </td>
                            <td>
                              <span className={s.diffPill}>{humanizeLabel(ex.exam_type)}</span>
                            </td>
                            <td style={{ textAlign: 'right', fontWeight: 700, color: ex.score != null ? scoreColor(ex.score) : '#64748b' }}>
                              {ex.score != null ? `${fmt(ex.score)}%` : '—'}
                            </td>
                            <td style={{ textAlign: 'right', color: '#475569' }}>
                              {ex.total_points != null && ex.max_points != null
                                ? `${fmt(ex.total_points)} / ${fmt(ex.max_points)}`
                                : '—'}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <span
                                className={s.statusPill}
                                style={{
                                  background: ex.passed ? '#ecfdf5' : '#fef2f2',
                                  color: ex.passed ? '#047857' : '#b91c1c',
                                }}
                              >
                                {ex.passed ? 'Passed' : `Below ${ex.pass_threshold}%`}
                              </span>
                            </td>
                            <td style={{ textAlign: 'right', color: '#64748b' }}>{formatDate(ex.submitted_at)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <TablePagination
                    page={examsPg.page}
                    totalItems={examsPg.totalItems}
                    pageSize={examsPg.pageSize}
                    onPageChange={examsPg.setPage}
                    onPageSizeChange={examsPg.setPageSize}
                    itemLabel="exams"
                  />
                </>
              )}
            </div>
          </>
        )}

        {/* ── TAB 5: PRACTICE & SELF-LEARNING ── */}
        {activeTab === 'practice' && (
          <>
            <div className={s.kpiGrid}>
              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Practice level &amp; XP</span>
                  <span className={s.kpiIcon} style={{ background: '#f5f3ff', color: '#7c3aed' }}>
                    <Sparkles size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>{(practice?.total_xp ?? 0).toLocaleString()} XP</div>
                <div className={s.kpiFoot}>
                  Level {practice?.level ?? 1} · {practice?.level_name || 'Newcomer'}
                </div>
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Coding streak</span>
                  <span className={s.kpiIcon} style={{ background: '#fff7ed', color: '#ea580c' }}>
                    <Flame size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>{practice?.streak_days ?? 0} days</div>
                <div className={s.kpiFoot}>
                  {practice?.acceptance_rate != null
                    ? `${fmt(practice.acceptance_rate)}% submission acceptance`
                    : 'No arena submissions yet'}
                </div>
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Problems solved</span>
                  <span className={s.kpiIcon} style={{ background: '#ecfdf5', color: '#059669' }}>
                    <Code2 size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>{practice?.problems_solved ?? 0}</div>
                <div className={s.kpiFoot}>
                  Easy {practice?.easy_solved ?? 0} · Med {practice?.medium_solved ?? 0} · Hard {practice?.hard_solved ?? 0}
                </div>
                {totalPracticeSolved > 0 && practice && (
                  <div className={s.splitBar} aria-label="Difficulty distribution">
                    <div style={{ width: `${(practice.easy_solved / totalPracticeSolved) * 100}%`, background: '#10b981' }} />
                    <div style={{ width: `${(practice.medium_solved / totalPracticeSolved) * 100}%`, background: '#f59e0b' }} />
                    <div style={{ width: `${(practice.hard_solved / totalPracticeSolved) * 100}%`, background: '#ef4444' }} />
                  </div>
                )}
              </div>

              <div className={s.kpiTile}>
                <div className={s.kpiHead}>
                  <span className={s.kpiLabel}>Competitive rating</span>
                  <span className={s.kpiIcon} style={{ background: '#fefce8', color: '#ca8a04' }}>
                    <Trophy size={16} />
                  </span>
                </div>
                <div className={s.kpiPrimary}>
                  {practice?.rating ? Math.round(practice.rating.rating) : 'Unrated'}
                </div>
                <div className={s.kpiFoot}>
                  {practice?.rating?.global_percentile != null
                    ? `Top ${fmt(100 - practice.rating.global_percentile)}% · Rank #${practice.rating.global_rank ?? '—'}`
                    : 'Complete rated problems to qualify'}
                </div>
              </div>
            </div>

            <div className={s.panel}>
              <div className={s.panelHeader}>
                <div>
                  <h2 className={s.panelTitle}>
                    <BookOpen size={16} style={{ color: '#7c3aed' }} />
                    <span>Self-paced platform courses</span>
                  </h2>
                  <p className={s.panelSubtitle}>Individual courses taken independently in the NexLab learning hub</p>
                </div>
              </div>
              {!practice?.courses?.length ? (
                <div className={s.emptyState}>This student has not started any self-paced platform courses yet.</div>
              ) : (
                <div className={s.courseGrid}>
                  {practice.courses.map((c) => (
                    <div key={c.course_id} className={s.courseCard}>
                      <div className={s.courseMetaRow}>
                        <span className={s.diffPill}>{humanizeLabel(c.difficulty)}</span>
                        <span>{humanizeLabel(c.language)}</span>
                      </div>
                      <div style={{ fontWeight: 700, fontSize: '0.94rem', color: '#0f172a' }}>{c.title}</div>
                      <div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', marginBottom: 5 }}>
                          <span style={{ color: '#475569' }}>
                            {c.solved_count} of {c.total_exercises} exercises
                          </span>
                          <span style={{ fontWeight: 700, color: '#6d28d9' }}>{fmt(c.completion_pct)}%</span>
                        </div>
                        <div className={s.progressTrack}>
                          <div className={s.progressFill} style={{ width: `${Math.min(100, c.completion_pct)}%` }} />
                        </div>
                      </div>
                      <div className={s.courseMetaRow}>
                        <span>+{c.xp_earned} XP earned</span>
                        <span>{c.last_activity_at ? `Updated ${formatDate(c.last_activity_at)}` : ''}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className={s.twoCol}>
              <div className={s.panel}>
                <div className={s.panelHeader}>
                  <div>
                    <h2 className={s.panelTitle}>Study plans</h2>
                    <p className={s.panelSubtitle}>Structured problem tracks in progress</p>
                  </div>
                </div>
                {!practice?.study_plans?.length ? (
                  <div className={s.emptyState}>No active study plans yet.</div>
                ) : (
                  <div className={s.snapshotList}>
                    {practice.study_plans.map((sp) => (
                      <div key={sp.plan_id} className={s.snapshotRow} style={{ flexDirection: 'column', alignItems: 'stretch', gap: 8 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                          <div>
                            <div className={s.snapshotName}>{sp.title}</div>
                            <div className={s.snapshotSub}>{sp.difficulty_mix}</div>
                          </div>
                          <div style={{ fontWeight: 700, color: '#6d28d9' }}>
                            {sp.solved_count}/{sp.total_problems} ({fmt(sp.completion_pct)}%)
                          </div>
                        </div>
                        <div className={s.progressTrack}>
                          <div className={s.progressFill} style={{ width: `${Math.min(100, sp.completion_pct)}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className={s.panel}>
                <div className={s.panelHeader}>
                  <div>
                    <h2 className={s.panelTitle}>Earned badges</h2>
                    <p className={s.panelSubtitle}>Milestones unlocked through consistent practice</p>
                  </div>
                </div>
                {!practice?.badges?.length ? (
                  <div className={s.emptyState}>No badges earned yet.</div>
                ) : (
                  <div className={s.badgeGrid}>
                    {practice.badges.map((b, idx) => (
                      <div key={b.id || `${b.badge_id}-${idx}`} className={s.badgeCard}>
                        <Award size={15} />
                        <span>{b.name || humanizeLabel(b.badge_id)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}

        {/* ── TAB 6: ATTENDANCE & INTEGRITY ── */}
        {activeTab === 'attendance' && (
          <div className={s.twoCol}>
            <div className={s.panel}>
              <div className={s.panelHeader}>
                <div>
                  <h2 className={s.panelTitle}>
                    <Calendar size={16} style={{ color: '#7c3aed' }} />
                    <span>Lab session attendance</span>
                  </h2>
                  <p className={s.panelSubtitle}>
                    {attendance.rate != null
                      ? `Weighted rate: ${fmt(attendance.rate)}% across ${attendance.total_count} non-cancelled sessions`
                      : 'No lab sessions recorded yet'}
                  </p>
                </div>
              </div>

              {attendance.total_count > 0 && (
                <div className={s.attSummaryRow}>
                  <span className={s.attChip} style={{ background: '#ecfdf5', color: '#047857', borderColor: '#a7f3d0' }}>
                    Present: {attendance.present_count}
                  </span>
                  <span className={s.attChip} style={{ background: '#fffbeb', color: '#b45309', borderColor: '#fde68a' }}>
                    Late: {attendance.late_count ?? 0}
                  </span>
                  <span className={s.attChip} style={{ background: '#eff6ff', color: '#1d4ed8', borderColor: '#bfdbfe' }}>
                    Partial: {attendance.partial_count ?? 0}
                  </span>
                  <span className={s.attChip} style={{ background: '#fef2f2', color: '#b91c1c', borderColor: '#fecaca' }}>
                    Absent: {attendance.absent_count ?? 0}
                  </span>
                </div>
              )}

              {attendance.records.length === 0 ? (
                <div className={s.emptyState}>No session attendance logs recorded yet.</div>
              ) : (
                <>
                  <div className={s.tableScroll}>
                    <table className={s.cleanTable}>
                      <thead>
                        <tr>
                          <th>Session</th>
                          <th>Date</th>
                          <th style={{ textAlign: 'right' }}>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {attendancePg.pageItems.map((rec) => {
                          const isPresent = rec.status === 'present';
                          const isLateOrPartial = rec.status === 'late' || rec.status === 'partial';
                          return (
                            <tr key={rec.session_id}>
                              <td>
                                <div style={{ fontWeight: 600 }}>{rec.session_title}</div>
                                {rec.subject_name && (
                                  <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{rec.subject_name}</div>
                                )}
                              </td>
                              <td style={{ color: '#64748b' }}>{formatDate(rec.scheduled_at)}</td>
                              <td style={{ textAlign: 'right' }}>
                                <span
                                  className={s.statusPill}
                                  style={{
                                    background: isPresent ? '#ecfdf5' : isLateOrPartial ? '#fffbeb' : '#fef2f2',
                                    color: isPresent ? '#047857' : isLateOrPartial ? '#b45309' : '#b91c1c',
                                  }}
                                >
                                  {humanizeLabel(rec.status)}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <TablePagination
                    page={attendancePg.page}
                    totalItems={attendancePg.totalItems}
                    pageSize={attendancePg.pageSize}
                    onPageChange={attendancePg.setPage}
                    onPageSizeChange={attendancePg.setPageSize}
                    itemLabel="records"
                  />
                </>
              )}
            </div>

            <div className={s.panel}>
              <div className={s.panelHeader}>
                <div>
                  <h2 className={s.panelTitle}>
                    {(integrity.total_violations ?? 0) > 0 ? (
                      <ShieldAlert size={16} style={{ color: '#dc2626' }} />
                    ) : (
                      <ShieldCheck size={16} style={{ color: '#059669' }} />
                    )}
                    <span>Proctoring &amp; integrity log</span>
                  </h2>
                  <p className={s.panelSubtitle}>
                    {(integrity.sessions_monitored ?? 0) === 0
                      ? 'No monitored sessions or exams yet'
                      : `${integrity.sessions_monitored} monitored sessions · ${integrity.total_violations} flagged events${integrity.integrity_score != null ? ` · Integrity ${fmt(integrity.integrity_score)}%` : ''}`}
                  </p>
                </div>
              </div>

              {(integrity.sessions_monitored ?? 0) === 0 ? (
                <div className={s.emptyState}>
                  <div className={s.emptyTitle}>No monitored sessions yet</div>
                  <span>Integrity telemetry will appear here once the student completes a monitored lab or exam.</span>
                </div>
              ) : integrity.events.length === 0 ? (
                <div className={s.emptyState}>
                  <ShieldCheck size={28} style={{ color: '#059669' }} />
                  <div className={s.emptyTitle}>No violations recorded</div>
                  <span>Zero proctoring flags across {integrity.sessions_monitored} monitored sessions.</span>
                </div>
              ) : (
                <div className={s.integrityList}>
                  {integrity.events.map((ev) => {
                    const isHigh = ev.severity === 'high' || ev.severity === 'critical';
                    return (
                      <div key={ev.id} className={s.integrityRow}>
                        <div>
                          <div style={{ fontWeight: 600, color: '#0f172a', fontSize: '0.86rem' }}>
                            {humanizeLabel(ev.event_type)}
                          </div>
                          <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: 2 }}>
                            {formatDateTime(ev.recorded_at)}
                          </div>
                        </div>
                        <span
                          className={s.statusPill}
                          style={{
                            background: isHigh ? '#fef2f2' : '#fffbeb',
                            color: isHigh ? '#b91c1c' : '#b45309',
                          }}
                        >
                          {humanizeLabel(ev.severity)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </InstitutionShell>
  );
}
