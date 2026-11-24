'use client';

import { Fragment, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { TablePagination } from '@/components/ui/TablePagination';
import { confirmDialog } from '@/components/ui/confirm';
import { toast } from '@/components/ui/toast';
import {
  Loader2, RefreshCw, Plus, BookOpen, ChevronRight, Trash2,
  Pencil, Globe, GlobeLock, Search, X, Calendar, Trophy, Award, Flame,
} from 'lucide-react';
import {
  adminContentService, adminOpsService,
  type AdminPlatformCourse, type AdminPlatformExercise, type AdminProblemBankRow,
} from '@/services/admin.service';
import styles from '../users/page.module.css';

type Tab = 'courses' | 'study_plans' | 'problems' | 'gamification' | 'contests';

const PROBLEM_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'no_tests', label: 'Missing test cases' },
  { key: 'disabled', label: 'Disabled' },
  { key: 'zero_solves', label: 'No solves yet' },
];

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

interface StudyPlanItem {
  id: string;
  slug: string;
  title: string;
  description?: string | null;
  icon?: string;
  difficulty_mix?: string;
  estimated_days?: number | null;
  is_premium?: boolean;
  sections?: { id: string; title: string; problem_ids?: string[] }[];
}

interface DailyScheduleItem {
  date: string;
  problem_id: string;
  slug: string;
  title: string;
  difficulty: string;
  is_active: boolean;
}

interface QuestItem {
  id: string;
  slug: string;
  title: string;
  description?: string | null;
  quest_type: string;
  target_count: number;
  xp_reward: number;
  is_active: boolean;
}

interface BadgeItem {
  id: string;
  slug: string;
  name: string;
  description?: string | null;
  icon?: string;
  category?: string;
  is_active: boolean;
}

interface ContestItem {
  id: string;
  title: string;
  description?: string | null;
  starts_at: string;
  ends_at: string;
  problem_ids: string[];
  status?: string;
}

