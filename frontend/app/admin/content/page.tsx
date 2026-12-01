'use client';

import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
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
import localStyles from './page.module.css';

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
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});

  useEffect(() => {
    const el = tabRefs.current[tab];
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
  }, [tab]);

  // ── Courses state ──
  const [courseSearch, setCourseSearch] = useState('');
  const [expandedCourseId, setExpandedCourseId] = useState<string | null>(null);
  const [courseModalOpen, setCourseModalOpen] = useState(false);
  const [editingCourse, setEditingCourse] = useState<AdminPlatformCourse | null>(null);
  const [courseForm, setCourseForm] = useState({
    title: '',
    slug: '',
    difficulty: 'beginner',
    language: 'python',
    description: '',
    free_preview_count: '',
    tags: '',
    order_index: '0',
    thumbnail_url: '',
  });

  // Lesson / Exercise modal
  const DEFAULT_LESSON_TEST_CASES = JSON.stringify([{ input: '2 3\n', expected: '5', hidden: false }], null, 2);
  const DEFAULT_PROBLEM_TEST_CASES = JSON.stringify([{ input_data: '2 7 11 15\n9\n', expected: '0 1', is_sample: true }], null, 2);

  const [lessonCourseId, setLessonCourseId] = useState<string | null>(null);
  const [editingExercise, setEditingExercise] = useState<AdminPlatformExercise | null>(null);
  const [lessonForm, setLessonForm] = useState({
    title: '',
    exercise_type: 'reading',
    difficulty: 'easy',
    xp_reward: 10,
    order_index: 0,
    description: '',
    hint_text: '',
    tags: '',
    allowed_languages: 'python,cpp,java,javascript',
    starter_code: '',
    test_cases: DEFAULT_LESSON_TEST_CASES,
    mcq_options: ['', '', '', ''],
    mcq_answer: 'A',
    mcq_explanation: '',
    simulation_path: '',
    is_published: false,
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
  const [pSearch, setPSearch] = useState('');
  const [pDifficulty, setPDifficulty] = useState('all');
  const [pTopic, setPTopic] = useState('all');
  const [dailyForm, setDailyForm] = useState({ date: new Date().toISOString().slice(0, 10), problem_id: '' });
  const [problemModalOpen, setProblemModalOpen] = useState(false);
  const [editingProblemId, setEditingProblemId] = useState<string | null>(null);
  const [loadingProblemDetail, setLoadingProblemDetail] = useState(false);
  const [problemForm, setProblemForm] = useState({
    title: '',
    slug: '',
    difficulty: 'Easy',
    nexlab_topic: 'Arrays',
    tags: '',
    description: '',
    starter_code: '',
    test_cases: DEFAULT_PROBLEM_TEST_CASES,
    is_active: false,
  });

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

  const problemTopics = useMemo(() => {
    const set = new Set<string>();
    (problemsData?.problems ?? []).forEach((p) => {
      if (p.nexlab_topic) set.add(p.nexlab_topic);
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [problemsData?.problems]);

  const filteredProblems = useMemo(() => {
    const q = pSearch.trim().toLowerCase();
    return (problemsData?.problems ?? []).filter((p) => {
      if (pDifficulty !== 'all' && p.difficulty !== pDifficulty) return false;
      if (pTopic !== 'all' && p.nexlab_topic !== pTopic) return false;
      if (q) {
        const hay = `${p.title ?? ''} ${p.slug ?? ''} ${p.nexlab_topic ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [problemsData?.problems, pSearch, pDifficulty, pTopic]);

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
  const parseStarterCodeMap = (raw: string, defaultLang: string): Record<string, string> | undefined => {
    const trimmed = raw.trim();
    if (!trimmed) return undefined;
    if (trimmed.startsWith('{')) {
      const parsed = JSON.parse(trimmed);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        return parsed as Record<string, string>;
      }
      throw new Error('starter_code JSON must be an object mapping language to code.');
    }
    return { [defaultLang || 'python']: trimmed };
  };

  const saveCourseMutation = useMutation({
    mutationFn: () => {
      const rawPreview = courseForm.free_preview_count.trim();
      const freePreviewCount = rawPreview === '' ? null : Math.max(0, Math.floor(Number(rawPreview)));
      const tags = courseForm.tags.split(',').map((t) => t.trim()).filter(Boolean);
      const orderIndex = Math.max(0, Math.floor(Number(courseForm.order_index) || 0));
      const thumbnailUrl = courseForm.thumbnail_url.trim() || null;
      if (editingCourse) {
        return adminContentService.updateCourse(editingCourse.id, {
          title: courseForm.title.trim(),
          difficulty: courseForm.difficulty,
          language: courseForm.language.trim() || 'python',
          description: courseForm.description.trim() || null,
          free_preview_count: Number.isFinite(freePreviewCount) ? freePreviewCount : null,
          tags,
          order_index: orderIndex,
          ...(thumbnailUrl !== null ? { thumbnail_url: thumbnailUrl } : {}),
        } as Record<string, unknown>);
      }
      return adminContentService.createCourse({
        title: courseForm.title.trim(),
        slug: courseForm.slug.trim().toLowerCase(),
        difficulty: courseForm.difficulty,
        language: courseForm.language.trim() || 'python',
        description: courseForm.description.trim() || undefined,
        tags,
        order_index: orderIndex,
        ...(thumbnailUrl ? { thumbnail_url: thumbnailUrl } : {}),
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
    mutationFn: async () => {
      const allowedLanguages = lessonForm.allowed_languages
        .split(',')
        .map((l) => l.trim().toLowerCase())
        .filter(Boolean);
      const tags = lessonForm.tags.split(',').map((t) => t.trim()).filter(Boolean);
      let parsedTestCases: Array<{ input: string; expected: string; hidden?: boolean }> | undefined;
      if (lessonForm.exercise_type === 'coding') {
        const rawCases = lessonForm.test_cases.trim();
        if (rawCases) {
          const parsed = JSON.parse(rawCases);
          if (!Array.isArray(parsed)) throw new Error('test_cases must be a JSON array.');
          parsedTestCases = parsed;
        } else {
          parsedTestCases = [];
        }
      }
      const starterCode =
        lessonForm.exercise_type === 'coding' || lessonForm.starter_code.trim()
          ? parseStarterCodeMap(lessonForm.starter_code, allowedLanguages[0] || 'python')
          : undefined;

      const payload: Record<string, unknown> = {
        title: lessonForm.title.trim(),
        exercise_type: lessonForm.exercise_type,
        difficulty: lessonForm.difficulty,
        xp_reward: Number(lessonForm.xp_reward) || 10,
        order_index: Math.max(0, Math.floor(Number(lessonForm.order_index) || 0)),
        description: lessonForm.description.trim(),
        hint_text: lessonForm.hint_text.trim() || null,
        tags,
        is_published: Boolean(lessonForm.is_published),
      };

      if (lessonForm.exercise_type === 'coding') {
        payload.allowed_languages = allowedLanguages.length > 0 ? allowedLanguages : ['python'];
        if (starterCode) payload.starter_code = starterCode;
        payload.test_cases = parsedTestCases ?? [];
      } else if (lessonForm.exercise_type === 'mcq') {
        payload.mcq_options = lessonForm.mcq_options.map((o) => o.trim()).filter(Boolean);
        payload.mcq_answer = (lessonForm.mcq_answer || 'A').trim().toUpperCase();
        payload.mcq_explanation = lessonForm.mcq_explanation.trim() || null;
      } else if (lessonForm.exercise_type === 'simulation') {
        payload.simulation_path = lessonForm.simulation_path.trim() || null;
      }

      if (editingExercise) return adminContentService.updateExercise(editingExercise.id, payload);
      return adminContentService.createExercise(lessonCourseId!, payload);
    },
    onSuccess: () => {
      toast.success(
        editingExercise
          ? 'Lesson updated.'
          : lessonForm.is_published
            ? 'Lesson created and published.'
            : 'Lesson created as draft.',
      );
      setLessonCourseId(null);
      setEditingExercise(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-exercises', expandedCourseId] });
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) => {
      const apiErr = (e as { response?: { data?: { error?: string } } })?.response?.data?.error;
      const errMsg = e instanceof Error ? e.message : undefined;
      toast.error(apiErr || errMsg || 'Could not save lesson.');
    },
  });

  const toggleLessonPublishMutation = useMutation({
    mutationFn: (ex: AdminPlatformExercise) =>
      adminContentService.updateExercise(ex.id, { is_published: !ex.is_published }),
    onSuccess: (_, ex) => {
      toast.success(ex.is_published ? 'Lesson unpublished.' : 'Lesson published.');
      void queryClient.invalidateQueries({ queryKey: ['admin-content-exercises', expandedCourseId] });
      void queryClient.invalidateQueries({ queryKey: ['admin-content-courses'] });
    },
    onError: (e: unknown) =>
      toast.error(
        (e as { response?: { data?: { error?: string } } })?.response?.data?.error ||
          'Could not update lesson publish state.',
      ),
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

  const saveProblemMutation = useMutation({
    mutationFn: async () => {
      const tags = problemForm.tags.split(',').map((t) => t.trim()).filter(Boolean);
      let parsedCases: Array<{ input_data: string; expected: string; is_sample?: boolean }> = [];
      const rawCases = problemForm.test_cases.trim();
      if (rawCases) {
        const parsed = JSON.parse(rawCases);
        if (!Array.isArray(parsed)) throw new Error('test_cases must be a JSON array.');
        parsedCases = parsed;
      }
      const starterCode = parseStarterCodeMap(problemForm.starter_code, 'python') ?? {};
      const payload: Record<string, unknown> = {
        title: problemForm.title.trim(),
        slug: problemForm.slug.trim().toLowerCase(),
        difficulty: problemForm.difficulty,
        nexlab_topic: problemForm.nexlab_topic.trim() || 'General',
        topics: tags,
        description: problemForm.description.trim(),
        starter_code: starterCode,
        test_cases: parsedCases,
        is_active: Boolean(problemForm.is_active),
      };
      if (editingProblemId) return adminContentService.updateProblem(editingProblemId, payload);
      return adminContentService.createProblem(payload);
    },
    onSuccess: () => {
      toast.success(editingProblemId ? 'Problem updated.' : 'Problem created.');
      setProblemModalOpen(false);
      setEditingProblemId(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-content-problems'] });
    },
    onError: (e: unknown) => {
      const apiErr = (e as { response?: { data?: { error?: string } } })?.response?.data?.error;
      const errMsg = e instanceof Error ? e.message : undefined;
      toast.error(apiErr || errMsg || 'Could not save problem.');
    },
  });

  const openEditProblem = async (p: AdminProblemBankRow) => {
    setEditingProblemId(p.id);
    setLoadingProblemDetail(true);
    setProblemModalOpen(true);
    setProblemForm({
      title: p.title,
      slug: p.slug,
      difficulty: p.difficulty || 'Easy',
      nexlab_topic: p.nexlab_topic || 'General',
      tags: '',
      description: '',
      starter_code: '',
      test_cases: DEFAULT_PROBLEM_TEST_CASES,
      is_active: Boolean(p.is_active),
    });
    try {
      const res = await adminContentService.getProblem(p.id);
      const d = res?.problem;
      if (d) {
        setProblemForm({
          title: d.title,
          slug: d.slug,
          difficulty: d.difficulty || 'Easy',
          nexlab_topic: d.nexlab_topic || 'General',
          tags: (d.topics ?? []).join(', '),
          description: d.description || '',
          starter_code: d.starter_code && Object.keys(d.starter_code).length > 0 ? JSON.stringify(d.starter_code, null, 2) : '',
          test_cases: JSON.stringify(
            (d.test_cases ?? []).map((tc) => ({
              input_data: tc.input_data ?? '',
              expected: tc.expected ?? '',
              is_sample: Boolean(tc.is_sample),
            })),
            null,
            2,
          ),
          is_active: Boolean(d.is_active),
        });
      }
    } catch {
      toast.error('Could not load full problem details.');
    } finally {
      setLoadingProblemDetail(false);
    }
  };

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
                setCourseForm({
                  title: '',
                  slug: '',
                  difficulty: 'beginner',
                  language: 'python',
                  description: '',
                  free_preview_count: '',
                  tags: '',
                  order_index: '0',
                  thumbnail_url: '',
                });
                setCourseModalOpen(true);
              }}
            >
              <Plus size={14} /> New Course
            </button>
          )}
          {tab === 'problems' && (
            <button
              type="button"
              className={styles.btnPrimary}
              onClick={() => {
                setEditingProblemId(null);
                setLoadingProblemDetail(false);
                setProblemForm({
                  title: '',
                  slug: '',
                  difficulty: 'Easy',
                  nexlab_topic: 'Arrays',
                  tags: '',
                  description: '',
                  starter_code: '',
                  test_cases: DEFAULT_PROBLEM_TEST_CASES,
                  is_active: false,
                });
                setProblemModalOpen(true);
              }}
            >
              <Plus size={14} /> New Problem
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
      <div className={localStyles.tabsWrap}>
        <div className={`${styles.tabs} ${localStyles.contentTabs}`}>
          <button
            ref={(el) => { tabRefs.current.courses = el; }}
            type="button"
            className={`${styles.tab} ${localStyles.contentTab} ${tab === 'courses' ? styles.tabActive : ''}`}
            onClick={() => setTab('courses')}
          >
            <BookOpen size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Courses
          </button>
          <button
            ref={(el) => { tabRefs.current.study_plans = el; }}
            type="button"
            className={`${styles.tab} ${localStyles.contentTab} ${tab === 'study_plans' ? styles.tabActive : ''}`}
            onClick={() => setTab('study_plans')}
          >
            <Flame size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Study Plans
          </button>
          <button
            ref={(el) => { tabRefs.current.problems = el; }}
            type="button"
            className={`${styles.tab} ${localStyles.contentTab} ${tab === 'problems' ? styles.tabActive : ''}`}
            onClick={() => setTab('problems')}
          >
            <Calendar size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Problem Bank & Daily
          </button>
          <button
            ref={(el) => { tabRefs.current.gamification = el; }}
            type="button"
            className={`${styles.tab} ${localStyles.contentTab} ${tab === 'gamification' ? styles.tabActive : ''}`}
            onClick={() => setTab('gamification')}
          >
            <Award size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Quests & Badges
          </button>
          <button
            ref={(el) => { tabRefs.current.contests = el; }}
            type="button"
            className={`${styles.tab} ${localStyles.contentTab} ${tab === 'contests' ? styles.tabActive : ''}`}
            onClick={() => setTab('contests')}
          >
            <Trophy size={13} style={{ marginRight: 5, verticalAlign: -2 }} /> Contests
          </button>
        </div>
      </div>

      {/* ═══ TAB 1: COURSES ═══ */}
      {tab === 'courses' && (
        <div className={localStyles.tabSection}>
          <div className={styles.toolBar}>
            <div className={`${styles.searchBox} ${localStyles.courseSearchBox}`}>
              <Search size={15} color="#64748b" />
              <input className={styles.searchInput} placeholder="Search courses…" value={courseSearch} onChange={(e) => setCourseSearch(e.target.value)} />
            </div>
          </div>

          <div className={styles.tableWrap}>
            {courses.length === 0 ? (
              <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b' }}>No courses found.</div>
            ) : (
              <>
              <div className={`${styles.tableScroll} ${localStyles.desktopTable}`}>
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
                                    const existingThumb = (c as AdminPlatformCourse & { thumbnail_url?: string | null }).thumbnail_url;
                                    setCourseForm({
                                      title: c.title,
                                      slug: c.slug,
                                      difficulty: c.difficulty,
                                      language: c.language,
                                      description: c.description || '',
                                      free_preview_count: existingPreview != null ? String(existingPreview) : '',
                                      tags: (c.tags ?? []).join(', '),
                                      order_index: String(c.order_index ?? 0),
                                      thumbnail_url: existingThumb || '',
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
                                      const nextOrder = (expandedExercises?.exercises ?? []).length;
                                      setLessonForm({
                                        title: '',
                                        exercise_type: 'reading',
                                        difficulty: 'easy',
                                        xp_reward: 10,
                                        order_index: nextOrder,
                                        description: '',
                                        hint_text: '',
                                        tags: '',
                                        allowed_languages: 'python,cpp,java,javascript',
                                        starter_code: '',
                                        test_cases: DEFAULT_LESSON_TEST_CASES,
                                        mcq_options: ['', '', '', ''],
                                        mcq_answer: 'A',
                                        mcq_explanation: '',
                                        simulation_path: '',
                                        is_published: false,
                                      });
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
                                      <div key={ex.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, padding: '10px 14px', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 10, flexWrap: 'wrap' }}>
                                        <div>
                                          <div style={{ fontWeight: 700, color: '#0f172a', fontSize: 13.5, display: 'flex', alignItems: 'center', gap: 8 }}>
                                            <span>{ex.title}</span>
                                            <span
                                              className={`${styles.pill} ${ex.is_published ? styles.pillGreen : styles.pillGray}`}
                                              style={{ fontSize: 11, padding: '2px 8px' }}
                                            >
                                              {ex.is_published ? 'Published' : 'Draft'}
                                            </span>
                                          </div>
                                          <div style={{ fontSize: 12, color: '#64748b' }}>
                                            #{ex.order_index ?? 0} · {ex.exercise_type} · {ex.difficulty} · {ex.xp_reward} XP
                                          </div>
                                        </div>
                                        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                                          <button
                                            type="button"
                                            className={styles.actionBtn}
                                            disabled={toggleLessonPublishMutation.isPending}
                                            onClick={() => toggleLessonPublishMutation.mutate(ex)}
                                            title={ex.is_published ? 'Unpublish lesson' : 'Publish lesson'}
                                            style={
                                              ex.is_published
                                                ? undefined
                                                : {
                                                    background: '#f5f3ff',
                                                    borderColor: '#ddd6fe',
                                                    color: '#6d28d9',
                                                  }
                                            }
                                          >
                                            {ex.is_published ? <GlobeLock size={12} /> : <Globe size={12} />}
                                            {ex.is_published ? 'Unpublish' : 'Publish'}
                                          </button>
                                          <button
                                            type="button"
                                            className={styles.actionBtn}
                                            onClick={() => {
                                              setEditingExercise(ex);
                                              const opts = ex.mcq_options ?? [];
                                              setLessonForm({
                                                title: ex.title,
                                                exercise_type: ex.exercise_type,
                                                difficulty: ex.difficulty,
                                                xp_reward: ex.xp_reward,
                                                order_index: ex.order_index ?? 0,
                                                description: ex.description || '',
                                                hint_text: ex.hint_text || '',
                                                tags: (ex.tags ?? []).join(', '),
                                                allowed_languages: (ex.allowed_languages ?? ['python', 'cpp', 'java', 'javascript']).join(', '),
                                                starter_code:
                                                  ex.starter_code && Object.keys(ex.starter_code).length > 0
                                                    ? JSON.stringify(ex.starter_code, null, 2)
                                                    : '',
                                                test_cases:
                                                  Array.isArray(ex.test_cases) && ex.test_cases.length > 0
                                                    ? JSON.stringify(ex.test_cases, null, 2)
                                                    : DEFAULT_LESSON_TEST_CASES,
                                                mcq_options: [opts[0] || '', opts[1] || '', opts[2] || '', opts[3] || ''],
                                                mcq_answer: (ex.mcq_answer || 'A').toUpperCase(),
                                                mcq_explanation: ex.mcq_explanation || '',
                                                simulation_path: ex.simulation_path || '',
                                                is_published: Boolean(ex.is_published),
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

              <div className={localStyles.mobileCardList}>
                {courses.map((c) => {
                  const isExpanded = expandedCourseId === c.id;
                  return (
                    <div key={`m-${c.id}`} className={localStyles.mobileCard}>
                      <div className={localStyles.mobileCardHeader}>
                        <button
                          type="button"
                          className={localStyles.mobileCardTitleBtn}
                          onClick={() => setExpandedCourseId(isExpanded ? null : c.id)}
                          aria-expanded={isExpanded}
                        >
                          <ChevronRight
                            size={15}
                            color="#64748b"
                            style={{
                              marginTop: 2,
                              flexShrink: 0,
                              transform: isExpanded ? 'rotate(90deg)' : 'none',
                              transition: 'transform 0.15s',
                            }}
                          />
                          <div className={localStyles.mobileCardTitleWrap}>
                            <div className={localStyles.mobileCardTitle}>{c.title}</div>
                            <div className={localStyles.mobileCardSlug}>{c.slug}</div>
                          </div>
                        </button>
                        <span className={`${styles.pill} ${c.is_published ? styles.pillGreen : styles.pillGray}`} style={{ flexShrink: 0 }}>
                          {c.is_published ? 'Published' : 'Draft'}
                        </span>
                      </div>

                      <div className={localStyles.mobileCardMeta}>
                        <span style={{ textTransform: 'capitalize', fontWeight: 600 }}>{c.difficulty}</span>
                        <span>·</span>
                        <code className={styles.code}>{c.language}</code>
                        <span>·</span>
                        <span>{c.exercise_count} lessons</span>
                        <span>·</span>
                        <span>{c.solves_count} solves</span>
                      </div>

                      <div className={localStyles.mobileCardActions}>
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
                            const existingThumb = (c as AdminPlatformCourse & { thumbnail_url?: string | null }).thumbnail_url;
                            setCourseForm({
                              title: c.title,
                              slug: c.slug,
                              difficulty: c.difficulty,
                              language: c.language,
                              description: c.description || '',
                              free_preview_count: existingPreview != null ? String(existingPreview) : '',
                              tags: (c.tags ?? []).join(', '),
                              order_index: String(c.order_index ?? 0),
                              thumbnail_url: existingThumb || '',
                            });
                            setCourseModalOpen(true);
                          }}
                          title="Edit course"
                          aria-label={`Edit ${c.title}`}
                        >
                          <Pencil size={13} /> Edit
                        </button>
                        <button
                          type="button"
                          className={`${styles.actionBtn} ${styles.actionBtnDanger}`}
                          onClick={async () => {
                            if (await confirmDialog({ title: 'Delete course?', message: `Delete "${c.title}"?`, confirmLabel: 'Delete', danger: true })) {
                              deleteCourseMutation.mutate(c.id);
                            }
                          }}
                          title="Delete course"
                          aria-label={`Delete ${c.title}`}
                        >
                          <Trash2 size={13} /> Delete
                        </button>
                      </div>

                      {isExpanded && (
                        <div className={localStyles.mobileExpandedPanel}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
                            <strong style={{ fontSize: 13, color: '#0f172a' }}>Lessons / Exercises</strong>
                            <button
                              type="button"
                              className={styles.btnPrimary}
                              style={{ padding: '6px 12px', fontSize: 12.5 }}
                              onClick={() => {
                                setEditingExercise(null);
                                const nextOrder = (expandedExercises?.exercises ?? []).length;
                                setLessonForm({
                                  title: '',
                                  exercise_type: 'reading',
                                  difficulty: 'easy',
                                  xp_reward: 10,
                                  order_index: nextOrder,
                                  description: '',
                                  hint_text: '',
                                  tags: '',
                                  allowed_languages: 'python,cpp,java,javascript',
                                  starter_code: '',
                                  test_cases: DEFAULT_LESSON_TEST_CASES,
                                  mcq_options: ['', '', '', ''],
                                  mcq_answer: 'A',
                                  mcq_explanation: '',
                                  simulation_path: '',
                                  is_published: false,
                                });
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
                                <div key={`m-ex-${ex.id}`} style={{ display: 'grid', gap: 8, padding: '10px 12px', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 10 }}>
                                  <div>
                                    <div style={{ fontWeight: 700, color: '#0f172a', fontSize: 13.5, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                      <span>{ex.title}</span>
                                      <span className={`${styles.pill} ${ex.is_published ? styles.pillGreen : styles.pillGray}`} style={{ fontSize: 11, padding: '2px 8px' }}>
                                        {ex.is_published ? 'Published' : 'Draft'}
                                      </span>
                                    </div>
                                    <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                                      #{ex.order_index ?? 0} · {ex.exercise_type} · {ex.difficulty} · {ex.xp_reward} XP
                                    </div>
                                  </div>
                                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                                    <button
                                      type="button"
                                      className={styles.actionBtn}
                                      disabled={toggleLessonPublishMutation.isPending}
                                      onClick={() => toggleLessonPublishMutation.mutate(ex)}
                                      style={ex.is_published ? undefined : { background: '#f5f3ff', borderColor: '#ddd6fe', color: '#6d28d9' }}
                                    >
                                      {ex.is_published ? <GlobeLock size={12} /> : <Globe size={12} />}
                                      {ex.is_published ? 'Unpublish' : 'Publish'}
                                    </button>
                                    <button
                                      type="button"
                                      className={styles.actionBtn}
                                      onClick={() => {
                                        setEditingExercise(ex);
                                        const opts = ex.mcq_options ?? [];
                                        setLessonForm({
                                          title: ex.title,
                                          exercise_type: ex.exercise_type,
                                          difficulty: ex.difficulty,
                                          xp_reward: ex.xp_reward,
                                          order_index: ex.order_index ?? 0,
                                          description: ex.description || '',
                                          hint_text: ex.hint_text || '',
                                          tags: (ex.tags ?? []).join(', '),
                                          allowed_languages: (ex.allowed_languages ?? ['python', 'cpp', 'java', 'javascript']).join(', '),
                                          starter_code: ex.starter_code && Object.keys(ex.starter_code).length > 0 ? JSON.stringify(ex.starter_code, null, 2) : '',
                                          test_cases: Array.isArray(ex.test_cases) && ex.test_cases.length > 0 ? JSON.stringify(ex.test_cases, null, 2) : DEFAULT_LESSON_TEST_CASES,
                                          mcq_options: [opts[0] || '', opts[1] || '', opts[2] || '', opts[3] || ''],
                                          mcq_answer: (ex.mcq_answer || 'A').toUpperCase(),
                                          mcq_explanation: ex.mcq_explanation || '',
                                          simulation_path: ex.simulation_path || '',
                                          is_published: Boolean(ex.is_published),
                                        });
                                        setLessonCourseId(c.id);
                                      }}
                                    >
                                      <Pencil size={12} /> Edit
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
                                      <Trash2 size={12} /> Delete
                                    </button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
              </>
            )}
          </div>
        </div>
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
                      {plan.is_premium && (
                        <span className={styles.pill} style={{ background: '#f5f3ff', color: '#6d28d9', border: '1px solid #ddd6fe' }}>
                          Pro
                        </span>
                      )}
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
        <div style={{ display: 'grid', gap: 16, paddingBottom: 96 }}>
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
                  <span key={`${d.date}-${d.problem_id}`} className={styles.pill} style={{ background: '#f5f3ff', color: '#6d28d9', border: '1px solid #ddd6fe' }}>
                    {d.date}: {d.title} ({d.difficulty})
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Filter Pills & Search/Dropdown Filter Bar */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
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
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
              <div style={{ position: 'relative', flex: '1 1 260px', minWidth: 200 }}>
                <Search
                  size={14}
                  style={{ position: 'absolute', left: 11, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8', pointerEvents: 'none' }}
                />
                <input
                  className={styles.searchInput}
                  style={{ width: '100%', paddingLeft: 32, paddingRight: pSearch ? 30 : 12 }}
                  placeholder="Search problems by title or slug…"
                  value={pSearch}
                  onChange={(e) => setPSearch(e.target.value)}
                  aria-label="Search problems"
                />
                {pSearch && (
                  <button
                    type="button"
                    onClick={() => setPSearch('')}
                    aria-label="Clear problem search"
                    style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)', background: 'transparent', border: 'none', color: '#64748b', cursor: 'pointer', padding: 2, display: 'flex' }}
                  >
                    <X size={13} />
                  </button>
                )}
              </div>
              <select
                className={`${styles.fieldInput} ${localStyles.problemFilterSelect}`}
                style={{ width: 'auto', minWidth: 150, height: 38 }}
                value={pDifficulty}
                onChange={(e) => setPDifficulty(e.target.value)}
                aria-label="Filter by difficulty"
              >
                <option value="all">All Difficulties</option>
                <option value="Easy">Easy</option>
                <option value="Medium">Medium</option>
                <option value="Hard">Hard</option>
              </select>
              <select
                className={`${styles.fieldInput} ${localStyles.problemFilterSelect}`}
                style={{ width: 'auto', minWidth: 150, height: 38 }}
                value={pTopic}
                onChange={(e) => setPTopic(e.target.value)}
                aria-label="Filter by topic"
              >
                <option value="all">All Topics</option>
                {problemTopics.map((topic) => (
                  <option key={topic} value={topic}>{topic}</option>
                ))}
              </select>
              {(pSearch || pDifficulty !== 'all' || pTopic !== 'all') && (
                <button
                  type="button"
                  className={styles.btnSecondary}
                  style={{ padding: '7px 12px', fontSize: 12.5 }}
                  onClick={() => { setPSearch(''); setPDifficulty('all'); setPTopic('all'); }}
                >
                  Clear filters
                </button>
              )}
            </div>
          </div>

          {/* Problems Table */}
          <div className={styles.tableWrap}>
            {problemsLoading ? (
              <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>Loading problems…</div>
            ) : filteredProblems.length === 0 ? (
              <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b' }}>
                {pSearch || pDifficulty !== 'all' || pTopic !== 'all'
                  ? 'No problems match your current search or filters on this page.'
                  : 'No problems in this view.'}
              </div>
            ) : (
              <>
              <div className={`${styles.tableScroll} ${localStyles.desktopTable}`}>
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
                    {filteredProblems.map((p) => (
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
                          <div className={styles.actions} style={{ justifyContent: 'flex-end' }}>
                            <button
                              type="button"
                              className={styles.actionBtn}
                              onClick={() => void openEditProblem(p)}
                              title="Edit problem"
                            >
                              <Pencil size={12} /> Edit
                            </button>
                            <button
                              type="button"
                              className={styles.actionBtn}
                              onClick={() => toggleProblemMutation.mutate(p)}
                            >
                              {p.is_active ? 'Disable' : 'Enable'}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className={localStyles.mobileCardList}>
                {filteredProblems.map((p) => (
                  <div key={`m-prob-${p.id}`} className={localStyles.mobileCard}>
                    <div className={localStyles.mobileCardHeader}>
                      <div className={localStyles.mobileCardTitleWrap}>
                        <div className={localStyles.mobileCardTitle}>{p.title}</div>
                        <div className={localStyles.mobileCardSlug}>{p.slug}</div>
                      </div>
                      <span className={`${styles.pill} ${p.is_active ? styles.pillGreen : styles.pillRed}`} style={{ flexShrink: 0 }}>
                        ● {p.is_active ? 'Live' : 'Disabled'}
                      </span>
                    </div>

                    <div className={localStyles.mobileCardMeta}>
                      <span className={`${styles.pill} ${p.difficulty === 'Easy' ? styles.pillGreen : p.difficulty === 'Hard' ? styles.pillRed : styles.pillAmber}`}>
                        {p.difficulty}
                      </span>
                      <span>{p.nexlab_topic}</span>
                      <span>·</span>
                      <span>{p.acceptance != null ? `${Math.round(p.acceptance * 100)}% acc.` : '—'}</span>
                    </div>

                    <div className={localStyles.mobileCardActions}>
                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={() => void openEditProblem(p)}
                        title="Edit problem"
                      >
                        <Pencil size={12} /> Edit
                      </button>
                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={() => toggleProblemMutation.mutate(p)}
                      >
                        {p.is_active ? 'Disable' : 'Enable'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
              </>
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
        <div className={localStyles.twoColGrid}>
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
            <div style={{ padding: '3.5rem 2rem', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', textAlign: 'center', gap: 12 }}>
              <div
                style={{
                  width: 48,
                  height: 48,
                  borderRadius: 14,
                  background: '#f5f3ff',
                  border: '1px solid #ddd6fe',
                  color: '#6d28d9',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Trophy size={22} />
              </div>
              <div>
                <h3 style={{ margin: '0 0 4px', fontSize: 15, fontWeight: 700, color: '#0f172a' }}>
                  No coding contests scheduled yet
                </h3>
                <p style={{ margin: 0, fontSize: 13, color: '#64748b', maxWidth: 420 }}>
                  Create a timed coding contest with curated problems to engage learners across the platform.
                </p>
              </div>
              <button
                type="button"
                className={styles.btnPrimary}
                style={{ marginTop: 4 }}
                onClick={() => {
                  setEditingContest(null);
                  setContestForm({ title: '', description: '', starts_at: '', ends_at: '', problem_ids: '' });
                  setContestModalOpen(true);
                }}
              >
                <Plus size={14} /> New Contest
              </button>
            </div>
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
                      <td>
                        <span
                          className={`${styles.pill} ${c.status === 'live' ? styles.pillGreen : c.status === 'upcoming' ? '' : styles.pillGray}`}
                          style={
                            c.status === 'upcoming'
                              ? { background: '#f5f3ff', color: '#6d28d9', border: '1px solid #ddd6fe' }
                              : undefined
                          }
                        >
                          {c.status || 'scheduled'}
                        </span>
                      </td>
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
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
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
                  <label className={styles.fieldLabel}>Order Index</label>
                  <input
                    type="number"
                    min={0}
                    step={1}
                    className={styles.fieldInput}
                    value={courseForm.order_index}
                    onChange={(e) => setCourseForm((f) => ({ ...f, order_index: e.target.value }))}
                  />
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Tags (comma-separated)</label>
                  <input
                    className={styles.fieldInput}
                    value={courseForm.tags}
                    onChange={(e) => setCourseForm((f) => ({ ...f, tags: e.target.value }))}
                    placeholder="python, fundamentals, loops"
                  />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Thumbnail URL (optional)</label>
                  <input
                    className={styles.fieldInput}
                    value={courseForm.thumbnail_url}
                    onChange={(e) => setCourseForm((f) => ({ ...f, thumbnail_url: e.target.value }))}
                    placeholder="https://… or /images/…"
                  />
                </div>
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
          <div
            className={styles.modalCard}
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: 680, maxHeight: 'calc(100dvh - 32px)', overflowY: 'auto' }}
          >
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingExercise ? 'Edit Lesson' : 'Add Lesson'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setLessonCourseId(null)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveLessonMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className={styles.fieldLabel}>Title</label>
                <input className={styles.fieldInput} required value={lessonForm.title} onChange={(e) => setLessonForm((f) => ({ ...f, title: e.target.value }))} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 10 }}>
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
                <div>
                  <label className={styles.fieldLabel}>Order Index</label>
                  <input type="number" className={styles.fieldInput} min={0} value={lessonForm.order_index} onChange={(e) => setLessonForm((f) => ({ ...f, order_index: Number(e.target.value) }))} />
                </div>
              </div>
              <div>
                <label className={styles.fieldLabel}>Description</label>
                <textarea className={styles.fieldInput} rows={3} value={lessonForm.description} onChange={(e) => setLessonForm((f) => ({ ...f, description: e.target.value }))} />
              </div>

              {lessonForm.exercise_type === 'coding' && (
                <>
                  <div>
                    <label className={styles.fieldLabel}>Allowed Languages (comma-separated)</label>
                    <input
                      className={styles.fieldInput}
                      value={lessonForm.allowed_languages}
                      onChange={(e) => setLessonForm((f) => ({ ...f, allowed_languages: e.target.value }))}
                      placeholder="python,cpp,java,javascript"
                    />
                  </div>
                  <div>
                    <label className={styles.fieldLabel}>Starter Code (JSON map or plain code)</label>
                    <textarea
                      className={styles.fieldInput}
                      rows={4}
                      style={{ fontFamily: 'var(--font-mono)', fontSize: 12.5 }}
                      value={lessonForm.starter_code}
                      onChange={(e) => setLessonForm((f) => ({ ...f, starter_code: e.target.value }))}
                      placeholder={'{\n  "python": "def solve():\\n    pass"\n}'}
                    />
                  </div>
                  <div>
                    <label className={styles.fieldLabel}>Test Cases (JSON array)</label>
                    <textarea
                      className={styles.fieldInput}
                      rows={5}
                      style={{ fontFamily: 'var(--font-mono)', fontSize: 12.5 }}
                      value={lessonForm.test_cases}
                      onChange={(e) => setLessonForm((f) => ({ ...f, test_cases: e.target.value }))}
                    />
                  </div>
                </>
              )}

              {lessonForm.exercise_type === 'mcq' && (
                <div style={{ display: 'grid', gap: 10, padding: 12, background: '#f5f3ff', border: '1px solid #ddd6fe', borderRadius: 10 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 700, color: '#6d28d9' }}>MCQ Options</div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {(['A', 'B', 'C', 'D'] as const).map((letter, idx) => (
                      <div key={letter}>
                        <label className={styles.fieldLabel}>Option {letter}</label>
                        <input
                          className={styles.fieldInput}
                          value={lessonForm.mcq_options[idx] ?? ''}
                          onChange={(e) =>
                            setLessonForm((f) => {
                              const next = [...f.mcq_options];
                              next[idx] = e.target.value;
                              return { ...f, mcq_options: next };
                            })
                          }
                          placeholder={`Option ${letter}`}
                        />
                      </div>
                    ))}
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: 10 }}>
                    <div>
                      <label className={styles.fieldLabel}>Correct Answer</label>
                      <select
                        className={styles.fieldInput}
                        value={lessonForm.mcq_answer}
                        onChange={(e) => setLessonForm((f) => ({ ...f, mcq_answer: e.target.value }))}
                      >
                        <option value="A">A</option>
                        <option value="B">B</option>
                        <option value="C">C</option>
                        <option value="D">D</option>
                      </select>
                    </div>
                    <div>
                      <label className={styles.fieldLabel}>Explanation (optional)</label>
                      <input
                        className={styles.fieldInput}
                        value={lessonForm.mcq_explanation}
                        onChange={(e) => setLessonForm((f) => ({ ...f, mcq_explanation: e.target.value }))}
                        placeholder="Why this answer is correct"
                      />
                    </div>
                  </div>
                </div>
              )}

              {lessonForm.exercise_type === 'simulation' && (
                <div>
                  <label className={styles.fieldLabel}>Simulation Path</label>
                  <input
                    className={styles.fieldInput}
                    value={lessonForm.simulation_path}
                    onChange={(e) => setLessonForm((f) => ({ ...f, simulation_path: e.target.value }))}
                    placeholder="/simulations/sorting-visualizer.html"
                  />
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className={styles.fieldLabel}>Tags (comma-separated)</label>
                  <input
                    className={styles.fieldInput}
                    value={lessonForm.tags}
                    onChange={(e) => setLessonForm((f) => ({ ...f, tags: e.target.value }))}
                    placeholder="arrays, recursion"
                  />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Hint (optional)</label>
                  <input className={styles.fieldInput} value={lessonForm.hint_text} onChange={(e) => setLessonForm((f) => ({ ...f, hint_text: e.target.value }))} />
                </div>
              </div>

              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={lessonForm.is_published}
                  onChange={(e) => setLessonForm((f) => ({ ...f, is_published: e.target.checked }))}
                  style={{ accentColor: '#7c3aed' }}
                />
                Published (visible to learners)
              </label>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setLessonCourseId(null)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={saveLessonMutation.isPending}>
                  {saveLessonMutation.isPending && <Loader2 size={14} className="spin" />} Save
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {problemModalOpen && (
        <div className={styles.modalBackdrop} onClick={() => !saveProblemMutation.isPending && setProblemModalOpen(false)}>
          <div
            className={styles.modalCard}
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: 680, maxHeight: 'calc(100dvh - 32px)', overflowY: 'auto' }}
          >
            <div className={styles.modalHeader}>
              <h2 className={styles.modalTitle}>{editingProblemId ? 'Edit Practice Problem' : 'New Practice Problem'}</h2>
              <button type="button" className={styles.actionBtn} onClick={() => setProblemModalOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            {loadingProblemDetail ? (
              <div style={{ padding: '2rem', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
                Loading problem details…
              </div>
            ) : (
              <form onSubmit={(e) => { e.preventDefault(); saveProblemMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                  <div>
                    <label className={styles.fieldLabel}>Title</label>
                    <input className={styles.fieldInput} required value={problemForm.title} onChange={(e) => setProblemForm((f) => ({ ...f, title: e.target.value }))} />
                  </div>
                  <div>
                    <label className={styles.fieldLabel}>Slug</label>
                    <input className={styles.fieldInput} required disabled={Boolean(editingProblemId)} value={problemForm.slug} onChange={(e) => setProblemForm((f) => ({ ...f, slug: e.target.value }))} placeholder="two-sum" />
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
                  <div>
                    <label className={styles.fieldLabel}>Difficulty</label>
                    <select className={styles.fieldInput} value={problemForm.difficulty} onChange={(e) => setProblemForm((f) => ({ ...f, difficulty: e.target.value }))}>
                      <option value="Easy">Easy</option>
                      <option value="Medium">Medium</option>
                      <option value="Hard">Hard</option>
                    </select>
                  </div>
                  <div>
                    <label className={styles.fieldLabel}>Category / Topic</label>
                    <input className={styles.fieldInput} required value={problemForm.nexlab_topic} onChange={(e) => setProblemForm((f) => ({ ...f, nexlab_topic: e.target.value }))} placeholder="Arrays" />
                  </div>
                  <div>
                    <label className={styles.fieldLabel}>Tags (comma-separated)</label>
                    <input className={styles.fieldInput} value={problemForm.tags} onChange={(e) => setProblemForm((f) => ({ ...f, tags: e.target.value }))} placeholder="hashmap, two-pointers" />
                  </div>
                </div>
                <div>
                  <label className={styles.fieldLabel}>Description</label>
                  <textarea className={styles.fieldInput} required rows={4} value={problemForm.description} onChange={(e) => setProblemForm((f) => ({ ...f, description: e.target.value }))} />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Starter Code (JSON map or plain Python)</label>
                  <textarea
                    className={styles.fieldInput}
                    rows={4}
                    style={{ fontFamily: 'var(--font-mono)', fontSize: 12.5 }}
                    value={problemForm.starter_code}
                    onChange={(e) => setProblemForm((f) => ({ ...f, starter_code: e.target.value }))}
                    placeholder={'{\n  "python": "def solve():\\n    pass"\n}'}
                  />
                </div>
                <div>
                  <label className={styles.fieldLabel}>Test Cases (JSON array)</label>
                  <textarea
                    className={styles.fieldInput}
                    rows={5}
                    style={{ fontFamily: 'var(--font-mono)', fontSize: 12.5 }}
                    value={problemForm.test_cases}
                    onChange={(e) => setProblemForm((f) => ({ ...f, test_cases: e.target.value }))}
                  />
                </div>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: '#0f172a', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={problemForm.is_active}
                    onChange={(e) => setProblemForm((f) => ({ ...f, is_active: e.target.checked }))}
                    style={{ accentColor: '#7c3aed' }}
                  />
                  Active (live in practice problem bank)
                </label>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button type="button" className={styles.btnSecondary} onClick={() => setProblemModalOpen(false)}>Cancel</button>
                  <button type="submit" className={styles.btnPrimary} disabled={saveProblemMutation.isPending}>
                    {saveProblemMutation.isPending && <Loader2 size={14} className="spin" />} Save
                  </button>
                </div>
              </form>
            )}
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
