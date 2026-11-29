'use client';

import React, { useState, useTransition, useMemo, useEffect, Suspense } from 'react';
import dynamic from 'next/dynamic';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  LayoutDashboard,
  Users,
  FlaskConical,
  TrendingUp,
  Brain,
  Zap,
  ShieldCheck,
  Trophy,
  Bot,
  RefreshCw,
  Download,
  Calendar,
  Layers,
  ChevronRight,
  Sparkles,
  BookOpen,
  RotateCcw,
  SlidersHorizontal,
  X,
} from 'lucide-react';

import InstructorShell from '@/components/layout/InstructorShell';
import instructorStyles from './instructor-analytics.module.css';

import { sessionService } from '@/services/session.service';
import { analyticsService } from '@/services/analytics.service';
import {
  LoadingState,
  EmptyState,
  Student360Drawer,
} from '@/components/analytics';
import { exportCSV } from '@/lib/analytics-utils';

const OverviewTab = dynamic(() => import('./OverviewTab').then((m) => m.OverviewTab), {
  loading: () => <LoadingState message="Loading overview..." />,
});
const StudentsTab = dynamic(() => import('./StudentsTab').then((m) => m.StudentsTab), {
  loading: () => <LoadingState message="Loading student cohort risk matrix..." />,
});
const ExperimentsTab = dynamic(() => import('./ExperimentsTab').then((m) => m.ExperimentsTab), {
  loading: () => <LoadingState message="Loading experiments overview..." />,
});
const TrendsTab = dynamic(() => import('./TrendsTab').then((m) => m.TrendsTab), {
  loading: () => <LoadingState message="Loading longitudinal trends..." />,
});
const MasteryTab = dynamic(() => import('./MasteryTab').then((m) => m.MasteryTab), {
  loading: () => <LoadingState message="Loading curriculum mastery..." />,
});
const EngagementTab = dynamic(() => import('./EngagementTab').then((m) => m.EngagementTab), {
  loading: () => <LoadingState message="Loading engagement metrics..." />,
});
const IntegrityTab = dynamic(() => import('./IntegrityTab').then((m) => m.IntegrityTab), {
  loading: () => <LoadingState message="Loading integrity confidence queue..." />,
});
const RankingsTab = dynamic(() => import('./RankingsTab').then((m) => m.RankingsTab), {
  loading: () => <LoadingState message="Loading student rankings..." />,
});
const AIUsageTab = dynamic(() => import('./AIUsageTab').then((m) => m.AIUsageTab), {
  loading: () => <LoadingState message="Loading AI usage and token consumption..." />,
});

type Tab =
  | 'today'
  | 'students'
  | 'experiments'
  | 'trends'
  | 'mastery'
  | 'engagement'
  | 'integrity'
  | 'rankings'
  | 'ai-usage';

interface SectionLite {
  section_subject_id: string;
  subject_id?: string;
  subject_name: string;
  section_name: string;
  section_id?: string;
  student_count: number;
  academic_year?: string;
  department_code?: string;
  department_name?: string;
}

interface AnalyticsTabItem {
  id: Tab;
  label: string;
  icon: React.ComponentType<{ size?: number | string; className?: string; strokeWidth?: number | string }>;
}

const TABS: AnalyticsTabItem[] = [
  { id: 'today',       label: 'Overview',    icon: LayoutDashboard },
  { id: 'students',    label: 'Students',    icon: Users },
  { id: 'experiments', label: 'Experiments', icon: FlaskConical },
  { id: 'trends',      label: 'Trends',      icon: TrendingUp },
  { id: 'mastery',     label: 'Mastery',     icon: Brain },
  { id: 'engagement',  label: 'Engagement',  icon: Zap },
  { id: 'integrity',   label: 'Integrity',   icon: ShieldCheck },
  { id: 'rankings',    label: 'Rankings',    icon: Trophy },
  { id: 'ai-usage',    label: 'AI Usage',    icon: Bot },
];

const TAB_QUERY_KEYS: Record<Tab, string> = {
  today: 'overview',
  students: 'cohort-matrix',
  experiments: 'experiments-overview',
  trends: 'trends-overview',
  mastery: 'mastery-overview',
  engagement: 'engagement-overview',
  integrity: 'integrity-overview',
  rankings: 'rankings-overview',
  'ai-usage': 'ai-usage-overview',
};