export default function ContentLibraryPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>('courses');

  // ── Courses state ──
  const [courseSearch, setCourseSearch] = useState('');
  const [expandedCourseId, setExpandedCourseId] = useState<string | null>(null);
  const [courseModalOpen, setCourseModalOpen] = useState(false);
  const [editingCourse, setEditingCourse] = useState<AdminPlatformCourse | null>(null);
  const [courseForm, setCourseForm] = useState({ title: '', slug: '', difficulty: 'beginner', language: 'python', description: '', free_preview_count: '' });

  // Lesson / Exercise quick modal
  const [lessonCourseId, setLessonCourseId] = useState<string | null>(null);
  const [editingExercise, setEditingExercise] = useState<AdminPlatformExercise | null>(null);
  const [lessonForm, setLessonForm] = useState({
    title: '',
    exercise_type: 'reading',
    difficulty: 'easy',
    xp_reward: 10,
    description: '',
    hint_text: '',
  });

  // ── Study Plans state ──
  const [planModalOpen, setPlanModalOpen] = useState(false);
  const [editingPlan, setEditingPlan] = useState<StudyPlanItem | null>(null);
  const [planForm, setPlanForm] = useState({ slug: '', title: '', description: '', icon: '🎯', difficulty_mix: 'Mixed', estimated_days: 14, is_premium: false });
  const [sectionPlanId, setSectionPlanId] = useState<string | null>(null);
  const [sectionForm, setSectionForm] = useState({ title: '', problem_ids: '' });

  // ── Problems & Daily Challenge state ──
  const [pFilter, setPFilter] = useState('all');
  const [pPage, setPPage] = useState(1);
  const [dailyForm, setDailyForm] = useState({ date: new Date().toISOString().slice(0, 10), problem_id: '' });

  // ── Quests & Badges state ──
  const [questModalOpen, setQuestModalOpen] = useState(false);
  const [editingQuest, setEditingQuest] = useState<QuestItem | null>(null);
  const [questForm, setQuestForm] = useState({ slug: '', title: '', description: '', quest_type: 'daily', target_count: 1, xp_reward: 25, is_active: true });

  const [badgeModalOpen, setBadgeModalOpen] = useState(false);
  const [editingBadge, setEditingBadge] = useState<BadgeItem | null>(null);
  const [badgeForm, setBadgeForm] = useState({ slug: '', name: '', description: '', icon: '🏅', category: 'general', is_active: true });

  // ── Contests state ──
  const [contestModalOpen, setContestModalOpen] = useState(false);
  const [editingContest, setEditingContest] = useState<ContestItem | null>(null);
  const [contestForm, setContestForm] = useState({ title: '', description: '', starts_at: '', ends_at: '', problem_ids: '' });

  // ── Queries ──
  const { data: coursesData, isLoading: coursesLoading, refetch: refetchCourses } = useQuery({
    queryKey: ['admin-content-courses'],
    queryFn: () => adminContentService.listCourses(),
  });

  const { data: expandedExercises, isLoading: exercisesLoading } = useQuery({
    queryKey: ['admin-content-exercises', expandedCourseId],
    queryFn: () => adminContentService.listExercises(expandedCourseId!),
    enabled: Boolean(expandedCourseId),
  });

  const { data: studyPlansData, isLoading: plansLoading } = useQuery({
    queryKey: ['admin-content-study-plans'],
    queryFn: () => adminOpsService.getStudyPlans(),
    enabled: tab === 'study_plans',
  });

  const { data: problemsData, isLoading: problemsLoading } = useQuery({
    queryKey: ['admin-content-problems', pFilter, pPage],
    queryFn: () => adminContentService.listProblems(pFilter, pPage),
    enabled: tab === 'problems',
    placeholderData: (prev) => prev,
  });

  const { data: dailyData } = useQuery({
    queryKey: ['admin-content-daily-schedule'],
    queryFn: () => adminOpsService.getDailySchedule(),
    enabled: tab === 'problems',
  });

  const { data: questsData, isLoading: questsLoading } = useQuery({
    queryKey: ['admin-content-quests'],
    queryFn: () => adminOpsService.getQuests(),
    enabled: tab === 'gamification',
  });

  const { data: badgesData, isLoading: badgesLoading } = useQuery({
    queryKey: ['admin-content-badges'],
    queryFn: () => adminOpsService.getBadges(),
    enabled: tab === 'gamification',
  });

  const { data: contestsData, isLoading: contestsLoading } = useQuery({
    queryKey: ['admin-content-contests'],
    queryFn: () => adminOpsService.getContests(),
    enabled: tab === 'contests',
  });

  const courses = useMemo(() => {
    const list = coursesData?.courses ?? [];
    const q = courseSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((c) => c.title.toLowerCase().includes(q) || c.slug.toLowerCase().includes(q));
  }, [coursesData, courseSearch]);

  const studyPlans = (studyPlansData?.study_plans ?? []) as unknown as StudyPlanItem[];
  const dailySchedule = (dailyData?.schedule ?? []) as unknown as DailyScheduleItem[];
  const quests = (questsData?.quests ?? []) as unknown as QuestItem[];
  const badges = (badgesData?.badges ?? []) as unknown as BadgeItem[];
  const contests = (contestsData?.contests ?? []) as unknown as ContestItem[];

  // ── Mutations ──
  const saveCourseMutation = useMutation({
    mutationFn: () => {
      const rawPreview = courseForm.free_preview_count.trim();
      const freePreviewCount = rawPreview === '' ? null : Math.max(0, Math.floor(Number(rawPreview)));
      if (editingCourse) {
        return adminContentService.updateCourse(editingCourse.id, {
          title: courseForm.title.trim(),
          difficulty: courseForm.difficulty,
          language: courseForm.language.trim() || 'python',
          description: courseForm.description.trim() || null,
          free_preview_count: Number.isFinite(freePreviewCount) ? freePreviewCount : null,
        } as Record<string, unknown>);
      }
      return adminContentService.createCourse({
        title: courseForm.title.trim(),
        slug: courseForm.slug.trim().toLowerCase(),
        difficulty: courseForm.difficulty,
        language: courseForm.language.trim() || 'python',
        description: courseForm.description.trim() || undefined,
        is_published: false,
        ...(Number.isFinite(freePreviewCount) ? { free_preview_count: freePreviewCount } : {}),
      } as Parameters<typeof adminContentService.createCourse>[0]);
    },
    onSuccess: () => {
      toast.success(editingCourse ? 'Course updated.' : 'Course created as draft.');
      setCourseModalOpen(false);
      setEditingCourse(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save course.'),
  });

  const toggleCoursePublishMutation = useMutation({
    mutationFn: (c: AdminPlatformCourse) => adminContentService.updateCourse(c.id, { is_published: !c.is_published }),
    onSuccess: (_, c) => {
      toast.success(c.is_published ? 'Course unpublished.' : 'Course published.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not update publish state.'),
  });

  const deleteCourseMutation = useMutation({
    mutationFn: (id: string) => adminContentService.deleteCourse(id),
    onSuccess: () => {
      toast.success('Course deleted.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not delete course.'),
  });

  const saveLessonMutation = useMutation({
    mutationFn: () => {
      const payload = {
        title: lessonForm.title.trim(),
        exercise_type: lessonForm.exercise_type,
        difficulty: lessonForm.difficulty,
        xp_reward: Number(lessonForm.xp_reward) || 10,
        description: lessonForm.description.trim(),
        hint_text: lessonForm.hint_text.trim() || null,
      };
      if (editingExercise) return adminContentService.updateExercise(editingExercise.id, payload);
      return adminContentService.createExercise(lessonCourseId!, { ...payload, is_published: false });
    },
    onSuccess: () => {
      toast.success(editingExercise ? 'Lesson updated.' : 'Lesson created as draft.');
      setLessonCourseId(null);
      setEditingExercise(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-exercises', expandedCourseId] });
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save lesson.'),
  });

  const deleteLessonMutation = useMutation({
    mutationFn: (id: string) => adminContentService.deleteExercise(id),
    onSuccess: () => {
      toast.success('Lesson deleted.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-exercises', expandedCourseId] });
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not delete lesson.'),
  });

  const savePlanMutation = useMutation({
    mutationFn: () => {
      const payload = {
        title: planForm.title.trim(),
        description: planForm.description.trim() || null,
        icon: planForm.icon || '🎯',
        difficulty_mix: planForm.difficulty_mix,
        estimated_days: Number(planForm.estimated_days) || null,
        is_premium: planForm.is_premium,
      };
      if (editingPlan) return adminOpsService.updateStudyPlan(editingPlan.id, payload);
      return adminOpsService.createStudyPlan({ ...payload, slug: planForm.slug.trim().toLowerCase() });
    },
    onSuccess: () => {
      toast.success(editingPlan ? 'Study plan updated.' : 'Study plan created.');
      setPlanModalOpen(false);
      setEditingPlan(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-study-plans'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save study plan.'),
  });

  const deletePlanMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.deleteStudyPlan(id),
    onSuccess: () => {
      toast.success('Study plan deleted.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-study-plans'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not delete study plan.'),
  });

  const addSectionMutation = useMutation({
    mutationFn: () =>
      adminOpsService.addStudyPlanSection(sectionPlanId!, {
        title: sectionForm.title.trim(),
        problem_ids: sectionForm.problem_ids.split(',').map((s) => s.trim()).filter(Boolean),
      }),
    onSuccess: () => {
      toast.success('Section added.');
      setSectionPlanId(null);
      setSectionForm({ title: '', problem_ids: '' });
      void queryClient.invalidateQueries({ queryKey: ['admin-content-study-plans'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not add section.'),
  });

  const deleteSectionMutation = useMutation({
    mutationFn: ({ planId, sectionId }: { planId: string; sectionId: string }) =>
      adminOpsService.deleteStudyPlanSection(planId, sectionId),
    onSuccess: () => {
      toast.success('Section deleted.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-study-plans'] });
    },
  });

  const toggleProblemMutation = useMutation({
    mutationFn: (p: AdminProblemBankRow) => adminContentService.toggleProblem(p.id, !p.is_active),
    onSuccess: (_, p) => {
      toast.success(p.is_active ? 'Problem disabled.' : 'Problem enabled.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-problems'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not toggle problem.'),
  });

  const assignDailyMutation = useMutation({
    mutationFn: () => adminOpsService.assignDailyChallenge({ date: dailyForm.date, problem_id: dailyForm.problem_id.trim() }),
    onSuccess: () => {
      toast.success('Daily challenge scheduled.');
      setDailyForm((f) => ({ ...f, problem_id: '' }));
      void queryClient.invalidateQueries({ queryKey: ['admin-content-daily-schedule'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not schedule daily challenge.'),
  });

  const saveQuestMutation = useMutation({
    mutationFn: () => {
      const payload = {
        title: questForm.title.trim(),
        description: questForm.description.trim() || null,
        quest_type: questForm.quest_type,
        target_count: Number(questForm.target_count) || 1,
        xp_reward: Number(questForm.xp_reward) || 0,
        is_active: questForm.is_active,
      };
      if (editingQuest) return adminOpsService.updateQuest(editingQuest.id, payload);
      return adminOpsService.createQuest({ ...payload, slug: questForm.slug.trim().toLowerCase() });
    },
    onSuccess: () => {
      toast.success(editingQuest ? 'Quest updated.' : 'Quest created.');
      setQuestModalOpen(false);
      setEditingQuest(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-quests'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save quest.'),
  });

  const deleteQuestMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.deleteQuest(id),
    onSuccess: () => { toast.success('Quest deleted.'); void queryClient.invalidateQueries({ queryKey: ['admin-content-quests'] }); },
  });

  const saveBadgeMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: badgeForm.name.trim(),
        description: badgeForm.description.trim() || null,
        icon: badgeForm.icon || '🏅',
        category: badgeForm.category || 'general',
        is_active: badgeForm.is_active,
      };
      if (editingBadge) return adminOpsService.updateBadge(editingBadge.id, payload);
      return adminOpsService.createBadge({ ...payload, slug: badgeForm.slug.trim().toLowerCase() });
    },
    onSuccess: () => {
      toast.success(editingBadge ? 'Badge updated.' : 'Badge created.');
      setBadgeModalOpen(false);
      setEditingBadge(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-badges'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save badge.'),
  });

  const deleteBadgeMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.deleteBadge(id),
    onSuccess: () => { toast.success('Badge deleted.'); void queryClient.invalidateQueries({ queryKey: ['admin-content-badges'] }); },
  });

  const saveContestMutation = useMutation({
    mutationFn: () => {
      const payload = {
        title: contestForm.title.trim(),
        description: contestForm.description.trim() || null,
        starts_at: new Date(contestForm.starts_at).toISOString(),
        ends_at: new Date(contestForm.ends_at).toISOString(),
        problem_ids: contestForm.problem_ids.split(',').map((s) => s.trim()).filter(Boolean),
      };
      if (editingContest) return adminOpsService.updateContest(editingContest.id, payload);
      return adminOpsService.createContest(payload);
    },
    onSuccess: () => {
      toast.success(editingContest ? 'Contest updated.' : 'Contest created.');
      setContestModalOpen(false);
      setEditingContest(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-contests'] });
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save contest.'),
  });

  const deleteContestMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.deleteContest(id),
    onSuccess: () => { toast.success('Contest deleted.'); void queryClient.invalidateQueries({ queryKey: ['admin-content-contests'] }); },
  });

  if (coursesLoading && !coursesData) {
    return (
      <AdminShell activePage="Content Library">
        <RouteSkeleton label="Loading content library…" variant="table" />
      </AdminShell>
    );
  }

  return (
    <AdminShell activePage="Content Library">
      <div className={styles.pageHeader}>
        <div>
          <h1 className={styles.pageTitle}>Content Library</h1>
          <p className={styles.pageSubtitle}>
            Manage platform courses, study plans, problem bank, daily challenges, quests, badges, and contests.
          </p>
        </div>
        <div className={styles.headerActions}>
          <button type="button" className={styles.btnSecondary} onClick={() => void refetchCourses()}>
            <RefreshCw size={14} /> Refresh
          </button>
          {tab === 'courses' && (
            <button
              type="button"
              className={styles.btnPrimary}
              onClick={() => {
                setEditingCourse(null);
                setCourseForm({ title: '', slug: '', difficulty: 'beginner', language: 'python', description: '', free_preview_count: '' });
                setCourseModalOpen(true);
              }}
            >
              <Plus size={14} /> New Course
            </button>
          )}
          {tab === 'study_plans' && (
            <button
              type="button"
              className={styles.btnPrimary}
              onClick={() => {
                setEditingPlan(null);
                setPlanForm({ slug: '', title: '', description: '', icon: '🎯', difficulty_mix: 'Mixed', estimated_days: 14, is_premium: false });
                setPlanModalOpen(true);
              }}
            >
              <Plus size={14} /> New Study Plan
            </button>
          )}
          {tab === 'contests' && (
            <button
              type="button"
              className={styles.btnPrimary}
              onClick={() => {
                setEditingContest(null);
                setContestForm({ title: '', description: '', starts_at: '', ends_at: '', problem_ids: '' });
                setContestModalOpen(true);
              }}
            >
              <Plus size={14} /> New Contest
            </button>
          )}
        </div>
      </div>

      {/* 5 Tabs */}
      <div className={styles.tabs} style={{ marginBottom: 16 }}>
        <button type="button" className={`${styles.tab} ${tab === 'courses' ? styles.tabActive : ''}`} onClick={() => setTab('courses')}>
          <BookOpen size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Courses
        </button>
        <button type="button" className={`${styles.tab} ${tab === 'study_plans' ? styles.tabActive : ''}`} onClick={() => setTab('study_plans')}>
          <Flame size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Study Plans
        </button>
        <button type="button" className={`${styles.tab} ${tab === 'problems' ? styles.tabActive : ''}`} onClick={() => setTab('problems')}>
          <Calendar size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Problem Bank & Daily
        </button>
        <button type="button" className={`${styles.tab} ${tab === 'gamification' ? styles.tabActive : ''}`} onClick={() => setTab('gamification')}>
          <Award size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Quests & Badges
        </button>
        <button type="button" className={`${styles.tab} ${tab === 'contests' ? styles.tabActive : ''}`} onClick={() => setTab('contests')}>
          <Trophy size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Contests
        </button>
      </div>

      {/* ═══ TAB 1: COURSES ═══ */}
      {tab === 'courses' && (
        <>
          <div className={styles.toolBar}>
            <div className={styles.searchBox}>
              <Search size={15} color="#64748b" />
              <input className={styles.searchInput} placeholder="Search courses…" value={courseSearch} onChange={(e) => setCourseSearch(e.target.value)} />
            </div>
          </div>

          <div className={styles.tableWrap}>
            {courses.length === 0 ? (
              <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b' }}>No courses found.</div>
            ) : (
              <div className={styles.tableScroll}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Course</th>
                      <th>Difficulty</th>
                      <th>Language</th>
                      <th>Lessons</th>
                      <th>Solves</th>
                      <th>Status</th>
                      <th style={{ textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {courses.map((c) => {
                      const isExpanded = expandedCourseId === c.id;
                      return (
                        <Fragment key={c.id}>
                          <tr>
                            <td>
                              <button
                                type="button"
                                onClick={() => setExpandedCourseId(isExpanded ? null : c.id)}
                                style={{ display: 'flex', alignItems: 'center', gap: 8, border: 'none', background: 'none', cursor: 'pointer', padding: 0, textAlign: 'left' }}
                              >
                                <ChevronRight size={15} color="#64748b" style={{ transform: isExpanded ? 'rotate(90deg)' : 'none', transition: 'transform 0.15s' }} />
                                <div>
                                  <div style={{ fontWeight: 700, color: '#0f172a' }}>{c.title}</div>
                                  <div style={{ fontSize: 12, color: '#64748b', fontFamily: 'var(--font-mono)' }}>{c.slug}</div>
                                </div>
                              </button>
                            </td>
                            <td style={{ textTransform: 'capitalize' }}>{c.difficulty}</td>
                            <td><code className={styles.code}>{c.language}</code></td>
                            <td>{c.exercise_count}</td>
                            <td>{c.solves_count}</td>
                            <td>
                              <span className={`${styles.pill} ${c.is_published ? styles.pillGreen : styles.pillGray}`}>
                                {c.is_published ? 'Published' : 'Draft'}
                              </span>
                            </td>
                            <td>
                              <div className={styles.actions}>
                                <button
                                  type="button"
                                  className={styles.actionBtn}
                                  onClick={() => toggleCoursePublishMutation.mutate(c)}
                                  title={c.is_published ? 'Unpublish' : 'Publish'}
                                >
                                  {c.is_published ? <GlobeLock size={13} /> : <Globe size={13} />}
                                  {c.is_published ? 'Unpublish' : 'Publish'}
                                </button>
                                <button
                                  type="button"
                                  className={styles.actionBtn}
                                  onClick={() => {
                                    setEditingCourse(c);
                                    const existingPreview = (c as AdminPlatformCourse & { free_preview_count?: number | null }).free_preview_count;
                                    setCourseForm({
                                      title: c.title,
                                      slug: c.slug,
                                      difficulty: c.difficulty,
                                      language: c.language,
                                      description: c.description || '',
                                      free_preview_count: existingPreview != null ? String(existingPreview) : '',
                                    });
                                    setCourseModalOpen(true);
                                  }}
                                >
                                  <Pencil size={13} />
                                </button>
                                <button
                                  type="button"
                                  className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                                  onClick={async () => {
                                    if (await confirmDialog({ title: 'Delete course?', message: `Delete "${c.title}"?`, confirmLabel: 'Delete', danger: true })) {
                                      deleteCourseMutation.mutate(c.id);
                                    }
                                  }}
                                >
                                  <Trash2 size={13} />
                                </button>
                              </div>
                            </td>
                          </tr>
                          {isExpanded && (
                            <tr>
                              <td colSpan={7} style={{ background: '#f8fafc', padding: 16 }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                                  <strong style={{ fontSize: 13, color: '#0f172a' }}>Lessons / Exercises</strong>
                                  <button
                                    type="button"
                                    className={styles.btnPrimary}
                                    style={{ padding: '6px 12px', fontSize: 12.5 }}
                                    onClick={() => {
                                      setEditingExercise(null);
                                      setLessonForm({ title: '', exercise_type: 'reading', difficulty: 'easy', xp_reward: 10, description: '', hint_text: '' });
                                      setLessonCourseId(c.id);
                                    }}
                                  >
                                    <Plus size={13} /> Add Lesson
                                  </button>
                                </div>
                                {exercisesLoading ? (
                                  <div style={{ fontSize: 13, color: '#64748b' }}>Loading lessons…</div>
                                ) : (expandedExercises?.exercises ?? []).length === 0 ? (
                                  <div style={{ fontSize: 13, color: '#64748b' }}>No lessons added yet.</div>
                                ) : (
                                  <div style={{ display: 'grid', gap: 8 }}>
                                    {(expandedExercises?.exercises ?? []).map((ex) => (
                                      <div key={ex.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, padding: '10px 14px', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 10 }}>
                                        <div>
                                          <div style={{ fontWeight: 700, color: '#0f172a', fontSize: 13.5 }}>{ex.title}</div>
                                          <div style={{ fontSize: 12, color: '#64748b' }}>
                                            {ex.exercise_type} · {ex.difficulty} · {ex.xp_reward} XP · {ex.is_published ? 'Published' : 'Draft'}
                                          </div>
                                        </div>
                                        <div style={{ display: 'flex', gap: 6 }}>
                                          <button
                                            type="button"
                                            className={styles.actionBtn}
                                            onClick={() => {
                                              setEditingExercise(ex);
                                              setLessonForm({
                                                title: ex.title,
                                                exercise_type: ex.exercise_type,
                                                difficulty: ex.difficulty,
                                                xp_reward: ex.xp_reward,
                                                description: ex.description || '',
                                                hint_text: ex.hint_text || '',
                                              });
                                              setLessonCourseId(c.id);
                                            }}
                                          >
                                            <Pencil size={12} />
                                          </button>
                                          <button
                                            type="button"
                                            className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                                            onClick={async () => {
                                              if (await confirmDialog({ title: 'Delete lesson?', message: `Delete "${ex.title}"?`, confirmLabel: 'Delete', danger: true })) {
                                                deleteLessonMutation.mutate(ex.id);
                                              }
                                            }}
                                          >
                                            <Trash2 size={12} />
                                          </button>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {/* ═══ TAB 2: STUDY PLANS ═══ */}
      {tab === 'study_plans' && (
        plansLoading ? (
          <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b' }}>Loading study plans…</div>
        ) : studyPlans.length === 0 ? (
          <div className={styles.card} style={{ textAlign: 'center', padding: '3rem', color: '#475569' }}>
            No study plans yet. Create one to organize curated problem tracks.
          </div>
        ) : (
          <div style={{ display: 'grid', gap: 14 }}>
            {studyPlans.map((plan) => (
              <div key={plan.id} className={styles.card}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span style={{ fontSize: 18 }}>{plan.icon || '🎯'}</span>
                      <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>{plan.title}</h3>
                      <code className={styles.code}>{plan.slug}</code>
                      {plan.is_premium && <span className={`${styles.pill} ${styles.pillIndigo}`}>Pro</span>}
                    </div>
                    {plan.description && <p style={{ margin: '6px 0 0', fontSize: 13, color: '#475569' }}>{plan.description}</p>}
                  </div>
                  <div className={styles.actions}>
                    <button type="button" className={styles.actionBtn} onClick={() => { setSectionPlanId(plan.id); setSectionForm({ title: '', problem_ids: '' }); }}>
                      <Plus size={13} /> Add Section
                    </button>
                    <button
                      type="button"
                      className={styles.actionBtn}
                      onClick={() => {
                        setEditingPlan(plan);
                        setPlanForm({
                          slug: plan.slug,
                          title: plan.title,
                          description: plan.description || '',
                          icon: plan.icon || '🎯',
                          difficulty_mix: plan.difficulty_mix || 'Mixed',
                          estimated_days: plan.estimated_days || 14,
                          is_premium: Boolean(plan.is_premium),
                        });
                        setPlanModalOpen(true);
                      }}
                    >
                      <Pencil size={13} />
                    </button>
                    <button
                      type="button"
                      className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                      onClick={async () => {
                        if (await confirmDialog({ title: 'Delete study plan?', message: `Delete "${plan.title}"?`, confirmLabel: 'Delete', danger: true })) {
                          deletePlanMutation.mutate(plan.id);
                        }
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
                {(plan.sections ?? []).length > 0 && (
                  <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid #e2e8f0', display: 'grid', gap: 8 }}>
                    {plan.sections!.map((sec) => (
                      <div key={sec.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0' }}>
                        <div>
                          <strong style={{ fontSize: 13, color: '#0f172a' }}>{sec.title}</strong>
                          <span style={{ fontSize: 12, color: '#64748b', marginLeft: 8 }}>{(sec.problem_ids ?? []).length} problems</span>
                        </div>
                        <button
                          type="button"
                          className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                          onClick={() => deleteSectionMutation.mutate({ planId: plan.id, sectionId: sec.id })}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )
      )}

      {/* ═══ TAB 3: PROBLEM BANK & DAILY CHALLENGE ═══ */}
      {tab === 'problems' && (
        <div style={{ display: 'grid', gap: 16 }}>
          {/* Daily Challenge Scheduler */}
          <div className={styles.card}>
            <h2 style={{ margin: '0 0 10px', fontSize: 15, fontWeight: 700, color: '#0f172a' }}>Daily Challenge Scheduler</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!dailyForm.date || !dailyForm.problem_id.trim()) return;
                assignDailyMutation.mutate();
              }}
              style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 14 }}
            >
              <div>
                <label className={styles.fieldLabel} htmlFor="daily-date">Date</label>
                <input id="daily-date" type="date" className={styles.fieldInput} value={dailyForm.date} onChange={(e) => setDailyForm((f) => ({ ...f, date: e.target.value }))} required />
              </div>
              <div style={{ flex: '1 1 220px' }}>
                <label className={styles.fieldLabel} htmlFor="daily-prob">Problem ID or Slug</label>
                <input id="daily-prob" className={styles.fieldInput} value={dailyForm.problem_id} onChange={(e) => setDailyForm((f) => ({ ...f, problem_id: e.target.value }))} placeholder="e.g. two-sum" required />
              </div>
              <button type="submit" className={styles.btnPrimary} disabled={assignDailyMutation.isPending}>
                {assignDailyMutation.isPending && <Loader2 size={14} className="spin" />} Schedule Challenge
              </button>
            </form>
            {dailySchedule.length > 0 && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {dailySchedule.slice(0, 8).map((d) => (
                  <span key={`${d.date}-${d.problem_id}`} className={`${styles.pill} ${styles.pillIndigo}`}>
                    {d.date}: {d.title} ({d.difficulty})
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Filter Pills */}
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {PROBLEM_FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => { setPFilter(f.key); setPPage(1); }}
                className={pFilter === f.key ? styles.btnPrimary : styles.btnSecondary}
                style={{ padding: '7px 14px', fontSize: 12.5, borderRadius: 999 }}
              >
                {f.label}
                {f.key === 'no_tests' && problemsData?.summary ? ` (${problemsData.summary.no_test_cases})` : ''}
                {f.key === 'disabled' && problemsData?.summary ? ` (${problemsData.summary.disabled})` : ''}
              </button>
            ))}
          </div>

          {/* Problems Table */}
          <div className={styles.tableWrap}>
            {problemsLoading ? (
              <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>Loading problems…</div>
            ) : (problemsData?.problems ?? []).length === 0 ? (
              <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>No problems in this view.</div>
            ) : (
              <div className={styles.tableScroll}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Problem</th>
                      <th>Topic</th>
                      <th>Difficulty</th>
                      <th>Acceptance</th>
                      <th>Status</th>
                      <th style={{ textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(problemsData?.problems ?? []).map((p) => (
                      <tr key={p.id}>
                        <td>
                          <div style={{ fontWeight: 700, color: '#0f172a' }}>{p.title}</div>
                          <div style={{ fontSize: 12, color: '#64748b', fontFamily: 'var(--font-mono)' }}>{p.slug}</div>
                        </td>
                        <td>{p.nexlab_topic}</td>
                        <td><span className={`${styles.pill} ${p.difficulty === 'Easy' ? styles.pillGreen : p.difficulty === 'Hard' ? styles.pillRed : styles.pillAmber}`}>{p.difficulty}</span></td>
                        <td>{p.acceptance != null ? `${Math.round(p.acceptance * 100)}%` : '—'}</td>
                        <td><span className={`${styles.pill} ${p.is_active ? styles.pillGreen : styles.pillRed}`}>● {p.is_active ? 'Live' : 'Disabled'}</span></td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            className={styles.actionBtn}
                            onClick={() => toggleProblemMutation.mutate(p)}
                          >
                            {p.is_active ? 'Disable' : 'Enable'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <TablePagination
              page={pPage}
              totalItems={problemsData?.total ?? 0}
              pageSize={25}
              onPageChange={setPPage}
              itemLabel="problems"
            />
          </div>
        </div>
      )}

      {/* ═══ TAB 4: QUESTS & BADGES ═══ */}
      {tab === 'gamification' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 16 }}>
          {/* Quests */}
          <div className={styles.card}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Quests ({quests.length})</h2>
              <button
                type="button"
                className={styles.btnPrimary}
                style={{ padding: '6px 12px', fontSize: 12.5 }}
                onClick={() => {
                  setEditingQuest(null);
                  setQuestForm({ slug: '', title: '', description: '', quest_type: 'daily', target_count: 1, xp_reward: 25, is_active: true });
                  setQuestModalOpen(true);
                }}
              >
                <Plus size={13} /> New Quest
              </button>
            </div>
            {questsLoading ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>Loading quests…</div>
            ) : quests.length === 0 ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>No quests configured yet.</div>
            ) : (
              <div style={{ display: 'grid', gap: 8 }}>
                {quests.map((q) => (
                  <div key={q.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10 }}>
                    <div>
                      <div style={{ fontWeight: 700, color: '#0f172a', fontSize: 13.5 }}>{q.title}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>
                        {q.quest_type} · target {q.target_count} · {q.xp_reward} XP · {q.is_active ? 'Active' : 'Inactive'}
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={() => {
                          setEditingQuest(q);
                          setQuestForm({ slug: q.slug, title: q.title, description: q.description || '', quest_type: q.quest_type, target_count: q.target_count, xp_reward: q.xp_reward, is_active: q.is_active });
                          setQuestModalOpen(true);
                        }}
                      >
                        <Pencil size={12} />
                      </button>
                      <button
                        type="button"
                        className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                        onClick={async () => {
                          if (await confirmDialog({ title: 'Delete quest?', message: `Delete "${q.title}"?`, confirmLabel: 'Delete', danger: true })) {
                            deleteQuestMutation.mutate(q.id);
                          }
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Badges */}
          <div className={styles.card}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Badges ({badges.length})</h2>
              <button
                type="button"
                className={styles.btnPrimary}
                style={{ padding: '6px 12px', fontSize: 12.5 }}
                onClick={() => {
                  setEditingBadge(null);
                  setBadgeForm({ slug: '', name: '', description: '', icon: '🏅', category: 'general', is_active: true });
                  setBadgeModalOpen(true);
                }}
              >
                <Plus size={13} /> New Badge
              </button>
            </div>
            {badgesLoading ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>Loading badges…</div>
            ) : badges.length === 0 ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>No badges configured yet.</div>
            ) : (
              <div style={{ display: 'grid', gap: 8 }}>
                {badges.map((b) => (
                  <div key={b.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <span style={{ fontSize: 20 }}>{b.icon || '🏅'}</span>
                      <div>
                        <div style={{ fontWeight: 700, color: '#0f172a', fontSize: 13.5 }}>{b.name}</div>
                        <div style={{ fontSize: 12, color: '#64748b' }}>
                          <code>{b.slug}</code> · {b.category || 'general'} · {b.is_active ? 'Active' : 'Inactive'}
                        </div>
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={() => {
                          setEditingBadge(b);
                          setBadgeForm({ slug: b.slug, name: b.name, description: b.description || '', icon: b.icon || '🏅', category: b.category || 'general', is_active: b.is_active });
                          setBadgeModalOpen(true);
                        }}
                      >
                        <Pencil size={12} />
                      </button>
                      <button
                        type="button"
                        className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                        onClick={async () => {
                          if (await confirmDialog({ title: 'Delete badge?', message: `Delete "${b.name}"?`, confirmLabel: 'Delete', danger: true })) {
                            deleteBadgeMutation.mutate(b.id);
                          }
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ═══ TAB 5: CONTESTS ═══ */}
      {tab === 'contests' && (
        <div className={styles.tableWrap}>
          {contestsLoading ? (
            <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>Loading contests…</div>
          ) : contests.length === 0 ? (
            <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>No coding contests scheduled yet.</div>
          ) : (
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Contest</th>
                    <th>Starts</th>
                    <th>Ends</th>
                    <th>Problems</th>
                    <th>Status</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {contests.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <div style={{ fontWeight: 700, color: '#0f172a' }}>{c.title}</div>
                        {c.description && <div style={{ fontSize: 12, color: '#64748b' }}>{c.description}</div>}
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(c.starts_at)}</td>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(c.ends_at)}</td>
                      <td>{(c.problem_ids ?? []).length}</td>
                      <td><span className={`${styles.pill} ${c.status === 'live' ? styles.pillGreen : c.status === 'upcoming' ? styles.pillIndigo : styles.pillGray}`}>{c.status || 'scheduled'}</span></td>
                      <td>
                        <div className={styles.actions}>
                          <button
                            type="button"
                            className={styles.actionBtn}
                            onClick={() => {
                              setEditingContest(c);
                              setContestForm({
                                title: c.title,
                                description: c.description || '',
                                starts_at: c.starts_at ? c.starts_at.slice(0, 16) : '',
                                ends_at: c.ends_at ? c.ends_at.slice(0, 16) : '',
                                problem_ids: (c.problem_ids ?? []).join(', '),
                              });
                              setContestModalOpen(true);
                            }}
                          >
                            <Pencil size={13} />
                          </button>
                          <button
                            type="button"
                            className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                            onClick={async () => {
                              if (await confirmDialog({ title: 'Delete contest?', message: `Delete "${c.title}"?`, confirmLabel: 'Delete', danger: true })) {
                                deleteContestMutation.mutate(c.id);
                              }
                            }}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ═══ MODALS ═══ */}
      {courseModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !saveCourseMutation.isPending && setCourseModalOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingCourse ? 'Edit Course' : 'New Course'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setCourseModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveCourseMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className={styles.fieldLabel}>Title</label>
                <input className={styles.fieldInput} required value={courseForm.title} onChange={(e) => setCourseForm((f) => ({ ...f, title: e.target.value }))} />
              </div>
              <div>
                <label className={styles.fieldLabel}>Slug</label>
                <input className={styles.fieldInput} required disabled={Boolean(editingCourse)} value={courseForm.slug} onChange={(e) => setCourseForm((f) => ({ ...f, slug: e.target.value }))} placeholder="python-basics" />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Difficulty</label>
                  <select className={styles.fieldInput} value={courseForm.difficulty} onChange={(e) => setCourseForm((f) => ({ ...f, difficulty: e.target.value }))}>
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="advanced">Advanced</option>
                  </select>
                </div>
                <div>
                  <label className={styles.fieldLabel}>Language</label>
                  <input className={styles.fieldInput} value={courseForm.language} onChange={(e) => setCourseForm((f) => ({ ...f, language: e.target.value }))} />
                </div>
              </div>
              <div>
                <label className={styles.fieldLabel}>Free preview lessons (blank = default)</label>
                <input
                  type="number"
                  min={0}
                  step={1}
                  className={styles.fieldInput}
                  value={courseForm.free_preview_count}
                  onChange={(e) => setCourseForm((f) => ({ ...f, free_preview_count: e.target.value }))}
                  placeholder="e.g. 2"
                />
              </div>
              <div>
                <label className={styles.fieldLabel}>Description</label>
                <textarea className={styles.fieldInput} rows={3} value={courseForm.description} onChange={(e) => setCourseForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setCourseModalOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveCourseMutation.isPending}>
                  {saveCourseMutation.isPending && <Loader2 size={14} className="spin" />} Save
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {lessonCourseId && (
        <div className={styles.modalBackdrop} onClick={() => !saveLessonMutation.isPending && setLessonCourseId(null)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingExercise ? 'Edit Lesson' : 'Add Lesson'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setLessonCourseId(null)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveLessonMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className={styles.fieldLabel}>Title</label>
                <input className={styles.fieldInput} required value={lessonForm.title} onChange={(e) => setLessonForm((f) => ({ ...f, title: e.target.value }))} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Type</label>
                  <select className={styles.fieldInput} value={lessonForm.exercise_type} onChange={(e) => setLessonForm((f) => ({ ...f, exercise_type: e.target.value }))}>
                    <option value="reading">Reading</option>
                    <option value="coding">Coding</option>
                    <option value="mcq">MCQ</option>
                    <option value="simulation">Simulation</option>
                  </select>
                </div>
                <div>
                  <label className={styles.fieldLabel}>Difficulty</label>
                  <select className={styles.fieldInput} value={lessonForm.difficulty} onChange={(e) => setLessonForm((f) => ({ ...f, difficulty: e.target.value }))}>
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                </div>
                <div>
                  <label className={styles.fieldLabel}>XP</label>
                  <input type="number" className={styles.fieldInput} min={0} value={lessonForm.xp_reward} onChange={(e) => setLessonForm((f) => ({ ...f, xp_reward: Number(e.target.value) }))} />
                </div>
              </div>
              <div>
                <label className={styles.fieldLabel}>Description</label>
                <textarea className={styles.fieldInput} rows={4} value={lessonForm.description} onChange={(e) => setLessonForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div>
                <label className={styles.fieldLabel}>Hint (optional)</label>
                <input className={styles.fieldInput} value={lessonForm.hint_text} onChange={(e) => setLessonForm((f) => ({ ...f, hint_text: e.target.value }))} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setLessonCourseId(null)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveLessonMutation.isPending}>Save</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {planModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !savePlanMutation.isPending && setPlanModalOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingPlan ? 'Edit Study Plan' : 'New Study Plan'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setPlanModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); savePlanMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Title</label>
                  <input className={styles.fieldInput} required value={planForm.title} onChange={(e) => setPlanForm((f) => ({ ...f, title: e.target.value }))} />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Slug</label>
                  <input className={styles.fieldInput} required disabled={Boolean(editingPlan)} value={planForm.slug} onChange={(e) => setPlanForm((f) => ({ ...f, slug: e.target.value }))} />
                </div>
              </div>
              <div>
                <label className={styles.fieldLabel}>Description</label>
                <textarea className={styles.fieldInput} rows={2} value={planForm.description} onChange={(e) => setPlanForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Icon</label>
                  <input className={styles.fieldInput} value={planForm.icon} onChange={(e) => setPlanForm((f) => ({ ...f, icon: e.target.value }))} />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Difficulty Mix</label>
                  <input className={styles.fieldInput} value={planForm.difficulty_mix} onChange={(e) => setPlanForm((f) => ({ ...f, difficulty_mix: e.target.value }))} />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Est. Days</label>
                  <input type="number" className={styles.fieldInput} value={planForm.estimated_days} onChange={(e) => setPlanForm((f) => ({ ...f, estimated_days: Number(e.target.value) }))} />
                </div>
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                <input type="checkbox" checked={planForm.is_premium} onChange={(e) => setPlanForm((f) => ({ ...f, is_premium: e.target.checked }))} /> Pro / Premium study plan
              </label>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setPlanModalOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={savePlanMutation.isPending}>Save</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {sectionPlanId && (
        <div className={styles.modalBackdrop} onClick={() => !addSectionMutation.isPending && setSectionPlanId(null)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>Add Study Plan Section</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setSectionPlanId(null)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); addSectionMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className={styles.fieldLabel}>Section Title</label>
                <input className={styles.fieldInput} required value={sectionForm.title} onChange={(e) => setSectionForm((f) => ({ ...f, title: e.target.value }))} placeholder="Arrays & Hashing" />
              </div>
              <div>
                <label className={styles.fieldLabel}>Problem Slugs (comma-separated)</label>
                <input className={styles.fieldInput} value={sectionForm.problem_ids} onChange={(e) => setSectionForm((f) => ({ ...f, problem_ids: e.target.value }))} placeholder="two-sum, valid-anagram" />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setSectionPlanId(null)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={addSectionMutation.isPending}>Add Section</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {questModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !saveQuestMutation.isPending && setQuestModalOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingQuest ? 'Edit Quest' : 'New Quest'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setQuestModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveQuestMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div><label className={styles.fieldLabel}>Title</label><input className={styles.fieldInput} required value={questForm.title} onChange={(e) => setQuestForm((f) => ({ ...f, title: e.target.value }))} /></div>
                <div><label className={styles.fieldLabel}>Slug</label><input className={styles.fieldInput} required disabled={Boolean(editingQuest)} value={questForm.slug} onChange={(e) => setQuestForm((f) => ({ ...f, slug: e.target.value }))} /></div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Type</label>
                  <select className={styles.fieldInput} value={questForm.quest_type} onChange={(e) => setQuestForm((f) => ({ ...f, quest_type: e.target.value }))}>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="milestone">Milestone</option>
                  </select>
                </div>
                <div><label className={styles.fieldLabel}>Target Count</label><input type="number" className={styles.fieldInput} min={1} value={questForm.target_count} onChange={(e) => setQuestForm((f) => ({ ...f, target_count: Number(e.target.value) }))} /></div>
                <div><label className={styles.fieldLabel}>XP Reward</label><input type="number" className={styles.fieldInput} min={0} value={questForm.xp_reward} onChange={(e) => setQuestForm((f) => ({ ...f, xp_reward: Number(e.target.value) }))} /></div>
              </div>
              <div><label className={styles.fieldLabel}>Description</label><textarea className={styles.fieldInput} rows={2} value={questForm.description} onChange={(e) => setQuestForm((f) => ({ ...f, description: e.target.value }))} /></div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                <input type="checkbox" checked={questForm.is_active} onChange={(e) => setQuestForm((f) => ({ ...f, is_active: e.target.checked }))} /> Active
              </label>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setQuestModalOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveQuestMutation.isPending}>Save</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {badgeModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !saveBadgeMutation.isPending && setBadgeModalOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingBadge ? 'Edit Badge' : 'New Badge'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setBadgeModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveBadgeMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div><label className={styles.fieldLabel}>Name</label><input className={styles.fieldInput} required value={badgeForm.name} onChange={(e) => setBadgeForm((f) => ({ ...f, name: e.target.value }))} /></div>
                <div><label className={styles.fieldLabel}>Slug</label><input className={styles.fieldInput} required disabled={Boolean(editingBadge)} value={badgeForm.slug} onChange={(e) => setBadgeForm((f) => ({ ...f, slug: e.target.value }))} /></div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: 10 }}>
                <div><label className={styles.fieldLabel}>Icon</label><input className={styles.fieldInput} value={badgeForm.icon} onChange={(e) => setBadgeForm((f) => ({ ...f, icon: e.target.value }))} /></div>
                <div><label className={styles.fieldLabel}>Category</label><input className={styles.fieldInput} value={badgeForm.category} onChange={(e) => setBadgeForm((f) => ({ ...f, category: e.target.value }))} /></div>
              </div>
              <div><label className={styles.fieldLabel}>Description</label><textarea className={styles.fieldInput} rows={2} value={badgeForm.description} onChange={(e) => setBadgeForm((f) => ({ ...f, description: e.target.value }))} /></div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                <input type="checkbox" checked={badgeForm.is_active} onChange={(e) => setBadgeForm((f) => ({ ...f, is_active: e.target.checked }))} /> Active
              </label>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setBadgeModalOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveBadgeMutation.isPending}>Save</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {contestModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !saveContestMutation.isPending && setContestModalOpen(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingContest ? 'Edit Contest' : 'New Contest'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setContestModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveContestMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div><label className={styles.fieldLabel}>Title</label><input className={styles.fieldInput} required value={contestForm.title} onChange={(e) => setContestForm((f) => ({ ...f, title: e.target.value }))} /></div>
              <div><label className={styles.fieldLabel}>Description</label><textarea className={styles.fieldInput} rows={2} value={contestForm.description} onChange={(e) => setContestForm((f) => ({ ...f, description: e.target.value }))} /></div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div><label className={styles.fieldLabel}>Starts At</label><input type="datetime-local" className={styles.fieldInput} required value={contestForm.starts_at} onChange={(e) => setContestForm((f) => ({ ...f, starts_at: e.target.value }))} /></div>
                <div><label className={styles.fieldLabel}>Ends At</label><input type="datetime-local" className={styles.fieldInput} required value={contestForm.ends_at} onChange={(e) => setContestForm((f) => ({ ...f, ends_at: e.target.value }))} /></div>
              </div>
              <div><label className={styles.fieldLabel}>Problem IDs / Slugs (comma-separated)</label><input className={styles.fieldInput} value={contestForm.problem_ids} onChange={(e) => setContestForm((f) => ({ ...f, problem_ids: e.target.value }))} placeholder="two-sum, lru-cache" /></div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setContestModalOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveContestMutation.isPending}>Save</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
