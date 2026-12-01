'use client';

import { useEffect, useState, useMemo, useCallback } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import StudentShell from '@/components/layout/StudentShell';
import { studentService, type StudentSubjectGradeSummary } from '@/services/student.service';
import type { SectionSubject, Experiment } from '@/types';
import {
  LayoutGrid, List, ChevronDown, ChevronUp, CheckCircle2,
  Clock, Circle, ArrowRight,
  BookOpen, FlaskConical, Loader2, PlayCircle, Layers,
  Award, FileCheck, X
} from 'lucide-react';
import styles from './page.module.css';

import { getSubjectIconDef } from '@/lib/subject-icons';

function getSubjectIcon(sub?: Partial<SectionSubject>, index = 0): { src?: string; gradient: string; isCustom?: boolean } {
  const def = getSubjectIconDef(sub?.icon || sub?.subject_icon, sub?.subject_code, sub?.subject_name, index);
  return {
    src: def.src,
    gradient: def.gradient,
    isCustom: def.isCustom,
  };
}

export default function StudentSubjectsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialSubjectParam = searchParams.get('subject');

  const [subjects, setSubjects] = useState<SectionSubject[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [experimentsMap, setExperimentsMap] = useState<Record<string, Experiment[]>>({});
  const [loadingExps, setLoadingExps] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Grade Breakdown Modal State
  const [gradeModalSubjectId, setGradeModalSubjectId] = useState<string | null>(null);
  const [gradeSummary, setGradeSummary] = useState<StudentSubjectGradeSummary | null>(null);
  const [loadingGradeSummary, setLoadingGradeSummary] = useState(false);

  const openGradeModal = async (subjectId: string) => {
    setGradeModalSubjectId(subjectId);
    setLoadingGradeSummary(true);
    try {
      const summary = await studentService.getSubjectGradeSummary(subjectId);
      setGradeSummary(summary);
    } catch {
      setGradeSummary(null);
    } finally {
      setLoadingGradeSummary(false);
    }
  };

  // Filtering & View Modes
  const [filter, setFilter] = useState<'all' | 'in_progress' | 'completed' | 'not_started'>('all');
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid');
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'progress'>('recent');
  const [sortMenuOpen, setSortMenuOpen] = useState(false);

  // Load enrolled subjects
  useEffect(() => {
    let cancelled = false;
    studentService.getSubjects()
      .then(list => {
        if (cancelled) return;
        setSubjects(list);
        const paramMatch = initialSubjectParam
          ? list.find(s => s.subject_id === initialSubjectParam || s.section_subject_id === initialSubjectParam || s.subject_code === initialSubjectParam)
          : undefined;
        if (paramMatch) {
          setExpandedId(paramMatch.section_subject_id);
        }
      })
      .catch(err => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load subjects');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => { cancelled = true; };
  }, [initialSubjectParam]);

  // Fetch experiments when a subject is expanded
  const fetchExperimentsForSubject = useCallback(async (sectionSub: SectionSubject) => {
    const key = sectionSub.section_subject_id;
    if (experimentsMap[key] || loadingExps[key]) return;

    setLoadingExps(prev => ({ ...prev, [key]: true }));
    try {
      const exps = await studentService.getExperiments(sectionSub.subject_id);
      setExperimentsMap(prev => ({ ...prev, [key]: exps }));
    } catch {
      // Do not permanently cache [] on transient error so retry on re-expand works
    } finally {
      setLoadingExps(prev => ({ ...prev, [key]: false }));
    }
  }, [experimentsMap, loadingExps]);

  // Trigger loading experiments for expanded card
  useEffect(() => {
    if (!expandedId) return;
    const sub = subjects.find(s => s.section_subject_id === expandedId);
    if (sub) {
      fetchExperimentsForSubject(sub);
    }
  }, [expandedId, subjects, fetchExperimentsForSubject]);

  // Status counts
  const counts = useMemo(() => {
    let inProgress = 0;
    let completed = 0;
    let notStarted = 0;
    subjects.forEach(s => {
      if (s.status === 'completed') completed++;
      else if (s.status === 'in_progress') inProgress++;
      else notStarted++;
    });
    return {
      all: subjects.length,
      in_progress: inProgress,
      completed,
      not_started: notStarted,
    };
  }, [subjects]);

  // Filtered & Sorted list
  const filteredSubjects = useMemo(() => {
    let list = [...subjects];

    // Status filter
    if (filter === 'in_progress') {
      list = list.filter(s => s.status === 'in_progress');
    } else if (filter === 'completed') {
      list = list.filter(s => s.status === 'completed');
    } else if (filter === 'not_started') {
      list = list.filter(s => s.status === 'not_started');
    }

    // Sort
    if (sortBy === 'name') {
      list.sort((a, b) => a.subject_name.localeCompare(b.subject_name));
    } else if (sortBy === 'progress') {
      list.sort((a, b) => (b.progress_percentage || 0) - (a.progress_percentage || 0));
    }

    return list;
  }, [subjects, filter, sortBy]);

  // Toggle card expansion
  const toggleExpand = (sectionSubjectId: string) => {
    setExpandedId(prev => (prev === sectionSubjectId ? null : sectionSubjectId));
  };

  // Close sort menu on outside click
  useEffect(() => {
    if (!sortMenuOpen) return;
    const handleClose = () => setSortMenuOpen(false);
    window.addEventListener('click', handleClose);
    return () => window.removeEventListener('click', handleClose);
  }, [sortMenuOpen]);

  // Close grade breakdown modal on Escape
  useEffect(() => {
    if (!gradeModalSubjectId) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setGradeModalSubjectId(null);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [gradeModalSubjectId]);

  // Radial progress stroke calculation
  const renderRadialDial = (
    percentage = 0,
    size = 64,
    strokeWidth = 5,
    variant: 'dark' | 'light' = 'dark'
  ) => {
    const radius = (size - strokeWidth) / 2;
    const circumference = 2 * Math.PI * radius;
    const strokeDashoffset = circumference - (percentage / 100) * circumference;

    return (
      <div
        className={`${styles.radialProgressBox} ${variant === 'light' ? styles.radialLight : ''}`}
        style={{ width: size, height: size }}
      >
        <svg className={styles.radialSvg} viewBox={`0 0 ${size} ${size}`}>
          <circle
            className={styles.radialBgCircle}
            cx={size / 2}
            cy={size / 2}
            r={radius}
            strokeWidth={strokeWidth}
          />
          <circle
            className={styles.radialProgressCircle}
            cx={size / 2}
            cy={size / 2}
            r={radius}
            strokeWidth={strokeWidth}
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
          />
        </svg>
        <span className={styles.radialCenterText}>{percentage}%</span>
      </div>
    );
  };

  // Shared timeline drawer rendered in both Grid View and List View
  const renderExperimentsDrawer = (sub: SectionSubject, extraClassName = '') => {
    const experiments = experimentsMap[sub.section_subject_id] || [];
    const isExpsLoading = loadingExps[sub.section_subject_id];

    return (
      <div className={`${styles.drawerBody} ${extraClassName}`}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
          <h3 className={styles.drawerTitle} style={{ margin: 0 }}>
            Assessments &amp; Labs ({isExpsLoading ? (sub.total_experiments ?? 0) : experiments.length})
          </h3>
          <button
            type="button"
            onClick={() => openGradeModal(sub.subject_id)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              background: '#f5f3ff',
              color: '#7c3aed',
              border: '1px solid #ddd6fe',
              padding: '5px 12px',
              borderRadius: 8,
              fontSize: 12,
              fontWeight: 700,
              cursor: 'pointer',
              transition: 'all 0.15s ease'
            }}
          >
            <Award size={13} /> View Grade Breakdown
          </button>
        </div>

        {isExpsLoading && (
          <div style={{ padding: '24px 0', textAlign: 'center', color: '#94a3b8', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
            <Loader2 size={18} className="animate-spin" />
            <span>Loading published experiments…</span>
          </div>
        )}

        {!isExpsLoading && experiments.length === 0 && (
          <p style={{ color: '#94a3b8', fontSize: 13.5, margin: '12px 0' }}>
            No published experiments available for this subject yet.
          </p>
        )}

        {!isExpsLoading && experiments.length > 0 && (
          <div className={styles.timelineTrack}>
            {experiments.map(exp => {
              const isCompleted = exp.student_status === 'completed';
              const isInProgress = exp.student_status === 'in_progress';
              const isExam = exp.delivery_mode === 'exam';

              return (
                <div key={exp.id} className={styles.timelineItem}>
                  <div
                    className={`${styles.timelineNode} ${
                      isCompleted
                        ? styles.timelineNodeCompleted
                        : isInProgress
                        ? styles.timelineNodeInProgress
                        : ''
                    }`}
                    style={isExam && !isCompleted ? { borderColor: '#7c3aed' } : undefined}
                  />

                  <div className={styles.expCard} style={isExam ? { borderLeft: '3px solid #7c3aed' } : undefined}>
                    <div className={styles.expMain}>
                      <div className={styles.expIconBox} style={isExam ? { background: '#ede9fe', color: '#7c3aed' } : undefined}>
                        {isExam ? <Clock size={18} strokeWidth={2.2} /> : <FlaskConical size={18} strokeWidth={2.2} />}
                      </div>
                      <div className={styles.expContent}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <h4 className={styles.expTitle}>{exp.title}</h4>
                          {isExam && (
                            <span style={{
                              fontSize: 10.5,
                              fontWeight: 800,
                              background: '#7c3aed',
                              color: '#ffffff',
                              padding: '2px 8px',
                              borderRadius: 6,
                              letterSpacing: '0.04em',
                            }}>
                              TIMED EXAM • {exp.weightage || 100} PTS
                            </span>
                          )}
                        </div>
                        <p className={styles.expAim}>{exp.aim || exp.problem_statement}</p>

                        {exp.concept_tags && exp.concept_tags.length > 0 && (
                          <div className={styles.expTagsRow}>
                            {exp.concept_tags.slice(0, 4).map(t => (
                              <span key={t} className={styles.expTag}>{t}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className={styles.expRight}>
                      {isCompleted ? (
                        <span className={styles.statusPillCompleted}>
                          <CheckCircle2 size={13} />
                          <span>Completed {exp.score !== null && exp.score !== undefined ? `(${exp.score}%)` : ''}</span>
                          {exp.completed_at && (
                            <span className={styles.statusDate}>{exp.completed_at}</span>
                          )}
                        </span>
                      ) : isInProgress ? (
                        <span className={styles.statusPillInProgress}>
                          <Clock size={13} />
                          <span>In Progress</span>
                        </span>
                      ) : exp.window_state === 'closed' ? (
                        <span className={styles.statusPillNotStarted} style={{ background: '#f1f5f9', color: '#64748b' }}>
                          <span>Closed</span>
                        </span>
                      ) : (
                        <span className={styles.statusPillNotStarted}>
                          <Circle size={12} />
                          <span>Not Started</span>
                        </span>
                      )}

                      {isExam ? (
                        isCompleted ? (
                          <button
                            className={styles.openLabBtn}
                            style={{ background: '#7c3aed' }}
                            onClick={() => router.push(`/student/exams/${exp.id}`)}
                          >
                            <span>View Result</span>
                            <ArrowRight size={13} />
                          </button>
                        ) : exp.window_state === 'closed' ? (
                          <button
                            className={styles.openLabBtn}
                            style={{ background: '#cbd5e1', cursor: 'not-allowed' }}
                            disabled
                          >
                            <span>Closed</span>
                          </button>
                        ) : (
                          <button
                            className={styles.openLabBtn}
                            style={{ background: 'linear-gradient(135deg, #7c3aed, #6d28d9)' }}
                            onClick={() => router.push(`/student/exams/${exp.id}`)}
                          >
                            <span>Take Exam</span>
                            <ArrowRight size={13} />
                          </button>
                        )
                      ) : (
                        <button
                          className={styles.openLabBtn}
                          onClick={() => router.push(`/student/pre-lab/${exp.id}`)}
                        >
                          <span>Open Lab</span>
                          <ArrowRight size={13} />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <div className={styles.showLessFooter}>
          <button
            className={styles.showLessBtn}
            onClick={() => toggleExpand(sub.section_subject_id)}
          >
            <span>Show Less</span>
            <ChevronUp size={14} />
          </button>
        </div>
      </div>
    );
  };

  return (
    <StudentShell activePage="My Subjects">
      <div className={styles.pageContainer}>

        {/* ══ TOP HERO BANNER ══ */}
        <header className={styles.heroBanner}>
          <div className={styles.heroLeft}>
            <h1 className={styles.pageTitle}>My Subjects</h1>
            <p className={styles.pageSubtitle}>
              Continue learning from your enrolled subjects and start experimenting.
            </p>
          </div>

          <div className={styles.heroRight}>
            <div className={styles.kpiPillGroup}>
              <div className={styles.kpiPill}>
                <span className={styles.kpiPillLabel}>Enrolled</span>
                <span className={styles.kpiPillValue}>{subjects.length}</span>
              </div>
              <div className={styles.kpiPill}>
                <span className={styles.kpiPillLabel}>Avg Progress</span>
                <span className={styles.kpiPillValue}>
                  {subjects.length > 0
                    ? `${Math.round(subjects.reduce((acc, s) => acc + (s.progress_percentage || 0), 0) / subjects.length)}%`
                    : '—'}
                </span>
              </div>
              <div className={styles.kpiPill}>
                <span className={styles.kpiPillLabel}>Completed Labs</span>
                <span className={styles.kpiPillValue}>
                  {subjects.reduce((acc, s) => acc + (s.completed_experiments || 0), 0)}
                </span>
              </div>
            </div>
          </div>
        </header>

        {/* ══ FILTER TABS & CONTROLS ══ */}
        <section className={styles.controlsBar}>
          <div className={styles.filterTabs}>
            <button
              className={`${styles.filterPill} ${filter === 'all' ? styles.filterPillActive : ''}`}
              onClick={() => setFilter('all')}
            >
              <span>All Subjects</span>
              <span className={styles.pillBadge}>{counts.all}</span>
            </button>

            <button
              className={`${styles.filterPill} ${filter === 'in_progress' ? styles.filterPillActive : ''}`}
              onClick={() => setFilter('in_progress')}
            >
              <Clock size={13} />
              <span>In Progress</span>
              <span className={styles.pillBadge}>{counts.in_progress}</span>
            </button>

            <button
              className={`${styles.filterPill} ${filter === 'completed' ? styles.filterPillActive : ''}`}
              onClick={() => setFilter('completed')}
            >
              <CheckCircle2 size={13} />
              <span>Completed</span>
              <span className={styles.pillBadge}>{counts.completed}</span>
            </button>

            <button
              className={`${styles.filterPill} ${filter === 'not_started' ? styles.filterPillActive : ''}`}
              onClick={() => setFilter('not_started')}
            >
              <Circle size={13} />
              <span>Not Started</span>
              <span className={styles.pillBadge}>{counts.not_started}</span>
            </button>
          </div>

          <div className={styles.viewAndSortControls}>
            {/* View Mode Toggle */}
            <div className={styles.viewToggleGroup}>
              <button
                className={`${styles.viewBtn} ${viewMode === 'grid' ? styles.viewBtnActive : ''}`}
                onClick={() => setViewMode('grid')}
                title="Grid view"
              >
                <LayoutGrid size={14} />
                <span>Grid</span>
              </button>
              <button
                className={`${styles.viewBtn} ${viewMode === 'list' ? styles.viewBtnActive : ''}`}
                onClick={() => setViewMode('list')}
                title="List view"
              >
                <List size={14} />
                <span>List</span>
              </button>
            </div>

            {/* Sort Dropdown */}
            <div className={styles.sortDropdownContainer} onClick={e => e.stopPropagation()}>
              <button
                className={styles.sortBtn}
                onClick={() => setSortMenuOpen(o => !o)}
              >
                <span>
                  Sort by: <strong>{sortBy === 'recent' ? 'Recent' : sortBy === 'name' ? 'Name' : 'Progress'}</strong>
                </span>
                <ChevronDown size={14} />
              </button>

              {sortMenuOpen && (
                <div className={styles.sortMenu}>
                  <button
                    className={`${styles.sortOption} ${sortBy === 'recent' ? styles.sortOptionActive : ''}`}
                    onClick={() => { setSortBy('recent'); setSortMenuOpen(false); }}
                  >
                    Recent
                  </button>
                  <button
                    className={`${styles.sortOption} ${sortBy === 'name' ? styles.sortOptionActive : ''}`}
                    onClick={() => { setSortBy('name'); setSortMenuOpen(false); }}
                  >
                    Subject Name
                  </button>
                  <button
                    className={`${styles.sortOption} ${sortBy === 'progress' ? styles.sortOptionActive : ''}`}
                    onClick={() => { setSortBy('progress'); setSortMenuOpen(false); }}
                  >
                    Highest Progress
                  </button>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* ══ LOADING & ERROR STATES ══ */}
        {loading && (
          <div className={styles.loadingContainer}>
            <Loader2 size={28} className="animate-spin" style={{ color: '#7c3aed' }} />
            <span>Loading your enrolled curriculum…</span>
          </div>
        )}

        {error && (
          <div className={styles.emptyStateCard}>
            <p className={styles.emptyTitle}>⚠️ {error}</p>
          </div>
        )}

        {!loading && !error && filteredSubjects.length === 0 && (
          <div className={styles.emptyStateCard}>
            <BookOpen size={40} className={styles.emptyIcon} />
            <h3 className={styles.emptyTitle}>No subjects found</h3>
            <p className={styles.emptyDesc}>
              {filter !== 'all'
                ? `You have no subjects categorized under '${filter.replace('_', ' ')}'.`
                : 'You are not enrolled in any subjects yet. Contact your institution administrator.'}
            </p>
          </div>
        )}

        {/* ══ SUBJECTS CONTENT ══ */}
        {!loading && !error && filteredSubjects.length > 0 && (
          <>
            {viewMode === 'grid' ? (
              <div className={styles.subjectsGrid}>
                {filteredSubjects.map((sub, idx) => {
                  const isExpanded = expandedId === sub.section_subject_id;
                  const iconInfo = getSubjectIcon(sub, idx);
                  const experiments = experimentsMap[sub.section_subject_id] || [];
                  const isExpsLoading = loadingExps[sub.section_subject_id];

                  // Render Expanded Featured Subject Card with Timeline Drawer
                  if (isExpanded) {
                    return (
                      <div key={sub.section_subject_id} className={styles.expandedWrapper}>
                        {/* Dark Gradient Header */}
                        <div className={styles.expandedHeader}>
                          <div className={styles.expandedLeft}>
                            <div className={styles.expandedIconBox}>
                              {iconInfo.src ? (
                                <Image
                                  src={iconInfo.src}
                                  unoptimized
                                  alt={sub.subject_name}
                                  width={80}
                                  height={80}
                                  className={styles.expandedIconImg}
                                />
                              ) : (
                                <div style={{ width: '100%', height: '100%', background: iconInfo.gradient, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', fontWeight: 800, fontSize: 24 }}>
                                  {sub.subject_code?.slice(0, 2) || 'SUB'}
                                </div>
                              )}
                            </div>

                            <div className={styles.expandedInfo}>
                              <span className={styles.expandedCode}>{sub.subject_code || 'LAB'}</span>
                              <h2 className={styles.expandedTitle}>{sub.subject_name}</h2>
                              <p className={styles.expandedDesc}>
                                {sub.description || 'Comprehensive curriculum experiments and practical hands-on problem solving.'}
                              </p>

                              {sub.concept_tags && sub.concept_tags.length > 0 && (
                                <div className={styles.conceptTagsRow}>
                                  {sub.concept_tags.slice(0, 5).map(tag => (
                                    <span key={tag} className={styles.conceptTag}>{tag}</span>
                                  ))}
                                  {sub.concept_tags.length > 5 && (
                                    <span className={styles.conceptTagMore}>+{sub.concept_tags.length - 5}</span>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>

                          <div className={styles.expandedRight}>
                            <div className={styles.progressCluster}>
                              {renderRadialDial(sub.progress_percentage || 0, 68, 5, 'dark')}
                              <div className={styles.progressMeta}>
                                <span className={styles.progressCount}>
                                  {sub.completed_experiments ?? 0} / {sub.total_experiments ?? 0}
                                </span>
                                <span className={styles.progressLabel}>Experiments completed</span>
                              </div>
                            </div>

                            <button
                              className={styles.collapseChevronBtn}
                              onClick={() => toggleExpand(sub.section_subject_id)}
                              title="Collapse experiments"
                              aria-label="Collapse"
                            >
                              <ChevronUp size={18} strokeWidth={2.5} />
                            </button>
                          </div>
                        </div>

                        {/* Connected Timeline Accordion Drawer */}
                        {renderExperimentsDrawer(sub)}
                      </div>
                    );
                  }

                  // Render Standard Subject Card
                  return (
                    <div key={sub.section_subject_id} className={styles.standardCard}>
                      <div className={styles.cardTopRow}>
                        <div className={styles.cardIconBox}>
                          {iconInfo.src ? (
                            <Image
                              src={iconInfo.src}
                              unoptimized
                              alt={sub.subject_name}
                              width={68}
                              height={68}
                              className={styles.cardIconImg}
                            />
                          ) : (
                            <div style={{ width: '100%', height: '100%', background: iconInfo.gradient, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', fontWeight: 800, fontSize: 18 }}>
                              {sub.subject_code?.slice(0, 2) || 'SUB'}
                            </div>
                          )}
                        </div>

                        <button
                          type="button"
                          className={styles.moreOptionsBtn}
                          aria-label="Grade Breakdown"
                          title="Grade Breakdown"
                          onClick={() => openGradeModal(sub.subject_id)}
                        >
                          <Award size={17} />
                        </button>
                      </div>

                      <div className={styles.cardBody}>
                        <span className={styles.cardCode}>{sub.subject_code || 'LAB'}</span>
                        <h3 className={styles.cardTitle}>{sub.subject_name}</h3>
                        <p className={styles.cardDesc}>
                          {sub.description || 'Relational databases, software modeling and core computing concepts.'}
                        </p>
                      </div>

                      <div className={styles.cardProgressSection}>
                        <div className={styles.cardProgressInfoRow}>
                          <span className={styles.cardProgressLabel}>
                            {sub.completed_experiments ?? 0} / {sub.total_experiments ?? 0} Experiments completed
                          </span>
                          <span className={styles.cardProgressPct}>{sub.progress_percentage || 0}%</span>
                        </div>
                        <div className={styles.cardProgressBarTrack}>
                          <div
                            className={styles.cardProgressBarFill}
                            style={{ width: `${sub.progress_percentage || 0}%` }}
                          />
                        </div>
                      </div>

                      <button
                        className={styles.viewExperimentsBtn}
                        onClick={() => toggleExpand(sub.section_subject_id)}
                      >
                        <span>View Experiments</span>
                        <ArrowRight size={14} />
                      </button>
                    </div>
                  );
                })}
              </div>
            ) : (
              /* ══ LIST VIEW ALTERNATE MODE ══ */
              <div className={styles.subjectsList}>
                {filteredSubjects.map((sub, idx) => {
                  const iconInfo = getSubjectIcon(sub, idx);
                  const isExpanded = expandedId === sub.section_subject_id;

                  return (
                    <div key={sub.section_subject_id} className={styles.listRowGroup}>
                      <div className={styles.listRowCard}>
                        <div className={styles.listRowLeft}>
                          <div className={styles.listRowIcon}>
                            {iconInfo.src ? (
                              <Image
                                src={iconInfo.src}
                                unoptimized
                                alt={sub.subject_name}
                                width={50}
                                height={50}
                                className={styles.cardIconImg}
                              />
                            ) : (
                              <div style={{ width: '100%', height: '100%', background: iconInfo.gradient }} />
                            )}
                          </div>
                          <div className={styles.listRowDetails}>
                            <span className={styles.cardCode}>{sub.subject_code}</span>
                            <h4 className={styles.cardTitle} style={{ fontSize: 16 }}>{sub.subject_name}</h4>
                            <span style={{ fontSize: 12, color: '#64748b' }}>{sub.description}</span>
                          </div>
                        </div>

                        <div className={styles.listRowMiddle}>
                          <div className={styles.listRowProgress}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, fontWeight: 700 }}>
                              <span>Progress</span>
                              <span>{sub.progress_percentage || 0}%</span>
                            </div>
                            <div className={styles.cardProgressBarTrack}>
                              <div
                                className={styles.cardProgressBarFill}
                                style={{ width: `${sub.progress_percentage || 0}%` }}
                              />
                            </div>
                            <span style={{ fontSize: 11, color: '#94a3b8' }}>
                              {sub.completed_experiments ?? 0} of {sub.total_experiments ?? 0} done
                            </span>
                          </div>

                          {sub.status === 'completed' ? (
                            <span className={styles.statusPillCompleted}>Completed</span>
                          ) : sub.status === 'in_progress' ? (
                            <span className={styles.statusPillInProgress}>In Progress</span>
                          ) : (
                            <span className={styles.statusPillNotStarted}>Not Started</span>
                          )}
                        </div>

                        <button
                          className={styles.viewExperimentsBtn}
                          style={{ width: 'auto', padding: '8px 16px' }}
                          onClick={() => toggleExpand(sub.section_subject_id)}
                        >
                          <span>{isExpanded ? 'Hide Experiments' : 'View Experiments'}</span>
                          {isExpanded ? <ChevronUp size={13} /> : <ArrowRight size={13} />}
                        </button>
                      </div>

                      {isExpanded && renderExperimentsDrawer(sub, styles.listRowDrawer)}
                    </div>
                  );
                })}
              </div>
            )}
          </>
        )}

        {/* ══ SUBJECT GRADE SUMMARY MODAL ══ */}
        {gradeModalSubjectId && (
          <div
            className={styles.gradeModalBackdrop}
            onClick={() => setGradeModalSubjectId(null)}
          >
            <div
              role="dialog"
              aria-modal="true"
              aria-label="Grade Breakdown"
              className={styles.gradeModalDialog}
              onClick={e => e.stopPropagation()}
            >
              <div className={styles.gradeModalHeader}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{
                    width: 36, height: 36, borderRadius: 10, background: '#ede9fe',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#7c3aed', flexShrink: 0
                  }}>
                    <Award size={20} />
                  </div>
                  <div>
                    <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
                      {gradeSummary?.subject.name || 'Subject Grade Breakdown'}
                    </h3>
                    <span style={{ fontSize: 12, color: '#64748b' }}>
                      {gradeSummary?.subject.code} • Cumulative Rollup Score
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  aria-label="Close grade breakdown"
                  onClick={() => setGradeModalSubjectId(null)}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#64748b', padding: 6, display: 'flex', alignItems: 'center', justifyContent: 'center', minWidth: 36, minHeight: 36, borderRadius: 8 }}
                >
                  <X size={20} />
                </button>
              </div>

              <div className={styles.gradeModalBody}>
                {loadingGradeSummary ? (
                  <div style={{ padding: '32px 0', textAlign: 'center', color: '#94a3b8', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                    <Loader2 size={18} className="animate-spin" />
                    <span>Loading your grades…</span>
                  </div>
                ) : !gradeSummary ? (
                  <p style={{ textAlign: 'center', color: '#64748b', padding: 24 }}>No grade details available.</p>
                ) : (
                  <>
                    <div className={styles.gradeModalKpiGrid}>
                      <div className={styles.gradeModalKpiCard}>
                        <span className={styles.gradeModalKpiLabel}>Earned Score</span>
                        <span className={styles.gradeModalKpiValue} style={{ color: '#059669' }}>
                          {gradeSummary.earned_score} pts
                        </span>
                      </div>
                      <div className={styles.gradeModalKpiCard}>
                        <span className={styles.gradeModalKpiLabel}>Total Possible</span>
                        <span className={styles.gradeModalKpiValue} style={{ color: '#7c3aed' }}>
                          {gradeSummary.total_possible_score} pts
                        </span>
                      </div>
                      <div className={styles.gradeModalKpiCard}>
                        <span className={styles.gradeModalKpiLabel}>Course Ceiling</span>
                        <span className={styles.gradeModalKpiValue} style={{ color: '#0f172a' }}>
                          {gradeSummary.subject.total_marks} Marks
                        </span>
                      </div>
                    </div>

                    <div className={styles.gradeModalTableWrap}>
                      <table className={styles.gradeModalTable}>
                        <thead>
                          <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
                            <th style={{ padding: '10px 14px' }}>Assessment</th>
                            <th style={{ padding: '10px 14px' }}>Type</th>
                            <th style={{ padding: '10px 14px', textAlign: 'center' }}>Raw Score</th>
                            <th style={{ padding: '10px 14px', textAlign: 'right' }}>Weighted Score</th>
                          </tr>
                        </thead>
                        <tbody>
                          {gradeSummary.items.map(item => (
                            <tr key={item.experiment_id || item.exam_id || item.title} style={{ borderBottom: '1px solid #f1f5f9' }}>
                              <td style={{ padding: '12px 14px' }}>
                                <div style={{ fontWeight: 600, color: '#0f172a' }}>
                                  {item.exp_number != null ? `#${item.exp_number} ` : ''}{item.title}
                                </div>
                                <span style={{ fontSize: 11, color: '#94a3b8' }}>
                                  Weight: {item.weightage} pts (Scale: {item.grade_scale})
                                </span>
                              </td>
                              <td style={{ padding: '12px 14px' }}>
                                <span style={{
                                  fontSize: 11, fontWeight: 700, padding: '2px 7px', borderRadius: 6,
                                  background: item.delivery_mode === 'exam' ? '#ede9fe' : '#e0f2fe',
                                  color: item.delivery_mode === 'exam' ? '#7c3aed' : '#0369a1'
                                }}>
                                  {item.delivery_mode === 'exam' ? 'Exam' : 'Lab'}
                                </span>
                              </td>
                              <td style={{ padding: '12px 14px', textAlign: 'center' }}>
                                {item.raw_score !== null ? (
                                  <span style={{ fontWeight: 700, color: '#0f172a' }}>
                                    {(item as any).display_score ?? item.raw_score} / {item.grade_scale}
                                  </span>
                                ) : (
                                  <span style={{ color: '#94a3b8' }}>Pending</span>
                                )}
                              </td>
                              <td style={{ padding: '12px 14px', textAlign: 'right' }}>
                                {item.weighted_score !== null ? (
                                  <span style={{ fontWeight: 700, color: '#059669' }}>
                                    +{item.weighted_score} pts
                                  </span>
                                ) : (
                                  <span style={{ color: '#94a3b8' }}>—</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}

      </div>
    </StudentShell>
  );
}