function AnalyticsDashboard() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [, startTransition] = useTransition();

  // URL state
  const currentTab = (searchParams.get('tab') as Tab) || 'today';
  const ssId = searchParams.get('ss') || '';
  const days = Number(searchParams.get('days')) || 30;
  const urlExp = searchParams.get('exp') || '';

  // Local state
  const [toast, setToast] = useState<string | null>(null);
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);
  const [selectedExpId, setSelectedExpId] = useState<string>(urlExp);
  const [selectedSubject, setSelectedSubject] = useState<string>('');
  const [selectedDepartment, setSelectedDepartment] = useState<string>('all');
  const [selectedAcademicYear, setSelectedAcademicYear] = useState<string>('all');
  const [selectedSectionFilter, setSelectedSectionFilter] = useState<string>('all');
  const [rankingScope, setRankingScope] = useState<string>('section');
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState<boolean>(false);

  // Date range controls (Preset / All Time / Custom)
  const [dateMode, setDateMode] = useState<'preset' | 'all_time' | 'custom'>(() =>
    days >= 3650 ? 'all_time' : 'preset',
  );
  const [customStartDate, setCustomStartDate] = useState<string>('');
  const [customEndDate, setCustomEndDate] = useState<string>('');

  // Keep selectedExpId in sync with URL `exp` param
  useEffect(() => {
    setSelectedExpId(urlExp);
  }, [urlExp]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  };

  const updateUrl = (updates: Record<string, string | number>) => {
    const params = new URLSearchParams(searchParams.toString());
    Object.entries(updates).forEach(([k, v]) => {
      if (v === '' || v === null || v === undefined) {
        params.delete(k);
      } else {
        params.set(k, String(v));
      }
    });
    startTransition(() => {
      router.replace(`/instructor/analytics?${params.toString()}`);
    });
  };

  const setTab = (t: Tab) => updateUrl({ tab: t });
  const setSsId = (id: string) => updateUrl({ ss: id });
  const setDays = (d: number) => {
    setDateMode(d >= 3650 ? 'all_time' : 'preset');
    updateUrl({ days: d });
  };

  const effectiveStartDate = dateMode === 'custom' && customStartDate ? customStartDate : undefined;
  const effectiveEndDate = dateMode === 'custom' && customEndDate ? customEndDate : undefined;
  const effectiveDays = dateMode === 'all_time' ? 3650 : days;
  const academicYearParam = selectedAcademicYear !== 'all' ? selectedAcademicYear : undefined;
  const departmentParam = selectedDepartment !== 'all' ? selectedDepartment : undefined;

  // ── Queries ────────────────────────────────────────────────────────────────
  // 0. Live Overview Query
  const {
    data: overviewData,
    isLoading: loadingOverview,
    isRefetching: isRefreshingOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getInstructorOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'today' || (currentTab as string) === 'overview',
    staleTime: 30 * 1000,
  });

  // Students Cohort Matrix Query
  const {
    data: cohortMatrixData,
    isLoading: loadingCohortMatrix,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'cohort-matrix',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getCohortMatrix(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'students',
    staleTime: 30 * 1000,
  });

  // Experiments Overview Query
  const {
    data: experimentsOverviewData,
    isLoading: loadingExperimentsOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'experiments-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getExperimentsOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'experiments',
    staleTime: 30 * 1000,
  });

  // Trends Overview Query
  const {
    data: trendsOverviewData,
    isLoading: loadingTrendsOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'trends-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getTrendsOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'trends',
    staleTime: 30 * 1000,
  });

  // Mastery Overview Query
  const {
    data: masteryOverviewData,
    isLoading: loadingMasteryOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'mastery-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getMasteryOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          subject_id: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'mastery',
    staleTime: 30 * 1000,
  });

  // Engagement Overview Query
  const {
    data: engagementOverviewData,
    isLoading: loadingEngagementOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'engagement-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getEngagementOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'engagement',
    staleTime: 30 * 1000,
  });

  // Integrity Overview Query
  const {
    data: integrityOverviewData,
    isLoading: loadingIntegrityOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'integrity-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getIntegrityOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'integrity',
    staleTime: 30 * 1000,
  });

  // Rankings Overview Query
  const {
    data: rankingsOverviewData,
    isLoading: loadingRankingsOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'rankings-overview',
      ssId, selectedSectionFilter, selectedSubject, rankingScope,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getRankingsOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          scope: rankingScope,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'rankings',
    staleTime: 30 * 1000,
  });

  // AI Usage Overview Query
  const {
    data: aiUsageOverviewData,
    isLoading: loadingAiUsageOverview,
  } = useQuery({
    queryKey: [
      'instructor', 'analytics', 'ai-usage-overview',
      ssId, selectedSectionFilter, selectedSubject, selectedExpId,
      academicYearParam, departmentParam, effectiveStartDate, effectiveEndDate, effectiveDays,
    ],
    queryFn: ({ signal }) =>
      analyticsService.getAiUsageOverview(
        {
          section_subject_id: ssId || undefined,
          section: selectedSectionFilter !== 'all' ? selectedSectionFilter : undefined,
          subject: selectedSubject || undefined,
          experiment_id: selectedExpId || undefined,
          academic_year: academicYearParam,
          department: departmentParam,
          start_date: effectiveStartDate,
          end_date: effectiveEndDate,
          days: effectiveDays,
        },
        { signal },
      ),
    enabled: currentTab === 'ai-usage',
    staleTime: 30 * 1000,
  });

  // 1. Sections list
  const { data: sectionsData } = useQuery({
    queryKey: ['instructor', 'sections'],
    queryFn: async () => {
      const res = await sessionService.getSectionSubjects();
      return (res.section_subjects ?? []) as SectionLite[];
    },
    staleTime: 5 * 60 * 1000,
  });
  const sections = sectionsData || [];

  // ── Filter options derived from what this instructor actually teaches ──
  // (previously hardcoded to "Section A/B", 24/12/36 students and 2024-2025)
  const normSec = (v?: string) => (v || '').replace(/^Section\s+/i, '').trim();

  const sectionsInYearDept = useMemo(
    () =>
      sections.filter(
        (s) =>
          (selectedAcademicYear === 'all' || s.academic_year === selectedAcademicYear) &&
          (selectedDepartment === 'all' || s.department_code === selectedDepartment),
      ),
    [sections, selectedAcademicYear, selectedDepartment],
  );

  const sectionOptions = useMemo(() => {
    const m = new Map<string, number>();
    sectionsInYearDept.forEach((s) => {
      const name = normSec(s.section_name);
      if (!name) return;
      m.set(name, Math.max(m.get(name) || 0, s.student_count || 0));
    });
    return Array.from(m, ([name, count]) => ({ name, count })).sort((a, b) =>
      a.name.localeCompare(b.name),
    );
  }, [sectionsInYearDept]);

  const academicYearOptions = useMemo(
    () => Array.from(new Set(sections.map((s) => s.academic_year).filter(Boolean) as string[])).sort(),
    [sections],
  );
  const departmentOptions = useMemo(
    () =>
      Array.from(
        new Map(
          sections
            .filter((s) => s.department_code)
            .map((s) => [s.department_code as string, s.department_name || s.department_code as string]),
        ),
      ).sort((a, b) => a[0].localeCompare(b[0])),
    [sections],
  );

  const sectionsInScope = useMemo(
    () =>
      sectionsInYearDept.filter(
        (s) => selectedSectionFilter === 'all' || normSec(s.section_name) === normSec(selectedSectionFilter),
      ),
    [sectionsInYearDept, selectedSectionFilter],
  );

  const totalSectionCount = useMemo(() => {
    const uniqueSecs = new Map<string, number>();
    sectionsInScope.forEach((s) => {
      const key = s.section_id || normSec(s.section_name);
      if (!key) return;
      uniqueSecs.set(key, Math.max(uniqueSecs.get(key) || 0, s.student_count || 0));
    });
    return Array.from(uniqueSecs.values()).reduce((sum, n) => sum + n, 0);
  }, [sectionsInScope]);

  // Cascading Available Subjects based on Section (within Year/Dept scope)
  const availableSubjects = useMemo(() => {
    const seen = new Set<string>();
    const unique: Array<{ id: string; name: string; ss_id: string }> = [];
    sectionsInScope.forEach((s) => {
      if (s.subject_name && !seen.has(s.subject_name)) {
        seen.add(s.subject_name);
        unique.push({
          id: s.subject_id || s.section_subject_id,
          name: s.subject_name,
          ss_id: s.section_subject_id,
        });
      }
    });
    return unique;
  }, [sectionsInScope]);

  // Cascade-reset child selections when Academic Year or Department changes
  const handleAcademicYearChange = (newYear: string) => {
    setSelectedAcademicYear(newYear);
    setSelectedSectionFilter('all');
    setSelectedSubject('');
    setSelectedExpId('');
    updateUrl({ ss: '', exp: '' });
  };

  const handleDepartmentChange = (newDept: string) => {
    setSelectedDepartment(newDept);
    setSelectedSectionFilter('all');
    setSelectedSubject('');
    setSelectedExpId('');
    updateUrl({ ss: '', exp: '' });
  };

  // Handler for Level 3: Section Change (matched against sectionsInYearDept)
  const handleSectionChange = (newSec: string) => {
    setSelectedSectionFilter(newSec);

    const newSecSubs = sectionsInYearDept
      .filter((s) => newSec === 'all' || normSec(s.section_name) === normSec(newSec))
      .map((s) => s.subject_name);

    let nextSubject = selectedSubject;
    if (selectedSubject && !newSecSubs.includes(selectedSubject)) {
      nextSubject = '';
      setSelectedSubject('');
      setSelectedExpId('');
      updateUrl({ exp: '' });
    }

    if (newSec !== 'all') {
      const match = sectionsInYearDept.find((s) => {
        const matchesSec = normSec(s.section_name) === normSec(newSec);
        return matchesSec && (!nextSubject || s.subject_name === nextSubject);
      });
      setSsId(match?.section_subject_id || '');
    } else {
      setSsId('');
    }
  };

  // Handler for Level 4a: Subject Change (matched against sectionsInScope / sectionsInYearDept)
  const handleSubjectChange = (newSub: string) => {
    setSelectedSubject(newSub);
    setSelectedExpId('');
    updateUrl({ exp: '' });

    if (newSub) {
      const match = sectionsInYearDept.find((s) => {
        const matchesSec =
          selectedSectionFilter === 'all' ||
          normSec(s.section_name) === normSec(selectedSectionFilter);
        return matchesSec && s.subject_name === newSub;
      });
      if (match) {
        setSsId(match.section_subject_id);
      }
    } else if (selectedSectionFilter !== 'all') {
      const match = sectionsInScope.find(
        (s) => normSec(s.section_name) === normSec(selectedSectionFilter),
      );
      setSsId(match?.section_subject_id || '');
    } else {
      setSsId('');
    }
  };

  // Handler for Reset Filters
  const handleResetFilters = () => {
    setSelectedAcademicYear('all');
    setSelectedDepartment('all');
    setSelectedSectionFilter('all');
    setSelectedSubject('');
    setSelectedExpId('');
    setDateMode('preset');
    setCustomStartDate('');
    setCustomEndDate('');
    updateUrl({ ss: '', exp: '', days: 30 });
    showToast('Filters reset to default cohort view.');
  };

  // Cascading Available Experiments based on real overview/experiment data (no mock fallback)
  const allAvailableExperiments = useMemo(() => {
    const list: Array<{ id: string; title: string; subject_name?: string }> = [];
    const seen = new Set<string>();

    if (overviewData?.all_experiments && overviewData.all_experiments.length > 0) {
      overviewData.all_experiments.forEach((e) => {
        const id = String(e.id || '');
        if (id && !seen.has(id)) {
          seen.add(id);
          list.push({ id, title: e.title, subject_name: e.subject_name });
        }
      });
    } else if (overviewData?.filters?.experiments && overviewData.filters.experiments.length > 0) {
      overviewData.filters.experiments.forEach((e) => {
        const id = String(e.experiment_id || '');
        if (id && !seen.has(id)) {
          seen.add(id);
          list.push({ id, title: e.title });
        }
      });
    }

    if (cohortMatrixData?.filters?.experiments && cohortMatrixData.filters.experiments.length > 0) {
      cohortMatrixData.filters.experiments.forEach((e) => {
        const id = String(e.id || '');
        if (id && id !== 'all' && !seen.has(id)) {
          seen.add(id);
          list.push({ id, title: e.label });
        }
      });
    }

    if (experimentsOverviewData?.item_metrics && experimentsOverviewData.item_metrics.length > 0) {
      experimentsOverviewData.item_metrics.forEach((e) => {
        const id = String(e.id || '');
        if (id && !seen.has(id)) {
          seen.add(id);
          list.push({ id, title: e.title });
        }
      });
    }

    return list;
  }, [overviewData?.all_experiments, overviewData?.filters?.experiments, cohortMatrixData?.filters?.experiments, experimentsOverviewData?.item_metrics]);

  const availableExperiments = useMemo(() => {
    if (!selectedSubject) {
      return allAvailableExperiments;
    }
    const filtered = allAvailableExperiments.filter(
      (e) => !e.subject_name || e.subject_name.toLowerCase() === selectedSubject.toLowerCase(),
    );
    return filtered.length > 0 ? filtered : allAvailableExperiments;
  }, [allAvailableExperiments, selectedSubject]);

  // Handle Refresh — only invalidate the active tab's query key
  const handleRefresh = async () => {
    const activeTabKey = TAB_QUERY_KEYS[currentTab] || 'overview';
    await queryClient.invalidateQueries({
      queryKey: ['instructor', 'analytics', activeTabKey],
    });
    showToast('Analytics refreshed with latest session data.');
  };

  // Tab-aware CSV Export
  const handleExportReport = () => {
    const stamp = new Date().toISOString().split('T')[0];
    let rows: Array<Record<string, unknown>> = [];
    let filename = `instructor_analytics_${currentTab}_${stamp}`;

    if (currentTab === 'students' && cohortMatrixData?.students?.length) {
      rows = cohortMatrixData.students.map((st) => ({
        Student: st.student_name,
        Roll: st.roll_number,
        RiskBand: st.risk_band,
        RiskScore: st.risk_score,
        MasteryPct: st.mastery_pct,
        GradeAvg: st.grade_avg,
        AttendancePct: st.attendance_rate,
        FocusScore: st.focus_score,
        Violations: st.violations_count,
      }));
    } else if (currentTab === 'experiments' && experimentsOverviewData?.item_metrics?.length) {
      rows = experimentsOverviewData.item_metrics.map((e) => ({
        Number: e.num,
        Title: e.title,
        AvgScore: e.avg_score,
        Completion: e.completion,
        AvgAttempts: e.avg_attempts,
        AvgExecTime: e.avg_exec_time,
        Difficulty: e.difficulty_badge?.label,
        SampleSize: e.sample_size,
      }));
    } else if (currentTab === 'rankings' && rankingsOverviewData?.students?.length) {
      rows = rankingsOverviewData.students.map((r) => ({
        Rank: r.rank,
        Student: r.student_name,
        Roll: r.roll_number,
        Score: r.holistic_score,
        Percentile: r.cohort_percentile,
      }));
    } else if (currentTab === 'ai-usage' && aiUsageOverviewData?.students_ledger?.length) {
      rows = aiUsageOverviewData.students_ledger.map((s) => ({
        Student: s.student_name,
        Roll: s.roll_number,
        Requests: s.api_requests,
        Tokens: s.total_tokens,
        CostUSD: s.estimated_cost_usd,
      }));
    } else if (currentTab === 'engagement' && engagementOverviewData?.student_details?.length) {
      rows = engagementOverviewData.student_details.map((s) => ({
        Student: s.name,
        Roll: s.roll_number,
        Status: s.status,
        EngagementScore: s.engagement_score,
        FocusPct: s.focus_pct,
        TimeOnTaskMin: s.time_on_task_min,
      }));
    } else if (currentTab === 'integrity' && integrityOverviewData?.review_queue?.length) {
      rows = integrityOverviewData.review_queue.map((s) => ({
        Student: s.student_name,
        Roll: s.roll_number,
        Confidence: s.confidence,
        Signals: s.evidence_count,
        Status: s.review_status,
      }));
    } else if (currentTab === 'trends' && trendsOverviewData?.longitudinal_performance?.length) {
      rows = trendsOverviewData.longitudinal_performance.map((p) => ({
        Date: p.full_date || p.date,
        ClassAvg: p.class_avg,
        CompletionAvg: p.completion_avg,
        AttendanceAvg: p.attendance_avg,
        FocusAvg: p.focus_avg,
        Students: p.students_count,
        IsForecast: p.is_forecast,
      }));
    } else if (currentTab === 'mastery' && masteryOverviewData?.heatmap?.rows?.length) {
      rows = masteryOverviewData.heatmap.rows.map((r) => ({
        Module: r.name,
        Count: r.count,
        Values: r.values.join(', '),
      }));
    } else if (overviewData?.needs_attention_students?.length) {
      filename = `instructor_analytics_report_${stamp}`;
      rows = overviewData.needs_attention_students.map((st) => ({
        Student: st.student_name,
        Roll: st.roll_number,
        Band: st.risk_band,
        Score: st.risk_score || st.score || 0,
        Driver: st.primary_warning_driver,
        SuggestedAction: st.suggested_action,
      }));
    }

    if (rows.length > 0) {
      exportCSV(rows, filename);
      showToast('Analytics report exported as CSV.');
    } else {
      showToast('No data to export for the current tab.');
    }
  };

  // Native mobile scope bar: active-filter count + one-line scope summary
  const activeAdvancedFilters = useMemo(() => {
    let n = 0;
    if (selectedAcademicYear !== 'all') n++;
    if (selectedDepartment !== 'all') n++;
    if (selectedSectionFilter !== 'all') n++;
    if (selectedSubject) n++;
    if (selectedExpId) n++;
    return n;
  }, [selectedAcademicYear, selectedDepartment, selectedSectionFilter, selectedSubject, selectedExpId]);

  const scopeSummary = useMemo(() => {
    const shorten = (t: string, n = 3) => t.split(' ').slice(0, n).join(' ');
    const parts: string[] = [];
    if (selectedAcademicYear !== 'all') parts.push(selectedAcademicYear);
    if (selectedDepartment !== 'all') parts.push(selectedDepartment);
    if (selectedSectionFilter !== 'all') parts.push(`Sec ${normSec(selectedSectionFilter)}`);
    if (selectedSubject) parts.push(shorten(selectedSubject, 2));
    if (selectedExpId) parts.push(shorten(availableExperiments.find((e) => e.id === selectedExpId)?.title || '1 Lab'));
    return parts.length > 0 ? parts.join(' • ') : 'All Sections & Labs';
  }, [selectedAcademicYear, selectedDepartment, selectedSectionFilter, selectedSubject, selectedExpId, availableExperiments]);

  return (
    <InstructorShell activePage="Analytics">
      {/* Toast Notification */}
      {toast && (
        <div
          style={{
            position: 'fixed',
            top: 20,
            right: 20,
            zIndex: 99999,
            background: '#111827',
            color: '#ffffff',
            padding: '10px 18px',
            borderRadius: 10,
            fontSize: '0.825rem',
            fontWeight: 600,
            boxShadow: '0 8px 24px rgba(0,0,0,0.2)',
          }}
        >
          {toast}
        </div>
      )}

      {/* ── Top Header matching Reference UI ── */}
      <div className={instructorStyles.headerRow} style={{ marginBottom: 16 }}>
        <div className={instructorStyles.headerTitleGroup}>
          <h1 className={instructorStyles.pageTitle}>
            {currentTab === 'students' ? 'Students' : 'Instructor Analytics'}
          </h1>
          <p className={instructorStyles.pageSubtitle}>
            {currentTab === 'students'
              ? 'Cohort risk and academic health'
              : currentTab === 'integrity'
              ? 'Review integrity signals, inspect evidence, and make fair, evidence-based decisions.'
              : currentTab === 'engagement'
              ? 'Analyze student engagement, effort patterns, and early signals to support timely interventions'
              : currentTab === 'mastery'
              ? 'Track concept mastery, identify learning gaps, and plan targeted interventions'
              : currentTab === 'trends'
              ? 'Track learning trends, predict outcomes, and identify early interventions'
              : 'Track progress, identify at-risk students, and take informed actions'}
          </p>
        </div>

      </div>

      {/* ── Native Mobile Filter Scope Bar (phones) ── */}
      {currentTab !== 'students' && (
        <>
          <div className={instructorStyles.analyticsMobileScopeBar}>
            <div className={instructorStyles.analyticsMobileScopeText} title={scopeSummary}>
              <Sparkles size={12} style={{ color: '#7c3aed', flexShrink: 0 }} />
              <span>{scopeSummary}</span>
            </div>
            <button
              type="button"
              className={instructorStyles.analyticsMobileToggleBtn}
              onClick={() => setMobileFiltersOpen((prev) => !prev)}
            >
              {mobileFiltersOpen ? <X size={13} /> : <SlidersHorizontal size={13} />}
              {mobileFiltersOpen ? 'Close' : `Filters${activeAdvancedFilters > 0 ? ` (${activeAdvancedFilters})` : ''}`}
            </button>
          </div>

          {/* ── Cascading 4-Level Filter Hierarchy Toolbar ── */}
          <div
            className={`${instructorStyles.cascadingToolbarCard} ${
              mobileFiltersOpen ? instructorStyles.analyticsFiltersOpen : ''
            }`}
          >
          {/* Main Tier: 5-Step Unified Pipeline Flow */}
          <div className={instructorStyles.cascadingPipelineGrid}>
            {/* LEVEL 1: Academic Year / Batch */}
            <div
              className={`${instructorStyles.cascadingLevelItem} ${
                selectedAcademicYear !== 'all' ? instructorStyles.cascadingLevelItemActive : ''
              }`}
            >
              <div className={instructorStyles.cascadingLevelHeader}>
                <span className={instructorStyles.cascadingStepLabel}>
                  <span className={instructorStyles.stepNumberCircle}>1</span>
                  Academic Year
                </span>
              </div>
              <div className={instructorStyles.cascadingControlBody}>
                <Calendar size={14} className={instructorStyles.cascadingLevelIcon} />
                <select
                  className={instructorStyles.cascadingSelectInput}
                  value={selectedAcademicYear}
                  onChange={(e) => handleAcademicYearChange(e.target.value)}
                  aria-label="Academic Year / Batch"
                >
                  <option value="all">All Years</option>
                  {academicYearOptions.map((y) => (
                    <option key={y} value={y}>
                      {y}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Connecting Chevron */}
            <div className={instructorStyles.cascadingConnector}>
              <ChevronRight size={14} />
            </div>

            {/* LEVEL 2: Department / Program */}
            <div
              className={`${instructorStyles.cascadingLevelItem} ${
                selectedDepartment !== 'all' ? instructorStyles.cascadingLevelItemActive : ''
              }`}
            >
              <div className={instructorStyles.cascadingLevelHeader}>
                <span className={instructorStyles.cascadingStepLabel}>
                  <span className={instructorStyles.stepNumberCircle}>2</span>
                  Department
                </span>
              </div>
              <div className={instructorStyles.cascadingControlBody}>
                <Layers size={14} className={instructorStyles.cascadingLevelIcon} />
                <select
                  className={instructorStyles.cascadingSelectInput}
                  value={selectedDepartment}
                  onChange={(e) => handleDepartmentChange(e.target.value)}
                  aria-label="Department / Program"
                >
                  <option value="all">All Departments</option>
                  {departmentOptions.map(([code, name]) => (
                    <option key={code} value={code}>
                      {name} ({code})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Connecting Chevron */}
            <div className={instructorStyles.cascadingConnector}>
              <ChevronRight size={14} />
            </div>

            {/* LEVEL 3: Section A / B / All */}
            <div
              className={`${instructorStyles.cascadingLevelItem} ${
                selectedSectionFilter !== 'all' ? instructorStyles.cascadingLevelItemActive : ''
              }`}
            >
              <div className={instructorStyles.cascadingLevelHeader}>
                <span className={instructorStyles.cascadingStepLabel}>
                  <span className={instructorStyles.stepNumberCircle}>3</span>
                  Section
                </span>
                <span className={instructorStyles.cascadingCountBadge}>
                  {totalSectionCount} Students
                </span>
              </div>
              <div className={instructorStyles.cascadingControlBody}>
                <Users size={14} className={instructorStyles.cascadingLevelIcon} />
                <select
                  className={instructorStyles.cascadingSelectInput}
                  value={selectedSectionFilter}
                  onChange={(e) => handleSectionChange(e.target.value)}
                  aria-label="Section Filter"
                >
                  <option value="all">All Sections ({totalSectionCount})</option>
                  {sectionOptions.map((o) => (
                    <option key={o.name} value={`Section ${o.name}`}>
                      Section {o.name} ({o.count} Students)
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Connecting Chevron */}
            <div className={instructorStyles.cascadingConnector}>
              <ChevronRight size={14} />
            </div>

            {/* LEVEL 4a: Subject (Cascades from Section) */}
            <div
              className={`${instructorStyles.cascadingLevelItem} ${
                selectedSubject ? instructorStyles.cascadingLevelItemActive : ''
              }`}
            >
              <div className={instructorStyles.cascadingLevelHeader}>
                <span className={instructorStyles.cascadingStepLabel}>
                  <span className={instructorStyles.stepNumberCircle}>4</span>
                  Subject
                </span>
                <span className={instructorStyles.cascadingCountBadge}>
                  {availableSubjects.length} Subj
                </span>
              </div>
              <div className={instructorStyles.cascadingControlBody}>
                <BookOpen size={14} className={instructorStyles.cascadingLevelIcon} />
                <select
                  className={instructorStyles.cascadingSelectInput}
                  value={selectedSubject}
                  onChange={(e) => handleSubjectChange(e.target.value)}
                  aria-label="Cascading Subject"
                >
                  <option value="">
                    {selectedSectionFilter !== 'all'
                      ? `All ${selectedSectionFilter} Subjects`
                      : 'All Subjects'}
                  </option>
                  {availableSubjects.map((sub) => (
                    <option key={sub.id || sub.name} value={sub.name}>
                      {sub.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Connecting Chevron */}
            <div className={instructorStyles.cascadingConnector}>
              <ChevronRight size={14} />
            </div>

            {/* LEVEL 4b: Experiment (Cascades from Subject) */}
            <div
              className={`${instructorStyles.cascadingLevelItem} ${
                selectedExpId ? instructorStyles.cascadingLevelItemActive : ''
              }`}
            >
              <div className={instructorStyles.cascadingLevelHeader}>
                <span className={instructorStyles.cascadingStepLabel}>
                  <span className={instructorStyles.stepNumberCircle}>5</span>
                  Experiment / Lab
                </span>
                <span className={instructorStyles.cascadingCountBadge}>
                  {availableExperiments.length} Labs
                </span>
              </div>
              <div className={instructorStyles.cascadingControlBody}>
                <FlaskConical size={14} className={instructorStyles.cascadingLevelIcon} />
                <select
                  className={instructorStyles.cascadingSelectInput}
                  value={selectedExpId}
                  onChange={(e) => setSelectedExpId(e.target.value)}
                  aria-label="Cascading Experiment"
                >
                  <option value="">
                    {selectedSubject ? `All ${selectedSubject} Experiments` : 'All Experiments'}
                  </option>
                  {availableExperiments.map((exp) => (
                    <option key={exp.id} value={exp.id}>
                      {exp.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          {/* Secondary Filter Badges & Aux Controls Bar */}
          <div className={instructorStyles.cascadingMetaRow}>
            <div className={instructorStyles.cascadingActivePillGroup}>
              <span className={instructorStyles.cascadingActiveTag}>
                <Sparkles size={12} style={{ color: '#7c3aed' }} />
                Active Scope:
              </span>
              <span className={`${instructorStyles.cascadingActiveTag} ${instructorStyles.cascadingActiveTagHighlight}`}>
                {selectedAcademicYear === 'all' ? 'All Years' : selectedAcademicYear}
              </span>
              <span className={`${instructorStyles.cascadingActiveTag} ${instructorStyles.cascadingActiveTagHighlight}`}>
                {selectedDepartment === 'all' ? 'All Departments' : selectedDepartment}
              </span>
              <span className={`${instructorStyles.cascadingActiveTag} ${instructorStyles.cascadingActiveTagHighlight}`}>
                {selectedSectionFilter === 'all'
                  ? `All Sections (${totalSectionCount} Students)`
                  : `Section ${normSec(selectedSectionFilter)} (${totalSectionCount} Students)`}
              </span>
              {selectedSubject && (
                <span className={`${instructorStyles.cascadingActiveTag} ${instructorStyles.cascadingActiveTagHighlight}`}>
                  {selectedSubject}
                </span>
              )}
              {selectedExpId && (
                <span className={`${instructorStyles.cascadingActiveTag} ${instructorStyles.cascadingActiveTagHighlight}`}>
                  {availableExperiments.find((e) => e.id === selectedExpId)?.title || '1 Experiment'}
                </span>
              )}

              {(selectedAcademicYear !== 'all' ||
                selectedDepartment !== 'all' ||
                selectedSectionFilter !== 'all' ||
                selectedSubject ||
                selectedExpId) && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className={instructorStyles.cascadingActiveTagReset}
                  title="Reset all filters to defaults"
                >
                  <RotateCcw size={11} />
                  Reset Filters
                </button>
              )}
            </div>

            <div className={instructorStyles.cascadingAuxControls}>
              {/* Time Horizon Filter */}
              <div className={instructorStyles.cascadingAuxItem}>
                <Calendar size={13} style={{ color: '#64748b' }} />
                <label className={instructorStyles.cascadingAuxLabel}>Window:</label>
                <select
                  className={instructorStyles.cascadingAuxSelect}
                  value={dateMode === 'custom' ? 'custom' : dateMode === 'all_time' ? 'all_time' : String(days)}
                  onChange={(e) => {
                    const val = e.target.value;
                    if (val === 'custom') {
                      setDateMode('custom');
                    } else if (val === 'all_time') {
                      setDateMode('all_time');
                      updateUrl({ days: 3650 });
                    } else {
                      setDateMode('preset');
                      setCustomStartDate('');
                      setCustomEndDate('');
                      setDays(Number(val));
                    }
                  }}
                >
                  <option value="7">Last 7 Days</option>
                  <option value="14">Last 14 Days</option>
                  <option value="30">Last 30 Days</option>
                  <option value="60">Last 60 Days</option>
                  <option value="90">Last 90 Days</option>
                  <option value="all_time">All Time (Archived)</option>
                  <option value="custom">Custom Range</option>
                </select>
              </div>

              {dateMode === 'custom' && (
                <div className={instructorStyles.cascadingAuxItem} style={{ gap: 6 }}>
                  <input
                    type="date"
                    className={instructorStyles.cascadingAuxSelect}
                    value={customStartDate}
                    onChange={(e) => setCustomStartDate(e.target.value)}
                    aria-label="Start date"
                  />
                  <span style={{ fontSize: '0.72rem', color: '#64748b' }}>to</span>
                  <input
                    type="date"
                    className={instructorStyles.cascadingAuxSelect}
                    value={customEndDate}
                    onChange={(e) => setCustomEndDate(e.target.value)}
                    aria-label="End date"
                  />
                </div>
              )}

              <div className={instructorStyles.cascadingDivider} />

              {/* Refresh Button */}
              <button
                type="button"
                onClick={handleRefresh}
                className={instructorStyles.refreshBtn}
                title="Refresh active tab analytics data"
              >
                <RefreshCw size={14} className={isRefreshingOverview ? 'animate-spin' : ''} />
                Refresh
              </button>

              {/* Export Report */}
              <button
                type="button"
                onClick={handleExportReport}
                className={instructorStyles.exportBtn}
              >
                <Download size={14} />
                Export Report
              </button>
            </div>
          </div>
        </div>
        </>
      )}

      {/* ── 9-Tab Navigation Strip matching Reference UI ── */}
      <div className={instructorStyles.tabNavRow} style={{ marginBottom: 20 }}>
        {TABS.map((t) => {
          const active = currentTab === t.id || (t.id === 'today' && (currentTab as string) === 'overview');
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setTab(t.id);
              }}
              className={`${instructorStyles.tabBtn} ${active ? instructorStyles.tabBtnActive : ''}`}
            >
              <Icon size={15} strokeWidth={active ? 2.2 : 1.8} className={instructorStyles.tabIcon} />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* ── Active Tab Content ── */}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 1: 🎯 OVERVIEW (Reference UI with 100% Real Database Analytics)
         ──────────────────────────────────────────────────────────────────────── */}
      {(currentTab === 'today' || (currentTab as string) === 'overview') && (
        loadingOverview && !overviewData ? (
          <LoadingState message="Loading live cohort analytics..." />
        ) : overviewData ? (
          <OverviewTab
            data={overviewData}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
            onViewAllStudents={() => setTab('students')}
            onActionClick={(action, st) => {
              showToast(`Action '${action}' recorded for ${st.student_name}`);
              setSelectedStudentId(st.student_id);
            }}
          />
        ) : (
          <EmptyState
            title="No Analytics Data Available"
            message="No active student submissions or sessions found for this filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 2: STUDENTS (Cohort Risk Matrix & Health Ledger)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'students' && (
        loadingCohortMatrix && !cohortMatrixData ? (
          <LoadingState message="Loading live student cohort risk matrix..." />
        ) : cohortMatrixData ? (
          <StudentsTab
            data={cohortMatrixData}
            selectedStudentId={selectedStudentId}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
            onRefresh={handleRefresh}
            onFilterChange={(filters) => {
              if (filters.experiment_id !== undefined) {
                setSelectedExpId(filters.experiment_id || '');
              }
              updateUrl({
                ...(filters.section_subject_id !== undefined ? { ss: filters.section_subject_id } : {}),
                ...(filters.experiment_id !== undefined ? { exp: filters.experiment_id } : {}),
                ...(filters.days !== undefined ? { days: filters.days } : {}),
              });
            }}
          />
        ) : (
          <EmptyState
            title="No Student Data Available"
            message="No active students found for this section filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 3: 📊 EXPERIMENTS (Matching Reference UI with 100% Real Database Analytics)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'experiments' && (
        loadingExperimentsOverview && !experimentsOverviewData ? (
          <LoadingState message="Loading live experiments performance and calibration data..." />
        ) : experimentsOverviewData ? (
          <ExperimentsTab
            data={experimentsOverviewData}
            onSelectExperiment={(expId) => {
              setSelectedExpId(expId);
              showToast(`Selected experiment filter: ${expId}`);
            }}
          />
        ) : (
          <EmptyState
            title="No Experiment Analytics Available"
            message="No active student submissions or test attempts found for this filter."
          />
        )
      )}


      {/* ────────────────────────────────────────────────────────────────────────
          TAB 4: 📈 TRENDS (Longitudinal Trends & Forecast Band)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'trends' && (
        loadingTrendsOverview && !trendsOverviewData ? (
          <LoadingState message="Loading live learning trends and predictive analytics..." />
        ) : trendsOverviewData ? (
          <TrendsTab
            data={trendsOverviewData}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
            onSelectExperiment={(eid) => setSelectedExpId(eid)}
          />
        ) : (
          <EmptyState
            title="No Trends Data Available"
            message="No historical learning trends recorded for this filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 5: 🧠 MASTERY (Matching Reference UI with 100% Real Database Analytics)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'mastery' && (
        loadingMasteryOverview && !masteryOverviewData ? (
          <LoadingState message="Loading live curriculum concept mastery and dependency analytics..." />
        ) : masteryOverviewData ? (
          <MasteryTab
            data={masteryOverviewData}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
          />
        ) : (
          <EmptyState
            title="No Concept Mastery Data"
            message="No concept assessment records found for this filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 6: ⚡ ENGAGEMENT (Matching Reference UI with 100% Real Database Analytics)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'engagement' && (
        loadingEngagementOverview && !engagementOverviewData ? (
          <LoadingState message="Loading live student engagement telemetry and effort patterns..." />
        ) : engagementOverviewData ? (
          <EngagementTab
            data={engagementOverviewData}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
          />
        ) : (
          <EmptyState
            title="No Engagement Data Available"
            message="No active student sessions logged for this cohort filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 7: 🛡 INTEGRITY (Integrity Confidence & Review Queue)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'integrity' && (
        <IntegrityTab
          data={integrityOverviewData}
          isLoading={loadingIntegrityOverview}
          onRefresh={handleRefresh}
        />
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 8: 🏆 RANKINGS (Multi-Scope Leaderboard matching Reference UI)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'rankings' && (
        loadingRankingsOverview && !rankingsOverviewData ? (
          <LoadingState message="Loading live multi-scope student leaderboard and rankings..." />
        ) : rankingsOverviewData ? (
          <RankingsTab
            data={rankingsOverviewData}
            currentScope={rankingScope}
            onScopeChange={(scope) => setRankingScope(scope)}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
          />
        ) : (
          <EmptyState
            title="No Rankings Data Available"
            message="No active student rankings recorded for this scope filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          TAB 9: 🤖 AI USAGE (Cost Efficiency & Consumption Breakdown matching Reference UI)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab === 'ai-usage' && (
        loadingAiUsageOverview && !aiUsageOverviewData ? (
          <LoadingState message="Loading live AI telemetry, token consumption and budget metrics..." />
        ) : aiUsageOverviewData ? (
          <AIUsageTab
            data={aiUsageOverviewData}
            onSelectStudent={(sid) => setSelectedStudentId(sid)}
            onWiderDateRange={() => {
              setDays(90);
              showToast('Expanded date window to Last 90 Days');
            }}
          />
        ) : (
          <EmptyState
            title="No AI Usage Analytics Available"
            message="No AI consumption logs or telemetry found for this filter."
          />
        )
      )}

      {/* ────────────────────────────────────────────────────────────────────────
          GLOBAL REUSABLE: Student 360 Slide-Over Diagnostic Drawer (used on Overview/other tabs)
         ──────────────────────────────────────────────────────────────────────── */}
      {currentTab !== 'students' && (
        <Student360Drawer
          studentId={selectedStudentId}
          isOpen={Boolean(selectedStudentId)}
          onClose={() => setSelectedStudentId(null)}
        />
      )}
    </InstructorShell>
  );
}

export default function InstructorAnalyticsPage() {
  return (
    <Suspense
      fallback={
        <InstructorShell activePage="Analytics">
          <LoadingState message="Loading instructor intelligence dashboard..." />
        </InstructorShell>
      }
    >
      <AnalyticsDashboard />
    </Suspense>
  );
}
