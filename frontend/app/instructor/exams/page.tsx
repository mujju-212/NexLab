'use client';

import { confirmDialog } from '@/components/ui/confirm';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  ClipboardList, Plus, Pencil, BarChart3, Radio, Trash2, Clock, CalendarClock,
  Eye, EyeOff, HelpCircle, Code2, Layers, Search, Archive, Copy,
} from 'lucide-react';
import InstructorShell from '@/components/layout/InstructorShell';
import InstructorWorkspaceTabs from '@/components/layout/InstructorWorkspaceTabs';
import styles from '../shared.module.css';
import { examService, type Exam } from '@/services/exam.service';

const fmtDateTime = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric',
    hour: 'numeric', minute: '2-digit', hour12: true,
  });
};

const getErrMsg = (e: unknown, fallback: string) =>
  (e as { response?: { data?: { error?: string } } })?.response?.data?.error || fallback;

const TYPE_META: Record<string, { label: string; Icon: typeof HelpCircle; cls: string }> = {
  mcq: { label: 'MCQ', Icon: HelpCircle, cls: styles.blueBadge },
  coding: { label: 'Coding', Icon: Code2, cls: styles.greenBadge },
  mixed: { label: 'Mixed', Icon: Layers, cls: styles.amberBadge },
};

type StatusFilter = 'all' | 'live' | 'published' | 'draft' | 'archived';
type SortKey = 'newest' | 'title' | 'attempts_desc' | 'due_soon';

