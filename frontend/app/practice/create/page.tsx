'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { useRouter } from 'next/navigation';
import {
  Plus, Lock, BookOpen, Code2, HelpCircle, FlaskConical,
  Trash2, Save, Eye, History, Send, FileText, Loader2, CheckCircle2, AlertCircle,
} from 'lucide-react';
import IndividualShell from '@/components/layout/IndividualShell';
import { confirmDialog } from '@/components/ui/confirm';
import { useAuthStore } from '@/store/auth-store';
import { apiClient } from '@/services/api-client';
import styles from './create.module.css';

type LessonType = 'text' | 'code' | 'quiz' | 'simulation';

interface TestCaseItem {
  input: string;
  expected: string;
  hidden: boolean;
}

interface QuizQuestionItem {
  question: string;
  options: string[];
  answer: number;
  explanation: string;
}

interface PersonalLesson {
  id: string;
  course_id: string;
  order_index: number;
  title: string;
  lesson_type: LessonType;
  content_markdown: string;
  starter_code: string;
  reference_solution: string;
  test_cases: TestCaseItem[];
  quiz_questions: QuizQuestionItem[];
  simulation_path: string;
}

interface PersonalRevision {
  id: string;
  course_id: string;
  version_number: number;
  published_at: string;
}

interface PersonalCourse {
  id: string;
  creator_user_id: string;
  title: string;
  slug: string;
  description: string;
  objectives: string[];
  language: string;
  visibility: 'private';
  status: 'draft' | 'published';
  published_version: number;
  lesson_count: number;
  lessons?: PersonalLesson[];
  revisions?: PersonalRevision[];
  updated_at?: string;
}

const LESSON_TYPE_META: Record<LessonType, { label: string; Icon: typeof Code2 }> = {
  text: { label: 'Text / Notes', Icon: FileText },
  code: { label: 'Code Challenge', Icon: Code2 },
  quiz: { label: 'Quiz', Icon: HelpCircle },
  simulation: { label: 'Simulation', Icon: FlaskConical },
};

const LANGUAGES = ['python', 'javascript', 'typescript', 'java', 'cpp', 'c', 'sql', 'bash'];

