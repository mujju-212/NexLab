'use client';
const safeUrl = (value: string): string => {
  const url = (value || '').trim();
  if (!url) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useRouter } from 'next/navigation';
import {
  platformUserService,
  type PlatformCourse,
  type PlatformExercise,
  type CourseUserProgress,
  type RunResult,
  type SubmitResult,
  type McqSubmitResult,
} from '@/services/platform-user.service';
import { useAuthStore } from '@/store/auth-store';
import PlatformLessonBlocks from '@/components/exercise/PlatformLessonBlocks';
import CodeEditor from '@/components/editor/code-editor';
import CodeVisualizer from '@/components/student/CodeVisualizer';
import { setCopilotScreenContext, clearCopilotScreenContext } from '@/lib/copilot-context';
import styles from './ExerciseWorkspace.module.css';
import {
  Code2, Zap, Play, Send, ChevronLeft, ChevronRight,
  RotateCcw, Wand2, Copy, Check, Settings, Terminal,
  Maximize2, Eye, Trash2, CheckCircle2, XCircle, Lightbulb,
  FlaskConical, RefreshCw, AlertCircle, FileCode, Lock
} from 'lucide-react';

type ExerciseWithDraft = PlatformExercise & {
  last_code?: string | null;
  language_used?: string | null;
};

const DEFAULT_LANGUAGES = ['python', 'javascript', 'cpp', 'java'];

const LANG_LABELS: Record<string, string> = {
  python: 'Python 3',
  python3: 'Python 3',
  javascript: 'JavaScript',
  js: 'JavaScript',
  typescript: 'TypeScript',
  ts: 'TypeScript',
  cpp: 'C++',
  c: 'C',
  java: 'Java',
  csharp: 'C#',
  go: 'Go',
  rust: 'Rust',
  sql: 'SQL',
  kotlin: 'Kotlin',
  ruby: 'Ruby',
  php: 'PHP',
  bash: 'Bash',
  shell: 'Shell',
  r: 'R',
};

function getLangLabel(id: string): string {
  return LANG_LABELS[id.toLowerCase()] || id.toUpperCase();
}

function getEditorMode(id: string): string {
  const key = id.toLowerCase();
  if (key === 'python' || key === 'python3') return 'python';
  if (key === 'javascript' || key === 'js' || key === 'typescript' || key === 'ts') return 'javascript';
  if (key === 'sql') return 'sql';
  if (key === 'bash' || key === 'shell') return 'shell';
  if (key === 'ruby') return 'ruby';
  if (key === 'php') return 'php';
  if (key === 'r') return 'r';
  return 'clike';
}

function getLineComment(id: string): string {
  const key = id.toLowerCase();
  if (key === 'python' || key === 'python3' || key === 'bash' || key === 'shell' || key === 'ruby' || key === 'r') return '#';
  if (key === 'sql') return '--';
  return '//';
}

function getStarterFallback(id: string): string {
  const key = id.toLowerCase();
  if (key === 'python' || key === 'python3') return '# Write your solution here\n';
  if (key === 'sql') return '-- Write your SQL query here\n';
  return '// Write your solution here\n';
}