export default function InstructorExamsPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [toast, setToast] = useState<{ msg: string; tone: 'info' | 'error' } | null>(null);

  const [search, setSearch] = useState('');
  const [subjectFilter, setSubjectFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [sortBy, setSortBy] = useState<SortKey>('newest');

  const showToast = (msg: string, tone: 'info' | 'error' = 'info') => setToast({ msg, tone });

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await examService.listExams();
      setExams(res);
    } catch (e) {
      setError(getErrMsg(e, 'Could not load exams.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const togglePublish = async (e: Exam) => {
    setBusyId(e.id);
    try {
      const updated = await examService.updateExam(e.id, { is_published: !e.is_published });
      setExams(xs => xs.map(x => x.id === e.id ? { ...x, ...updated } : x));
      showToast(updated.is_published ? 'Exam published — visible to enrolled students ✓' : 'Exam unpublished.');
    } catch (err) {
      showToast(getErrMsg(err, 'Failed to update publish state.'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const archiveExam = async (e: Exam) => {
    if (!(await confirmDialog({
      title: `Archive "${e.title}"?`,
      message: 'Students will no longer see or start this exam, but all existing attempts and grades are preserved.',
      confirmLabel: 'Archive',
    }))) return;
    setBusyId(e.id);
    try {
      const updated = await examService.archiveExam(e.id);
      setExams(xs => xs.map(x => x.id === e.id ? { ...x, ...updated } : x));
      showToast('Exam archived.');
    } catch (err) {
      showToast(getErrMsg(err, 'Failed to archive exam.'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const cloneExam = async (e: Exam) => {
    setBusyId(e.id);
    try {
      const copy = await examService.cloneExam(e.id);
      setExams(xs => [copy, ...xs]);
      showToast(`Cloned "${e.title}" as a new draft ✓`);
    } catch (err) {
      showToast(getErrMsg(err, 'Failed to clone exam.'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const removeExam = async (e: Exam) => {
    if (!(await confirmDialog({
      title: `Delete "${e.title}"?`,
      message: 'This permanently removes this exam and all its questions. Exams with student attempts must be archived instead.',
      confirmLabel: 'Delete',
      danger: true,
    }))) return;
    setBusyId(e.id);
    try {
      await examService.deleteExam(e.id);
      setExams(xs => xs.filter(x => x.id !== e.id));
      showToast('Exam deleted.');
    } catch (err) {
      showToast(getErrMsg(err, 'Failed to delete exam.'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const subjectOptions = useMemo(() => {
    const map = new Map<string, string>();
    for (const ex of exams) {
      if (ex.subject_id && !map.has(ex.subject_id)) {
        map.set(ex.subject_id, ex.subject_name || 'Subject');
      }
    }
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  }, [exams]);

  const filteredExams = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = exams.filter(e => {
      if (subjectFilter !== 'all' && e.subject_id !== subjectFilter) return false;
      if (statusFilter === 'archived' && !e.is_archived) return false;
      if (statusFilter === 'live' && (e.is_archived || !e.is_published || e.window_state !== 'open')) return false;
      if (statusFilter === 'published' && (e.is_archived || !e.is_published)) return false;
      if (statusFilter === 'draft' && (e.is_archived || e.is_published)) return false;
      if (statusFilter === 'all' && e.is_archived && !q) return true;
      if (q) {
        const hay = `${e.title} ${e.subject_name || ''} ${e.subject_code || ''} ${e.exam_type}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    return [...list].sort((a, b) => {
      if (sortBy === 'title') return a.title.localeCompare(b.title);
      if (sortBy === 'attempts_desc') return (b.attempt_count || 0) - (a.attempt_count || 0);
      if (sortBy === 'due_soon') {
        const ta = a.due_at ? new Date(a.due_at).getTime() : Number.MAX_SAFE_INTEGER;
        const tb = b.due_at ? new Date(b.due_at).getTime() : Number.MAX_SAFE_INTEGER;
        return ta - tb;
      }
      const ca = a.created_at ? new Date(a.created_at).getTime() : 0;
      const cb = b.created_at ? new Date(b.created_at).getTime() : 0;
      return cb - ca;
    });
  }, [exams, search, subjectFilter, statusFilter, sortBy]);

  const activeExams = exams.filter(e => !e.is_archived);
  const published = activeExams.filter(e => e.is_published).length;
  const open = activeExams.filter(e => e.is_published && e.window_state === 'open').length;
  const totalAttempts = exams.reduce((s, e) => s + (e.attempt_count || 0), 0);

  return (
    <InstructorShell
      activePage="Experiments"
      title="Timed Exams"
      subtitle="Create standalone timed assessments (MCQ / coding) with an availability window and per-attempt countdown"
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 18 }}>
        <InstructorWorkspaceTabs active="timed-exams" />
        <button type="button" className={styles.primaryBtn} onClick={() => router.push('/instructor/exams/new')}>
          <Plus size={16} strokeWidth={2.2} /> New Exam
        </button>
      </div>

      {toast && (
        <div style={{
          background: toast.tone === 'error' ? '#fef2f2' : '#f5f3ff',
          border: `1px solid ${toast.tone === 'error' ? '#fecaca' : '#ddd6fe'}`,
          padding: '11px 16px',
          borderRadius: 12,
          marginBottom: 18,
          color: toast.tone === 'error' ? '#b91c1c' : '#6d28d9',
          fontSize: 13.5,
          fontWeight: 600,
        }}>
          {toast.msg}
        </div>
      )}
      {error && (
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', padding: '12px 16px', borderRadius: 12, marginBottom: 18, color: '#b91c1c', fontSize: 13.5, fontWeight: 600 }}>
          {error}
        </div>
      )}

      {loading ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className={styles.kpiRow}>
            {[0, 1, 2, 3].map(i => (
              <div key={i} className={styles.kpiCard} style={{ minHeight: 96, opacity: 0.55 }} />
            ))}
          </div>
          <div className={styles.sectionCard} style={{ minHeight: 220, opacity: 0.55 }} />
        </div>
      ) : (
        <>
          <div className={styles.kpiRow}>
            <div className={styles.kpiCard}>
              <p className={styles.kpiLabel}>Total Exams</p>
              <p className={styles.kpiValue} style={{ color: '#7c3aed' }}>{exams.length}</p>
              <p className={styles.kpiSub}>{activeExams.length} active · {exams.length - activeExams.length} archived</p>
            </div>
            <div className={styles.kpiCard}>
              <p className={styles.kpiLabel}>Published</p>
              <p className={styles.kpiValue} style={{ color: '#059669' }}>{published}</p>
              <p className={styles.kpiSub}>Visible to students</p>
            </div>
            <div className={styles.kpiCard}>
              <p className={styles.kpiLabel}>Open Now</p>
              <p className={styles.kpiValue} style={{ color: '#b45309' }}>{open}</p>
              <p className={styles.kpiSub}>Inside the window</p>
            </div>
            <div className={styles.kpiCard}>
              <p className={styles.kpiLabel}>Attempts</p>
              <p className={styles.kpiValue} style={{ color: '#7c3aed' }}>{totalAttempts}</p>
              <p className={styles.kpiSub}>Student submissions</p>
            </div>
          </div>

          <section className={styles.sectionCard}>
            <div className={styles.sectionHeader} style={{ flexWrap: 'wrap', gap: 12 }}>
              <div>
                <h2 className={styles.sectionTitle}>All Exams</h2>
                <p className={styles.sectionSub}>Publish to make an exam available, or archive exams with attempts to preserve grades</p>
              </div>
              <div className={styles.filterControlsRow}>
                <div style={{ position: 'relative', minWidth: 180, flex: '1 1 180px' }}>
                  <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: '#9ca3af' }} />
                  <input
                    className={styles.input}
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    placeholder="Search exams…"
                    style={{ paddingLeft: 32, height: 36, fontSize: 13 }}
                  />
                </div>
                {subjectOptions.length > 1 && (
                  <select
                    className={styles.select}
                    value={subjectFilter}
                    onChange={e => setSubjectFilter(e.target.value)}
                    aria-label="Filter by subject"
                    style={{ height: 36, fontSize: 13, minWidth: 140, width: 'auto' }}
                  >
                    <option value="all">All Subjects</option>
                    {subjectOptions.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                )}
                <select
                  className={styles.select}
                  value={statusFilter}
                  onChange={e => setStatusFilter(e.target.value as StatusFilter)}
                  aria-label="Filter by status"
                  style={{ height: 36, fontSize: 13, minWidth: 125, width: 'auto' }}
                >
                  <option value="all">All Status</option>
                  <option value="live">Live Now</option>
                  <option value="published">Published</option>
                  <option value="draft">Draft</option>
                  <option value="archived">Archived</option>
                </select>
                <select
                  className={styles.select}
                  value={sortBy}
                  onChange={e => setSortBy(e.target.value as SortKey)}
                  aria-label="Sort exams"
                  style={{ height: 36, fontSize: 13, minWidth: 140, width: 'auto' }}
                >
                  <option value="newest">Sort: Newest</option>
                  <option value="due_soon">Sort: Due Soon</option>
                  <option value="attempts_desc">Sort: Most Attempts</option>
                  <option value="title">Sort: Title A–Z</option>
                </select>
              </div>
            </div>

            {filteredExams.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '40px 20px', color: '#9ca3af' }}>
                <ClipboardList size={40} strokeWidth={1.4} style={{ marginBottom: 12, opacity: 0.5 }} />
                <p style={{ fontSize: 14, fontWeight: 600, margin: '0 0 6px', color: '#6b7280' }}>
                  {exams.length === 0 ? 'No exams yet' : 'No matching exams'}
                </p>
                <p style={{ fontSize: 13, margin: 0 }}>
                  {exams.length === 0
                    ? 'Click “New Exam” to create your first timed assessment.'
                    : 'Try clearing your search or status filter.'}
                </p>
              </div>
            ) : (
              <div className={styles.list}>
                {filteredExams.map(e => {
                  const tm = TYPE_META[e.exam_type] || TYPE_META.mcq;
                  const TypeIcon = tm.Icon;
                  const stateBadge =
                    e.window_state === 'open' ? styles.greenBadge
                      : e.window_state === 'upcoming' ? styles.blueBadge
                        : styles.slateBadge;
                  const weightPct = Math.round((e.grade_weight || 0) * 100);
                  return (
                    <div key={e.id} className={styles.listRow} style={{ flexWrap: 'wrap', alignItems: 'flex-start', ...(e.is_archived ? { opacity: 0.78 } : {}) }}>
                      <div className={styles.rowIcon}>
                        <TypeIcon size={19} strokeWidth={1.9} />
                      </div>
                      <div className={styles.rowBody} style={{ minWidth: 280 }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 6 }}>
                          <p className={styles.rowTitle} style={{ margin: 0 }}>{e.title}</p>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                            <span className={`${styles.badge} ${tm.cls}`}><TypeIcon size={11} /> {tm.label}</span>
                            {e.is_archived ? (
                              <span className={`${styles.badge} ${styles.amberBadge}`}><Archive size={11} /> Archived</span>
                            ) : e.is_published ? (
                              <span className={`${styles.badge} ${styles.greenBadge}`}><Eye size={11} /> Published</span>
                            ) : (
                              <span className={`${styles.badge} ${styles.slateBadge}`}><EyeOff size={11} /> Draft</span>
                            )}
                            {!e.is_archived && (
                              <span className={`${styles.badge} ${stateBadge}`} style={{ textTransform: 'capitalize' }}>
                                <CalendarClock size={11} /> {e.window_state}
                              </span>
                            )}
                            {weightPct > 0 && (
                              <span className={`${styles.badge} ${styles.slateBadge}`}>
                                Weight {weightPct}%
                              </span>
                            )}
                          </div>
                        </div>
                        <p className={styles.rowMeta}>
                          {e.subject_name || 'Subject'}
                          {e.subject_is_active === false ? ' (Archived Subject)' : ''}
                          {' · '}{e.question_count} question{e.question_count === 1 ? '' : 's'} · {e.attempt_count || 0} attempt{(e.attempt_count || 0) === 1 ? '' : 's'}
                        </p>
                        <p className={styles.rowSub}>
                          <Clock size={11} style={{ verticalAlign: -1 }} /> {e.duration_minutes} min · pass {e.pass_threshold}% · max {e.max_attempts} attempt{e.max_attempts === 1 ? '' : 's'}
                          {' · '}<span style={{ whiteSpace: 'normal', wordBreak: 'break-word' }}>Window: {(!e.available_from && !e.due_at) ? 'Always open' : `${fmtDateTime(e.available_from)} → ${fmtDateTime(e.due_at)}`}</span>
                        </p>
                      </div>
                      <div className={styles.rowSide} style={{ width: '100%', alignItems: 'flex-start', paddingTop: 6, borderTop: '1px solid #f1f5f9', marginTop: 4 }}>
                        <div className={styles.examActionsWrap} style={{ justifyContent: 'flex-start' }}>
                          {!e.is_archived && (
                            <button type="button" className={styles.rowAction} onClick={() => togglePublish(e)} disabled={busyId === e.id}
                              title={e.is_published ? 'Unpublish' : 'Publish'}>
                              {e.is_published ? <EyeOff size={14} /> : <Eye size={14} />}
                              {e.is_published ? 'Unpublish' : 'Publish'}
                            </button>
                          )}
                          <button type="button" className={styles.rowAction} onClick={() => router.push(`/instructor/exams/${e.id}/edit`)}>
                            <Pencil size={14} /> Edit
                          </button>
                          {!e.is_archived && e.is_published && (
                            <button type="button" className={styles.rowAction} style={{ color: '#047857', borderColor: 'rgba(16,185,129,.28)', background: 'rgba(236,253,245,.8)' }} onClick={() => router.push(`/instructor/exams/${e.id}/edit?tab=live`)}>
                              <Radio size={14} /> Live Monitor
                            </button>
                          )}
                          <button type="button" className={styles.rowAction} onClick={() => router.push(`/instructor/exams/${e.id}/edit?tab=results`)}>
                            <BarChart3 size={14} /> Results
                          </button>
                          <button type="button" className={styles.rowAction} onClick={() => cloneExam(e)} disabled={busyId === e.id} title="Clone as new draft">
                            <Copy size={14} /> Clone
                          </button>
                          {!e.is_archived && (
                            <button type="button" className={styles.rowAction} onClick={() => archiveExam(e)} disabled={busyId === e.id} title="Archive exam">
                              <Archive size={14} /> Archive
                            </button>
                          )}
                          {(e.attempt_count || 0) === 0 && (
                            <button type="button" className={styles.rowAction} style={{ color: '#b91c1c', borderColor: 'rgba(239,68,68,.2)', background: 'rgba(254,242,242,.7)' }}
                              onClick={() => removeExam(e)} disabled={busyId === e.id} title="Delete exam" aria-label="Delete exam">
                              <Trash2 size={14} />
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </>
      )}
    </InstructorShell>
  );
}
