'use client';

import { confirmDialog } from '@/components/ui/confirm';
import { Fragment, useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  ArrowLeft, Plus, Trash2, Save, Loader2, Eye, EyeOff, HelpCircle, Code2,
  GripVertical, X, CheckCircle2, BarChart3, Settings2, ListOrdered, Pencil, Archive, Copy, Radio, AlertTriangle, RefreshCw, Send,
} from 'lucide-react';
import InstructorShell from '@/components/layout/InstructorShell';
import InstructorWorkspaceTabs from '@/components/layout/InstructorWorkspaceTabs';
import styles from '../../../shared.module.css';
import {
  examService, type Exam, type ExamQuestion, type QuestionType,
  type ExamTestCase, type InstructorAttemptRow, type InstructorStudentRow, type ExamLiveMonitorResponse,
} from '@/services/exam.service';

const toIso = (v: string): string | null => {
  if (!v) return null;
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
};
const toLocalInput = (iso: string | null | undefined): string => {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const fmtDateTime = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true,
  });
};
const getErrMsg = (e: unknown, fallback: string) =>
  (e as { response?: { data?: { error?: string } } })?.response?.data?.error || fallback;

const CODE_LANGS = ['python', 'cpp', 'c', 'java'];

interface QDraft {
  id?: string;
  question_type: QuestionType;
  prompt: string;
  points: number;
  explanation: string;
  options: string[];
  correct_answer: string;      // option index as string
  language: string;
  starter_code: string;
  test_cases: ExamTestCase[];
}

const emptyDraft = (type: QuestionType): QDraft => ({
  question_type: type,
  prompt: '',
  points: 1,
  explanation: '',
  options: type === 'mcq' ? ['', '', '', ''] : [],
  correct_answer: '0',
  language: 'python',
  starter_code: '',
  test_cases: type === 'coding' ? [{ input: '', expected: '', hidden: false, weight: 1 }] : [],
});

const toDraft = (q: ExamQuestion): QDraft => ({
  id: q.id,
  question_type: q.question_type,
  prompt: q.prompt || '',
  points: q.points ?? 1,
  explanation: q.explanation || '',
  options: q.question_type === 'mcq' ? (q.options && q.options.length ? q.options : ['', '', '', '']) : [],
  correct_answer: q.correct_answer ?? '0',
  language: q.language || 'python',
  starter_code: q.starter_code || '',
  test_cases: q.question_type === 'coding'
    ? (q.test_cases && q.test_cases.length ? q.test_cases : [{ input: '', expected: '', hidden: false, weight: 1 }])
    : [],
});

