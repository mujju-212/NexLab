'use client';

import React, { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Cookies from 'js-cookie';
import IndividualShell from '@/components/layout/IndividualShell';
import {
  platformUserService,
  type PlatformCourse,
  type Progress,
  type PlatformAnalyticsOverview,
} from '@/services/platform-user.service';
import { practiceExtraService, type RecommendedProblem } from '@/services/practice-extra.service';
import { authService } from '@/services/auth.service';
import { useAuthStore } from '@/store/auth-store';
import { apiClient } from '@/services/api-client';
import {
  Zap,
  CheckCircle2,
  GraduationCap,
  Terminal,
  BookOpen,
  ArrowRight,
  Sparkles,
  Play,
  Flame,
  Target,
  BarChart3,
  Clock,
  ThumbsUp,
  Users,
  Layers,
  Trophy,
  RefreshCw,
  Crown,
  Compass,
  Megaphone,
  X,
} from 'lucide-react';
import { DashboardSkeleton } from '@/components/practice/PracticeSkeletons';
import styles from './page.module.css';

interface QuestXPData {
  total_xp: number;
  level: number;
  level_name: string;
  current_level_xp?: number;
  next_level_xp: number | null;
  streak_days: number;
  problems_solved: number;
}

interface AiMeterData {
  plan_key?: string;
  used: number;
  limit: number;
  remaining: number;
  tier?: string;
  plan?: string;
}

const DEFAULT_RECOMMENDED: RecommendedProblem[] = [];

export default function IndividualDashboardPage() {
  const router = useRouter();
  const { user, isAuthenticated, hasHydrated, setUser } = useAuthStore();
  const [mounted, setMounted] = useState(false);

  const [progress, setProgress] = useState<Progress | null>(null);
  const [courses, setCourses] = useState<PlatformCourse[]>([]);
  const [recs, setRecs] = useState<RecommendedProblem[]>(DEFAULT_RECOMMENDED);
  const [questXP, setQuestXP] = useState<QuestXPData | null>(null);
  const [overview, setOverview] = useState<PlatformAnalyticsOverview | null>(null);
  const [aiMeter, setAiMeter] = useState<AiMeterData | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [libraryTotal, setLibraryTotal] = useState<number>(0);
  const [dailyChallenge, setDailyChallenge] = useState<{ slug: string; title: string; difficulty: string; solved?: boolean; xp_reward?: number } | null>(null);
  const [studyPlans, setStudyPlans] = useState<Array<{ id: string; slug: string; title: string; problem_count?: number; solved_count?: number; difficulty_mix?: string }>>([]);
  const [diffFilter, setDiffFilter] = useState<'All' | 'Easy' | 'Medium' | 'Hard'>('All');
  const [refreshTick, setRefreshTick] = useState(0);
  const [announcements, setAnnouncements] = useState<Array<{ id: string; title: string; message: string; sent_at?: string | null; created_at?: string | null }>>([]);
  const [dismissedAnnouncementIds, setDismissedAnnouncementIds] = useState<string[]>([]);

  useEffect(() => {
    setMounted(true);
    try {
      const saved = window.sessionStorage.getItem('nexlab_dismissed_announcements');
      if (saved) setDismissedAnnouncementIds(JSON.parse(saved) as string[]);
    } catch {
      // ignore storage errors
    }
  }, []);

  const isReady = mounted && (hasHydrated || typeof window !== 'undefined');

  // Guard: only logged-in platform_user may view the dashboard
  useEffect(() => {
    if (!isReady) return;

    const token = Boolean(
      Cookies.get('csrf_access_token') ||
      Cookies.get('access_token') ||
      (typeof window !== 'undefined' && localStorage.getItem('access_token')),
    );

    if (!token && !isAuthenticated) {
      router.replace('/login');
      return;
    }

    if (token && !user) {
      authService
        .getMe()
        .then((u) => setUser(u))
        .catch(() => router.replace('/login'));
    }
  }, [isReady, isAuthenticated, user, router, setUser]);

  useEffect(() => {
    if (!user || user.must_change_password) return;
    setLoadError(false);
    if (refreshTick > 0) setRefreshing(true);

    let cancelled = false;

    // Critical above-the-fold data: unlock dashboard UI immediately once core stats resolve
    Promise.all([
      platformUserService.getProgress().catch(() => null),
      platformUserService.listCourses().catch(() => null),
      apiClient.get('/practice/quest/stats').catch(() => ({ data: { xp: null } })),
    ])
      .then(([prog, courseList, questRes]) => {
        if (cancelled) return;
        if (!prog && !courseList && !questRes?.data?.xp) {
          setLoadError(true);
        }
        if (prog) setProgress(prog);
        if (courseList) setCourses(courseList);
        if (questRes?.data?.xp) setQuestXP(questRes.data.xp);
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      });

    // Secondary enrichment calls stream in without blocking first paint
    Promise.all([
      practiceExtraService.recommended().catch(() => ({ recommendations: [] })),
      platformUserService.getPlatformOverview().catch(() => null),
      practiceExtraService.aiMeter().catch(() => null),
      apiClient.get<{ announcements?: Array<{ id: string; title: string; message: string; sent_at?: string | null; created_at?: string | null }> }>('/platform-user/announcements').catch(() => ({ data: { announcements: [] } })),
      apiClient.get<{ problems?: unknown[]; total?: number }>('/practice/problems?all=1').catch(() => null),
      apiClient.get<{ daily?: { slug: string; title: string; difficulty: string; xp_reward?: number } | null; solved_today?: boolean }>('/practice/daily').catch(() => null),
      practiceExtraService.getPlans().catch(() => null),
    ]).then(([recsRes, ovRes, meterRes, annRes, problemsRes, dailyRes, plansRes]) => {
      if (cancelled) return;
      const fetchedRecs: RecommendedProblem[] = (recsRes?.recommendations || []).map((r) => ({
        ...r,
        topics:
          r.topics && r.topics.length > 0
            ? r.topics
            : r.nexlab_topic
              ? [r.nexlab_topic]
              : [],
        description: r.description || `Practice challenge in ${r.nexlab_topic || 'this topic'}.`,
        acceptance_pct:
          r.acceptance_pct ||
          (r.acceptance != null
            ? Math.round(Number(r.acceptance) * (Number(r.acceptance) <= 1 ? 100 : 1))
            : undefined),
      }));
      setRecs(fetchedRecs.slice(0, 8));

      if (ovRes) {
        setOverview(ovRes);
        setLoadError(false);
      }
      if (meterRes) {
        setAiMeter(meterRes as AiMeterData);
      }
      if (Array.isArray(annRes?.data?.announcements)) {
        setAnnouncements(annRes.data.announcements);
      }
      if (problemsRes?.data) {
        const totalCount =
          typeof problemsRes.data.total === 'number'
            ? problemsRes.data.total
            : Array.isArray(problemsRes.data.problems)
              ? problemsRes.data.problems.length
              : 0;
        setLibraryTotal(totalCount);
      }
      if (dailyRes?.data?.daily) {
        setDailyChallenge({
          ...dailyRes.data.daily,
          solved: Boolean(dailyRes.data.solved_today),
        });
      }
      if (Array.isArray(plansRes?.plans)) {
        setStudyPlans(
          plansRes.plans.slice(0, 3).map((p) => ({
            id: p.id,
            slug: p.slug,
            title: p.title,
            problem_count: p.total_problems,
            solved_count: p.solved_count,
            difficulty_mix: p.difficulty_mix,
          })),
        );
      }
    });

    return () => { cancelled = true; };
  }, [user, refreshTick]);

  if (!isReady || !isAuthenticated || !user || loading) {
    return (
      <IndividualShell activePage="Dashboard">
        <DashboardSkeleton />
      </IndividualShell>
    );
  }

  const nameParts = (user.full_name || '').trim().split(/\s+/).filter(Boolean);
  const firstName = nameParts.length >= 2 && nameParts[0].length <= 3 ? `${nameParts[0]} ${nameParts[1]}` : (nameParts[0] || 'Learner');
  const totalXp = Math.max(questXP?.total_xp ?? 0, progress?.total_xp ?? 0, overview?.standing?.total_xp ?? 0);
  const totalSolved = Math.max(
    progress?.total_solved ?? 0,
    questXP?.problems_solved ?? 0,
    overview?.standing?.problems_solved ?? 0,
  );
  const streakDays = questXP?.streak_days ?? overview?.standing?.streak_days ?? 0;
  const byCourse = progress?.by_course ?? {};

  const courseEntries = Object.entries(byCourse)
    .filter(([, d]) => (d.solved ?? 0) > 0 || (d.attempted ?? 0) > 0)
    .sort((a, b) => (b[1].xp ?? 0) - (a[1].xp ?? 0));

  const coursesInProgress = courseEntries.length;
  const courseMap = Object.fromEntries(courses.map((c) => [c.id, c]));

  // Derive fallback level band from totalXp so Level/XP never desyncs before overview loads
  const XP_BANDS: Array<[number, string, number]> = [
    [1, 'Newcomer', 0],
    [2, 'Explorer', 100],
    [3, 'Builder', 300],
    [4, 'Solver', 700],
    [5, 'Architect', 1500],
    [6, 'Master', 3000],
  ];
  let derivedBandIdx = 0;
  for (let i = 0; i < XP_BANDS.length; i++) {
    if (totalXp >= XP_BANDS[i][2]) derivedBandIdx = i;
  }
  const derivedLevel = XP_BANDS[derivedBandIdx][0];
  const derivedName = XP_BANDS[derivedBandIdx][1];
  const derivedCurrentXp = XP_BANDS[derivedBandIdx][2];
  const derivedNextXp = derivedBandIdx + 1 < XP_BANDS.length ? XP_BANDS[derivedBandIdx + 1][2] : null;

  // Level & XP math (aligned with progress/page.tsx / PlatformOverviewTab)
  const level = questXP?.level ?? overview?.standing?.level ?? derivedLevel;
  const levelName = questXP?.level_name || overview?.standing?.level_name || derivedName;
  const rawNextLevelXp =
    questXP?.next_level_xp !== undefined
      ? questXP.next_level_xp
      : overview?.standing?.next_level_xp !== undefined
        ? overview.standing.next_level_xp
        : derivedNextXp;
  const currentLevelXp =
    questXP?.current_level_xp ??
    (overview?.standing as { current_level_xp?: number } | undefined)?.current_level_xp ??
    derivedCurrentXp;
  const xpForNext = rawNextLevelXp ?? 0;
  const xpSpan = Math.max(1, xpForNext - currentLevelXp);
  const xpInBand = Math.max(0, totalXp - currentLevelXp);
  const xpRemaining = Math.max(0, xpForNext - totalXp);
  const levelProgressPct =
    rawNextLevelXp === null
      ? 100
      : xpForNext > currentLevelXp
        ? Math.min(100, Math.max(0, Math.round((xpInBand / xpSpan) * 100)))
        : 0;

  // Tier badge & AI daily quota meter
  const rawPlanKey = (aiMeter?.plan_key || aiMeter?.plan || aiMeter?.tier || '').toLowerCase();
  const isProPlan = rawPlanKey
    ? ['pro', 'individual_pro', 'individual_ultra', 'ultra'].includes(rawPlanKey)
    : Boolean(aiMeter?.limit != null && aiMeter.limit > 25);

  // Ring geometry
  const ringRadius = 42;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringDashOffset = ringCircumference * (1 - levelProgressPct / 100);

  // Courses overall completion percentage
  const totalCourseExercises = courses.reduce((acc, c) => acc + (c.exercise_count || 0), 0);
  const totalExercisesSolved = Object.values(byCourse).reduce((acc, c) => acc + (c.solved || 0), 0);
  const courseCompletionPct =
    totalCourseExercises > 0
      ? Math.min(100, Math.round((totalExercisesSolved / totalCourseExercises) * 100))
      : 0;

  // Dynamic real topic mastery from overview API
  const topicMasteryList = (overview?.topic_strength || []).slice(0, 5);
  const TOPIC_COLORS = ['#7c3aed', '#10b981', '#3b82f6', '#f59e0b', '#7c3aed'];

  // Filterable recommended problems (clean 4-card grid)
  const filteredRecs =
    diffFilter === 'All'
      ? recs
      : recs.filter((r) => (r.difficulty || '').toLowerCase() === diffFilter.toLowerCase());
  const visibleRecs = filteredRecs.slice(0, 4);

  // Recent activity
  const recentRecords = (progress?.records ?? []).slice(0, 4);

  const visibleAnnouncements = announcements.filter(
    (a) => a.id && !dismissedAnnouncementIds.includes(a.id),
  );
  const activeAnnouncement = visibleAnnouncements[0] || null;
  const dismissAnnouncement = (id: string) => {
    setDismissedAnnouncementIds((prev) => {
      const next = prev.includes(id) ? prev : [...prev, id];
      try {
        window.sessionStorage.setItem('nexlab_dismissed_announcements', JSON.stringify(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  return (
    <IndividualShell activePage="Dashboard">
      <div className={styles.dashboardContainer}>
        {activeAnnouncement && (
          <div
            role="status"
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              justifyContent: 'space-between',
              gap: 12,
              padding: '12px 16px',
              marginBottom: 16,
              background: '#f5f3ff',
              border: '1px solid #ddd6fe',
              borderRadius: 12,
              color: '#0f172a',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, minWidth: 0 }}>
              <div
                style={{
                  width: 30,
                  height: 30,
                  borderRadius: 8,
                  background: '#ede9fe',
                  color: '#7c3aed',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                  marginTop: 1,
                }}
              >
                <Megaphone size={15} />
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a', lineHeight: 1.35 }}>
                  {activeAnnouncement.title}
                </div>
                <div style={{ fontSize: 12.5, color: '#475569', marginTop: 2, lineHeight: 1.45 }}>
                  {activeAnnouncement.message}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => dismissAnnouncement(activeAnnouncement.id)}
              aria-label="Dismiss announcement"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                width: 26,
                height: 26,
                borderRadius: 6,
                border: 'none',
                background: 'transparent',
                color: '#6d28d9',
                cursor: 'pointer',
                flexShrink: 0,
              }}
            >
              <X size={15} />
            </button>
          </div>
        )}
        {/* ── 1. Top Row: Unified NexLab Hero + Level Progress Ring ── */}
        <div className={styles.heroRow}>
          <section className={styles.heroBanner}>
            <div className={styles.heroContent}>
              <div className={styles.heroKickerRow}>
                <div className={styles.heroKicker}>
                  <Sparkles size={13} />
                  <span>NexLab Practice Hub</span>
                </div>
                {aiMeter && (
                  <>
                    <button
                      type="button"
                      onClick={() => router.push('/practice/profile?tab=billing')}
                      className={`${styles.tierBadge} ${
                        isProPlan ? styles.tierBadgePro : styles.tierBadgeFree
                      }`}
                      style={{ cursor: 'pointer' }}
                      title="Manage subscription & billing"
                    >
                      {isProPlan && <Crown size={11} />}
                      {isProPlan ? 'Pro Plan' : 'Free Plan · Upgrade'}
                    </button>
                    <button
                      type="button"
                      onClick={() => router.push('/practice/profile?tab=billing')}
                      className={`${styles.aiMeterPill} ${
                        aiMeter.remaining === 0 ? styles.aiMeterPillEmpty : ''
                      }`}
                      style={{ cursor: 'pointer' }}
                      title={`${aiMeter.remaining} AI calls remaining today — click to manage plan`}
                    >
                      <Zap size={11} />
                      {aiMeter.used} / {aiMeter.limit} AI calls today
                    </button>
                  </>
                )}
              </div>
              <h1 className={styles.heroTitle}>
                {totalXp === 0 && totalSolved === 0
                  ? `Welcome, ${firstName} 👋`
                  : `Welcome back, ${firstName} 👋`}
              </h1>
              <p className={styles.heroSubtitle}>
                Keep the momentum going — pick up where you left off, tackle today&apos;s coding
                challenge, or build in the interactive playground.
              </p>

              <div className={styles.heroActions}>
                {courseEntries.length > 0 ? (
                  <button
                    type="button"
                    className={styles.btnPrimary}
                    onClick={() => {
                      const topCourseId = courseEntries[0][0];
                      const c = courseMap[topCourseId];
                      router.push(`/practice/${c?.slug || topCourseId}`);
                    }}
                  >
                    <Play size={14} fill="#ffffff" /> Continue
                  </button>
                ) : (
                  <button
                    type="button"
                    className={styles.btnPrimary}
                    onClick={() => router.push('/practice')}
                  >
                    <Play size={14} fill="#ffffff" /> Start Learning
                  </button>
                )}

                <button
                  type="button"
                  className={styles.btnSecondary}
                  onClick={() => router.push('/practice/library/daily')}
                >
                  <Flame size={14} color="#ea580c" /> Daily Challenge
                </button>

                <button
                  type="button"
                  className={styles.btnSecondary}
                  onClick={() => router.push('/practice')}
                >
                  <GraduationCap size={14} /> Courses
                </button>

                <button
                  type="button"
                  className={styles.btnSecondary}
                  onClick={() => router.push('/practice/playground')}
                >
                  <Terminal size={14} /> Playground
                </button>
              </div>
            </div>

            <div className={styles.heroVisual}>
              <img
                src="/student_hero_3d.jpg"
                alt="Practice workspace illustration"
                className={styles.heroImg}
              />
            </div>
          </section>

          {/* Right Card: Level & XP Progress Ring (matches Student Dashboard ring card) */}
          <div
            role="button"
            tabIndex={0}
            className={styles.levelCard}
            onClick={() => router.push('/practice/library/quest')}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                router.push('/practice/library/quest');
              }
            }}
          >
            <div className={styles.levelHeader}>
              <div>
                <span className={styles.levelKicker}>XP Progress</span>
                <h2 className={styles.levelTitle}>Level {level}</h2>
              </div>
              <span className={styles.levelBadge}>{levelName}</span>
            </div>

            <div className={styles.ringWrap}>
              <svg width="108" height="108" viewBox="0 0 108 108" className={styles.ringSvg}>
                <circle
                  cx="54"
                  cy="54"
                  r={ringRadius}
                  fill="none"
                  stroke="#ede9fe"
                  strokeWidth="9"
                />
                <circle
                  cx="54"
                  cy="54"
                  r={ringRadius}
                  fill="none"
                  stroke="#7c3aed"
                  strokeWidth="9"
                  strokeLinecap="round"
                  strokeDasharray={ringCircumference}
                  strokeDashoffset={ringDashOffset}
                  transform="rotate(-90 54 54)"
                />
              </svg>
              <div className={styles.ringCenter}>
                <span className={styles.ringPct}>{levelProgressPct}%</span>
                <span className={styles.ringLabel}>
                  {rawNextLevelXp === null ? 'Max Lv.' : `to Lv.${level + 1}`}
                </span>
              </div>
            </div>

            <div className={styles.levelFooter}>
              <span className={styles.levelXpText}>
                {rawNextLevelXp === null
                  ? `${totalXp.toLocaleString()} XP`
                  : `${xpInBand.toLocaleString()} / ${xpSpan.toLocaleString()} XP in Lv.${level} · ${xpRemaining.toLocaleString()} to Lv.${level + 1}`}
              </span>
              <span className={styles.streakPill}>
                <Flame size={12} color="#ea580c" /> {streakDays}d streak
              </span>
            </div>
          </div>
        </div>

        {/* ── Error Banner ── */}
        {loadError && (
          <div className={styles.errorBanner} role="alert">
            <span>Could not load your latest practice progress. Check your connection and retry.</span>
            <button
              type="button"
              className={styles.retryBtn}
              onClick={() => setRefreshTick((n) => n + 1)}
            >
              Retry
            </button>
          </div>
        )}

        {/* ── Onboarding Strip (new learners) ── */}
        {totalSolved === 0 && (
          <section className={styles.onboardingStrip} aria-label="Start here">
            <div className={styles.onboardingLeft}>
              <div className={styles.onboardingIcon}>
                <Compass size={16} />
              </div>
              <div className={styles.onboardingText}>
                <span className={styles.onboardingTitle}>Start here</span>
                <span className={styles.onboardingDesc}>
                  Solve your first problem or pick a guided course to unlock XP, streaks, and topic mastery.
                </span>
              </div>
            </div>
            <div className={styles.onboardingActions}>
              <button
                type="button"
                className={styles.onboardingBtnPrimary}
                onClick={() => router.push('/practice/library/daily')}
              >
                Try Daily Challenge
              </button>
              <button
                type="button"
                className={styles.onboardingBtnSecondary}
                onClick={() => router.push('/practice')}
              >
                Explore Courses
              </button>
            </div>
          </section>
        )}

        {/* ── 2. 4 Horizontal Pastel-Icon KPI Cards ── */}
        <section className={styles.kpiGrid} aria-label="Practice metrics">
          <div
            role="button"
            tabIndex={0}
            className={styles.kpiCard}
            onClick={() => router.push('/practice/library/quest')}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                router.push('/practice/library/quest');
              }
            }}
          >
            <div className={`${styles.kpiIcon} ${styles.iconAmber}`}>
              <Zap size={20} />
            </div>
            <div className={styles.kpiBody}>
              <div className={styles.kpiValue}>{totalXp.toLocaleString()}</div>
              <div className={styles.kpiLabel}>Total XP</div>
              <div className={styles.kpiSub}>Level {level} · View quests →</div>
            </div>
          </div>

          <div
            role="button"
            tabIndex={0}
            className={styles.kpiCard}
            onClick={() => router.push('/practice/library')}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                router.push('/practice/library');
              }
            }}
          >
            <div className={`${styles.kpiIcon} ${styles.iconEmerald}`}>
              <CheckCircle2 size={20} />
            </div>
            <div className={styles.kpiBody}>
              <div className={styles.kpiValue}>{totalSolved}</div>
              <div className={styles.kpiLabel}>{totalSolved === 1 ? 'Problem Solved' : 'Problems Solved'}</div>
              <div className={styles.kpiSub}>Across library &amp; courses →</div>
            </div>
          </div>

          <div
            role="button"
            tabIndex={0}
            className={styles.kpiCard}
            onClick={() => router.push('/practice')}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                router.push('/practice');
              }
            }}
          >
            <div className={`${styles.kpiIcon} ${styles.iconViolet}`}>
              <BookOpen size={20} />
            </div>
            <div className={styles.kpiBody}>
              <div className={styles.kpiValue}>{coursesInProgress}</div>
              <div className={styles.kpiLabel}>{coursesInProgress === 1 ? 'Course in Progress' : 'Courses in Progress'}</div>
              <div className={styles.kpiSub}>
                {courses.length} available · {courseCompletionPct}% done
              </div>
            </div>
          </div>

          <div
            role="button"
            tabIndex={0}
            className={styles.kpiCard}
            onClick={() => router.push('/practice/library')}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                router.push('/practice/library');
              }
            }}
          >
            <div className={`${styles.kpiIcon} ${styles.iconBlue}`}>
              <Trophy size={20} />
            </div>
            <div className={styles.kpiBody}>
              <div className={styles.kpiValue}>{libraryTotal > 0 ? libraryTotal.toLocaleString() : 'Open'}</div>
              <div className={styles.kpiLabel}>Practice Library</div>
              <div className={styles.kpiSub}>DSA, SQL &amp; study plans →</div>
            </div>
          </div>
        </section>

        {/* ── 2b. Daily Challenge & Study Plans Spotlight ── */}
        {(dailyChallenge || studyPlans.length > 0) && (
          <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 16 }}>
            {dailyChallenge && (
              <div
                className={styles.panelCard}
                style={{ margin: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 14, boxShadow: 'inset 3px 0 0 #f59e0b' }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 8 }}>
                    <span style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: '#b45309' }}>
                      Daily Challenge Spotlight
                    </span>
                    <span style={{ fontSize: 11.5, fontWeight: 700, padding: '2px 9px', borderRadius: 999, background: dailyChallenge.solved ? '#ecfdf5' : '#fef3c7', color: dailyChallenge.solved ? '#047857' : '#92400e', fontVariantNumeric: 'tabular-nums' }}>
                      {dailyChallenge.solved ? 'Completed Today ✓' : `+${dailyChallenge.xp_reward ?? 15} XP`}
                    </span>
                  </div>
                  <h3 style={{ margin: '0 0 4px', fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
                    {dailyChallenge.title}
                  </h3>
                  <p style={{ margin: 0, fontSize: 12.5, color: '#64748b' }}>
                    Difficulty: <strong>{dailyChallenge.difficulty}</strong> · Keep your daily coding streak alive.
                  </p>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    onClick={() => router.push(`/practice/library/${dailyChallenge.slug}`)}
                    style={{ padding: '8px 14px', borderRadius: 9, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 700, fontSize: 12.5, cursor: 'pointer' }}
                  >
                    {dailyChallenge.solved ? 'Review Solution' : 'Solve Daily Challenge'}
                  </button>
                  <button
                    type="button"
                    onClick={() => router.push('/practice/library/daily')}
                    style={{ padding: '8px 12px', borderRadius: 9, border: '1px solid #e2e8f0', background: '#f8fafc', color: '#334155', fontWeight: 600, fontSize: 12.5, cursor: 'pointer' }}
                  >
                    Calendar
                  </button>
                </div>
              </div>
            )}

            {studyPlans.length > 0 && (
              <div className={styles.panelCard} style={{ margin: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: '#6d28d9' }}>
                    Structured Study Plans
                  </span>
                  <button
                    type="button"
                    onClick={() => router.push('/practice/library/study-plans')}
                    style={{ border: 'none', background: 'transparent', color: '#7c3aed', fontWeight: 700, fontSize: 12, cursor: 'pointer' }}
                  >
                    View all →
                  </button>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {studyPlans.map((plan) => (
                    <button
                      key={plan.id}
                      type="button"
                      onClick={() => router.push(`/practice/library/study-plans/${plan.slug}`)}
                      style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '9px 12px', borderRadius: 10, border: '1px solid #e2e8f0', background: '#f8fafc', cursor: 'pointer', textAlign: 'left', width: '100%' }}
                    >
                      <span style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{plan.title}</span>
                      <span style={{ fontSize: 11.5, fontWeight: 600, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                        {plan.problem_count ? `${plan.solved_count ?? 0}/${plan.problem_count}` : (plan.difficulty_mix || 'Open')}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {/* ── 3. Recommended Next Section (Card Surface with Difficulty Filters) ── */}
        <section className={styles.panelCard}>
          <div className={styles.panelHeader}>
            <div className={styles.panelTitleGroup}>
              <div className={`${styles.panelIconBadge} ${styles.iconViolet}`}>
                <Sparkles size={16} />
              </div>
              <div>
                <h2 className={styles.panelTitle}>Recommended Next</h2>
                <p className={styles.panelSubtitle}>
                  Curated coding problems matched to your current practice track
                </p>
              </div>
            </div>

            <div className={styles.panelControls}>
              <div
                className={styles.diffPills}
                role="tablist"
                aria-label="Filter recommendations by difficulty"
              >
                {(['All', 'Easy', 'Medium', 'Hard'] as const).map((d) => (
                  <button
                    key={d}
                    type="button"
                    role="tab"
                    aria-selected={diffFilter === d}
                    className={`${styles.diffPill} ${diffFilter === d ? styles.diffPillActive : ''}`}
                    onClick={() => setDiffFilter(d)}
                  >
                    {d}
                  </button>
                ))}
              </div>

              <button
                type="button"
                className={styles.iconActionBtn}
                onClick={() => setRefreshTick((n) => n + 1)}
                disabled={refreshing}
                title="Refresh recommendations"
                aria-label="Refresh recommendations"
              >
                <RefreshCw size={14} className={refreshing ? styles.spin : ''} />
              </button>

              <button
                type="button"
                className={styles.panelLink}
                onClick={() => router.push('/practice/library')}
              >
                View Library →
              </button>
            </div>
          </div>

          {visibleRecs.length === 0 ? (
            <div className={styles.emptyBox}>
              <p>
                {diffFilter === 'All'
                  ? 'No personalized recommendations right now — explore the full practice library.'
                  : `No ${diffFilter} problems in your current recommendation set.`}
              </p>
              {diffFilter !== 'All' ? (
                <button
                  type="button"
                  className={styles.panelLink}
                  onClick={() => setDiffFilter('All')}
                >
                  Show all difficulties →
                </button>
              ) : (
                <button
                  type="button"
                  className={styles.panelLink}
                  onClick={() => router.push('/practice/library')}
                >
                  Open Practice Library →
                </button>
              )}
            </div>
          ) : (
            <div className={styles.recGrid}>
              {visibleRecs.map((prob) => {
                const diffCls =
                  prob.difficulty === 'Hard'
                    ? styles.diffHard
                    : prob.difficulty === 'Medium'
                      ? styles.diffMedium
                      : styles.diffEasy;

                const probTopics = (prob as { topics?: string[] | string }).topics;
                const displayTags =
                  Array.isArray(probTopics) && probTopics.length > 0
                    ? probTopics.slice(0, 2)
                    : typeof probTopics === 'string' && probTopics.trim().length > 0
                      ? [probTopics.trim()]
                      : prob.nexlab_topic
                        ? [prob.nexlab_topic]
                        : [];

                return (
                  <div
                    key={prob.id}
                    role="button"
                    tabIndex={0}
                    className={styles.problemCard}
                    onClick={() => router.push(`/practice/library/${prob.slug}`)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        router.push(`/practice/library/${prob.slug}`);
                      }
                    }}
                  >
                    <div>
                      <div className={styles.problemTop}>
                        <span className={`${styles.diffBadge} ${diffCls}`}>{prob.difficulty}</span>
                      </div>
                      <h3 className={styles.problemTitle}>{prob.title}</h3>
                      <p className={styles.problemDesc}>{prob.description}</p>
                      <div className={styles.problemTags}>
                        {displayTags.map((tag) => (
                          <span key={tag} className={styles.tagPill}>
                            {tag}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className={styles.problemFooter}>
                      <div className={styles.problemStats}>
                        {prob.acceptance_pct != null && (
                          <span className={styles.statMeta}>
                            <ThumbsUp size={11} /> {prob.acceptance_pct}%
                          </span>
                        )}
                        {prob.solves_display && (
                          <span className={styles.statMeta}>
                            <Users size={11} /> {prob.solves_display}
                          </span>
                        )}
                        {prob.acceptance_pct == null && !prob.solves_display && (
                          <span className={styles.statMeta}>Start problem</span>
                        )}
                      </div>
                      <span className={styles.arrowCircle} aria-hidden="true">
                        <ArrowRight size={13} strokeWidth={2.4} />
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* ── 4. Bottom 2-Column Analytics Row: Learning Progress & Recent Activity ── */}
        <div className={styles.bottomGrid}>
          {/* Learning Progress */}
          <section className={styles.panelCard}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <div className={`${styles.panelIconBadge} ${styles.iconBlue}`}>
                  <BarChart3 size={16} />
                </div>
                <div>
                  <h2 className={styles.panelTitle}>Learning Progress</h2>
                  <p className={styles.panelSubtitle}>Topic mastery across solved exercises</p>
                </div>
              </div>
              <button
                type="button"
                className={styles.panelLink}
                onClick={() => router.push('/practice/progress')}
              >
                View Progress →
              </button>
            </div>

            <div className={styles.topicList}>
              {topicMasteryList.length === 0 ? (
                <div className={styles.emptyBox}>
                  <p>Solve your first practice problem to track live topic mastery here.</p>
                  <button
                    type="button"
                    className={styles.panelLink}
                    onClick={() => router.push('/practice/library')}
                  >
                    Start Practicing →
                  </button>
                </div>
              ) : (
                topicMasteryList.map((topic, idx) => {
                  const color = TOPIC_COLORS[idx % TOPIC_COLORS.length];
                  const pct =
                    topic.total_attempted > 0
                      ? Math.min(100, Math.round((topic.total_solved / topic.total_attempted) * 100))
                      : 0;
                  const href = `/practice/library?topic=${encodeURIComponent(topic.topic)}`;
                  return (
                    <div
                      key={topic.topic}
                      role="button"
                      tabIndex={0}
                      className={styles.topicRow}
                      onClick={() => router.push(href)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          router.push(href);
                        }
                      }}
                      title={`Practice ${topic.topic}`}
                    >
                      <div
                        className={styles.topicIcon}
                        style={{ background: `${color}16`, color }}
                      >
                        <Layers size={15} />
                      </div>
                      <span className={styles.topicLabel}>{topic.topic}</span>
                      <div className={styles.topicTrack}>
                        <div
                          className={styles.topicFill}
                          style={{ width: `${pct}%`, background: color }}
                        />
                      </div>
                      <span className={styles.topicRatio}>
                        {topic.total_solved} / {topic.total_attempted}
                      </span>
                    </div>
                  );
                })
              )}
            </div>
          </section>

          {/* Recent Activity */}
          <section className={styles.panelCard}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <div className={`${styles.panelIconBadge} ${styles.iconEmerald}`}>
                  <Clock size={16} />
                </div>
                <div>
                  <h2 className={styles.panelTitle}>Recent Activity</h2>
                  <p className={styles.panelSubtitle}>Your latest submissions and XP gains</p>
                </div>
              </div>
              <button
                type="button"
                className={styles.panelLink}
                onClick={() => router.push('/practice/progress?tab=activity')}
              >
                View All →
              </button>
            </div>

            <div className={styles.timeline}>
              {recentRecords.length > 0 ? (
                recentRecords.map((rec, i) => {
                  const course = courseMap[rec.course_id];
                  const recAny = rec as { course_slug?: string; exercise_title?: string };
                  return (
                    <div
                      key={`${rec.exercise_id}-${i}`}
                      role="button"
                      tabIndex={0}
                      className={styles.timelineItem}
                      onClick={() => {
                        const slug = recAny.course_slug || course?.slug || rec.course_id;
                        router.push(
                          slug && rec.exercise_id
                            ? `/practice/${slug}/${rec.exercise_id}`
                            : '/practice',
                        );
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          const slug = recAny.course_slug || course?.slug || rec.course_id;
                          router.push(
                            slug && rec.exercise_id
                              ? `/practice/${slug}/${rec.exercise_id}`
                              : '/practice',
                          );
                        }
                      }}
                    >
                      <div
                        className={styles.timelineIcon}
                        style={{
                          background: rec.status === 'solved' ? '#ecfdf5' : '#fffbeb',
                          color: rec.status === 'solved' ? '#059669' : '#d97706',
                        }}
                      >
                        {rec.status === 'solved' ? (
                          <CheckCircle2 size={15} />
                        ) : (
                          <Target size={15} />
                        )}
                      </div>
                      <div className={styles.timelineBody}>
                        <p className={styles.timelineTitle}>
                          {recAny.exercise_title || rec.exercise_id}
                        </p>
                        <p className={styles.timelineDesc}>{course?.title || 'Practice Module'}</p>
                      </div>
                      <span
                        className={`${styles.xpPill} ${
                          rec.xp_earned > 0 ? styles.xpPillEarned : styles.xpPillAttempt
                        }`}
                      >
                        {rec.xp_earned > 0 ? `+${rec.xp_earned} XP` : 'Attempted'}
                      </span>
                    </div>
                  );
                })
              ) : (
                <div className={styles.emptyBox}>
                  <p>No activity yet — solve your first problem to start your journey.</p>
                  <button
                    type="button"
                    className={styles.panelLink}
                    onClick={() => router.push('/practice/library')}
                  >
                    Browse Problems →
                  </button>
                </div>
              )}
            </div>
          </section>
        </div>

        {/* ── 5. Enrolled Courses (when user has active courses) ── */}
        {courseEntries.length > 0 && (
          <section className={styles.panelCard}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <div className={`${styles.panelIconBadge} ${styles.iconViolet}`}>
                  <GraduationCap size={16} />
                </div>
                <div>
                  <h2 className={styles.panelTitle}>Your Enrolled Courses</h2>
                  <p className={styles.panelSubtitle}>Continue right where you left off</p>
                </div>
              </div>
              <button
                type="button"
                className={styles.panelLink}
                onClick={() => router.push('/practice')}
              >
                Browse All →
              </button>
            </div>

            <div className={styles.courseGrid}>
              {courseEntries.map(([courseId, data]) => {
                const course = courseMap[courseId];
                const total = course?.exercise_count || data.attempted || 1;
                const pct = Math.min(100, Math.round((data.solved / total) * 100));
                return (
                  <div
                    key={courseId}
                    role="button"
                    tabIndex={0}
                    className={styles.courseCard}
                    onClick={() => router.push(`/practice/${course?.slug || courseId}`)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        router.push(`/practice/${course?.slug || courseId}`);
                      }
                    }}
                  >
                    <div className={styles.courseTop}>
                      <h3 className={styles.courseName}>{course?.title ?? courseId}</h3>
                      <span className={styles.solvedBadge}>
                        <CheckCircle2 size={11} /> {data.solved}/{total}
                      </span>
                    </div>
                    {course?.description && (
                      <p className={styles.courseDesc}>{course.description}</p>
                    )}
                    <div className={styles.progressRow}>
                      <div className={styles.progressTrack}>
                        <div className={styles.progressFill} style={{ width: `${pct}%` }} />
                      </div>
                      <span className={styles.progressPct}>{pct}%</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}
      </div>
    </IndividualShell>
  );
}
