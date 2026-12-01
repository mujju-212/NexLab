'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  AlertTriangle, ArrowLeft, Check, CheckCircle2, ChevronLeft, ChevronRight,
  Code2, Eye, HelpCircle, Loader2, Play, Send, Terminal, Timer, XCircle,
} from 'lucide-react';
import CodeEditor from '@/components/editor/code-editor';
import StudentShell from '@/components/layout/StudentShell';
import styles from '../../exams.module.css';
import {
  examService, type Exam, type ExamQuestion, type ExamAttempt, type ProctorConfig,
} from '@/services/exam.service';
import { useServerCountdown } from '@/lib/countdown';
import {
  clearLocalExamDraft,
  loadLocalExamDraft,
  markLocalExamDraftSynced,
  saveLocalExamDraft,
  shouldRestoreLocalDraft,
} from '@/lib/exam-offline-queue';

type Answers = Record<string, unknown>;

export default function TakeExamPage({ params }: { params: Promise<{ examId: string }> }) {
  const router = useRouter();
  const [examId, setExamId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [proctor, setProctor] = useState<ProctorConfig | null>(null);
  const [violationCount, setViolationCount] = useState(0);
  const [violationNotice, setViolationNotice] = useState<string | null>(null);

  const [attempt, setAttempt] = useState<ExamAttempt | null>(null);
  const [exam, setExam] = useState<Exam | null>(null);
  const [questions, setQuestions] = useState<ExamQuestion[]>([]);
  const [answers, setAnswers] = useState<Answers>({});
  const [current, setCurrent] = useState(0);
  const [expiresAt, setExpiresAt] = useState<string | null>(null);
  const [serverNow, setServerNow] = useState<string>(new Date().toISOString());
  const [graceSeconds, setGraceSeconds] = useState<number>(15);

  const [submitting, setSubmitting] = useState(false);
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'offline'>('idle');
  const [confirmOpen, setConfirmOpen] = useState(false);

  // Coding execution states
  const [runningQuestionId, setRunningQuestionId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, Array<{
    index: number;
    input: string;
    expected: string | null;
    actual: string;
    stderr: string;
    compile_output?: string;
    passed: boolean;
    status: string;
    time_ms?: number;
    memory_kb?: number;
  }>>>({});
  const [runError, setRunError] = useState<Record<string, string>>({});

  // Refs keep the latest values available to timers/effects without re-firing them.
  const answersRef = useRef<Answers>({});
  const attemptRef = useRef<ExamAttempt | null>(null);
  const dirtyRef = useRef(false);
  const editVersionRef = useRef(0);
  const submittedRef = useRef(false);

  // ── Start (or resume) the attempt ────────────────────────────────────────
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const { examId: id } = await params;
      if (cancelled) return;
      setExamId(id);
      try {
        const res = await examService.startExam(id);
        if (cancelled) return;
        const init: Answers = { ...(res.answers || {}) };
        // Seed coding answers with starter code so a submit without edits still runs it.
        for (const q of res.questions) {
          if (q.question_type === 'coding' && init[q.id] == null) init[q.id] = q.starter_code ?? '';
        }
        const localDraft = loadLocalExamDraft<Answers>(id, res.attempt.id);
        if (shouldRestoreLocalDraft(localDraft, (res.attempt as any).updated_at || res.attempt.started_at)) {
          Object.assign(init, localDraft!.answers);
          dirtyRef.current = true;
        }
        answersRef.current = init;
        attemptRef.current = res.attempt;
        setAttempt(res.attempt);
        setExam(res.exam);
        setQuestions(res.questions);
        setAnswers(init);
        setExpiresAt(res.expires_at);
        setServerNow(res.server_now);
        setGraceSeconds(res.grace_seconds ?? res.exam.grace_seconds ?? 15);
        setProctor(res.proctor ?? null);
        setViolationCount(res.violations?.total ?? 0);
      } catch (e) {
        if (!cancelled) {
          const msg = (e as { response?: { data?: { error?: string } } })?.response?.data?.error;
          setError(msg || 'Could not start this exam.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [params]);

  const cd = useServerCountdown(expiresAt, serverNow, graceSeconds);

  const setAnswer = useCallback((qid: string, value: unknown) => {
    const next = { ...answersRef.current, [qid]: value };
    answersRef.current = next;
    editVersionRef.current += 1;
    dirtyRef.current = true;
    setAnswers(next);
    if (examId && attemptRef.current?.id) {
      saveLocalExamDraft(examId, attemptRef.current.id, next, true);
    }
  }, [examId]);

  // ── Debounced auto-save (1.2s after the last edit) ───────────────────────
  useEffect(() => {
    if (!attempt || submitting || submittedRef.current || cd.expired || !dirtyRef.current) return;
    setSaveState('saving');
    const t = setTimeout(() => {
      if (submittedRef.current || cd.expired) return;
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        saveLocalExamDraft(examId!, attempt.id, answersRef.current, true);
        setSaveState('offline');
        return;
      }
      const version = editVersionRef.current;
      const snapshot = { ...answersRef.current };
      examService.saveAttempt(examId!, attempt.id, snapshot)
        .then(() => {
          if (editVersionRef.current === version) {
            setSaveState('saved');
            dirtyRef.current = false;
            markLocalExamDraftSynced(examId!, attempt.id, snapshot);
          }
        })
        .catch((err: unknown) => {
          const res = (err as { response?: { status?: number; data?: { error?: string } } })?.response;
          if (!res) {
            saveLocalExamDraft(examId!, attempt.id, answersRef.current, true);
            setSaveState('offline');
            return;
          }
          setSaveState('idle');
          // 403 = the attempt clock has run out or attempt is finalized. Lock editing
          // and navigate to the result page instead of letting the student keep typing.
          if (res?.status === 403) {
            submittedRef.current = true;
            dirtyRef.current = false;
            clearLocalExamDraft(examId!, attempt.id);
            setError(res.data?.error || 'Time is up for this attempt.');
            router.replace(`/student/exams/${examId}/result`);
          }
        });
    }, 1200);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [answers, attempt, submitting]);

  // ── Flush locally buffered exam draft immediately when network reconnects ──
  useEffect(() => {
    if (!attempt || !examId) return;
    const handleOnline = () => {
      if (submittedRef.current || cd.expired || !dirtyRef.current) return;
      setSaveState('saving');
      const version = editVersionRef.current;
      const snapshot = { ...answersRef.current };
      examService.saveAttempt(examId, attempt.id, snapshot)
        .then(() => {
          if (editVersionRef.current === version) {
            setSaveState('saved');
            dirtyRef.current = false;
            markLocalExamDraftSynced(examId, attempt.id, snapshot);
          }
        })
        .catch(() => {
          setSaveState('offline');
        });
    };
    const handleOffline = () => {
      if (dirtyRef.current) {
        saveLocalExamDraft(examId, attempt.id, answersRef.current, true);
      }
      setSaveState('offline');
    };
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, [attempt, examId, cd.expired]);

  const doSubmit = useCallback(async () => {
    if (!attempt || !examId || submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    setConfirmOpen(false);
    try {
      // Flush any pending edits, then submit the full answer set.
      await examService.submitAttempt(examId, attempt.id, answersRef.current);
      clearLocalExamDraft(examId, attempt.id);
      router.replace(`/student/exams/${examId}/result`);
    } catch (e) {
      const msg = (e as { response?: { data?: { error?: string } } })?.response?.data?.error;
      submittedRef.current = false;
      setSubmitting(false);
      setError(msg || 'Submission failed. Please try again.');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt, examId, router]);

  // ── Proctoring: report focus/lockdown violations while the exam is live ──
  // The server decides what counts; this only reports what it asked to watch.
  useEffect(() => {
    if (!proctor || !attempt || !examId) return;
    if (!proctor.focus_enabled && !proctor.lockdown_enabled) return;
    if (submitting || submittedRef.current) return;

    const report = (eventType: string, detail?: string) => {
      if (submittedRef.current) return;
      examService.recordViolation(examId, attempt.id, eventType, detail)
        .then(res => {
          setViolationCount(res.violations.total);
          const remaining = res.remaining_before_auto_submit;
          setViolationNotice(
            res.auto_submitted
              ? 'Too many proctoring violations — your exam has been submitted automatically.'
              : remaining != null && remaining <= 2
                ? `Proctoring warning: ${res.violations.total} violation(s) recorded. ${remaining} more and your exam is submitted automatically.`
                : `${res.violations.total} proctoring violation(s) recorded. Your instructor can see these.`,
          );
          if (res.auto_submitted) {
            submittedRef.current = true;
            clearLocalExamDraft(examId, attempt.id);
            router.replace(`/student/exams/${examId}/result`);
          }
        })
        .catch((err: unknown) => {
          const resp = (err as { response?: { status?: number; data?: { finalized?: boolean } } })?.response;
          if (resp?.status === 409 || resp?.data?.finalized) {
            submittedRef.current = true;
            clearLocalExamDraft(examId, attempt.id);
            setViolationNotice('This exam attempt has already been submitted.');
            router.replace(`/student/exams/${examId}/result`);
          }
        });
    };

    let lastFocusEventAt = 0;
    const onVisibility = () => {
      if (!document.hidden) return;
      const now = Date.now();
      if (now - lastFocusEventAt < 1500) return;
      lastFocusEventAt = now;
      report('tab_switch', 'tab hidden during exam');
    };
    const onBlur = () => {
      const now = Date.now();
      if (now - lastFocusEventAt < 1500) return;
      lastFocusEventAt = now;
      report('focus_lost', 'window lost focus');
    };
    const onFullscreen = () => {
      if (!document.fullscreenElement) report('fullscreen_exit', 'left fullscreen');
    };
    const onCopy = (e: ClipboardEvent) => {
      if (!proctor.lockdown_enabled) return;
      e.preventDefault();
      report('copy', 'copy attempted');
    };
    const onCut = (e: ClipboardEvent) => {
      if (!proctor.lockdown_enabled) return;
      e.preventDefault();
      report('copy', 'cut attempted');
    };
    const onPaste = (e: ClipboardEvent) => {
      if (!proctor.lockdown_enabled) return;
      e.preventDefault();
      report('paste', 'paste attempted');
    };
    const onContextMenu = (e: MouseEvent) => {
      if (!proctor.lockdown_enabled) return;
      e.preventDefault();
      report('context_menu', 'right-click attempted');
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (!proctor.lockdown_enabled) return;
      const key = e.key.toLowerCase();
      const isDevTools =
        e.key === 'F12' ||
        ((e.ctrlKey || e.metaKey) && e.shiftKey && (key === 'i' || key === 'j' || key === 'c')) ||
        ((e.ctrlKey || e.metaKey) && key === 'u');
      if (isDevTools) {
        e.preventDefault();
        report('devtools', `blocked shortcut ${e.key}`);
      }
    };
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('blur', onBlur);
    document.addEventListener('fullscreenchange', onFullscreen);
    document.addEventListener('copy', onCopy);
    document.addEventListener('cut', onCut);
    document.addEventListener('paste', onPaste);
    document.addEventListener('contextmenu', onContextMenu);
    window.addEventListener('keydown', onKeyDown);

    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('blur', onBlur);
      document.removeEventListener('fullscreenchange', onFullscreen);
      document.removeEventListener('copy', onCopy);
      document.removeEventListener('cut', onCut);
      document.removeEventListener('paste', onPaste);
      document.removeEventListener('contextmenu', onContextMenu);
      window.removeEventListener('keydown', onKeyDown);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proctor, attempt, examId, submitting, router]);

  // ── Accidental tab-close / reload guard for ALL live attempts ────────────
  useEffect(() => {
    if (!attempt || submitting || submittedRef.current) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (submittedRef.current) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [attempt, submitting]);

  // ── Auto-submit when the countdown hits zero ─────────────────────────────
  useEffect(() => {
    if (cd.ready && cd.expired && attempt && expiresAt && !submittedRef.current && !submitting) {
      doSubmit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cd.ready, cd.expired, attempt, expiresAt, submitting]);

  const isAnswered = useCallback((qq: ExamQuestion): boolean => {
    const a = answers[qq.id];
    if (qq.question_type === 'mcq') return a != null && a !== '';
    const code = typeof a === 'string' ? a : '';
    const starter = qq.starter_code ?? '';
    return code.trim().length > 0 && code !== starter;
  }, [answers]);

  const handleRunSampleTests = async (q: ExamQuestion) => {
    if (!examId) return;
    const currentCode = typeof answers[q.id] === 'string' ? (answers[q.id] as string) : (q.starter_code ?? '');
    if (!currentCode.trim()) {
      setRunError(prev => ({ ...prev, [q.id]: 'Please write some code before testing.' }));
      return;
    }
    setRunningQuestionId(q.id);
    setRunError(prev => ({ ...prev, [q.id]: '' }));

    try {
      const res = await examService.runCode(examId, {
        question_id: q.id,
        code: currentCode,
        language: q.language || 'python',
      });
      setTestResults(prev => ({ ...prev, [q.id]: res.results }));
    } catch (err: any) {
      setRunError(prev => ({ ...prev, [q.id]: err?.response?.data?.error || err?.message || 'Execution error.' }));
    } finally {
      setRunningQuestionId(null);
    }
  };

  if (loading) {
    return (
      <StudentShell activePage="Exams" title="Exam" subtitle="Starting your attempt…">
        <div className={styles.loadingBox}><Loader2 size={20} className={styles.spinner} /> Starting exam…</div>
      </StudentShell>
    );
  }

  if (error && !attempt) {
    return (
      <StudentShell activePage="Exams" title="Exam" subtitle="Unable to start">
        <div role="alert" className={styles.errorBox}><AlertTriangle size={15} style={{ verticalAlign: -2, marginRight: 6 }} />{error}</div>
        <button type="button" className={styles.secondaryBtn}
          onClick={() => router.push(examId ? `/student/exams/${examId}` : '/student/exams')}>
          <ArrowLeft size={16} /> Back
        </button>
      </StudentShell>
    );
  }

  const q = questions[current];
  const answeredCount = questions.filter(isAnswered).length;

  return (
    <StudentShell activePage="Exams" chrome={false} hideAgent>
      {error && <div role="alert" className={styles.errorBox}><AlertTriangle size={15} style={{ verticalAlign: -2, marginRight: 6 }} />{error}</div>}

      {/* Proctoring: the student is told, in advance and as it happens. */}
      {proctor && (proctor.focus_enabled || proctor.lockdown_enabled) && (
        <div
          role={violationCount > 0 ? 'alert' : 'status'}
          className={`${styles.proctorBanner} ${violationCount > 0 ? styles.proctorBannerAlert : ''}`}
        >
          <span className={styles.proctorIcon}>
            {violationCount > 0 ? <AlertTriangle size={16} /> : <Eye size={16} />}
          </span>
          <span>
            {violationNotice
              ?? `This exam is proctored${proctor.focus_enabled ? ' — leaving this tab or losing focus is recorded' : ''}${proctor.lockdown_enabled ? '; copy, paste and right-click are blocked' : ''}.`}
            {proctor.max_violations > 0 && violationCount === 0 && (
              <strong> Auto-submit after {proctor.max_violations} violations.</strong>
            )}
          </span>
          {violationCount > 0 && (
            <strong className={styles.proctorCount}>
              {violationCount} violation{violationCount === 1 ? '' : 's'}
              {proctor.max_violations > 0 ? ` / ${proctor.max_violations}` : ''}
            </strong>
          )}
        </div>
      )}

      {/* Header: progress + live countdown + submit */}
      <div className={styles.takeHeader}>
        <div style={{ minWidth: 0 }}>
          <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: '#111827', letterSpacing: '-.02em' }}>
            {exam?.title}
          </h2>
          <p style={{ margin: '5px 0 0', fontSize: 12.5, color: '#6b7280' }}>
            Question {questions.length ? current + 1 : 0} of {questions.length} · {answeredCount} answered
            {saveState === 'saving' && <span style={{ color: '#b45309' }}> · Saving…</span>}
            {saveState === 'saved' && <span className={styles.savedStatus}><Check size={12} /> Saved</span>}
            {saveState === 'offline' && <span style={{ color: '#b91c1c', fontWeight: 600 }}> · Offline — saved locally</span>}
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <span className={`${styles.countdownPill} ${cd.warn || cd.inGrace ? styles.countdownWarn : ''} ${cd.expired ? styles.countdownExpired : ''}`}>
            <Timer size={16} /> {cd.inGrace ? `Grace ${cd.graceLabel}` : cd.label}
          </span>
          {proctor?.lockdown_enabled && (
            <button
              type="button"
              className={styles.secondaryBtn}
              onClick={() => { document.documentElement.requestFullscreen?.().catch(() => {}); }}
            >
              Enter Fullscreen
            </button>
          )}
          <button type="button" className={styles.primaryBtn} onClick={() => setConfirmOpen(true)} disabled={submitting}>
            {submitting ? <Loader2 size={16} className={styles.spinner} /> : <Send size={16} />} Submit
          </button>
        </div>
      </div>

      <div className={styles.takeLayout}>
        {/* Question navigator */}
        <aside className={styles.navPanel}>
          <p className={styles.navTitle}>Questions</p>
          <div className={styles.navGrid}>
            {questions.map((qq, i) => (
              <button key={qq.id} type="button"
                aria-label={`Go to question ${i + 1}${isAnswered(qq) ? ' (answered)' : ''}`}
                aria-current={i === current ? 'step' : undefined}
                className={`${styles.navDot} ${i === current ? styles.navActive : isAnswered(qq) ? styles.navAnswered : ''}`}
                onClick={() => setCurrent(i)}>
                {i + 1}
              </button>
            ))}
          </div>
          <div style={{ marginTop: 16, fontSize: 11.5, color: 'var(--text-3)', lineHeight: 1.7 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <span style={{ width: 12, height: 12, borderRadius: 4, background: 'var(--success-pale)', border: '1.5px solid color-mix(in srgb, var(--success) 40%, transparent)' }} /> Answered
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <span style={{ width: 12, height: 12, borderRadius: 4, background: 'var(--surface-elevated)', border: '1.5px solid var(--border-default)' }} /> Not answered
            </div>
          </div>
        </aside>

        {/* Active question */}
        <section className={styles.questionCard}>
          {!q ? (
            <p style={{ margin: 0, color: 'var(--text-3)', fontSize: 14, textAlign: 'center', padding: '20px 0' }}>
              This exam has no questions. You can submit to finish.
            </p>
          ) : (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14, flexWrap: 'wrap' }}>
                <span className={`${styles.badge} ${q.question_type === 'mcq' ? styles.blueBadge : styles.greenBadge}`}>
                  {q.question_type === 'mcq' ? <HelpCircle size={11} /> : <Code2 size={11} />}
                  {q.question_type === 'mcq' ? 'Multiple Choice' : `Coding · ${q.language || 'python'}`}
                </span>
                <span style={{ fontSize: 12, color: 'var(--text-3)', fontWeight: 600 }}>
                  {q.points} point{q.points === 1 ? '' : 's'}
                </span>
              </div>

              <p className={styles.qPrompt}>{q.prompt}</p>

              {q.question_type === 'mcq' ? (
                <div className={styles.mcqOptions}>
                  {(q.options || []).map((opt, i) => {
                    const selected = answers[q.id] != null && Number(answers[q.id]) === i;
                    return (
                      <button key={i} type="button"
                        aria-pressed={selected}
                        className={`${styles.mcqOption} ${selected ? styles.mcqOptionSelected : ''}`}
                        onClick={() => setAnswer(q.id, i)}>
                        <span className={styles.mcqLetter}>{String.fromCharCode(65 + i)}</span>
                        <span>{opt || `Option ${String.fromCharCode(65 + i)}`}</span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <>
                  <div className={styles.codeEditorShell}>
                    <CodeEditor
                      value={typeof answers[q.id] === 'string' ? (answers[q.id] as string) : (q.starter_code ?? '')}
                      onChange={val => setAnswer(q.id, val)}
                      mode={q.language || 'python'}
                      lineComment={q.language === 'python' || !q.language ? '#' : '//'}
                      onRun={() => handleRunSampleTests(q)}
                      ariaLabel={`Code editor for question ${current + 1}`}
                      theme="dark"
                    />
                  </div>

                  {/* Run Sample Tests Action Row */}
                  <div className={styles.runTestsRow}>
                    <button
                      type="button"
                      disabled={runningQuestionId === q.id}
                      onClick={() => handleRunSampleTests(q)}
                      className={styles.runTestsBtn}
                    >
                      {runningQuestionId === q.id ? (
                        <Loader2 size={14} className={styles.spinner} />
                      ) : (
                        <Play size={14} fill="currentColor" />
                      )}
                      <span>{runningQuestionId === q.id ? 'Running Tests…' : 'Run Sample Tests'}</span>
                    </button>

                    <span className={styles.runTestsHint}>
                      Tests your code against public sample cases (Ctrl/Cmd+Enter · does not submit exam).
                    </span>
                  </div>

                  {runError[q.id] && (
                    <div role="alert" className={styles.runErrorBox}>
                      <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                      <span>{runError[q.id]}</span>
                    </div>
                  )}

                  {/* Real Execution Console & Results */}
                  {testResults[q.id] && testResults[q.id].length > 0 && (
                    <div className={styles.testConsole}>
                      <div className={styles.testConsoleHeader}>
                        <div className={styles.testConsoleTitle}>
                          <Terminal size={15} color="#38bdf8" />
                          <span>Sample Test Cases Console</span>
                        </div>
                        <span className={`${styles.testConsoleSummary} ${testResults[q.id].every(r => r.passed) ? styles.testConsoleSummaryPass : styles.testConsoleSummaryWarn}`}>
                          {testResults[q.id].filter(r => r.passed).length} / {testResults[q.id].length} Passed
                        </span>
                      </div>
                      <div className={styles.testConsoleBody}>
                        {testResults[q.id].map((r, i) => (
                          <div key={i} className={`${styles.testCaseCard} ${r.passed ? styles.testCasePass : styles.testCaseFail}`}>
                            <div className={styles.testCaseHead}>
                              <span className={styles.testCaseName}>Sample Case #{r.index}</span>
                              <span className={`${styles.testCaseBadge} ${r.passed ? styles.testCaseBadgePass : styles.testCaseBadgeFail}`}>
                                {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                                {r.passed ? 'PASSED' : 'FAILED'}{r.time_ms != null ? ` · ${r.time_ms}ms` : ''}
                              </span>
                            </div>
                            <div className={styles.testCaseIO}>
                              <div className={styles.testCaseLine}>
                                Input: <span className={styles.testCaseVal}>{r.input || '(none)'}</span>
                              </div>
                              {r.expected !== null && (
                                <div className={styles.testCaseLine}>
                                  Expected: <span className={styles.testCaseValPass}>{r.expected}</span>
                                </div>
                              )}
                              <div className={styles.testCaseLine}>
                                Actual Output: <span className={r.passed ? styles.testCaseVal : styles.testCaseValFail}>{r.actual || '(no output)'}</span>
                              </div>
                              {r.stderr && (
                                <div className={styles.testCaseStderr}>
                                  Stderr: {r.stderr}
                                </div>
                              )}
                              {r.compile_output && (
                                <div className={styles.testCaseCompiler}>
                                  Compiler: {r.compile_output}
                                </div>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {(q.test_cases || []).length > 0 && (
                    <div style={{ marginTop: 18, display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <p className={styles.tcLabel}>Sample test case specifications</p>
                      {q.test_cases!.map((tc, i) => (
                        <div key={i} className={styles.tcBox}>
                          <div className={styles.tcLabel}>Input</div>
                          <pre className={styles.tcPre}>{tc.input || '(none)'}</pre>
                          <div className={styles.tcLabel} style={{ marginTop: 8 }}>Expected output</div>
                          <pre className={styles.tcPre}>{tc.expected || '(empty)'}</pre>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}

              {/* Prev / Next */}
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, marginTop: 26 }}>
                <button type="button" className={styles.secondaryBtn}
                  onClick={() => setCurrent(c => Math.max(0, c - 1))} disabled={current === 0}>
                  <ChevronLeft size={16} /> Previous
                </button>
                {current < questions.length - 1 ? (
                  <button type="button" className={styles.primaryBtn}
                    onClick={() => setCurrent(c => Math.min(questions.length - 1, c + 1))}>
                    Next <ChevronRight size={16} />
                  </button>
                ) : (
                  <button type="button" className={styles.primaryBtn} onClick={() => setConfirmOpen(true)} disabled={submitting}>
                    <Send size={16} /> Submit Exam
                  </button>
                )}
              </div>
            </>
          )}
        </section>
      </div>

      {/* Confirm submit modal */}
      {confirmOpen && (
        <div className={styles.modalOverlay} onClick={() => !submitting && setConfirmOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={e => e.stopPropagation()} style={{ maxWidth: 440 }}>
            <h3 style={{ margin: '0 0 8px', fontSize: 17, fontWeight: 800, color: '#111827' }}>Submit exam?</h3>
            <p style={{ margin: '0 0 20px', fontSize: 13.5, color: '#475569', lineHeight: 1.6 }}>
              You have answered <strong>{answeredCount}</strong> of <strong>{questions.length}</strong> questions.
              {answeredCount < questions.length && ' Unanswered questions will be scored as incorrect.'}
              {' '}Once submitted, you cannot change your answers.
            </p>
            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
              <button type="button" className={styles.secondaryBtn} onClick={() => setConfirmOpen(false)} disabled={submitting}>
                Keep Working
              </button>
              <button type="button" className={styles.primaryBtn} onClick={doSubmit} disabled={submitting}>
                {submitting ? <Loader2 size={16} className={styles.spinner} /> : <Send size={16} />} Submit
              </button>
            </div>
          </div>
        </div>
      )}
    </StudentShell>
  );
}