function AttemptDetailBlock({ attempt }: { attempt: InstructorAttemptRow }) {
  const hasViolations = (attempt.violations?.length ?? 0) > 0;
  const hasAnswers = (attempt.answers?.length ?? 0) > 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {hasViolations && (
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 10, padding: '10px 14px' }}>
          <div style={{ fontSize: 12.5, fontWeight: 700, color: '#991b1b', marginBottom: 6 }}>
            Proctoring violations ({attempt.violations!.length})
          </div>
          {attempt.violations!.map((v, vi) => (
            <div key={vi} style={{ fontSize: 12.5, color: '#7f1d1d', marginBottom: 2 }}>
              {fmtDateTime(v.recorded_at)} — <strong>{v.event_type.replace(/_/g, ' ')}</strong>
              {v.severity ? ` (${v.severity})` : ''}
              {v.payload?.detail ? ` · ${String(v.payload.detail)}` : ''}
            </div>
          ))}
        </div>
      )}

      {hasAnswers && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {attempt.answers!.map((qq, qi) => {
            const isUngraded = qq.is_correct === null || qq.is_correct === undefined;
            const isCoding = qq.question_type === 'coding';
            const borderColor = isUngraded ? '#64748b' : qq.is_correct ? '#16a34a' : '#dc2626';
            const answerColor = isUngraded ? '#334155' : qq.is_correct ? '#16a34a' : '#dc2626';
            const rawAnswer = qq.student_answer_text == null || qq.student_answer_text === ''
              ? ''
              : String(qq.student_answer_text);

            return (
              <div key={qq.question_id} style={{ borderLeft: `3px solid ${borderColor}`, paddingLeft: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                  <div style={{ fontSize: 13, fontWeight: 600, color: '#111827' }}>
                    {qi + 1}. {qq.prompt}
                  </div>
                  <span className={`${styles.badge} ${isUngraded ? styles.slateBadge : qq.is_correct ? styles.greenBadge : styles.redBadge}`}>
                    {isUngraded ? 'In progress' : qq.is_correct ? 'Correct' : 'Incorrect'}
                  </span>
                </div>

                {isCoding ? (
                  <div style={{ marginTop: 6 }}>
                    {rawAnswer ? (
                      <pre style={{
                        margin: '0 0 8px',
                        padding: '10px 12px',
                        borderRadius: 8,
                        background: '#1e1b2e',
                        color: '#e9d5ff',
                        fontFamily: "'JetBrains Mono', monospace",
                        fontSize: 12,
                        lineHeight: 1.5,
                        overflowX: 'auto',
                        whiteSpace: 'pre-wrap',
                        wordBreak: 'break-word',
                      }}>
                        <code>{rawAnswer}</code>
                      </pre>
                    ) : (
                      <div style={{ fontSize: 12.5, color: '#6b7280', fontStyle: 'italic', marginBottom: 6 }}>(no code submitted)</div>
                    )}
                    {qq.test_results && qq.test_results.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 4 }}>
                        {qq.test_results.map((tc, ti) => (
                          <span
                            key={ti}
                            title={!tc.passed && tc.expected !== undefined ? `Expected: ${tc.expected} | Actual: ${tc.actual ?? ''}` : undefined}
                            style={{
                              fontSize: 11.5,
                              fontWeight: 700,
                              padding: '3px 8px',
                              borderRadius: 999,
                              background: tc.passed ? '#ecfdf5' : '#fef2f2',
                              color: tc.passed ? '#047857' : '#b91c1c',
                              border: `1px solid ${tc.passed ? '#a7f3d0' : '#fecaca'}`,
                            }}
                          >
                            Case {(tc.index ?? ti) + 1}{tc.hidden ? ' (hidden)' : ''}: {tc.passed ? 'PASS' : 'FAIL'}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <>
                    <div style={{ fontSize: 12.5, color: '#374151' }}>
                      Student answered:{' '}
                      <strong style={{ color: answerColor }}>
                        {rawAnswer || '(left blank)'}
                      </strong>
                    </div>
                    {!isUngraded && !qq.is_correct && qq.correct_answer_text != null && (
                      <div style={{ fontSize: 12.5, color: '#374151' }}>
                        Correct answer: <strong style={{ color: '#16a34a' }}>{String(qq.correct_answer_text)}</strong>
                      </div>
                    )}
                  </>
                )}

                <div style={{ fontSize: 11.5, color: '#6b7280', marginTop: 2 }}>
                  {qq.earned != null ? `${qq.earned} / ${qq.points ?? '—'} points` : 'Ungraded'}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function EditExamPage({ params }: { params: Promise<{ examId: string }> }) {
  const router = useRouter();
  const [examId, setExamId] = useState<string | null>(null);
  const [exam, setExam] = useState<Exam | null>(null);
  const [questions, setQuestions] = useState<ExamQuestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ msg: string; tone: 'info' | 'error' } | null>(null);
  const [tab, setTab] = useState<'questions' | 'settings' | 'live' | 'results'>('questions');

  // Question editor modal
  const [draft, setDraft] = useState<QDraft | null>(null);
  const [savingQ, setSavingQ] = useState(false);

  // Settings form
  const [settings, setSettings] = useState({
    title: '', description: '', exam_type: 'mcq' as Exam['exam_type'],
    available_from: '', due_at: '', duration_minutes: 30, grace_seconds: 15,
    max_attempts: 1, pass_threshold: 40, grade_weight_pct: 0, shuffle_questions: true,
    proctor_focus_enabled: false, proctor_lockdown_enabled: false, max_violations: 0,
  });
  const [savingSettings, setSavingSettings] = useState(false);

  // Results
  const [studentResults, setStudentResults] = useState<InstructorStudentRow[]>([]);
  const [resultsError, setResultsError] = useState<string | null>(null);
  const [openStudent, setOpenStudent] = useState<string | null>(null);
  const [openAttempt, setOpenAttempt] = useState<string | null>(null);
  const [loadingAttempts, setLoadingAttempts] = useState(false);

  // Live Monitor state
  const [liveData, setLiveData] = useState<ExamLiveMonitorResponse | null>(null);
  const [loadingLive, setLoadingLive] = useState(false);
  const [liveOnlyFlagged, setLiveOnlyFlagged] = useState(false);
  const [forcingId, setForcingId] = useState<string | null>(null);

  const showToast = (msg: string, tone: 'info' | 'error' = 'info') => setToast({ msg, tone });

  useEffect(() => {
    (async () => {
      const { examId: id } = await params;
      setExamId(id);
      if (typeof window !== 'undefined') {
        if (window.location.search.includes('tab=live')) setTab('live');
        else if (window.location.search.includes('tab=results')) setTab('results');
      }
    })();
  }, [params]);

  const load = useCallback(async (id: string) => {
    try {
      setError(null);
      const e = await examService.getExam(id);
      setExam(e);
      setQuestions(e.questions || []);
      setSettings({
        title: e.title, description: e.description || '', exam_type: e.exam_type,
        available_from: toLocalInput(e.available_from), due_at: toLocalInput(e.due_at),
        duration_minutes: e.duration_minutes, grace_seconds: e.grace_seconds ?? 15, max_attempts: e.max_attempts,
        pass_threshold: e.pass_threshold,
        grade_weight_pct: Math.round((e.grade_weight || 0) * 100),
        shuffle_questions: e.shuffle_questions,
        proctor_focus_enabled: !!e.proctor_focus_enabled,
        proctor_lockdown_enabled: !!e.proctor_lockdown_enabled,
        max_violations: e.max_violations ?? 0,
      });
    } catch (err) {
      setError(getErrMsg(err, 'Could not load this exam.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { if (examId) load(examId); }, [examId, load]);

  const loadLiveMonitor = useCallback(async (id: string, silent = false) => {
    if (!silent) setLoadingLive(true);
    try {
      const res = await examService.getLiveMonitor(id);
      setLiveData(res);
    } catch (err) {
      if (!silent) showToast(getErrMsg(err, 'Could not load live monitor.'), 'error');
    } finally {
      if (!silent) setLoadingLive(false);
    }
  }, []);

  useEffect(() => {
    if (tab !== 'live' || !examId) return;
    loadLiveMonitor(examId, false);
    const iv = setInterval(() => { loadLiveMonitor(examId, true); }, 5000);
    return () => clearInterval(iv);
  }, [tab, examId, loadLiveMonitor]);

  const handleForceSubmit = async (payload: { attempt_id?: string; all?: boolean }, label: string) => {
    if (!examId) return;
    if (!(await confirmDialog({
      title: `Force submit ${label}?`,
      message: 'This will immediately finalize and grade the in-progress attempt(s) using their latest saved answers.',
      confirmLabel: 'Force Submit',
      danger: true,
    }))) return;
    setForcingId(payload.attempt_id || 'ALL');
    try {
      const res = await examService.forceSubmit(examId, payload);
      showToast(`Force-submitted ${res.finalized_count} attempt${res.finalized_count === 1 ? '' : 's'}.`);
      await loadLiveMonitor(examId, true);
    } catch (err) {
      showToast(getErrMsg(err, 'Force submit failed.'), 'error');
    } finally {
      setForcingId(null);
    }
  };

  useEffect(() => {
    if (tab === 'results' && examId) {
      setLoadingAttempts(true);
      setResultsError(null);
      examService.getStudentResults(examId)
        .then(setStudentResults)
        .catch(err => {
          setStudentResults([]);
          setResultsError(getErrMsg(err, 'Could not load student results.'));
        })
        .finally(() => setLoadingAttempts(false));
    }
  }, [tab, examId]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const saveQuestion = async () => {
    if (!draft || !examId) return;
    if (!draft.prompt.trim()) { showToast('Question prompt is required.', 'error'); return; }
    setSavingQ(true);
    try {
      const payload = draft.question_type === 'mcq'
        ? {
          question_type: 'mcq' as const, prompt: draft.prompt.trim(), points: draft.points,
          explanation: draft.explanation, options: draft.options, correct_answer: draft.correct_answer,
        }
        : {
          question_type: 'coding' as const, prompt: draft.prompt.trim(), points: draft.points,
          explanation: draft.explanation, language: draft.language, starter_code: draft.starter_code,
          test_cases: draft.test_cases,
        };
      if (draft.id) await examService.updateQuestion(draft.id, payload);
      else await examService.addQuestion(examId, payload);
      setDraft(null);
      await load(examId);
      showToast('Question saved ✓');
    } catch (err) {
      showToast(getErrMsg(err, 'Failed to save question.'), 'error');
    } finally {
      setSavingQ(false);
    }
  };

  const deleteQuestion = async (qid: string) => {
    if (!examId || !(await confirmDialog({ title: 'Delete question?', message: 'This question will be removed from the exam.', confirmLabel: 'Delete', danger: true }))) return;
    try {
      await examService.deleteQuestion(qid);
      await load(examId);
      showToast('Question deleted.');
    } catch (err) { showToast(getErrMsg(err, 'Failed to delete question.'), 'error'); }
  };

  const move = async (index: number, dir: -1 | 1) => {
    if (!examId) return;
    const next = [...questions];
    const j = index + dir;
    if (j < 0 || j >= next.length) return;
    [next[index], next[j]] = [next[j], next[index]];
    setQuestions(next);
    try { await examService.reorderQuestions(examId, next.map(q => q.id)); }
    catch (err) { showToast(getErrMsg(err, 'Reorder failed.'), 'error'); await load(examId); }
  };

  const saveSettings = async () => {
    if (!examId) return;
    const from = toIso(settings.available_from);
    const due = toIso(settings.due_at);
    if (from && due && due <= from) { showToast('Due date must be after the availability start.', 'error'); return; }
    setSavingSettings(true);
    try {
      const updated = await examService.updateExam(examId, {
        title: settings.title, description: settings.description, exam_type: settings.exam_type,
        available_from: from, due_at: due, duration_minutes: settings.duration_minutes, grace_seconds: settings.grace_seconds,
        max_attempts: settings.max_attempts, pass_threshold: settings.pass_threshold,
        grade_weight: Math.max(0, Math.min(100, settings.grade_weight_pct)) / 100,
        shuffle_questions: settings.shuffle_questions,
        proctor_focus_enabled: settings.proctor_focus_enabled,
        proctor_lockdown_enabled: settings.proctor_lockdown_enabled,
        max_violations: settings.max_violations,
      });
      setExam(prev => prev ? { ...prev, ...updated } : prev);
      showToast('Settings saved ✓');
    } catch (err) { showToast(getErrMsg(err, 'Failed to save settings.'), 'error'); }
    finally { setSavingSettings(false); }
  };

  const togglePublish = async () => {
    if (!examId || !exam) return;
    try {
      const updated = await examService.updateExam(examId, { is_published: !exam.is_published });
      setExam(prev => prev ? { ...prev, ...updated } : prev);
      showToast(updated.is_published ? 'Exam published ✓' : 'Exam unpublished.');
    } catch (err) { showToast(getErrMsg(err, 'Failed to update publish state.'), 'error'); }
  };

  const archiveExam = async () => {
    if (!examId || !exam) return;
    if (!(await confirmDialog({
      title: `Archive "${exam.title}"?`,
      message: 'Students will no longer see or start this exam, while all existing attempts remain intact.',
      confirmLabel: 'Archive',
    }))) return;
    try {
      const updated = await examService.archiveExam(examId);
      setExam(prev => prev ? { ...prev, ...updated } : prev);
      showToast('Exam archived.');
    } catch (err) { showToast(getErrMsg(err, 'Failed to archive exam.'), 'error'); }
  };

  const cloneExam = async () => {
    if (!examId || !exam) return;
    try {
      const copy = await examService.cloneExam(examId);
      showToast('Cloned as a new draft — opening…');
      router.push(`/instructor/exams/${copy.id}/edit`);
    } catch (err) { showToast(getErrMsg(err, 'Failed to clone exam.'), 'error'); }
  };

  if (loading) {
    return (
      <InstructorShell activePage="Experiments" title="Edit Exam" subtitle="Loading…">
        <InstructorWorkspaceTabs active="timed-exams" />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#6b7280', fontSize: 13.5, padding: 24 }}>
          <Loader2 size={18} className="spin" /> Loading exam…
        </div>
      </InstructorShell>
    );
  }

  const TABS = [
    { id: 'questions' as const, label: 'Questions', Icon: ListOrdered },
    { id: 'settings' as const, label: 'Settings', Icon: Settings2 },
    { id: 'live' as const, label: 'Live Monitor', Icon: Radio },
    { id: 'results' as const, label: 'Results', Icon: BarChart3 },
  ];

  return (
    <InstructorShell
      activePage="Experiments"
      title={exam?.title || 'Edit Exam'}
      subtitle={`${questions.length} question${questions.length === 1 ? '' : 's'} · ${exam?.is_archived ? 'Archived' : exam?.is_published ? 'Published' : 'Draft'}`}
    >
      <InstructorWorkspaceTabs active="timed-exams" />
      <div className={styles.actionRow} style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
        <button type="button" className={styles.secondaryBtn} onClick={() => router.push('/instructor/exams')}>
          <ArrowLeft size={16} /> Back to Exams
        </button>
        <div className={styles.examEditHeaderActions}>
          <button type="button" className={styles.secondaryBtn} onClick={cloneExam}>
            <Copy size={15} /> Clone Draft
          </button>
          {!exam?.is_archived && (
            <button type="button" className={styles.secondaryBtn} onClick={archiveExam}>
              <Archive size={15} /> Archive
            </button>
          )}
          {!exam?.is_archived && (
            <button type="button" className={exam?.is_published ? styles.secondaryBtn : styles.primaryBtn} onClick={togglePublish}>
              {exam?.is_published ? <><EyeOff size={16} /> Unpublish</> : <><Eye size={16} /> Publish Exam</>}
            </button>
          )}
        </div>
      </div>

      {toast && (
        <div style={{
          background: toast.tone === 'error' ? '#fef2f2' : '#f5f3ff',
          border: `1px solid ${toast.tone === 'error' ? '#fecaca' : '#ddd6fe'}`,
          padding: '11px 16px',
          borderRadius: 12,
          marginBottom: 16,
          color: toast.tone === 'error' ? '#b91c1c' : '#6d28d9',
          fontSize: 13.5,
          fontWeight: 600,
        }}>{toast.msg}</div>
      )}
      {error && (
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', padding: '12px 16px', borderRadius: 12, marginBottom: 16, color: '#b91c1c', fontSize: 13.5, fontWeight: 600 }}>{error}</div>
      )}

      <div className={styles.tabRow}>
        {TABS.map(t => {
          const Icon = t.Icon;
          return (
            <button key={t.id} type="button" className={`${styles.tabChip} ${tab === t.id ? styles.tabChipActive : ''}`} onClick={() => setTab(t.id)}>
              <Icon size={15} /> {t.label}
            </button>
          );
        })}
      </div>

      {/* ══ QUESTIONS ══════════════════════════════════════════════════════ */}
      {tab === 'questions' && (
        <section className={styles.sectionCard}>
          <div className={styles.sectionHeader} style={{ flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h2 className={styles.sectionTitle}>Questions</h2>
              <p className={styles.sectionSub}>
                {exam?.exam_type === 'mcq' ? 'MCQ exam — add multiple-choice questions.'
                  : exam?.exam_type === 'coding' ? 'Coding exam — add docker-graded questions.'
                    : 'Mixed exam — add MCQ and coding questions.'}
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {(exam?.exam_type === 'mcq' || exam?.exam_type === 'mixed') && (
                <button type="button" className={styles.primaryBtn} onClick={() => setDraft(emptyDraft('mcq'))}>
                  <HelpCircle size={15} /> Add MCQ
                </button>
              )}
              {(exam?.exam_type === 'coding' || exam?.exam_type === 'mixed') && (
                <button type="button" className={styles.primaryBtn} onClick={() => setDraft(emptyDraft('coding'))}>
                  <Code2 size={15} /> Add Coding
                </button>
              )}
            </div>
          </div>

          {questions.length === 0 ? (
            <p style={{ color: '#475569', fontSize: 13.5, margin: 0, padding: '20px 0' }}>
              No questions yet. Add your first question above.
            </p>
          ) : (
            <div className={styles.list}>
              {questions.map((q, i) => (
                <div key={q.id} className={styles.listRow} style={{ alignItems: 'flex-start' }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'center' }}>
                    <GripVertical size={16} style={{ color: '#cbd5e1' }} />
                    <span style={{ fontSize: 11, fontWeight: 700, color: '#475569' }}>{i + 1}</span>
                  </div>
                  <div className={styles.rowIcon} style={{ background: q.question_type === 'mcq' ? 'rgba(245,243,255,.9)' : 'rgba(236,253,245,.9)', color: q.question_type === 'mcq' ? '#7c3aed' : '#059669' }}>
                    {q.question_type === 'mcq' ? <HelpCircle size={18} /> : <Code2 size={18} />}
                  </div>
                  <div className={styles.rowBody}>
                    <p className={styles.rowTitle} style={{ whiteSpace: 'pre-wrap' }}>{q.prompt}</p>
                    <p className={styles.rowMeta}>
                      {q.points} point{q.points === 1 ? '' : 's'}
                      {q.question_type === 'mcq'
                        ? ` · ${(q.options || []).length} options · correct: ${String.fromCharCode(65 + Number(q.correct_answer || 0))}`
                        : ` · ${q.language || 'python'} · ${(q.test_cases || []).length} test case${(q.test_cases || []).length === 1 ? '' : 's'}`}
                    </p>
                  </div>
                  <div className={styles.rowSide}>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <button type="button" className={styles.rowAction} onClick={() => move(i, -1)} disabled={i === 0} title="Move up" aria-label="Move question up">↑</button>
                      <button type="button" className={styles.rowAction} onClick={() => move(i, 1)} disabled={i === questions.length - 1} title="Move down" aria-label="Move question down">↓</button>
                      <button type="button" className={styles.rowAction} onClick={() => setDraft(toDraft(q))} aria-label="Edit question"><Pencil size={14} /> Edit</button>
                      <button type="button" className={styles.rowAction} style={{ color: '#b91c1c' }} onClick={() => deleteQuestion(q.id)} title="Delete question" aria-label="Delete question"><Trash2 size={14} /></button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* ══ SETTINGS ═══════════════════════════════════════════════════════ */}
      {tab === 'settings' && exam && (
        <section className={styles.sectionCard} style={{ maxWidth: 760 }}>
          <div className={styles.sectionHeader}>
            <div>
              <h2 className={styles.sectionTitle}>Exam Settings</h2>
              <p className={styles.sectionSub}>Window, timing, weightage, and proctoring configuration</p>
            </div>
            {exam.is_archived
              ? <span className={`${styles.badge} ${styles.amberBadge}`}><Archive size={11} /> Archived</span>
              : exam.is_published
                ? <span className={`${styles.badge} ${styles.greenBadge}`}><CheckCircle2 size={11} /> Published</span>
                : <span className={`${styles.badge} ${styles.slateBadge}`}>Draft</span>}
          </div>

          <div className={styles.formGroup}>
            <label className={styles.formLabel}>Title</label>
            <input className={styles.input} value={settings.title} onChange={e => setSettings(s => ({ ...s, title: e.target.value }))} />
          </div>
          <div className={styles.formGroup}>
            <label className={styles.formLabel}>Description / Instructions</label>
            <textarea className={styles.textarea} value={settings.description} onChange={e => setSettings(s => ({ ...s, description: e.target.value }))} />
          </div>
          <div className={styles.formGroup}>
            <label className={styles.formLabel}>Exam Type</label>
            <select className={styles.select} value={settings.exam_type} onChange={e => setSettings(s => ({ ...s, exam_type: e.target.value as Exam['exam_type'] }))}>
              <option value="mcq">Multiple Choice</option>
              <option value="coding">Coding</option>
              <option value="mixed">Mixed</option>
            </select>
            <span style={{ fontSize: 11.5, color: '#475569' }}>Changing the type controls which question kinds you can add.</span>
          </div>
          <div className={styles.gridTwo}>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Available From</label>
              <input type="datetime-local" className={styles.input} value={settings.available_from} onChange={e => setSettings(s => ({ ...s, available_from: e.target.value }))} />
            </div>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Due At</label>
              <input type="datetime-local" className={styles.input} value={settings.due_at} onChange={e => setSettings(s => ({ ...s, due_at: e.target.value }))} />
            </div>
          </div>
          <div className={styles.gridTwo}>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Duration (minutes)</label>
              <input type="number" min={1} className={styles.input} value={settings.duration_minutes} onChange={e => setSettings(s => ({ ...s, duration_minutes: Math.max(1, Number(e.target.value) || 1) }))} />
            </div>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Grace Window (seconds, 0–300)</label>
              <input
                type="number"
                min={0}
                max={300}
                className={styles.input}
                value={settings.grace_seconds}
                onChange={e => setSettings(s => ({ ...s, grace_seconds: Math.max(0, Math.min(300, Number(e.target.value) || 0)) }))}
              />
            </div>
          </div>
          <div className={styles.gridTwo}>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Max Attempts</label>
              <input type="number" min={1} className={styles.input} value={settings.max_attempts} onChange={e => setSettings(s => ({ ...s, max_attempts: Math.max(1, Number(e.target.value) || 1) }))} />
            </div>
            <div className={styles.formGroup} />
          </div>
          <div className={styles.gridTwo}>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Pass Threshold (%): {settings.pass_threshold}%</label>
              <input type="range" min={0} max={100} step={5} value={settings.pass_threshold} onChange={e => setSettings(s => ({ ...s, pass_threshold: Number(e.target.value) }))} style={{ width: '100%' }} />
            </div>
            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Gradebook Weight (%)</label>
              <input
                type="number"
                min={0}
                max={100}
                step={5}
                className={styles.input}
                value={settings.grade_weight_pct}
                onChange={e => setSettings(s => ({ ...s, grade_weight_pct: Math.max(0, Math.min(100, Number(e.target.value) || 0)) }))}
              />
            </div>
          </div>

          <div style={{ border: '1px solid #e5e7eb', borderRadius: 12, padding: 16, marginBottom: 16 }}>
            <h3 style={{ margin: '0 0 4px', fontSize: 14, fontWeight: 700, color: '#111827' }}>Proctoring</h3>
            <p style={{ margin: '0 0 12px', fontSize: 12.5, color: '#6b7280' }}>
              Applies only to timed exams. Every violation is stored against the attempt and shown
              to you on the Results tab.
            </p>

            <label style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10, fontSize: 13.5, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={settings.proctor_focus_enabled}
                onChange={e => setSettings(s => ({ ...s, proctor_focus_enabled: e.target.checked }))}
                style={{ width: 17, height: 17, accentColor: '#7c3aed' }}
              />
              <span>
                <strong>Focus tracking</strong>
                <span style={{ color: '#6b7280' }}> — record tab switches and focus loss</span>
              </span>
            </label>

            <label style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10, fontSize: 13.5, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={settings.proctor_lockdown_enabled}
                onChange={e => setSettings(s => ({ ...s, proctor_lockdown_enabled: e.target.checked }))}
                style={{ width: 17, height: 17, accentColor: '#7c3aed' }}
              />
              <span>
                <strong>Lockdown</strong>
                <span style={{ color: '#6b7280' }}> — block and record copy, paste and right-click</span>
              </span>
            </label>

            {(settings.proctor_focus_enabled || settings.proctor_lockdown_enabled) && (
              <div className={styles.formGroup} style={{ marginTop: 8, marginBottom: 0 }}>
                <label className={styles.formLabel}>Auto-submit after violations (0 = never)</label>
                <input
                  type="number" min={0} className={styles.input}
                  value={settings.max_violations}
                  onChange={e => setSettings(s => ({ ...s, max_violations: Math.max(0, Number(e.target.value) || 0) }))}
                />
              </div>
            )}
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13.5, color: '#374151', fontWeight: 600, marginBottom: 20, cursor: 'pointer' }}>
            <input type="checkbox" checked={settings.shuffle_questions} onChange={e => setSettings(s => ({ ...s, shuffle_questions: e.target.checked }))} style={{ width: 17, height: 17, accentColor: '#7c3aed' }} />
            Shuffle question order per attempt
          </label>
          <button type="button" className={styles.primaryBtn} onClick={saveSettings} disabled={savingSettings}>
            {savingSettings ? <Loader2 size={16} className="spin" /> : <Save size={16} />} Save Settings
          </button>
        </section>
      )}

      {/* ══ LIVE MONITOR ══════════════════════════════════════════════════ */}
      {tab === 'live' && (
        <section className={styles.sectionCard}>
          <div className={styles.sectionHeader} style={{ flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h2 className={styles.sectionTitle} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Radio size={17} style={{ color: '#059669' }} /> Timed Exam Live Monitor
              </h2>
              <p className={styles.sectionSub}>
                Auto-refreshes every 5 seconds · Grace window: {exam?.grace_seconds ?? 15}s
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 600, color: '#374151', cursor: 'pointer' }}>
                <input type="checkbox" checked={liveOnlyFlagged} onChange={e => setLiveOnlyFlagged(e.target.checked)} />
                Flagged / Attention only
              </label>
              <button type="button" className={styles.secondaryBtn} onClick={() => examId && loadLiveMonitor(examId, false)} disabled={loadingLive}>
                <RefreshCw size={14} /> Refresh
              </button>
              {(liveData?.summary.active_count ?? 0) > 0 && (
                <button
                  type="button"
                  className={styles.primaryBtn}
                  style={{ background: '#dc2626' }}
                  disabled={forcingId === 'ALL'}
                  onClick={() => handleForceSubmit({ all: true }, `all ${liveData?.summary.active_count} active attempt(s)`)}
                >
                  <Send size={14} /> Force Submit All ({liveData?.summary.active_count})
                </button>
              )}
            </div>
          </div>

          {loadingLive && !liveData ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#6b7280', padding: '24px 0' }}>
              <Loader2 size={16} className="spin" /> Loading live exam roster…
            </div>
          ) : liveData ? (
            <>
              <div className={styles.kpiRow} style={{ marginBottom: 18 }}>
                <div className={styles.kpiCard}>
                  <p className={styles.kpiLabel}>Enrolled</p>
                  <p className={styles.kpiValue}>{liveData.summary.total_enrolled}</p>
                  <p className={styles.kpiSub}>{liveData.summary.not_started_count} not started</p>
                </div>
                <div className={styles.kpiCard}>
                  <p className={styles.kpiLabel}>Active Now</p>
                  <p className={styles.kpiValue} style={{ color: '#7c3aed' }}>{liveData.summary.active_count}</p>
                  <p className={styles.kpiSub}>In progress</p>
                </div>
                <div className={styles.kpiCard}>
                  <p className={styles.kpiLabel}>Submitted</p>
                  <p className={styles.kpiValue} style={{ color: '#059669' }}>{liveData.summary.submitted_count}</p>
                  <p className={styles.kpiSub}>{liveData.summary.expired_count} expired</p>
                </div>
                <div className={styles.kpiCard}>
                  <p className={styles.kpiLabel}>Needs Attention</p>
                  <p className={styles.kpiValue} style={{ color: liveData.summary.flagged_count > 0 ? '#dc2626' : '#6b7280' }}>
                    {liveData.summary.flagged_count}
                  </p>
                  <p className={styles.kpiSub}>Violations or grace window</p>
                </div>
              </div>

              {(() => {
                const rows = liveOnlyFlagged ? liveData.students.filter(r => r.needs_attention) : liveData.students;
                if (rows.length === 0) {
                  return (
                    <div style={{ textAlign: 'center', padding: '28px 16px', color: '#6b7280', fontSize: 13.5 }}>
                      {liveOnlyFlagged ? 'No students currently flagged for attention.' : 'No enrolled students found for this subject yet.'}
                    </div>
                  );
                }
                return (
                  <div style={{ overflowX: 'auto' }}>
                    <table className={styles.table}>
                      <thead>
                        <tr>
                          <th>Student</th>
                          <th>Status</th>
                          <th>Progress</th>
                          <th>Time Left</th>
                          <th>Violations</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map(r => {
                          const remMin = r.remaining_seconds != null ? Math.floor(r.remaining_seconds / 60) : null;
                          const remSec = r.remaining_seconds != null ? r.remaining_seconds % 60 : null;
                          return (
                            <tr key={r.student_id} style={r.needs_attention ? { background: '#fef2f2' } : undefined}>
                              <td>
                                <div className={styles.tdStrong}>{r.full_name}</div>
                                <div style={{ fontSize: 11.5, color: '#6b7280' }}>{r.roll_number || r.email}</div>
                              </td>
                              <td>
                                <span className={`${styles.badge} ${
                                  r.status === 'in_progress' ? styles.blueBadge
                                    : r.status === 'submitted' ? styles.greenBadge
                                      : r.status === 'expired' ? styles.amberBadge
                                        : styles.slateBadge
                                }`}>
                                  {r.status.replace('_', ' ')}
                                </span>
                                {r.score != null && r.status !== 'in_progress' && (
                                  <span style={{ marginLeft: 6, fontSize: 12, fontWeight: 700, color: '#374151' }}>{Math.round(r.score)}%</span>
                                )}
                              </td>
                              <td style={{ fontSize: 13, fontWeight: 600 }}>
                                {r.answered_count} / {r.total_questions}
                              </td>
                              <td>
                                {r.status === 'in_progress' ? (
                                  r.in_grace ? (
                                    <span className={`${styles.badge} ${styles.amberBadge}`}>In Grace Window</span>
                                  ) : remMin != null && remSec != null ? (
                                    <span style={{ fontFamily: 'monospace', fontWeight: 700 }}>
                                      {String(remMin).padStart(2, '0')}:{String(remSec).padStart(2, '0')}
                                    </span>
                                  ) : '—'
                                ) : '—'}
                              </td>
                              <td>
                                {r.violations_count > 0 ? (
                                  <span className={`${styles.badge} ${styles.redBadge}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                    <AlertTriangle size={11} /> {r.violations_count}
                                    {r.latest_violation ? ` (${r.latest_violation.event_type.replace(/_/g, ' ')})` : ''}
                                  </span>
                                ) : (
                                  <span style={{ color: '#475569', fontSize: 12 }}>0</span>
                                )}
                              </td>
                              <td>
                                {r.status === 'in_progress' && r.attempt_id ? (
                                  <button
                                    type="button"
                                    className={styles.ghostBtn}
                                    style={{ color: '#b91c1c', borderColor: '#fecaca' }}
                                    disabled={forcingId === r.attempt_id}
                                    onClick={() => handleForceSubmit({ attempt_id: r.attempt_id! }, r.full_name)}
                                  >
                                    {forcingId === r.attempt_id ? 'Submitting…' : 'Force Submit'}
                                  </button>
                                ) : (
                                  <span style={{ color: '#475569', fontSize: 12 }}>—</span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                );
              })()}
            </>
          ) : null}
        </section>
      )}

      {/* ══ RESULTS ════════════════════════════════════════════════════════ */}
      {tab === 'results' && (
        <section className={styles.tableCard}>
          <div className={styles.sectionHeader}>
            <div>
              <h2 className={styles.sectionTitle}>Student Results</h2>
              <p className={styles.sectionSub}>
                {studentResults.length} student{studentResults.length === 1 ? '' : 's'}
                {' · best score shown; expand for every attempt, answer, coding test case, and violation'}
              </p>
            </div>
          </div>
          {loadingAttempts ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#6b7280', fontSize: 13.5, padding: 20 }}><Loader2 size={16} className="spin" /> Loading results…</div>
          ) : resultsError ? (
            <div style={{ background: '#fef2f2', border: '1px solid #fecaca', padding: '12px 16px', borderRadius: 12, color: '#b91c1c', fontSize: 13.5, fontWeight: 600 }}>
              {resultsError}
            </div>
          ) : studentResults.length === 0 ? (
            <p style={{ color: '#475569', fontSize: 13.5, margin: 0, padding: '16px 0' }}>No attempts yet.</p>
          ) : (
            <>
              <div className={styles.desktopTableView} style={{ overflowX: 'auto' }}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Student</th>
                      <th>Attempts</th>
                      <th>Best Score</th>
                      <th>Result</th>
                      <th>Violations</th>
                      <th>Last Activity</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {studentResults.map(st => (
                      <Fragment key={st.student_id}>
                        <tr>
                          <td>
                            <span className={styles.tdStrong}>{st.student_name}</span><br />
                            <span style={{ fontSize: 11.5, color: '#475569' }}>{st.student_email}</span>
                          </td>
                          <td>
                            {st.attempts_used} / {exam?.max_attempts ?? '—'}
                            {st.attempts_count > st.attempts_used && (
                              <span style={{ fontSize: 11, color: '#475569' }}> ({st.attempts_count} total)</span>
                            )}
                          </td>
                          <td>
                            {st.best_score != null
                              ? <span className={styles.tdStrong}>{Math.round(st.best_score)}%</span>
                              : <span style={{ color: '#475569' }}>—</span>}
                          </td>
                          <td>
                            {st.best_score == null
                              ? <span className={`${styles.badge} ${styles.blueBadge}`}>{st.latest_status}</span>
                              : st.best_passed
                                ? <span className={`${styles.badge} ${styles.greenBadge}`}>Passed</span>
                                : <span className={`${styles.badge} ${styles.redBadge}`}>Failed</span>}
                          </td>
                          <td>
                            {st.violation_count > 0
                              ? <span className={`${styles.badge} ${styles.redBadge}`} title="Proctoring violations across attempts">{st.violation_count}</span>
                              : <span style={{ color: '#475569', fontSize: 12 }}>none</span>}
                          </td>
                          <td>{fmtDateTime(st.latest_submitted_at)}</td>
                          <td>
                            <button
                              type="button"
                              className={styles.ghostBtn}
                              onClick={() => { setOpenStudent(openStudent === st.student_id ? null : st.student_id); setOpenAttempt(null); }}
                            >
                              {openStudent === st.student_id ? 'Hide' : `View attempts (${st.attempts_count})`}
                            </button>
                          </td>
                        </tr>

                        {openStudent === st.student_id && st.attempts.map((a, idx) => {
                          const canInspect = (a.answers?.length ?? 0) > 0 || (a.violations?.length ?? 0) > 0;
                          return (
                            <Fragment key={a.attempt_id}>
                              <tr style={{ background: '#fbfaff' }}>
                                <td style={{ paddingLeft: 28 }}>
                                  <span style={{ fontWeight: 700, color: '#4c1d95' }}>Attempt {st.attempts.length - idx}</span>
                                  <br />
                                  <span className={`${styles.badge} ${a.status === 'submitted' ? styles.greenBadge : a.status === 'expired' ? styles.amberBadge : styles.blueBadge}`}>{a.status}</span>
                                </td>
                                <td style={{ fontSize: 12, color: '#6b7280' }}>
                                  {a.answered_count ?? a.answers?.length ?? 0} answered
                                </td>
                                <td>
                                  <span style={{ fontWeight: 700 }}>{Math.round(a.score ?? 0)}%</span>
                                  <br />
                                  <span style={{ fontSize: 11.5, color: '#475569' }}>{a.total_points ?? 0} / {a.max_points ?? 0} pts</span>
                                </td>
                                <td>
                                  {a.status === 'in_progress'
                                    ? <span className={`${styles.badge} ${styles.blueBadge}`}>In progress</span>
                                    : a.passed
                                      ? <span className={`${styles.badge} ${styles.greenBadge}`}>Passed</span>
                                      : <span className={`${styles.badge} ${styles.redBadge}`}>Failed</span>}
                                </td>
                                <td>
                                  {(a.violation_count ?? 0) > 0
                                    ? <span style={{ color: '#b91c1c', fontWeight: 700, fontSize: 12.5 }}>{a.violation_count}</span>
                                    : <span style={{ color: '#475569', fontSize: 12 }}>—</span>}
                                </td>
                                <td>{fmtDateTime(a.submitted_at || a.started_at)}</td>
                                <td>
                                  {canInspect && (
                                    <button
                                      type="button"
                                      className={styles.ghostBtn}
                                      onClick={() => setOpenAttempt(openAttempt === a.attempt_id ? null : a.attempt_id)}
                                    >
                                      {openAttempt === a.attempt_id
                                        ? 'Hide'
                                        : (a.answers?.length ?? 0) > 0
                                          ? `Answers (${a.answers!.length})`
                                          : `Violations (${a.violations!.length})`}
                                    </button>
                                  )}
                                </td>
                              </tr>

                              {openAttempt === a.attempt_id && canInspect && (
                                <tr>
                                  <td colSpan={7} style={{ background: '#faf9ff', padding: '12px 18px 18px' }}>
                                    <AttemptDetailBlock attempt={a} />
                                  </td>
                                </tr>
                              )}
                            </Fragment>
                          );
                        })}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile Card Feed */}
              <div className={styles.mobileStudentCards}>
                {studentResults.map(st => {
                  const passed = st.best_passed;
                  const statusCls = st.best_score == null ? styles.blueBadge : passed ? styles.greenBadge : styles.redBadge;
                  const statusText = st.best_score == null ? st.latest_status : passed ? 'Passed' : 'Failed';
                  return (
                    <div key={st.student_id} className={styles.mobileCard}>
                      <div className={styles.mobileCardHeader}>
                        <div>
                          <div style={{ fontSize: 14.5, fontWeight: 800, color: '#0f172a' }}>{st.student_name}</div>
                          <div style={{ fontSize: 11.5, color: '#64748b' }}>{st.student_email}</div>
                        </div>
                        <span className={`${styles.badge} ${statusCls}`}>{statusText}</span>
                      </div>

                      <div className={styles.mobileCardBody}>
                        <div className={styles.mobileCardStat}>
                          <span className={styles.mobileCardStatLabel}>Best Score</span>
                          <span className={styles.mobileCardStatValue} style={{ color: st.best_score == null ? '#64748b' : passed ? '#16a34a' : '#dc2626' }}>
                            {st.best_score != null ? `${Math.round(st.best_score)}%` : '—'}
                          </span>
                        </div>
                        <div className={styles.mobileCardStat}>
                          <span className={styles.mobileCardStatLabel}>Attempts</span>
                          <span className={styles.mobileCardStatValue}>
                            {st.attempts_used} / {exam?.max_attempts ?? '—'}
                          </span>
                        </div>
                        <div className={styles.mobileCardStat}>
                          <span className={styles.mobileCardStatLabel}>Violations</span>
                          <span className={styles.mobileCardStatValue} style={{ color: st.violation_count > 0 ? '#dc2626' : '#64748b' }}>
                            {st.violation_count}
                          </span>
                        </div>
                      </div>

                      <div className={styles.mobileCardActions}>
                        <button
                          type="button"
                          className={styles.ghostBtn}
                          style={{ width: '100%', minHeight: 44, borderRadius: 10, fontSize: 13, fontWeight: 700, border: '1px solid #e2e8f0' }}
                          onClick={() => { setOpenStudent(openStudent === st.student_id ? null : st.student_id); setOpenAttempt(null); }}
                        >
                          {openStudent === st.student_id ? 'Hide Attempts' : `View Attempts (${st.attempts_count}) →`}
                        </button>
                      </div>

                      {openStudent === st.student_id && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 8, borderTop: '1px dashed #e2e8f0', paddingTop: 10 }}>
                          {st.attempts.map((a, idx) => {
                            const canInspect = (a.answers?.length ?? 0) > 0 || (a.violations?.length ?? 0) > 0;
                            return (
                              <div key={a.attempt_id} style={{ background: '#f8fafc', borderRadius: 12, padding: 12, border: '1px solid #e2e8f0' }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                                  <span style={{ fontWeight: 800, fontSize: 13, color: '#4c1d95' }}>Attempt {st.attempts.length - idx}</span>
                                  <span className={`${styles.badge} ${a.status === 'in_progress' ? styles.blueBadge : a.passed ? styles.greenBadge : styles.redBadge}`}>
                                    {a.status === 'in_progress' ? 'In progress' : `${Math.round(a.score ?? 0)}%`}
                                  </span>
                                </div>
                                <div style={{ fontSize: 11.5, color: '#64748b', marginBottom: 6 }}>
                                  {a.submitted_at ? `Submitted: ${fmtDateTime(a.submitted_at)}` : `Started: ${fmtDateTime(a.started_at)}`} · {a.total_points ?? 0}/{a.max_points ?? 0} pts
                                  {(a.violation_count ?? 0) > 0 ? ` · ${a.violation_count} violation${a.violation_count === 1 ? '' : 's'}` : ''}
                                </div>
                                {canInspect && (
                                  <button
                                    type="button"
                                    className={styles.ghostBtn}
                                    style={{ fontSize: 12, padding: '6px 10px', marginTop: 4 }}
                                    onClick={() => setOpenAttempt(openAttempt === a.attempt_id ? null : a.attempt_id)}
                                  >
                                    {openAttempt === a.attempt_id
                                      ? 'Hide details'
                                      : (a.answers?.length ?? 0) > 0
                                        ? `Inspect ${a.answers!.length} answers`
                                        : `Inspect ${a.violations!.length} violations`}
                                  </button>
                                )}
                                {openAttempt === a.attempt_id && canInspect && (
                                  <div style={{ marginTop: 10, paddingTop: 10, borderTop: '1px solid #e2e8f0' }}>
                                    <AttemptDetailBlock attempt={a} />
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </section>
      )}

      {/* ══ QUESTION EDITOR MODAL ══════════════════════════════════════════ */}
      {draft && (
        <div className={styles.modalOverlay} onClick={() => !savingQ && setDraft(null)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" aria-label="Question Editor" onClick={e => e.stopPropagation()} style={{ maxWidth: 720 }}>
            <div className={styles.modalHeader}>
              <h3 className={styles.modalTitle}>
                {draft.id ? 'Edit' : 'Add'} {draft.question_type === 'mcq' ? 'MCQ' : 'Coding'} Question
              </h3>
              <button type="button" className={styles.closeBtn} disabled={savingQ} onClick={() => { if (!savingQ) setDraft(null); }}><X size={17} /></button>
            </div>

            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Prompt *</label>
              <textarea className={styles.textarea} value={draft.prompt} onChange={e => setDraft(d => d ? { ...d, prompt: e.target.value } : d)} placeholder="Write the question…" />
            </div>

            <div className={styles.gridTwo}>
              <div className={styles.formGroup}>
                <label className={styles.formLabel}>Points</label>
                <input type="number" min={0} step={0.5} className={styles.input} value={draft.points} onChange={e => setDraft(d => d ? { ...d, points: Number(e.target.value) || 0 } : d)} />
              </div>
              {draft.question_type === 'coding' && (
                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>Language</label>
                  <select className={styles.select} value={draft.language} onChange={e => setDraft(d => d ? { ...d, language: e.target.value } : d)}>
                    {CODE_LANGS.map(l => <option key={l} value={l}>{l}</option>)}
                  </select>
                </div>
              )}
            </div>

            {draft.question_type === 'mcq' ? (
              <div className={styles.formGroup}>
                <label className={styles.formLabel}>Options (select the correct one)</label>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {draft.options.map((opt, i) => (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <input type="radio" name="correct" checked={draft.correct_answer === String(i)}
                        onChange={() => setDraft(d => d ? { ...d, correct_answer: String(i) } : d)}
                        title="Mark as correct" style={{ width: 17, height: 17, cursor: 'pointer', accentColor: '#7c3aed' }} />
                      <span style={{ fontWeight: 700, color: '#7c3aed', width: 16 }}>{String.fromCharCode(65 + i)}</span>
                      <input className={styles.input} value={opt} placeholder={`Option ${String.fromCharCode(65 + i)}`}
                        onChange={e => setDraft(d => {
                          if (!d) return d;
                          const options = [...d.options]; options[i] = e.target.value; return { ...d, options };
                        })} />
                    </div>
                  ))}
                </div>
                <button type="button" className={styles.ghostBtn} style={{ marginTop: 8 }}
                  onClick={() => setDraft(d => d ? { ...d, options: [...d.options, ''] } : d)} disabled={draft.options.length >= 6}>
                  <Plus size={14} /> Add Option
                </button>
              </div>
            ) : (
              <>
                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>Starter Code</label>
                  <textarea value={draft.starter_code} onChange={e => setDraft(d => d ? { ...d, starter_code: e.target.value } : d)}
                    spellCheck={false}
                    style={{ width: '100%', minHeight: 140, fontFamily: "'JetBrains Mono', monospace", fontSize: 13, padding: 14, borderRadius: 12, background: '#201b2e', color: '#e9d5ff', border: '1px solid #3b2f52', outline: 'none', lineHeight: 1.55, resize: 'vertical' }}
                    placeholder="# Code the student starts with" />
                </div>
                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>Test Cases (input → expected output)</label>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {draft.test_cases.map((tc, i) => (
                      <div key={i} style={{ border: '1px solid #e5e7eb', borderRadius: 12, padding: 12, background: 'rgba(255,255,255,.6)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                          <span style={{ fontSize: 12, fontWeight: 700, color: '#6b7280' }}>Case {i + 1}</span>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                            <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11.5, color: '#6b7280', cursor: 'pointer' }}>
                              <input type="checkbox" checked={!!tc.hidden} style={{ accentColor: '#7c3aed' }}
                                onChange={e => setDraft(d => {
                                  if (!d) return d;
                                  const test_cases = [...d.test_cases]; test_cases[i] = { ...tc, hidden: e.target.checked }; return { ...d, test_cases };
                                })} /> Hidden
                            </label>
                            <input type="number" min={1} value={tc.weight ?? 1} title="Weight"
                              onChange={e => setDraft(d => {
                                if (!d) return d;
                                const test_cases = [...d.test_cases]; test_cases[i] = { ...tc, weight: Number(e.target.value) || 1 }; return { ...d, test_cases };
                              })}
                              style={{ width: 56, padding: '4px 6px', borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 12 }} />
                            <button type="button" onClick={() => setDraft(d => {
                              if (!d) return d;
                              const test_cases = d.test_cases.filter((_, k) => k !== i);
                              return { ...d, test_cases: test_cases.length ? test_cases : [{ input: '', expected: '', hidden: false, weight: 1 }] };
                            })} style={{ background: 'none', border: 'none', color: '#b91c1c', cursor: 'pointer' }}><Trash2 size={14} /></button>
                          </div>
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                          <textarea value={tc.input} placeholder="Input (stdin)" onChange={e => setDraft(d => {
                            if (!d) return d;
                            const test_cases = [...d.test_cases]; test_cases[i] = { ...tc, input: e.target.value }; return { ...d, test_cases };
                          })} style={{ minHeight: 60, fontFamily: "'JetBrains Mono', monospace", fontSize: 12, padding: 8, borderRadius: 8, border: '1px solid #e5e7eb', resize: 'vertical' }} />
                          <textarea value={tc.expected} placeholder="Expected output" onChange={e => setDraft(d => {
                            if (!d) return d;
                            const test_cases = [...d.test_cases]; test_cases[i] = { ...tc, expected: e.target.value }; return { ...d, test_cases };
                          })} style={{ minHeight: 60, fontFamily: "'JetBrains Mono', monospace", fontSize: 12, padding: 8, borderRadius: 8, border: '1px solid #e5e7eb', resize: 'vertical' }} />
                        </div>
                      </div>
                    ))}
                  </div>
                  <button type="button" className={styles.ghostBtn} style={{ marginTop: 8 }}
                    onClick={() => setDraft(d => d ? { ...d, test_cases: [...d.test_cases, { input: '', expected: '', hidden: false, weight: 1 }] } : d)}>
                    <Plus size={14} /> Add Test Case
                  </button>
                </div>
              </>
            )}

            <div className={styles.formGroup}>
              <label className={styles.formLabel}>Explanation (shown to students after submission)</label>
              <textarea className={styles.textarea} value={draft.explanation} onChange={e => setDraft(d => d ? { ...d, explanation: e.target.value } : d)} />
            </div>

            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
              <button type="button" className={styles.secondaryBtn} onClick={() => setDraft(null)} disabled={savingQ}>Cancel</button>
              <button type="button" className={styles.primaryBtn} onClick={saveQuestion} disabled={savingQ}>
                {savingQ ? <Loader2 size={16} className="spin" /> : <Save size={16} />} {draft.id ? 'Save Changes' : 'Add Question'}
              </button>
            </div>
          </div>
        </div>
      )}
    </InstructorShell>
  );
}