function draftStorageKey(exerciseId: string, lang: string): string {
  return `nexlab.exercise.draft.${exerciseId}.${lang}`;
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const regex = /(`[^`]+`|\*\*[^*]+\*\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('`') && token.endsWith('`')) {
      nodes.push(
        <code key={`c-${keyIdx++}`} className={styles.inlineCode}>
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith('**') && token.endsWith('**')) {
      nodes.push(
        <strong key={`b-${keyIdx++}`}>
          {token.slice(2, -2)}
        </strong>
      );
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function renderDescriptionMarkdown(text: string): React.ReactNode[] {
  const blocks: React.ReactNode[] = [];
  const fenceRegex = /```([\w+-]*)\n?([\s\S]*?)```/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let blockIdx = 0;

  const pushParagraphs = (chunk: string) => {
    chunk
      .split('\n')
      .filter((line) => line.trim().length > 0)
      .forEach((line, idx) => {
        blocks.push(
          <p
            key={`p-${blockIdx++}`}
            style={{ margin: 0, color: blockIdx === 1 && idx === 0 ? '#1e293b' : '#475569' }}
          >
            {renderInlineMarkdown(line)}
          </p>
        );
      });
  };

  while ((match = fenceRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      pushParagraphs(text.slice(lastIndex, match.index));
    }
    const codeText = match[2].replace(/\n$/, '');
    blocks.push(
      <pre key={`pre-${blockIdx++}`} className={styles.descCodeBlock}>
        <code>{codeText}</code>
      </pre>
    );
    lastIndex = fenceRegex.lastIndex;
  }

  if (lastIndex < text.length) {
    pushParagraphs(text.slice(lastIndex));
  }

  return blocks;
}

interface ExerciseWorkspaceProps {
  courseId: string;
  exerciseId: string;
  basePath?: string; // '/practice' or '/student/courses'
}

export default function ExerciseWorkspace({
  courseId,
  exerciseId,
  basePath = '/practice',
}: ExerciseWorkspaceProps) {
  const router = useRouter();
  const { user } = useAuthStore();

  const [course, setCourse] = useState<PlatformCourse | null>(null);
  const [exercise, setExercise] = useState<PlatformExercise | null>(null);
  const [exercises, setExercises] = useState<PlatformExercise[]>([]);
  const [courseProgress, setCourseProgress] = useState<CourseUserProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [upgradeRequired, setUpgradeRequired] = useState<string | null>(null);
  const [draftToast, setDraftToast] = useState<string | null>(null);
  const draftToastTimer = useRef<number | null>(null);

  const showDraftToast = useCallback((msg: string) => {
    setDraftToast(msg);
    if (draftToastTimer.current) window.clearTimeout(draftToastTimer.current);
    draftToastTimer.current = window.setTimeout(() => setDraftToast(null), 2200);
  }, []);

  // Editor state
  const [lang, setLang] = useState('python');
  const [code, setCode] = useState('');
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Execution outputs
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [submitResult, setSubmitResult] = useState<SubmitResult | null>(null);
  const [executionError, setExecutionError] = useState<string | null>(null);
  const [completionMessage, setCompletionMessage] = useState<string | null>(null);
  const [mcqAnswer, setMcqAnswer] = useState<string | null>(null);
  const [mcqResult, setMcqResult] = useState<McqSubmitResult | null>(null);
  const [consoleTab, setConsoleTab] = useState<'output' | 'tests' | 'console' | 'visualize'>('output');
  const [customInput, setCustomInput] = useState('');
  const [vizSnapshot, setVizSnapshot] = useState<{ code: string; language: string; stdin: string } | null>(null);
  const [vizModalOpen, setVizModalOpen] = useState(false);
  const [consoleExpanded, setConsoleExpanded] = useState(false);

  const canVisualize = !['html', 'css', 'sql', 'sqlite', 'mysql', 'postgresql'].includes((lang || '').toLowerCase());

  const handleOpenVisualize = () => {
    if (!canVisualize) return;
    setVizSnapshot({
      code,
      language: lang || 'python',
      stdin: customInput || publicExamples[0]?.input || '',
    });
    setConsoleTab('visualize');
    setConsoleExpanded(true);
  };

  useEffect(() => {
    if (!exercise) return;
    setCopilotScreenContext({
      page: 'Course Exercise',
      exercise_title: exercise.title,
      difficulty: exercise.difficulty,
      language: lang,
      code: code.slice(0, 4000),
      last_error: executionError || undefined,
      last_output: runResult?.results?.[0]?.output?.slice(0, 800) || undefined,
    });
    return () => { clearCopilotScreenContext(); };
  }, [exercise?.id, exercise?.title, exercise?.difficulty, lang, code, executionError, runResult?.results?.[0]?.output]);

  // View tabs (Problem / Test Cases / Hints / Simulation)
  const [activeTab, setActiveTab] = useState<'problem' | 'testcases' | 'hints' | 'simulation'>('problem');
  const simulationFrameRef = useRef<HTMLIFrameElement>(null);

  // Copy feedback state
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Load course and exercises
  const loadData = useCallback(async () => {
    setUpgradeRequired(null);
    try {
      const data = await platformUserService.getCourse(courseId);
      setCourse(data.course);
      setExercises(data.exercises || []);
      setCourseProgress(data.user_progress ?? null);

      let current: ExerciseWithDraft | undefined = (data.exercises || []).find(e => e.id === exerciseId);
      try {
        // Fetch the full lesson only when opened; course outlines intentionally omit HTML/content blocks.
        current = await platformUserService.getExercise(exerciseId);
      } catch (exErr: unknown) {
        const status = (exErr as { response?: { status?: number } })?.response?.status;
        const respData = (exErr as { response?: { data?: { error?: string; message?: string; upgrade_required?: boolean } } })?.response?.data;
        if (status === 403 || respData?.upgrade_required) {
          setUpgradeRequired(
            respData?.error || respData?.message || 'Upgrade to NexLab Pro to unlock this exercise.'
          );
          setExercise(null);
          return;
        }
        if (!current) throw exErr;
      }
      if (!current) throw new Error('Exercise content is unavailable.');
      setExercise(current);
      setMcqAnswer(null);
      setMcqResult(null);
      setExecutionError(null);
      setCompletionMessage(null);
      setRunResult(null);
      setSubmitResult(null);

      if (current.exercise_type === 'simulation' || current.simulation_path) {
        setActiveTab('simulation');
      } else {
        setActiveTab('problem');
      }

      // Allowed languages and initial language/code hydration
      const allowed = current.allowed_languages && current.allowed_languages.length > 0
        ? current.allowed_languages
        : DEFAULT_LANGUAGES;
      const hydratedLang = current.language_used && allowed.includes(current.language_used)
        ? current.language_used
        : allowed[0] || 'python';
      setLang(hydratedLang);

      let savedDraft: string | null = null;
      try {
        savedDraft = window.localStorage.getItem(draftStorageKey(current.id, hydratedLang));
      } catch {
        savedDraft = null;
      }

      const initialCode =
        (typeof current.last_code === 'string' && current.last_code.trim() ? current.last_code : null) ||
        (savedDraft && savedDraft.trim() ? savedDraft : null) ||
        current.starter_code?.[hydratedLang] ||
        current.starter_code?.['python'] ||
        getStarterFallback(hydratedLang);
      setCode(initialCode);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      const respData = (err as { response?: { data?: { error?: string; message?: string; upgrade_required?: boolean } } })?.response?.data;
      if (status === 403 || respData?.upgrade_required) {
        setUpgradeRequired(
          respData?.error || respData?.message || 'Upgrade to NexLab Pro to unlock this exercise.'
        );
      } else {
        console.error('Failed to load exercise:', err);
      }
    } finally {
      setLoading(false);
    }
  }, [courseId, exerciseId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const refreshCourseProgress = async () => {
    try {
      const refreshed = await platformUserService.getCourse(courseId);
      setCourseProgress(refreshed.user_progress ?? null);
      setExercises(refreshed.exercises || []);
    } catch {
      // The saved result remains visible even if the progress refresh is unavailable.
    }
  };

  // Index and neighbors
  const currentIndex = useMemo(() => {
    if (!exercises.length || !exercise) return 0;
    const idx = exercises.findIndex(e => e.id === exercise.id);
    return idx >= 0 ? idx : 0;
  }, [exercises, exercise]);

  const prevEx = exercises[currentIndex - 1];
  const nextEx = exercises[currentIndex + 1];

  const totalLessons = exercises.length;
  const currentLessonNum = exercise && exercises.some((item) => item.id === exercise.id) ? currentIndex + 1 : null;
  const completedLessons = courseProgress?.solved_count ?? (user ? exercises.filter((item) => item.is_solved).length : null);
  const lessonPct = totalLessons && completedLessons != null
    ? Math.round((completedLessons / totalLessons) * 100)
    : null;

  const availableLanguages = useMemo(() => {
    if (exercise?.allowed_languages && exercise.allowed_languages.length > 0) {
      return exercise.allowed_languages;
    }
    return DEFAULT_LANGUAGES;
  }, [exercise?.allowed_languages]);

  // Examples come only from the exercise's published public test cases.
  const publicExamples = exercise?.test_cases ?? [];

  // Save draft locally
  const handleSaveDraft = useCallback(() => {
    if (!exercise) return;
    try {
      window.localStorage.setItem(draftStorageKey(exercise.id, lang), code);
      showDraftToast('Draft saved');
    } catch {
      showDraftToast('Could not save draft');
    }
  }, [code, exercise, lang, showDraftToast]);

  // Language change
  const handleLangChange = (newLang: string) => {
    setLang(newLang);
    if (!exercise) return;
    let savedDraft: string | null = null;
    try {
      savedDraft = window.localStorage.getItem(draftStorageKey(exercise.id, newLang));
    } catch {
      savedDraft = null;
    }
    if (savedDraft && savedDraft.trim()) {
      setCode(savedDraft);
    } else if (exercise.starter_code?.[newLang]) {
      setCode(exercise.starter_code[newLang]);
    } else {
      setCode(getStarterFallback(newLang));
    }
  };

  // Reset starter code
  const handleReset = () => {
    if (!exercise) return;
    const initial =
      exercise.starter_code?.[lang] ||
      exercise.starter_code?.['python'] ||
      getStarterFallback(lang);
    setCode(initial);
  };

  // Simple auto-format
  const handleFormat = () => {
    const trimmed = code
      .split('\n')
      .map(line => line.trimEnd())
      .join('\n');
    setCode(trimmed);
  };

  // Copy to clipboard helper
  const handleCopy = (text: string, id: string) => {
    navigator.clipboard?.writeText(text).then(() => {
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1500);
    }).catch(() => {});
  };

  // Run Code action
  const errorText = (err: unknown, fallback: string) => {
    const responseError = (err as any)?.response?.data?.error;
    return typeof responseError === 'string' ? responseError : (err instanceof Error ? err.message : fallback);
  };

  const handleRun = async () => {
    if (!exercise || !code.trim()) return;
    setRunning(true);
    setConsoleTab('output');
    setExecutionError(null);
    setCompletionMessage(null);
    setSubmitResult(null);
    try {
      const res = await platformUserService.runCode(exercise.id, code, lang);
      setRunResult(res);
    } catch (err) {
      setRunResult(null);
      setExecutionError(errorText(err, 'Code execution failed. Your code was not run.'));
      console.error('Run code error:', err);
    } finally {
      setRunning(false);
    }
  };

  const handleMcqSubmit = async () => {
    if (!exercise || !mcqAnswer || submitting) return;
    setSubmitting(true);
    setExecutionError(null);
    try {
      const result = await platformUserService.submitMcq(exercise.id, mcqAnswer);
      setMcqResult(result);
      if (result.correct) await refreshCourseProgress();
    } catch (err) {
      setExecutionError(errorText(err, 'Your answer could not be recorded.'));
    } finally {
      setSubmitting(false);
    }
  };

  // Submit Solution / record a non-code completion.
  const handleSubmit = async () => {
    if (!exercise || submitting) return;
    setExecutionError(null);
    setCompletionMessage(null);
    if (exercise.exercise_type === 'simulation' || exercise.exercise_type === 'reading') {
      setSubmitting(true);
      try {
        const result = await platformUserService.completeSimulation(exercise.id);
        setCompletionMessage(result.solved ? `Completed • +${result.xp_earned} XP earned` : 'Completion recorded.');
        if (result.solved) await refreshCourseProgress();
      } catch (err) {
        setExecutionError(errorText(err, 'Completion could not be recorded.'));
      } finally {
        setSubmitting(false);
      }
      return;
    }

    const submissionCode = code.trim();
    if (!submissionCode) return;
    setSubmitting(true);
    setConsoleTab('output');
    try {
      const res = await platformUserService.submitCode(exercise.id, submissionCode, lang || 'python');
      setSubmitResult(res);
      if (res.solved) await refreshCourseProgress();
      setRunResult({
        results: [],
        passed: res.passed,
        total: res.total,
        score: res.score,
        all_passed: res.solved,
      });
    } catch (err) {
      setSubmitResult(null);
      setRunResult(null);
      setExecutionError(errorText(err, 'Submission failed. Your code was not saved.'));
      console.error('Submit code error:', err);
    } finally {
      setSubmitting(false);
    }
  };

  // Navigate to another exercise
  const navigateTo = (targetEx?: PlatformExercise) => {
    if (!targetEx) return;
    router.push(`${basePath}/${courseId}/${targetEx.id}`);
  };

  // Keyboard shortcuts listener (capture phase so Ctrl+Shift+Enter intercepts before CodeEditor's Ctrl+Enter)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.shiftKey && e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        void handleSubmit();
      } else if (mod && e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        void handleRun();
      } else if (mod && (e.key === 's' || e.key === 'S')) {
        e.preventDefault();
        handleSaveDraft();
      }
    };
    window.addEventListener('keydown', handleKeyDown, true);
    return () => window.removeEventListener('keydown', handleKeyDown, true);
  }, [code, exercise, lang, handleSaveDraft]);

  // A simulation can be an existing static file or inline HTML authored in the lesson studio.
  const inlineSimulationHtml = exercise?.content_blocks?.find((block) => block.module_type === 'html')?.content_data?.html;
  const hasInlineSimulation = typeof inlineSimulationHtml === 'string' && Boolean(inlineSimulationHtml.trim());
  const hasSimulation = Boolean(exercise?.simulation_path || hasInlineSimulation);
  const openInlineFullscreen = () => {
    const requestFullscreen = simulationFrameRef.current?.requestFullscreen;
    if (requestFullscreen) void requestFullscreen.call(simulationFrameRef.current).catch(() => setExecutionError('Fullscreen mode is unavailable in this browser.'));
    else setExecutionError('Fullscreen mode is unavailable in this browser.');
  };

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 400, gap: 12, color: '#64748b' }}>
        <RefreshCw size={24} style={{ animation: 'spin 1s linear infinite' }} />
        <span style={{ fontSize: 15, fontWeight: 600 }}>Loading lesson…</span>
      </div>
    );
  }

  if (upgradeRequired) {
    return (
      <div className={styles.upgradeCard} role="region" aria-label="Pro upgrade required">
        <div className={styles.upgradeIconWrap}>
          <Lock size={28} />
        </div>
        <h2 className={styles.upgradeTitle}>Pro Exercise Locked</h2>
        <p className={styles.upgradeText}>{upgradeRequired}</p>
        <div className={styles.upgradeActions}>
          <button
            type="button"
            className={styles.btnSubmit}
            onClick={() => router.push('/pricing')}
          >
            Upgrade to Pro
          </button>
          <button
            type="button"
            className={styles.navBtnPrev}
            onClick={() => router.push(`${basePath}/${courseId}`)}
          >
            Return to Course
          </button>
        </div>
      </div>
    );
  }

  if (!exercise) {
    return (
      <div style={{ padding: 40, textAlign: 'center', color: '#64748b' }}>
        <p>Exercise not found.</p>
        <button
          onClick={() => router.push(`${basePath}/${courseId}`)}
          style={{ marginTop: 12, padding: '8px 16px', background: '#7c3aed', color: '#fff', border: 'none', borderRadius: 8, cursor: 'pointer' }}
        >
          Return to Course
        </button>
      </div>
    );
  }

  const isNonCoding = exercise.exercise_type === 'mcq' || exercise.exercise_type === 'reading';

  return (
    <div className={styles.container}>
      {/* ══════════════════════════════════════════════════════════════════════
          TOP COURSE HEADER CARD
          ══════════════════════════════════════════════════════════════════════ */}
      <div className={styles.headerCard}>
        <div className={styles.headerLeft}>
          <div className={styles.courseIconBox}>
            <FileCode size={22} strokeWidth={2.2} />
          </div>
          <div className={styles.courseInfo}>
            <div className={styles.courseTitleRow}>
              <h1 className={styles.courseTitle}>{course?.title ?? 'Course title unavailable'}</h1>
              <span className={styles.badgeDifficulty}>{course?.difficulty ?? exercise.difficulty ?? 'Difficulty unavailable'}</span>
              <span className={styles.badgeXp}>
                <Zap size={12} fill="#f59e0b" color="#d97706" /> +{exercise.xp_reward ?? 0} XP
              </span>
            </div>
            {course?.description && <p className={styles.courseSubtitle}>{course.description}</p>}
          </div>
        </div>

        <div className={styles.headerRight}>
          {/* Lesson progress */}
          <div className={styles.progressWrap}>
            <div className={styles.progressLabelRow}>
              <span className={styles.progressLabel}>
                {completedLessons != null ? `Course progress: ${completedLessons} of ${totalLessons}` : user ? 'Course progress unavailable' : 'Sign in to track course progress'}
              </span>
              <span className={styles.progressPercent}>{lessonPct != null ? `${lessonPct}%` : '—'}</span>
            </div>
            <div className={styles.progressBarTrack}>
              <div className={styles.progressBarFill} style={{ width: `${lessonPct ?? 0}%` }} />
            </div>
          </div>

          {/* Navigation buttons */}
          <div className={styles.headerNavBtns}>
            <button
              className={styles.navBtnPrev}
              disabled={!prevEx}
              onClick={() => navigateTo(prevEx)}
            >
              <ChevronLeft size={15} /> Previous
            </button>
            <button
              className={styles.navBtnNext}
              disabled={!nextEx}
              onClick={() => navigateTo(nextEx)}
            >
              Next <ChevronRight size={15} />
            </button>
          </div>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════════════
          WORKSPACE TABS BAR
          ══════════════════════════════════════════════════════════════════════ */}
      <div className={styles.workspaceTabs}>
        <button
          className={`${styles.tabItem} ${activeTab === 'problem' ? styles.tabItemActive : ''}`}
          onClick={() => setActiveTab('problem')}
        >
          <Code2 size={16} /> Problem
        </button>
        <button
          className={`${styles.tabItem} ${activeTab === 'testcases' ? styles.tabItemActive : ''}`}
          onClick={() => setActiveTab('testcases')}
        >
          <Settings size={16} /> Test Cases
        </button>
        <button
          className={`${styles.tabItem} ${activeTab === 'hints' ? styles.tabItemActive : ''}`}
          onClick={() => setActiveTab('hints')}
        >
          <Lightbulb size={16} /> Hints
        </button>
        {hasSimulation && (
          <button
            className={`${styles.tabItem} ${activeTab === 'simulation' ? styles.tabItemActive : ''}`}
            onClick={() => setActiveTab('simulation')}
          >
            <FlaskConical size={16} /> Simulation Lab
          </button>
        )}
      </div>

      {/* ══════════════════════════════════════════════════════════════════════
          TWO-COLUMN WORKSPACE
          ══════════════════════════════════════════════════════════════════════ */}
      {/* ══════════════════════════════════════════════════════════════════════
          SIMULATION STUDIO (FULL-WIDTH) OR TWO-COLUMN CODING WORKSPACE
          ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === 'simulation' && hasSimulation ? (
        <div className={styles.simulationStudio}>
          <div className={styles.simulationHeader}>
            <div className={styles.simulationTitleWrap}>
              <span className={styles.simulationBadge}>
                <span className={styles.pulseDot} /> Virtual Lab Active
              </span>
              <h2 className={styles.simulationTitle}>{exercise.title}</h2>
              <span className={styles.badgeXp}>
                <Zap size={12} fill="#f59e0b" color="#d97706" /> +{exercise.xp_reward ?? 0} XP
              </span>
            </div>
            <div className={styles.simulationActions}>
              {hasInlineSimulation ? (
                <button type="button" onClick={openInlineFullscreen} className={styles.openExternalBtn}>
                  <Maximize2 size={14} /> Open Fullscreen
                </button>
              ) : safeUrl(exercise.simulation_path || '') ? (
                <a href={safeUrl(exercise.simulation_path || '')} target="_blank" rel="noopener noreferrer" className={styles.openExternalBtn}>
                  <Maximize2 size={14} /> Open Fullscreen
                </a>
              ) : null}
              <button
                className={styles.markCompleteBtn}
                onClick={handleSubmit}
                disabled={submitting}
              >
                <CheckCircle2 size={15} /> {submitting ? 'Recording...' : 'Mark Completed (+XP)'}
              </button>
            </div>
          </div>

          <div className={styles.simulationFrameWrap}>
            <iframe
              ref={simulationFrameRef}
              {...(hasInlineSimulation
                ? { srcDoc: inlineSimulationHtml as string, sandbox: 'allow-scripts' }
                : { src: safeUrl(exercise.simulation_path || '') || undefined, sandbox: 'allow-scripts allow-forms allow-popups allow-modals' })}
              title={exercise.title}
              className={styles.simulationIframe}
              allow="fullscreen"
              allowFullScreen={hasInlineSimulation}
            />
          </div>

          <div className={styles.problemBottomNav} style={{ background: '#ffffff', borderRadius: 12, padding: '12px 20px', border: '1px solid #f1f5f9' }}>
            <button
              className={styles.navBtnPrev}
              disabled={!prevEx}
              onClick={() => navigateTo(prevEx)}
            >
              <ChevronLeft size={15} /> Previous
            </button>
            <span className={styles.lessonCountCenter}>
              {totalLessons ? `${currentLessonNum} of ${totalLessons}` : `${currentLessonNum}`}
            </span>
            <button
              className={styles.navBtnNext}
              disabled={!nextEx}
              onClick={() => navigateTo(nextEx)}
            >
              Next <ChevronRight size={15} />
            </button>
          </div>
        </div>
      ) : (
        <div className={styles.workspaceGrid} style={isNonCoding ? { gridTemplateColumns: '1fr' } : undefined}>
          {/* ── Left Column: Problem Statement ── */}
          <div className={styles.problemPanel} style={{ minHeight: 460 }}>
            {activeTab === 'problem' && (
              <>
                <div className={styles.problemHeader}>
                  <div className={styles.problemTopRow}>
                    <span className={styles.problemLessonBreadcrumb}>
                      {course?.title ? `${course.title} — ` : ''}{currentLessonNum ? `Lesson ${currentLessonNum} of ${totalLessons}` : 'Lesson position unavailable'}
                    </span>
                    <span className={styles.badgeXp}>
                      <Zap size={12} fill="#f59e0b" color="#d97706" /> +{exercise.xp_reward ?? 0} XP
                    </span>
                  </div>
                  <h2 className={styles.problemMainTitle}>{exercise.title}</h2>
                </div>

                {/* Problem Description */}
                <div className={styles.problemDescArea}>
                  {exercise.description ? (
                    renderDescriptionMarkdown(
                      publicExamples.length > 0
                        ? exercise.description.replace(
                            /\n*(?:\*\*|###?\s*)?Example Output:?(?:\*\*)?\s*\n*```[\w+-]*\n[\s\S]*?```\s*/gi,
                            '\n'
                          ).trim()
                        : exercise.description
                    )
                  ) : (
                    <p style={{ margin: 0, color: '#64748b' }}>No problem statement has been provided for this exercise yet.</p>
                  )}
                </div>

                <PlatformLessonBlocks blocks={exercise.content_blocks || []} />

                {exercise.exercise_type === 'mcq' ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 18 }}>
                    <h3 style={{ margin: 0, fontSize: 15, fontWeight: 800 }}>Choose one answer</h3>
                    {(exercise.mcq_options || []).map((rawOption, index) => {
                      const option = rawOption as unknown as string | { id?: string; text?: string };
                      const letter = String.fromCharCode(65 + index);
                      const optId = typeof option === 'string' ? letter : (option.id ?? letter);
                      const optText = typeof option === 'string' ? option : (option.text ?? String(option));
                      const selected = mcqAnswer === optId;
                      const isCorrect = mcqResult?.correct_answer === optId;
                      const isWrongSelection = mcqResult?.your_answer === optId && !mcqResult.correct;
                      return (
                        <button
                          key={`${optId}-${index}`}
                          type="button"
                          onClick={() => { setMcqAnswer(optId); setMcqResult(null); setExecutionError(null); }}
                          style={{ display: 'flex', alignItems: 'center', gap: 12, width: '100%', padding: '12px 14px', borderRadius: 10, border: `1px solid ${isCorrect ? '#86efac' : isWrongSelection ? '#fca5a5' : selected ? '#a78bfa' : '#e2e8f0'}`, background: isCorrect ? '#f0fdf4' : isWrongSelection ? '#fef2f2' : selected ? '#f5f3ff' : '#fff', textAlign: 'left', cursor: 'pointer', color: '#1e293b' }}
                        >
                          <span style={{ width: 26, height: 26, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', borderRadius: 7, background: selected ? '#7c3aed' : '#f1f5f9', color: selected ? '#fff' : '#475569', fontWeight: 800, flexShrink: 0 }}>{letter}</span>
                          <span>{optText}</span>
                        </button>
                      );
                    })}
                    <button type="button" onClick={handleMcqSubmit} disabled={!mcqAnswer || submitting || !exercise.mcq_options?.length} className={styles.btnSubmit} style={{ alignSelf: 'flex-start', opacity: !mcqAnswer || submitting ? 0.55 : 1 }}>
                      {submitting ? 'Checking…' : 'Submit Answer'}
                    </button>
                    {mcqResult && (
                      <div style={{ padding: 14, borderRadius: 10, background: mcqResult.correct ? '#ecfdf5' : '#fef2f2', border: `1px solid ${mcqResult.correct ? '#a7f3d0' : '#fecaca'}` }}>
                        <strong style={{ color: mcqResult.correct ? '#047857' : '#b91c1c' }}>{mcqResult.correct ? `Correct • +${mcqResult.xp_earned} XP` : `Not quite • correct answer: ${mcqResult.correct_answer}`}</strong>
                        {mcqResult.explanation && <p style={{ margin: '6px 0 0', color: '#475569' }}>{mcqResult.explanation}</p>}
                      </div>
                    )}
                    {!exercise.mcq_options?.length && <p style={{ margin: 0, color: '#64748b' }}>No answer choices have been provided for this exercise.</p>}
                  </div>
                ) : exercise.exercise_type === 'reading' ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 18 }}>
                    <button
                      type="button"
                      onClick={handleSubmit}
                      disabled={submitting}
                      className={styles.markCompleteBtn}
                      style={{ alignSelf: 'flex-start' }}
                    >
                      <CheckCircle2 size={15} />
                      {submitting
                        ? 'Recording…'
                        : exercise.is_solved || completionMessage
                          ? 'Completed ✓'
                          : 'Mark Lesson Completed'}
                    </button>
                    {completionMessage && (
                      <div role="status" style={{ padding: 12, borderRadius: 10, background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#047857', fontSize: 13, fontWeight: 700 }}>
                        {completionMessage}
                      </div>
                    )}
                    {executionError && (
                      <div role="alert" style={{ padding: 12, borderRadius: 10, background: '#fff7ed', border: '1px solid #fed7aa', color: '#9a3412', fontSize: 13, fontWeight: 600 }}>
                        <AlertCircle size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />{executionError}
                      </div>
                    )}
                  </div>
                ) : (
                  <>
                {publicExamples.length ? publicExamples.map((example, index) => (
                  <div key={`example-${index}`} className={styles.exampleCard}>
                    <span className={styles.exampleTitle}>Example {index + 1}</span>
                    <div className={styles.exampleField}>
                      <span className={styles.exampleLabel}>Input</span>
                      <div className={styles.exampleBox}>
                        <span>{example.input}</span>
                        <button
                          className={styles.copyBtn}
                          onClick={() => handleCopy(example.input, `ex-${index}-in`)}
                          title="Copy"
                          aria-label={`Copy example ${index + 1} input`}
                        >
                          {copiedId === `ex-${index}-in` ? <Check size={14} color="#10b981" /> : <Copy size={14} />}
                        </button>
                      </div>
                    </div>
                    <div className={styles.exampleField}>
                      <span className={styles.exampleLabel}>Expected Output</span>
                      <div className={styles.exampleBox}>
                        <span>{example.expected}</span>
                        <button
                          className={styles.copyBtn}
                          onClick={() => handleCopy(example.expected, `ex-${index}-out`)}
                          title="Copy"
                          aria-label={`Copy example ${index + 1} expected output`}
                        >
                          {copiedId === `ex-${index}-out` ? <Check size={14} color="#10b981" /> : <Copy size={14} />}
                        </button>
                      </div>
                    </div>
                  </div>
                )) : (
                  <p style={{ margin: '14px 0 0', color: '#64748b' }}>No examples supplied.</p>
                )}
                <div className={styles.exampleCard} style={{ marginTop: 12 }}>
                  <span className={styles.exampleTitle}>Constraints</span>
                  <p style={{ margin: 0, color: '#64748b' }}>Standard time and memory limits apply.</p>
                </div>
                  </>
                )}
              </>
            )}

            {activeTab === 'testcases' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Public Test Cases</h3>
                {(exercise.test_cases || []).length ? (exercise.test_cases || []).map((tc, idx) => (
                  <div key={idx} className={styles.exampleCard}>
                    <span className={styles.exampleTitle}>Case {idx + 1}</span>
                    <div className={styles.exampleField}>
                      <span className={styles.exampleLabel}>Input</span>
                      <div className={styles.exampleBox}>
                        <span>{tc.input}</span>
                      </div>
                    </div>
                    <div className={styles.exampleField}>
                      <span className={styles.exampleLabel}>Expected Output</span>
                      <div className={styles.exampleBox}>
                        <span>{tc.expected}</span>
                      </div>
                    </div>
                  </div>
                )) : <p style={{ margin: 0, color: '#64748b' }}>No public test cases are available for this exercise.</p>}
              </div>
            )}

            {activeTab === 'hints' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12, flex: 1 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Problem Hints</h3>
                {exercise.hint_text ? (
                  <div className={styles.exampleCard}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#b45309', fontWeight: 700, fontSize: 13 }}>
                      <Lightbulb size={16} /> Hint 1
                    </div>
                    <p style={{ margin: 0, fontSize: 13.5, color: '#334155' }}>
                      {exercise.hint_text}
                    </p>
                  </div>
                ) : (
                  <div
                    style={{
                      padding: '18px 16px',
                      borderRadius: 10,
                      border: '1px dashed #cbd5e1',
                      background: '#f8fafc',
                      color: '#64748b',
                      fontSize: 13.5,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                    }}
                  >
                    <Lightbulb size={15} color="#94a3b8" />
                    <span>No hints have been added for this exercise yet.</span>
                  </div>
                )}
              </div>
            )}

            {/* Bottom Pagination Inside Left Panel */}
            <div className={styles.problemBottomNav} style={{ marginTop: 'auto', paddingTop: 16, paddingBottom: 4, flexShrink: 0 }}>
              <button
                className={styles.navBtnPrev}
                disabled={!prevEx}
                onClick={() => navigateTo(prevEx)}
              >
                <ChevronLeft size={15} /> Previous
              </button>
              <span className={styles.lessonCountCenter}>
                {currentLessonNum} of {totalLessons}
              </span>
              <button
                className={styles.navBtnNext}
                disabled={!nextEx}
                onClick={() => navigateTo(nextEx)}
              >
                Next <ChevronRight size={15} />
              </button>
            </div>
          </div>

        {/* ── Right Column: Code Editor & Console ── */}
        {!isNonCoding && (
        <div className={styles.editorPanel}>
          {/* Top Code Editor */}
          <div className={styles.editorContainer}>
            <div className={styles.editorToolbar}>
              {/* Language Selector */}
              <select
                value={lang}
                onChange={(e) => handleLangChange(e.target.value)}
                className={styles.langSelector}
                aria-label="Select programming language"
              >
                {availableLanguages.map((langOption) => (
                  <option key={langOption} value={langOption}>
                    {getLangLabel(langOption)}
                  </option>
                ))}
              </select>

              {/* Action buttons */}
              <div className={styles.toolbarRight}>
                <button className={styles.toolBtn} onClick={handleFormat} title="Format Code" aria-label="Format Code">
                  <Wand2 size={13} />
                </button>
                <button className={styles.toolBtn} onClick={handleReset} title="Reset to Starter Code" aria-label="Reset Code">
                  <RotateCcw size={13} />
                </button>
                {canVisualize && (
                  <button
                    type="button"
                    className={styles.toolBtn}
                    onClick={handleOpenVisualize}
                    disabled={running || submitting}
                    title="Step-by-step execution visualization"
                    aria-label="Visualize Execution"
                  >
                    <Eye size={13} />
                  </button>
                )}
                <button
                  className={styles.btnRunCode}
                  onClick={handleRun}
                  disabled={running || submitting}
                >
                  {running ? <RefreshCw size={14} style={{ animation: 'spin 1s linear infinite' }} /> : <Play size={14} />}
                  Run
                </button>
                <button
                  className={styles.btnSubmit}
                  onClick={handleSubmit}
                  disabled={running || submitting}
                >
                  {submitting ? <RefreshCw size={14} style={{ animation: 'spin 1s linear infinite' }} /> : <Send size={14} />}
                  Submit
                </button>
              </div>
            </div>

            {/* Code Editor */}
            <div className={styles.codeAreaWrapper}>
              <CodeEditor
                value={code}
                onChange={setCode}
                mode={getEditorMode(lang)}
                lineComment={getLineComment(lang)}
                onRun={handleRun}
                ariaLabel="Exercise code editor"
              />
              <button
                className={styles.editorCornerBtn}
                title="Fullscreen"
                aria-label="Toggle fullscreen"
                onClick={() => {
                  const el = document.documentElement;
                  if (!document.fullscreenElement) {
                    void el.requestFullscreen?.();
                  } else {
                    void document.exitFullscreen();
                  }
                }}
              >
                <Maximize2 size={13} />
              </button>
            </div>
          </div>

          {/* Bottom Console / Output Terminal */}
          <div className={styles.consoleCard}>
            <div className={styles.consoleHead}>
              <div className={styles.consoleTabs}>
                <button
                  className={`${styles.consoleTabBtn} ${consoleTab === 'output' ? styles.consoleTabBtnActive : ''}`}
                  onClick={() => setConsoleTab('output')}
                >
                  <Code2 size={14} /> Output
                </button>
                <button
                  className={`${styles.consoleTabBtn} ${consoleTab === 'tests' ? styles.consoleTabBtnActive : ''}`}
                  onClick={() => setConsoleTab('tests')}
                >
                  <Settings size={14} /> Test Cases
                </button>
                <button
                  className={`${styles.consoleTabBtn} ${consoleTab === 'console' ? styles.consoleTabBtnActive : ''}`}
                  onClick={() => setConsoleTab('console')}
                >
                  <Terminal size={14} /> Custom Input
                </button>
                {canVisualize && (
                  <button
                    type="button"
                    className={`${styles.consoleTabBtn} ${consoleTab === 'visualize' ? styles.consoleTabBtnActive : ''}`}
                    onClick={handleOpenVisualize}
                  >
                    <Eye size={14} /> Visualize
                  </button>
                )}
              </div>

              <div className={styles.consoleRightBtns}>
                <button
                  className={styles.consoleClearBtn}
                  aria-label="Clear console"
                  title="Clear console"
                  onClick={() => {
                    setRunResult(null);
                    setSubmitResult(null);
                    setExecutionError(null);
                    setCompletionMessage(null);
                  }}
                >
                  <Trash2 size={12} /> <span className={styles.consoleClearLabel}>Clear</span>
                </button>
                <button
                  className={styles.consoleClearBtn}
                  title="Expand Output"
                  aria-label="Expand output"
                  onClick={() => setConsoleExpanded((v) => !v)}
                >
                  <Maximize2 size={12} />
                </button>
              </div>
            </div>

            {/* Console Output Body */}
            <div className={styles.consoleBody} style={consoleExpanded ? { maxHeight: 460, height: 460 } : undefined}>
              {consoleTab === 'visualize' && vizSnapshot ? (
                <div style={{ width: '100%', height: '100%', minHeight: 360 }}>
                  <CodeVisualizer
                    code={vizSnapshot.code}
                    language={vizSnapshot.language}
                    stdin={vizSnapshot.stdin}
                    embedded
                    onExpand={() => setVizModalOpen(true)}
                  />
                </div>
              ) : consoleTab === 'tests' ? (
                <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {publicExamples.length ? publicExamples.map((tc, i) => {
                    const res = runResult?.results?.[i];
                    return (
                      <div key={`console-tc-${i}`} style={{ padding: 12, background: '#f8fafc', border: `1px solid ${res ? (res.passed ? '#a7f3d0' : '#fecaca') : '#e2e8f0'}`, borderRadius: 10, fontSize: 12.5, fontFamily: 'monospace' }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, fontFamily: 'inherit' }}>
                          <span style={{ fontWeight: 700, color: '#0f172a' }}>Case {i + 1}</span>
                          {res && (
                            <span style={{ fontSize: 11.5, fontWeight: 700, color: res.passed ? '#059669' : '#dc2626' }}>
                              {res.passed ? '✓ Passed' : '✗ Failed'}
                            </span>
                          )}
                        </div>
                        <div style={{ color: '#475569' }}>Input: {tc.input || '(empty)'}</div>
                        <div style={{ color: '#475569' }}>Expected: {tc.expected}</div>
                        {res && (
                          <div style={{ color: res.passed ? '#047857' : '#b91c1c', marginTop: 4 }}>
                            Actual: {res.output || '(empty)'}
                          </div>
                        )}
                      </div>
                    );
                  }) : (
                    <div className={styles.emptyTerminalState}>
                      <h4 className={styles.terminalEmptyTitle}>No public test cases</h4>
                      <p className={styles.terminalEmptySub}>Use the Output or Custom Input tabs to test your code.</p>
                    </div>
                  )}
                </div>
              ) : consoleTab === 'console' ? (
                <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <label htmlFor="custom-stdin-input" style={{ fontSize: 12.5, fontWeight: 700, color: '#334155' }}>
                    Custom Input (stdin)
                  </label>
                  <textarea
                    id="custom-stdin-input"
                    value={customInput}
                    onChange={(e) => setCustomInput(e.target.value)}
                    placeholder="Enter custom stdin for visualization or quick testing..."
                    rows={4}
                    style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontFamily: 'var(--font-mono)', fontSize: 13, color: '#0f172a', resize: 'vertical', background: '#f8fafc' }}
                  />
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className={styles.btnRunCode}
                      onClick={handleRun}
                      disabled={running || submitting}
                    >
                      <Play size={13} /> Run
                    </button>
                    {canVisualize && (
                      <button
                        type="button"
                        className={styles.toolBtn}
                        onClick={handleOpenVisualize}
                        disabled={running || submitting}
                      >
                        <Eye size={13} /> Visualize with Input
                      </button>
                    )}
                  </div>
                </div>
              ) : executionError ? (
                <div role="alert" style={{ width: '100%', padding: 14, borderRadius: 10, background: '#fff7ed', border: '1px solid #fed7aa', color: '#9a3412', fontSize: 13, fontWeight: 600 }}>
                  <AlertCircle size={16} style={{ verticalAlign: 'middle', marginRight: 8 }} />{executionError}
                </div>
              ) : completionMessage ? (
                <div role="status" style={{ width: '100%', padding: 14, borderRadius: 10, background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#047857', fontSize: 13, fontWeight: 700 }}>{completionMessage}</div>
              ) : running || submitting ? (
                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, color: '#7c3aed' }}>
                  <RefreshCw size={24} style={{ animation: 'spin 1s linear infinite' }} />
                  <span style={{ fontSize: 13.5, fontWeight: 600 }}>Executing code in Docker sandbox…</span>
                </div>
              ) : submitResult ? (
                <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: 12, background: submitResult.solved ? '#ecfdf5' : '#fef2f2', border: `1px solid ${submitResult.solved ? '#a7f3d0' : '#fecaca'}`, borderRadius: 10 }}>
                    {submitResult.solved ? (
                      <CheckCircle2 size={20} color="#059669" />
                    ) : (
                      <XCircle size={20} color="#dc2626" />
                    )}
                    <div>
                      <div style={{ fontWeight: 800, fontSize: 14, color: submitResult.solved ? '#065f46' : '#991b1b' }}>
                        {submitResult.solved ? '🎉 Solution Accepted!' : 'Submission Failed'}
                      </div>
                      <div style={{ fontSize: 12, color: '#475569' }}>
                        Passed {submitResult.passed} of {submitResult.total} test cases • +{submitResult.xp_earned} XP earned
                      </div>
                    </div>
                  </div>
                </div>
              ) : runResult ? (
                <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 12px', background: runResult.all_passed ? '#ecfdf5' : '#fffbeb', borderRadius: 8, fontSize: 13, fontWeight: 700 }}>
                    <span style={{ color: runResult.all_passed ? '#059669' : '#b45309' }}>
                      {runResult.all_passed ? 'All Test Cases Passed' : 'Some Test Cases Failed'}
                    </span>
                    <span style={{ color: '#64748b' }}>
                      {runResult.passed} / {runResult.total} Passed
                    </span>
                  </div>
                  {runResult.results.map((r, i) => (
                    <div key={i} style={{ padding: 10, background: '#f8fafc', borderRadius: 8, fontSize: 12.5, fontFamily: 'monospace' }}>
                      <div>Input: {r.input}</div>
                      <div>Output: {r.output || '(empty)'}</div>
                      <div>Expected: {r.expected}</div>
                      <div style={{ color: r.passed ? '#059669' : '#dc2626', fontWeight: 700, marginTop: 4 }}>
                        {r.passed ? '✓ Passed' : '✗ Failed'}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                /* Empty state matching mockup */
                <div className={styles.emptyTerminalState}>
                  <div className={styles.terminalIconSquare}>
                    &gt;_
                  </div>
                  <h4 className={styles.terminalEmptyTitle}>Run your code to see the output</h4>
                  <p className={styles.terminalEmptySub}>
                    Tap &quot;Run&quot; to execute your code<span className={styles.desktopShortcutHint}> or press Ctrl + Enter</span>
                  </p>
                </div>
              )}
            </div>

            {/* Bottom Status & Shortcuts Footer */}
            <div className={styles.consoleStatusFooter}>
              <div className={styles.statusReady}>
                <span className={styles.statusDot} />
                <span>
                  {running
                    ? 'Executing...'
                    : runResult
                      ? (runResult.total > 0 && runResult.passed < runResult.total ? 'Last run: Failed' : 'Last run: Passed')
                      : 'Ready to run'}
                </span>
              </div>

              <div className={styles.shortcutHints}>
                <div className={styles.shortcutItem}>
                  <kbd className={styles.shortcutKbd}>Ctrl+↵</kbd>
                  <span>Run</span>
                </div>
                <div className={styles.shortcutItem}>
                  <kbd className={styles.shortcutKbd}>Ctrl+⇧+↵</kbd>
                  <span>Submit</span>
                </div>
                <div className={styles.shortcutItem}>
                  <kbd className={styles.shortcutKbd}>Ctrl+S</kbd>
                  <span>Save</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        )}
      </div>
    )}

    {draftToast && (
      <div className={styles.draftToast} role="status" aria-live="polite">
        <CheckCircle2 size={15} />
        <span>{draftToast}</span>
      </div>
    )}

    {vizModalOpen && vizSnapshot && (
      <CodeVisualizer
        code={vizSnapshot.code}
        language={vizSnapshot.language}
        stdin={vizSnapshot.stdin}
        onExit={() => setVizModalOpen(false)}
      />
    )}
  </div>
);
}