export default function CreatorWorkspacePage() {
  const router = useRouter();
  const { user } = useAuthStore();

  const [courses, setCourses] = useState<PersonalCourse[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeCourse, setActiveCourse] = useState<PersonalCourse | null>(null);
  const [selectedLessonId, setSelectedLessonId] = useState<string | null>(null);
  const [tab, setTab] = useState<'editor' | 'preview' | 'revisions'>('editor');

  const [loadingList, setLoadingList] = useState(true);
  const [loadingCourse, setLoadingCourse] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // New private course form state
  const [showNewForm, setShowNewForm] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newLanguage, setNewLanguage] = useState('python');
  const [newObjectives, setNewObjectives] = useState('');

  // Editable course metadata
  const [editTitle, setEditTitle] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editLanguage, setEditLanguage] = useState('python');
  const [editObjectives, setEditObjectives] = useState('');

  // Editable lesson draft
  const [lessonDraft, setLessonDraft] = useState<PersonalLesson | null>(null);

  const successTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const selectedLessonIdRef = useRef<string | null>(selectedLessonId);
  selectedLessonIdRef.current = selectedLessonId;

  useEffect(() => {
    return () => {
      if (successTimerRef.current) clearTimeout(successTimerRef.current);
    };
  }, []);

  const flashSuccess = (msg: string) => {
    setErrorMsg(null);
    setSuccessMsg(msg);
    if (successTimerRef.current) clearTimeout(successTimerRef.current);
    successTimerRef.current = setTimeout(() => setSuccessMsg(null), 4000);
  };

  const fetchCourses = useCallback(async () => {
    setLoadingList(true);
    try {
      const res = await apiClient.get('/practice/creator/courses');
      const list: PersonalCourse[] = res.data?.courses || [];
      setCourses(list);
      if (!selectedId && list.length > 0) {
        setSelectedId(list[0].id);
      }
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 401) {
        router.push('/login?next=/practice/create');
        return;
      }
      setErrorMsg('Failed to load your private courses.');
    } finally {
      setLoadingList(false);
    }
  }, [router, selectedId]);

  const fetchCourseDetail = useCallback(async (courseId: string, preserveLessonId?: string | null) => {
    setLoadingCourse(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.get(`/practice/creator/courses/${courseId}`);
      const c: PersonalCourse = res.data.course;
      setActiveCourse(c);
      setEditTitle(c.title);
      setEditDescription(c.description || '');
      setEditLanguage(c.language || 'python');
      setEditObjectives((c.objectives || []).join('\n'));
      const lessons = c.lessons || [];
      if (lessons.length > 0) {
        const targetId = preserveLessonId !== undefined ? preserveLessonId : selectedLessonIdRef.current;
        const keep = lessons.find((l) => l.id === targetId) || lessons[0];
        setSelectedLessonId(keep.id);
        setLessonDraft({ ...keep });
      } else {
        setSelectedLessonId(null);
        setLessonDraft(null);
      }
    } catch {
      setErrorMsg('Could not load course details.');
    } finally {
      setLoadingCourse(false);
    }
  }, []);

  useEffect(() => {
    fetchCourses();
  }, [fetchCourses]);

  useEffect(() => {
    if (selectedId) {
      fetchCourseDetail(selectedId, null);
    }
  }, [selectedId, fetchCourseDetail]);

  const handleSelectLesson = (lesson: PersonalLesson) => {
    setSelectedLessonId(lesson.id);
    setLessonDraft({
      ...lesson,
      test_cases: [...(lesson.test_cases || [])],
      quiz_questions: (lesson.quiz_questions || []).map((q) => ({
        ...q,
        options: [...(q.options || [])],
      })),
    });
  };

  const handleCreateCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) {
      setErrorMsg('Please enter a title for your private course.');
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.post('/practice/creator/courses', {
        title: newTitle.trim(),
        description: newDescription.trim(),
        language: newLanguage,
        objectives: newObjectives
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
      });
      const created: PersonalCourse = res.data.course;
      setCourses((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setActiveCourse(created);
      setShowNewForm(false);
      setNewTitle('');
      setNewDescription('');
      setNewObjectives('');
      setNewLanguage('python');
      flashSuccess(`Created private course "${created.title}".`);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      setErrorMsg(msg || 'Failed to create private course.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveCourseMeta = async () => {
    if (!activeCourse) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.put(`/practice/creator/courses/${activeCourse.id}`, {
        title: editTitle.trim(),
        description: editDescription.trim(),
        language: editLanguage,
        objectives: editObjectives
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
      });
      const updated: PersonalCourse = res.data.course;
      setActiveCourse(updated);
      setCourses((prev) => prev.map((c) => (c.id === updated.id ? { ...c, ...updated } : c)));
      flashSuccess('Course settings saved.');
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      setErrorMsg(msg || 'Failed to save course settings.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteCourse = async () => {
    if (!activeCourse) return;
    const confirmed = await confirmDialog({
      title: 'Delete private course?',
      message: `Delete "${activeCourse.title}" and all its lessons and revisions? This cannot be undone.`,
      confirmLabel: 'Delete Course',
      danger: true,
    });
    if (!confirmed) return;
    setBusy(true);
    try {
      await apiClient.delete(`/practice/creator/courses/${activeCourse.id}`);
      const remaining = courses.filter((c) => c.id !== activeCourse.id);
      setCourses(remaining);
      setActiveCourse(null);
      setLessonDraft(null);
      setSelectedLessonId(null);
      setSelectedId(remaining[0]?.id ?? null);
      flashSuccess('Private course deleted.');
    } catch {
      setErrorMsg('Failed to delete course.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddLesson = async (type: LessonType) => {
    if (!activeCourse) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const defaults: Partial<PersonalLesson> = {
        title: `New ${LESSON_TYPE_META[type].label}`,
        lesson_type: type,
        content_markdown: type === 'text' ? '# Lesson Notes\n\nWrite your explanation here.' : '',
        starter_code: type === 'code' ? 'def solve(x):\n    return x\n' : '',
        reference_solution: '',
        test_cases: type === 'code' ? [{ input: '1', expected: '1', hidden: false }] : [],
        quiz_questions:
          type === 'quiz'
            ? [{ question: 'Sample question?', options: ['Option A', 'Option B'], answer: 0, explanation: '' }]
            : [],
        simulation_path: type === 'simulation' ? '/simulations/' : '',
      };
      const res = await apiClient.post(`/practice/creator/courses/${activeCourse.id}/lessons`, defaults);
      const created: PersonalLesson = res.data.lesson;
      await fetchCourseDetail(activeCourse.id);
      handleSelectLesson(created);
      setCourses((prev) =>
        prev.map((c) => (c.id === activeCourse.id ? { ...c, lesson_count: (c.lesson_count || 0) + 1 } : c))
      );
      flashSuccess(`Added "${created.title}".`);
    } catch {
      setErrorMsg('Failed to add lesson.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveLesson = async () => {
    if (!activeCourse || !lessonDraft) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      await apiClient.put(
        `/practice/creator/courses/${activeCourse.id}/lessons/${lessonDraft.id}`,
        lessonDraft
      );
      await fetchCourseDetail(activeCourse.id);
      flashSuccess(`Saved lesson "${lessonDraft.title}".`);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      setErrorMsg(msg || 'Failed to save lesson.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteLesson = async (lessonId: string) => {
    if (!activeCourse) return;
    setBusy(true);
    try {
      await apiClient.delete(`/practice/creator/courses/${activeCourse.id}/lessons/${lessonId}`);
      await fetchCourseDetail(activeCourse.id);
      setCourses((prev) =>
        prev.map((c) =>
          c.id === activeCourse.id ? { ...c, lesson_count: Math.max(0, (c.lesson_count || 1) - 1) } : c
        )
      );
      flashSuccess('Lesson removed.');
    } catch {
      setErrorMsg('Failed to delete lesson.');
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async () => {
    if (!activeCourse) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.post(`/practice/creator/courses/${activeCourse.id}/publish`, {});
      const rev: PersonalRevision = res.data.revision;
      await fetchCourseDetail(activeCourse.id);
      await fetchCourses();
      setTab('revisions');
      flashSuccess(`Published immutable private revision v${rev.version_number}.`);
    } catch (err: unknown) {
      const data = (err as { response?: { data?: { error?: string; details?: string[] } } })?.response?.data;
      const details = data?.details?.length ? ` ${data.details.join(' ')}` : '';
      setErrorMsg((data?.error || 'Publish failed.') + details);
    } finally {
      setBusy(false);
    }
  };

  if (!user && !loadingList) {
    return (
      <IndividualShell
        activePage="create"
        title="Creator Workspace"
        subtitle="Build private personal courses with lessons, code challenges, quizzes, and simulations"
      >
        <div className={styles.emptyState}>
          <Lock size={32} />
          <p>Please sign in to access your private Creator Workspace.</p>
          <button className={styles.primaryBtn} onClick={() => router.push('/login?next=/practice/create')}>
            Sign In
          </button>
        </div>
      </IndividualShell>
    );
  }

  return (
    <IndividualShell
      activePage="create"
      title="Creator Workspace"
      subtitle="Author private personal courses with immutable revision history (visible only to you)"
      breadcrumbs={[{ label: 'Practice', href: '/practice' }, { label: 'Create' }]}
    >
      <div className={styles.workspace}>
        {/* Left Sidebar: Private Course List + New Course Form */}
        <aside className={styles.sidebarCard}>
          <div className={styles.sidebarHeader}>
            <h2 className={styles.sidebarTitle}>
              <BookOpen size={17} /> My Private Courses
            </h2>
            <button className={styles.primaryBtn} onClick={() => setShowNewForm((v) => !v)}>
              <Plus size={15} /> New
            </button>
          </div>

          {loadingList ? (
            <div className={styles.emptyState}>
              <Loader2 size={20} /> Loading courses...
            </div>
          ) : courses.length === 0 ? (
            <div className={styles.emptyState}>
              <Lock size={24} />
              <p style={{ margin: 0, fontSize: 13 }}>No private courses yet. Click &ldquo;New&rdquo; to create one.</p>
            </div>
          ) : (
            <div className={styles.courseList}>
              {courses.map((course) => (
                <button
                  key={course.id}
                  type="button"
                  onClick={() => {
                    setShowNewForm(false);
                    setSelectedId(course.id);
                    setTab('editor');
                  }}
                  className={`${styles.courseItem} ${course.id === selectedId && !showNewForm ? styles.courseItemActive : ''}`}
                >
                  <p className={styles.courseItemTitle}>{course.title}</p>
                  <div className={styles.courseItemMeta}>
                    <span className={styles.badgePrivate}>
                      <Lock size={10} /> Private
                    </span>
                    <span className={course.status === 'published' ? styles.badgePublished : styles.badgeDraft}>
                      {course.status === 'published' ? `v${course.published_version}` : 'Draft'}
                    </span>
                    <span>{course.lesson_count || 0} lessons</span>
                    <span>{course.language}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </aside>

        {/* Main Editor Area */}
        <section className={styles.mainCard}>
          {errorMsg && (
            <div className={styles.noticeError} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <AlertCircle size={16} /> <span>{errorMsg}</span>
            </div>
          )}
          {successMsg && (
            <div className={styles.noticeSuccess} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <CheckCircle2 size={16} /> <span>{successMsg}</span>
            </div>
          )}

          {loadingCourse ? (
            <div className={styles.emptyState}>
              <Loader2 size={24} /> Loading course workspace...
            </div>
          ) : showNewForm ? (
            <form onSubmit={handleCreateCourse} className={styles.lessonEditor}>
              <div className={styles.topBar}>
                <div>
                  <h2 style={{ margin: '0 0 4px', fontSize: 20, color: '#0f172a' }}>New Private Course</h2>
                  <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>
                    Strictly private to your account. Add lessons, challenges, and quizzes after creation.
                  </p>
                </div>
              </div>
              <div className={styles.formGrid}>
                <div>
                  <label className={styles.label}>Title</label>
                  <input
                    className={styles.input}
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="e.g. Graph Theory Practice"
                    required
                  />
                </div>
                <div>
                  <label className={styles.label}>Language</label>
                  <select
                    className={styles.select}
                    value={newLanguage}
                    onChange={(e) => setNewLanguage(e.target.value)}
                  >
                    {LANGUAGES.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={styles.label}>Description</label>
                  <textarea
                    className={styles.textarea}
                    value={newDescription}
                    onChange={(e) => setNewDescription(e.target.value)}
                    placeholder="What will you practice in this course?"
                  />
                </div>
                <div>
                  <label className={styles.label}>Learning Objectives (one per line)</label>
                  <textarea
                    className={styles.textarea}
                    value={newObjectives}
                    onChange={(e) => setNewObjectives(e.target.value)}
                    placeholder={'Master BFS/DFS\nSolve shortest path problems'}
                  />
                </div>
              </div>
              <div className={styles.inlineRow}>
                <button type="submit" className={styles.primaryBtn} disabled={busy}>
                  {busy ? <Loader2 size={14} /> : <Plus size={14} />} Create Private Course
                </button>
                <button type="button" className={styles.secondaryBtn} onClick={() => setShowNewForm(false)}>
                  Cancel
                </button>
              </div>
            </form>
          ) : !activeCourse ? (
            <div className={styles.emptyState}>
              <BookOpen size={36} />
              <h3 style={{ margin: 0, color: '#1e293b' }}>Select or create a private course</h3>
              <p style={{ margin: 0, maxWidth: 420, fontSize: 13.5 }}>
                Your personal courses stay strictly private to your account. Add text notes, coding challenges,
                quizzes, and simulations, then publish immutable revisions (v1, v2, ...).
              </p>
              <button className={styles.primaryBtn} onClick={() => setShowNewForm(true)}>
                <Plus size={15} /> New Private Course
              </button>
            </div>
          ) : (
            <>
              <div className={styles.topBar}>
                <div>
                  <h2 style={{ margin: '0 0 6px', fontSize: 20, color: '#0f172a' }}>{activeCourse.title}</h2>
                  <div className={styles.courseItemMeta}>
                    <span className={styles.badgePrivate}>
                      <Lock size={11} /> Strictly Private
                    </span>
                    <span className={activeCourse.status === 'published' ? styles.badgePublished : styles.badgeDraft}>
                      {activeCourse.status === 'published'
                        ? `Published v${activeCourse.published_version}`
                        : 'Draft (unpublished)'}
                    </span>
                    <span>Slug: {activeCourse.slug}</span>
                  </div>
                </div>
                <div className={styles.inlineRow}>
                  <button className={styles.primaryBtn} onClick={handlePublish} disabled={busy}>
                    <Send size={14} /> Publish Private Revision
                  </button>
                  <button className={styles.dangerBtn} onClick={handleDeleteCourse} disabled={busy}>
                    <Trash2 size={14} /> Delete
                  </button>
                </div>
              </div>

              <div className={styles.tabRow}>
                <button
                  type="button"
                  className={`${styles.tabBtn} ${tab === 'editor' ? styles.tabBtnActive : ''}`}
                  onClick={() => setTab('editor')}
                >
                  <Code2 size={15} /> Course &amp; Lessons Editor
                </button>
                <button
                  type="button"
                  className={`${styles.tabBtn} ${tab === 'preview' ? styles.tabBtnActive : ''}`}
                  onClick={() => setTab('preview')}
                >
                  <Eye size={15} /> Live Preview
                </button>
                <button
                  type="button"
                  className={`${styles.tabBtn} ${tab === 'revisions' ? styles.tabBtnActive : ''}`}
                  onClick={() => setTab('revisions')}
                >
                  <History size={15} /> Version History ({activeCourse.revisions?.length || 0})
                </button>
              </div>

              {tab === 'editor' && (
                <>
                  {/* Course Metadata */}
                  <div className={styles.formGrid}>
                    <div>
                      <label className={styles.label}>Course Title</label>
                      <input
                        className={styles.input}
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className={styles.label}>Primary Language</label>
                      <select
                        className={styles.select}
                        value={editLanguage}
                        onChange={(e) => setEditLanguage(e.target.value)}
                      >
                        {LANGUAGES.map((lang) => (
                          <option key={lang} value={lang}>
                            {lang}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className={styles.label}>Description</label>
                      <textarea
                        className={styles.textarea}
                        value={editDescription}
                        onChange={(e) => setEditDescription(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className={styles.label}>Objectives (one per line)</label>
                      <textarea
                        className={styles.textarea}
                        value={editObjectives}
                        onChange={(e) => setEditObjectives(e.target.value)}
                      />
                    </div>
                    <div className={styles.fieldFull}>
                      <button className={styles.secondaryBtn} onClick={handleSaveCourseMeta} disabled={busy}>
                        <Save size={14} /> Save Course Details
                      </button>
                    </div>
                  </div>

                  {/* Ordered Lessons Builder */}
                  <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: 16 }}>
                    <div className={styles.sidebarHeader} style={{ marginBottom: 12, flexWrap: 'wrap' }}>
                      <h3 style={{ margin: 0, fontSize: 15, color: '#1e293b' }}>Ordered Lessons</h3>
                      <div className={styles.inlineRow}>
                        {(['text', 'code', 'quiz', 'simulation'] as LessonType[]).map((type) => {
                          const { label, Icon } = LESSON_TYPE_META[type];
                          return (
                            <button
                              key={type}
                              type="button"
                              className={styles.secondaryBtn}
                              onClick={() => handleAddLesson(type)}
                              disabled={busy}
                            >
                              <Icon size={13} /> + {label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className={styles.lessonSplit}>
                      <div className={styles.lessonList}>
                        {(activeCourse.lessons || []).length === 0 ? (
                          <p style={{ fontSize: 13, color: '#64748b' }}>
                            No lessons yet. Add a text, code, quiz, or simulation lesson above.
                          </p>
                        ) : (
                          (activeCourse.lessons || []).map((lesson, idx) => {
                            const { Icon } = LESSON_TYPE_META[lesson.lesson_type] || LESSON_TYPE_META.code;
                            return (
                              <button
                                key={lesson.id}
                                type="button"
                                onClick={() => handleSelectLesson(lesson)}
                                className={`${styles.lessonItem} ${
                                  lesson.id === selectedLessonId ? styles.lessonItemActive : ''
                                }`}
                              >
                                <span style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                                  <Icon size={14} />
                                  <span style={{ fontSize: 13, fontWeight: 600, color: '#1e293b' }}>
                                    {idx + 1}. {lesson.title}
                                  </span>
                                </span>
                                <span style={{ fontSize: 11, color: '#64748b', textTransform: 'uppercase' }}>
                                  {lesson.lesson_type}
                                </span>
                              </button>
                            );
                          })
                        )}
                      </div>

                      {lessonDraft ? (
                        <div className={styles.lessonEditor}>
                          <div className={styles.formGrid}>
                            <div>
                              <label className={styles.label}>Lesson Title</label>
                              <input
                                className={styles.input}
                                value={lessonDraft.title}
                                onChange={(e) => setLessonDraft({ ...lessonDraft, title: e.target.value })}
                              />
                            </div>
                            <div className={styles.inlineRow}>
                              <div style={{ flex: 1 }}>
                                <label className={styles.label}>Type</label>
                                <select
                                  className={styles.select}
                                  value={lessonDraft.lesson_type}
                                  onChange={(e) =>
                                    setLessonDraft({
                                      ...lessonDraft,
                                      lesson_type: e.target.value as LessonType,
                                    })
                                  }
                                >
                                  {(['text', 'code', 'quiz', 'simulation'] as LessonType[]).map((t) => (
                                    <option key={t} value={t}>
                                      {LESSON_TYPE_META[t].label}
                                    </option>
                                  ))}
                                </select>
                              </div>
                              <div style={{ width: 90 }}>
                                <label className={styles.label}>Order</label>
                                <input
                                  type="number"
                                  className={styles.input}
                                  value={lessonDraft.order_index}
                                  onChange={(e) =>
                                    setLessonDraft({
                                      ...lessonDraft,
                                      order_index: Number(e.target.value) || 0,
                                    })
                                  }
                                />
                              </div>
                            </div>
                          </div>

                          <div>
                            <label className={styles.label}>Content (Markdown)</label>
                            <textarea
                              className={styles.textarea}
                              value={lessonDraft.content_markdown}
                              onChange={(e) =>
                                setLessonDraft({ ...lessonDraft, content_markdown: e.target.value })
                              }
                            />
                          </div>

                          {lessonDraft.lesson_type === 'code' && (
                            <>
                              <div>
                                <label className={styles.label}>Starter Code</label>
                                <textarea
                                  className={`${styles.textarea} ${styles.codeArea}`}
                                  value={lessonDraft.starter_code}
                                  onChange={(e) =>
                                    setLessonDraft({ ...lessonDraft, starter_code: e.target.value })
                                  }
                                />
                              </div>
                              <div>
                                <label className={styles.label}>Reference Solution (private)</label>
                                <textarea
                                  className={`${styles.textarea} ${styles.codeArea}`}
                                  value={lessonDraft.reference_solution}
                                  onChange={(e) =>
                                    setLessonDraft({ ...lessonDraft, reference_solution: e.target.value })
                                  }
                                />
                              </div>
                              <div>
                                <div className={styles.sidebarHeader} style={{ marginBottom: 6 }}>
                                  <label className={styles.label} style={{ margin: 0 }}>
                                    Test Cases
                                  </label>
                                  <button
                                    type="button"
                                    className={styles.secondaryBtn}
                                    onClick={() =>
                                      setLessonDraft({
                                        ...lessonDraft,
                                        test_cases: [
                                          ...lessonDraft.test_cases,
                                          { input: '', expected: '', hidden: false },
                                        ],
                                      })
                                    }
                                  >
                                    <Plus size={12} /> Add Case
                                  </button>
                                </div>
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                  {lessonDraft.test_cases.map((tc, i) => (
                                    <div key={i} className={styles.testCaseRow}>
                                      <input
                                        className={styles.input}
                                        placeholder="Input"
                                        value={tc.input}
                                        onChange={(e) => {
                                          const next = [...lessonDraft.test_cases];
                                          next[i] = { ...tc, input: e.target.value };
                                          setLessonDraft({ ...lessonDraft, test_cases: next });
                                        }}
                                      />
                                      <input
                                        className={styles.input}
                                        placeholder="Expected Output"
                                        value={tc.expected}
                                        onChange={(e) => {
                                          const next = [...lessonDraft.test_cases];
                                          next[i] = { ...tc, expected: e.target.value };
                                          setLessonDraft({ ...lessonDraft, test_cases: next });
                                        }}
                                      />
                                      <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
                                        <input
                                          type="checkbox"
                                          checked={tc.hidden}
                                          onChange={(e) => {
                                            const next = [...lessonDraft.test_cases];
                                            next[i] = { ...tc, hidden: e.target.checked };
                                            setLessonDraft({ ...lessonDraft, test_cases: next });
                                          }}
                                        />
                                        Hidden
                                      </label>
                                      <button
                                        type="button"
                                        className={styles.dangerBtn}
                                        onClick={() =>
                                          setLessonDraft({
                                            ...lessonDraft,
                                            test_cases: lessonDraft.test_cases.filter((_, idx) => idx !== i),
                                          })
                                        }
                                      >
                                        <Trash2 size={12} />
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            </>
                          )}

                          {lessonDraft.lesson_type === 'quiz' && (
                            <div>
                              <div className={styles.sidebarHeader} style={{ marginBottom: 6 }}>
                                <label className={styles.label} style={{ margin: 0 }}>
                                  Quiz Questions
                                </label>
                                <button
                                  type="button"
                                  className={styles.secondaryBtn}
                                  onClick={() =>
                                    setLessonDraft({
                                      ...lessonDraft,
                                      quiz_questions: [
                                        ...lessonDraft.quiz_questions,
                                        {
                                          question: '',
                                          options: ['Option A', 'Option B'],
                                          answer: 0,
                                          explanation: '',
                                        },
                                      ],
                                    })
                                  }
                                >
                                  <Plus size={12} /> Add Question
                                </button>
                              </div>
                              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                                {lessonDraft.quiz_questions.map((q, qi) => (
                                  <div key={qi} className={styles.quizCard}>
                                    <div className={styles.inlineRow}>
                                      <input
                                        className={styles.input}
                                        style={{ flex: 1 }}
                                        placeholder="Question prompt"
                                        value={q.question}
                                        onChange={(e) => {
                                          const next = [...lessonDraft.quiz_questions];
                                          next[qi] = { ...q, question: e.target.value };
                                          setLessonDraft({ ...lessonDraft, quiz_questions: next });
                                        }}
                                      />
                                      <button
                                        type="button"
                                        className={styles.dangerBtn}
                                        onClick={() =>
                                          setLessonDraft({
                                            ...lessonDraft,
                                            quiz_questions: lessonDraft.quiz_questions.filter((_, idx) => idx !== qi),
                                          })
                                        }
                                      >
                                        <Trash2 size={12} />
                                      </button>
                                    </div>
                                    <label className={styles.label} style={{ margin: 0 }}>
                                      Options (one per line)
                                    </label>
                                    <textarea
                                      className={styles.textarea}
                                      style={{ minHeight: 68 }}
                                      value={(q.options || []).join('\n')}
                                      onChange={(e) => {
                                        const next = [...lessonDraft.quiz_questions];
                                        next[qi] = { ...q, options: e.target.value.split('\n') };
                                        setLessonDraft({ ...lessonDraft, quiz_questions: next });
                                      }}
                                    />
                                    <div className={styles.inlineRow}>
                                      <label className={styles.label} style={{ margin: 0 }}>
                                        Correct option:
                                      </label>
                                      <select
                                        className={styles.select}
                                        style={{ width: 'auto', minWidth: 160, maxWidth: '100%' }}
                                        value={Math.min(Math.max(0, q.answer), Math.max(0, (q.options?.length || 1) - 1))}
                                        onChange={(e) => {
                                          const next = [...lessonDraft.quiz_questions];
                                          next[qi] = { ...q, answer: Number(e.target.value) || 0 };
                                          setLessonDraft({ ...lessonDraft, quiz_questions: next });
                                        }}
                                      >
                                        {(q.options?.length ? q.options : ['Option A']).map((opt, oi) => (
                                          <option key={oi} value={oi}>
                                            {oi + 1}. {opt.trim() || `Option ${oi + 1}`}
                                          </option>
                                        ))}
                                      </select>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {lessonDraft.lesson_type === 'simulation' && (
                            <div>
                              <label className={styles.label}>Local Simulation Path</label>
                              <input
                                className={styles.input}
                                placeholder="/simulations/sorting/index.html"
                                value={lessonDraft.simulation_path}
                                onChange={(e) =>
                                  setLessonDraft({ ...lessonDraft, simulation_path: e.target.value })
                                }
                              />
                            </div>
                          )}

                          <div className={styles.inlineRow} style={{ justifyContent: 'space-between' }}>
                            <button className={styles.primaryBtn} onClick={handleSaveLesson} disabled={busy}>
                              <Save size={14} /> Save Lesson
                            </button>
                            <button
                              className={styles.dangerBtn}
                              onClick={() => handleDeleteLesson(lessonDraft.id)}
                              disabled={busy}
                            >
                              <Trash2 size={14} /> Remove Lesson
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className={styles.previewCard}>
                          <p style={{ margin: 0, fontSize: 13.5, color: '#64748b' }}>
                            Select a lesson on the left to edit its content, starter code, test cases, quiz, or
                            simulation path.
                          </p>
                        </div>
                      )}
                    </div>
                  </div>
                </>
              )}

              {tab === 'preview' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div className={styles.previewCard}>
                    <h3 style={{ margin: 0, color: '#0f172a' }}>{editTitle || activeCourse.title}</h3>
                    <p style={{ margin: 0, fontSize: 13.5, color: '#475569' }}>
                      {editDescription || 'No description provided.'}
                    </p>
                    {editObjectives.trim() && (
                      <ul style={{ margin: '4px 0 0', paddingLeft: 20, fontSize: 13, color: '#334155' }}>
                        {editObjectives
                          .split('\n')
                          .map((s) => s.trim())
                          .filter(Boolean)
                          .map((obj, idx) => (
                            <li key={idx}>{obj}</li>
                          ))}
                      </ul>
                    )}
                  </div>
                  {(activeCourse.lessons || []).map((lesson, idx) => (
                    <div key={lesson.id} className={styles.previewCard}>
                      <div className={styles.sidebarHeader}>
                        <strong style={{ color: '#1e293b' }}>
                          {idx + 1}. {lesson.title}
                        </strong>
                        <span className={styles.badgePrivate}>{lesson.lesson_type}</span>
                      </div>
                      {lesson.content_markdown && (
                        <pre
                          style={{
                            margin: 0,
                            whiteSpace: 'pre-wrap',
                            fontFamily: 'inherit',
                            fontSize: 13,
                            color: '#334155',
                          }}
                        >
                          {lesson.content_markdown}
                        </pre>
                      )}
                      {lesson.lesson_type === 'code' && lesson.starter_code && (
                        <pre
                          style={{
                            margin: 0,
                            padding: 12,
                            borderRadius: 9,
                            background: '#0f172a',
                            color: '#e2e8f0',
                            fontSize: 12,
                            overflowX: 'auto',
                          }}
                        >
                          {lesson.starter_code}
                        </pre>
                      )}
                      {lesson.lesson_type === 'quiz' && (
                        <p style={{ margin: 0, fontSize: 12.5, color: '#475569' }}>
                          {lesson.quiz_questions?.length || 0} question(s) configured
                        </p>
                      )}
                      {lesson.lesson_type === 'simulation' && (
                        <p style={{ margin: 0, fontSize: 12.5, color: '#475569' }}>
                          Simulation path: <code>{lesson.simulation_path || 'not set'}</code>
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {tab === 'revisions' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {(activeCourse.revisions || []).length === 0 ? (
                    <div className={styles.emptyState}>
                      <History size={28} />
                      <p style={{ margin: 0, fontSize: 13.5 }}>
                        No published revisions yet. Click &ldquo;Publish Private Revision&rdquo; to snapshot v1.
                      </p>
                    </div>
                  ) : (
                    (activeCourse.revisions || []).map((rev) => (
                      <div key={rev.id} className={styles.revisionRow}>
                        <div className={styles.inlineRow}>
                          <span className={styles.badgePublished}>v{rev.version_number}</span>
                          <span style={{ color: '#334155', fontWeight: 600 }}>
                            Immutable Private Snapshot
                          </span>
                        </div>
                        <span style={{ color: '#64748b', fontSize: 12.5 }}>
                          {rev.published_at ? new Date(rev.published_at).toLocaleString() : '—'}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </IndividualShell>
  );
}
