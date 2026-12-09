'use client';
import { practiceExtraService } from '@/services/practice-extra.service';
const safeUrl = (value: string): string => {
  const url = (value || '').trim();
  if (!url) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

import { useState, useEffect, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import IndividualShell from '@/components/layout/IndividualShell';
import { useAuthStore } from '@/store/auth-store';
import { authService } from '@/services/auth.service';
import { toast } from '@/components/ui/toast';
import { promptDialog } from '@/components/ui/confirm';
import TwoFactorSetupModal from '@/components/shared/TwoFactorSetupModal';
import { apiClient } from '@/services/api-client';
import { platformUserService, type PlatformAnalyticsOverview } from '@/services/platform-user.service';
import styles from './profile.module.css';
import {
  User, Mail, Phone, Lock, Save, LogOut,
  Zap, CheckCircle2, Eye, EyeOff,
  Target, TrendingUp, AlertCircle, Trophy, Sparkles,
  Camera, Globe, Calendar, Link as LinkIcon,
  Clock, XCircle, ShieldCheck, CreditCard, Check,
  Download, Sliders, ChevronRight, Copy, FileText,
  CheckCheck, Edit3, X, Laptop, Award,
  Sprout, Flame, Gem, Timer, ShieldAlert, Crown
} from 'lucide-react';
import { ProfileSkeleton } from '@/components/practice/PracticeSkeletons';
import Cookies from 'js-cookie';
import { getAvatarInitials } from '@/lib/name-utils';

type TabKey = 'Overview' | 'Achievements' | 'Activity' | 'Preferences' | 'Security' | 'Billing';

export default function ProfilePage() {
  const router = useRouter();
  const { user, setUser, clearAuth, isAuthenticated, hasHydrated } = useAuthStore();
  const [mounted, setMounted] = useState(false);
  const [activeTab, setActiveTab] = useState<TabKey>('Overview');

  useEffect(() => {
    document.title = 'Profile | NexLab';
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const rawTab = new URLSearchParams(window.location.search).get('tab')?.toLowerCase();
    const tabMap: Record<string, TabKey> = {
      overview: 'Overview',
      achievements: 'Achievements',
      activity: 'Activity',
      preferences: 'Preferences',
      security: 'Security',
      billing: 'Billing',
    };
    if (rawTab && tabMap[rawTab]) {
      setActiveTab(tabMap[rawTab]);
    }
  }, []);

  // Overview / Backend Data
  const [fallbackXp, setFallbackXp] = useState<number>(0);
  const [meterPlanKey, setMeterPlanKey] = useState<string | null>(null);
  const [analytics, setAnalytics] = useState<PlatformAnalyticsOverview | null>(null);
  const [courseCertificates, setCourseCertificates] = useState<
    { course_id: string; course_title?: string; title?: string; certificate_id?: string; completed_at?: string; download_url?: string }[]
  >([]);
  const [submissions, setSubmissions] = useState<Array<{
    id: string;
    problem_id: string;
    title: string;
    slug: string;
    href?: string;
    source?: string;
    difficulty: string;
    nexlab_topic?: string;
    status: string;
    is_solved: boolean;
    language: string;
    passed: number;
    total: number;
    time_ms: number;
    memory_kb: number;
    xp_earned: number;
    submitted_at: string;
  }>>([]);
  const [showcase, setShowcase] = useState<{ profile_public: boolean; profile_slug: string | null; share_url?: string | null } | null>(null);
  const [loading, setLoading] = useState(true);

  // Edit Profile Modal
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [editName, setEditName] = useState('');
  const [editBio, setEditBio] = useState('');
  const [editPhone, setEditPhone] = useState('');
  const [editLocation, setEditLocation] = useState('');
  const [editWebsite, setEditWebsite] = useState('');
  const [billingInvoices, setBillingInvoices] = useState<Array<{ id: string; date: string; description: string; amount: string; status: string }>>([]);
  const [subscription, setSubscription] = useState<{
    plan_key?: string;
    status?: string;
    billing_cycle?: 'monthly' | 'yearly' | string;
    current_period_start?: string | null;
    current_period_end?: string | null;
    auto_renew?: boolean;
    custom_ai_daily_calls?: number | null;
  } | null>(null);
  const [availablePlans, setAvailablePlans] = useState<Array<{
    key?: string;
    plan_key: string;
    name: string;
    description?: string | null;
    price_monthly_inr?: number;
    price_yearly_inr?: number;
    price_yearly_total_inr?: number;
    ai_daily_calls?: number;
    daily_exec_runs_limit?: number | null;
    storage_gb_limit?: number | null;
    features?: string[];
  }>>([]);
  const [hasPendingUpgrade, setHasPendingUpgrade] = useState(false);
  const [planRequests, setPlanRequests] = useState<Array<{
    id: string;
    current_plan?: string;
    requested_plan?: string;
    billing_cycle?: string;
    status?: string;
    created_at?: string | null;
    admin_note?: string | null;
  }>>([]);
  const [billingCycle, setBillingCycle] = useState<'monthly' | 'yearly'>('monthly');
  const [upgradeBusy, setUpgradeBusy] = useState(false);
  const [upgradeMsg, setUpgradeMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [editSaving, setEditSaving] = useState(false);
  const [editMsg, setEditMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Password Change State
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showCurrentPw, setShowCurrentPw] = useState(false);
  const [showNewPw, setShowNewPw] = useState(false);
  const [showConfirmPw, setShowConfirmPw] = useState(false);
  const [pwSaving, setPwSaving] = useState(false);
  const [pwMsg, setPwMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // 2FA State
  const [twoFactorEnabled, setTwoFactorEnabled] = useState(false);
  const [toggling2FA, setToggling2FA] = useState(false);

  // Preferences State
  const [prefLang, setPrefLang] = useState('python');
  const [prefTheme, setPrefTheme] = useState('dark');
  const [prefFontSize, setPrefFontSize] = useState('14px');
  const [prefAiLevel, setPrefAiLevel] = useState('balanced');
  const [prefDailyNotif, setPrefDailyNotif] = useState(true);
  const [prefStreakNotif, setPrefStreakNotif] = useState(true);
  const [prefSavedToast, setPrefSavedToast] = useState(false);

  // Activity filter state
  const [activityFilter, setActivityFilter] = useState<'all' | 'solved' | 'attempted'>('all');
  const [overviewRange, setOverviewRange] = useState('Last 30 Days');
  const [heatmapRange, setHeatmapRange] = useState('Past 12 Months');

  // Heatmap tooltip state
  const [hoveredCell, setHoveredCell] = useState<{ date: string; count: number } | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isReady = mounted && (hasHydrated || typeof window !== 'undefined');

  // Auth gate
  useEffect(() => {
    if (!isReady) return;
    const token = Boolean(Cookies.get('csrf_access_token') || Cookies.get('access_token') || (typeof window !== 'undefined' && localStorage.getItem('access_token')));

    if (!token && !isAuthenticated) {
      router.replace('/login');
      return;
    }

    if (token && !user) {
      authService.getMe()
        .then((u) => setUser(u))
        .catch(() => router.replace('/login'));
    }
  }, [isReady, isAuthenticated, user, router, setUser]);

  // Sync form state when user changes
  useEffect(() => {
    if (user) {
      setEditName(user.full_name || '');
      setEditBio(user.bio || '');
      setEditPhone(user.phone || '');
      setEditLocation(user.location || 'Global');
      setEditWebsite(user.website || '');
      setTwoFactorEnabled(Boolean(user.two_factor_enabled));
    }
  }, [user]);

  // Hydrate preferences from localStorage
  useEffect(() => {
    try {
      const raw = localStorage.getItem('nexlab_prefs');
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved && typeof saved === 'object') {
        if (typeof saved.prefLang === 'string') setPrefLang(saved.prefLang);
        if (typeof saved.prefTheme === 'string') setPrefTheme(saved.prefTheme);
        if (typeof saved.prefFontSize === 'string') setPrefFontSize(saved.prefFontSize);
        if (typeof saved.prefAiLevel === 'string') setPrefAiLevel(saved.prefAiLevel);
        if (typeof saved.prefDailyNotif === 'boolean') setPrefDailyNotif(saved.prefDailyNotif);
        else if (typeof saved.daily_notif === 'boolean') setPrefDailyNotif(saved.daily_notif);
        if (typeof saved.prefStreakNotif === 'boolean') setPrefStreakNotif(saved.prefStreakNotif);
      }
    } catch { /* storage unavailable */ }
  }, []);

  // Fetch real analytics and submission history
  useEffect(() => {
    if (!user) return;
    setLoading(true);

    Promise.all([
      platformUserService.getPlatformOverview().catch(() => null),
      platformUserService.getSubmissions(20).catch(() => ({ submissions: [], total: 0 })),
      platformUserService.getMyShowcase().catch(() => null),
      platformUserService.getCoursesAnalytics().catch(() => null),
      apiClient.get('/platform-user/billing/invoices').then((r) => r.data).catch(() => null),
      platformUserService.getProgress().catch(() => null),
      apiClient.get('/practice/quest/stats').then((r) => r.data).catch(() => null),
      practiceExtraService.aiMeter().catch(() => null),
    ]).then(([overviewData, subsData, showcaseData, coursesData, billingData, progressData, questStats, aiMeterData]) => {
      const qXp = (questStats as { total_xp?: number } | null)?.total_xp ?? 0;
      const pXp = (progressData as { total_xp?: number } | null)?.total_xp ?? 0;
      setFallbackXp(Math.max(qXp, pXp));
      if (aiMeterData && typeof (aiMeterData as { plan_key?: string }).plan_key === 'string') {
        setMeterPlanKey((aiMeterData as { plan_key?: string }).plan_key || null);
      }
      if (overviewData) {
        setAnalytics(overviewData);
      }
      if (subsData && subsData.submissions) {
        setSubmissions(subsData.submissions);
      }
      if (showcaseData) {
        setShowcase(showcaseData);
      }
      if (coursesData) {
        setCourseCertificates(coursesData.certificates || []);
      }
      if (billingData) {
        if (Array.isArray(billingData.invoices)) {
          setBillingInvoices(billingData.invoices);
        }
        if (billingData.subscription) {
          setSubscription(billingData.subscription);
        }
        if (Array.isArray(billingData.available_plans)) {
          setAvailablePlans(billingData.available_plans);
        }
        setHasPendingUpgrade(Boolean(billingData.has_pending_upgrade));
        if (Array.isArray(billingData.requests)) {
          setPlanRequests(billingData.requests);
        }
      }
    }).finally(() => {
      setLoading(false);
    });
  }, [user]);

  // Handle Edit Profile Save
  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setEditSaving(true);
    setEditMsg(null);

    try {
      const updatedUser = await authService.updateProfile({
        full_name: editName,
        bio: editBio,
        phone: editPhone || undefined,
        location: editLocation || undefined,
        website: editWebsite,
      });
      setUser(updatedUser);
      setEditMsg({ type: 'success', text: 'Profile updated successfully!' });
      setTimeout(() => {
        setIsEditModalOpen(false);
        setEditMsg(null);
      }, 1200);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error ?? 'Failed to update profile.';
      setEditMsg({ type: 'error', text: msg });
    } finally {
      setEditSaving(false);
    }
  };

  // Handle Change Password
  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPw !== confirmPw) {
      setPwMsg({ type: 'error', text: 'New passwords do not match.' });
      return;
    }
    if (newPw.length < 8) {
      setPwMsg({ type: 'error', text: 'Password must be at least 8 characters.' });
      return;
    }
    setPwSaving(true);
    setPwMsg(null);
    try {
      await authService.changePassword(currentPw, newPw);
      setPwMsg({ type: 'success', text: 'Password changed successfully!' });
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error ?? 'Failed to change password.';
      setPwMsg({ type: 'error', text: msg });
    } finally {
      setPwSaving(false);
    }
  };

  const [twoFaModalOpen, setTwoFaModalOpen] = useState(false);
  const [twoFaSecret, setTwoFaSecret] = useState('');
  const [twoFaUri, setTwoFaUri] = useState('');

  // Handle 2FA Toggle (opens TOTP enrollment modal when enabling; prompts for password/TOTP when disabling)
  const handleToggle2FA = async () => {
    if (twoFactorEnabled) {
      const credential = await promptDialog({
        title: 'Disable Two-Factor Authentication',
        message: 'Enter your current password or a 6-digit authenticator code to disable 2FA.',
        label: 'Current password or 6-digit code',
        placeholder: 'Password or 6-digit TOTP code',
        inputType: 'password',
        required: true,
        confirmLabel: 'Disable 2FA',
        variant: 'danger',
      });
      if (!credential) return;
      setToggling2FA(true);
      try {
        const payload = /^\d{6}$/.test(credential)
          ? { enabled: false, code: credential }
          : { enabled: false, password: credential };
        const res = await authService.toggle2FA(payload);
        setTwoFactorEnabled(res.two_factor_enabled);
        if (user) {
          setUser({ ...user, two_factor_enabled: res.two_factor_enabled });
        }
        toast.success('Two-factor authentication disabled.');
      } catch (err: unknown) {
        const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Failed to disable two-factor authentication.';
        toast.error(msg);
      } finally {
        setToggling2FA(false);
      }
      return;
    }
    setToggling2FA(true);
    try {
      const setup = await authService.setup2FA();
      setTwoFaSecret(setup.secret);
      setTwoFaUri(setup.otpauth_uri);
      setTwoFaModalOpen(true);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Failed to update two-factor authentication settings.';
      toast.error(msg);
    } finally {
      setToggling2FA(false);
    }
  };

  // Handle Export Data
  const handleExportData = async () => {
    try {
      const data = await authService.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `nexlab_account_export_${user?.id || 'profile'}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Failed to export account data.');
    }
  };

  // Handle Copy Showcase Link
  const handleCopyShowcase = () => {
    const origin = typeof window !== 'undefined' ? window.location.origin : 'https://nexlab.io';
    const slug = showcase?.profile_slug || user?.id?.slice(0, 8) || 'learner';
    navigator.clipboard.writeText(`${origin}/u/${slug}`).then(() => {
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    });
  };

  // Format initials
  const initials = useMemo(() => getAvatarInitials(user?.full_name, '?'), [user]);

  // Real telemetry only — zero until the API answers. No invented numbers.
  const totalXp = Math.max(analytics?.standing?.total_xp ?? 0, fallbackXp);
  const problemsSolved = analytics?.standing?.problems_solved ?? 0;
  const problemsAttempted = analytics?.difficulty_mix?.total_attempted ? Math.max(0, analytics.difficulty_mix.total_attempted - problemsSolved) : 0;
  const totalSubmissions = analytics?.activity?.summary?.total_submissions ?? 0;

  const easySolved = analytics?.difficulty_mix?.easy ?? 0;
  const medSolved = analytics?.difficulty_mix?.medium ?? 0;
  const hardSolved = analytics?.difficulty_mix?.hard ?? 0;
  const solvedTotal = easySolved + medSolved + hardSolved;
  const shareOfSolved = (n: number) => (solvedTotal > 0 ? Math.round((n / solvedTotal) * 100) : 0);

  const acceptanceRate = analytics?.difficulty_mix?.acceptance_rate
    ? Math.min(100, Math.round(analytics.difficulty_mix.acceptance_rate))
    : 0;

  // Format relative time helper
  const formatTimeAgo = (dateStr: string) => {
    if (!dateStr) return 'Recently';
    const now = new Date();
    const past = new Date(dateStr);
    const diffMs = now.getTime() - past.getTime();
    const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
    if (diffHours < 1) return 'Just now';
    if (diffHours < 24) return `${diffHours} hours ago`;
    const diffDays = Math.floor(diffHours / 24);
    if (diffDays === 1) return '1 day ago';
    if (diffDays < 30) return `${diffDays} days ago`;
    return past.toLocaleDateString();
  };

  const recentList = submissions.slice(0, 5).map(s => ({
    title: s.title,
    slug: s.slug,
    href: s.href || (s.slug ? `/practice/library/${s.slug}` : '/practice/library'),
    difficulty: s.difficulty,
    status: s.is_solved ? 'Solved' : 'Attempted',
    is_solved: s.is_solved,
    timeAgo: formatTimeAgo(s.submitted_at),
  }));

  // Badge DEFINITIONS (display catalog) — earned state comes only from the API.
  const BADGE_DEFS = [
    { id: 'first_solve', title: 'First Steps', desc: 'Solve your first problem' },
    { id: 'streak_7', title: 'Week Warrior', desc: 'Maintain a 7-day streak' },
    { id: 'streak_30', title: 'Month Master', desc: 'Maintain a 30-day streak' },
    { id: 'easy_10', title: 'Easy Mode', desc: 'Solve 10 Easy problems' },
    { id: 'medium_10', title: 'Rising Star', desc: 'Solve 10 Medium problems' },
    { id: 'hard_5', title: 'Diamond Coder', desc: 'Solve 5 Hard problems' },
    { id: 'centurion', title: 'Centurion', desc: 'Solve 100 problems' },
    { id: 'speed_demon', title: 'Speed Demon', desc: 'Accepted under 5 minutes' },
  ];

  const getBadgeIcon = (id: string, earned: boolean) => {
    switch (id) {
      case 'first_solve':
        return <Sprout size={22} color={earned ? '#16a34a' : '#94a3b8'} />;
      case 'streak_7':
        return <Flame size={22} color={earned ? '#f97316' : '#94a3b8'} />;
      case 'streak_30':
        return <Flame size={22} color={earned ? '#dc2626' : '#94a3b8'} />;
      case 'easy_10':
        return <CheckCircle2 size={22} color={earned ? '#059669' : '#94a3b8'} />;
      case 'medium_10':
        return <Zap size={22} color={earned ? '#eab308' : '#94a3b8'} />;
      case 'hard_5':
        return <Gem size={22} color={earned ? '#8b5cf6' : '#94a3b8'} />;
      case 'centurion':
        return <Award size={22} color={earned ? '#7c3aed' : '#94a3b8'} />;
      case 'speed_demon':
        return <Timer size={22} color={earned ? '#06b6d4' : '#94a3b8'} />;
      default:
        return <Trophy size={22} color={earned ? '#7c3aed' : '#94a3b8'} />;
    }
  };
  const earnedBadges = analytics?.standing?.badges || [];
  type EarnedBadge = { badge_id: string; earned_at?: string | null };
  const earnedList: EarnedBadge[] = earnedBadges;
  const earnedBadgeIds = earnedList.map((b) => b.badge_id);
  const earnedBadgeDates: Record<string, string | null | undefined> = Object.fromEntries(
    earnedList.map((b) => [b.badge_id, b.earned_at ?? undefined]),
  );

  // Derived plan & billing helpers (Basic default, Pro, Ultimate)
  const rawPlanKey = (subscription?.plan_key || meterPlanKey || 'basic').toLowerCase();
  const normalizedPlanKey =
    rawPlanKey === 'individual_ultra' || rawPlanKey === 'ultimate'
      ? 'ultimate'
      : rawPlanKey === 'individual_pro' || rawPlanKey === 'pro'
      ? 'pro'
      : 'basic';
  const isPro = (normalizedPlanKey === 'pro' || normalizedPlanKey === 'ultimate') && (subscription?.status === 'active' || subscription?.status === 'trialing' || !subscription?.status);
  const activePlanLabel =
    normalizedPlanKey === 'ultimate'
      ? 'NexLab Ultimate'
      : normalizedPlanKey === 'pro'
      ? 'NexLab Pro'
      : 'NexLab Platform Free';
  const heroPlanLabel =
    normalizedPlanKey === 'ultimate'
      ? 'Ultimate'
      : normalizedPlanKey === 'pro'
      ? 'Pro'
      : 'Free Plan';
  const basicPlan = availablePlans.find((p) => ['basic', 'individual_free', 'free'].includes((p.plan_key || p.key || '').toLowerCase()));
  const proPlan = availablePlans.find((p) => ['pro', 'individual_pro'].includes((p.plan_key || p.key || '').toLowerCase()));
  const ultimatePlan = availablePlans.find((p) => ['ultimate', 'individual_ultra'].includes((p.plan_key || p.key || '').toLowerCase()));
  const freeAiQuota = basicPlan?.ai_daily_calls ?? 15;
  const computeYearlyTotal = (
    plan: typeof proPlan,
    fallbackMonthly: number,
    fallbackYearlyMonthly: number,
  ) => {
    if (plan?.price_yearly_total_inr != null) return plan.price_yearly_total_inr;
    if (plan?.price_yearly_inr != null) {
      const monthly = plan.price_monthly_inr ?? fallbackMonthly;
      return plan.price_yearly_inr > monthly
        ? plan.price_yearly_inr
        : plan.price_yearly_inr * 12;
    }
    return fallbackYearlyMonthly * 12;
  };
  const proMonthlyPrice = proPlan?.price_monthly_inr ?? 499;
  const proYearlyPrice = computeYearlyTotal(proPlan, 499, 399);
  const proAiQuota = proPlan?.ai_daily_calls ?? 100;
  const ultimateMonthlyPrice = ultimatePlan?.price_monthly_inr ?? 999;
  const ultimateYearlyPrice = computeYearlyTotal(ultimatePlan, 999, 799);
  const ultimateAiQuota = ultimatePlan?.ai_daily_calls ?? 300;
  const renewalDateLabel = subscription?.current_period_end
    ? new Date(subscription.current_period_end).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
    : null;

  // Filter overview metrics by selected overviewRange
  const overviewMetrics = useMemo(() => {
    if (overviewRange === 'All Time') {
      return {
        easy: easySolved,
        med: medSolved,
        hard: hardSolved,
        totalSolved: solvedTotal,
        submissionsCount: totalSubmissions,
        acceptance: acceptanceRate,
      };
    }
    const daysBack = overviewRange === 'Last 30 Days' ? 30 : 90;
    const cutoff = Date.now() - daysBack * 24 * 60 * 60 * 1000;
    const windowed = submissions.filter((s) => {
      if (!s.submitted_at) return false;
      const t = new Date(s.submitted_at).getTime();
      return !Number.isNaN(t) && t >= cutoff;
    });
    const solvedInWindow = windowed.filter((s) => s.is_solved);
    const uniqueByProblem = new Map<string, string>();
    solvedInWindow.forEach((s) => {
      const key = s.problem_id || s.slug || s.title;
      if (!uniqueByProblem.has(key)) uniqueByProblem.set(key, (s.difficulty || '').toLowerCase());
    });
    let easy = 0;
    let med = 0;
    let hard = 0;
    uniqueByProblem.forEach((d) => {
      if (d === 'easy') easy += 1;
      else if (d === 'medium') med += 1;
      else if (d === 'hard') hard += 1;
    });
    const total = easy + med + hard;
    const acc = windowed.length > 0 ? Math.min(100, Math.round((solvedInWindow.length / windowed.length) * 100)) : 0;
    return {
      easy,
      med,
      hard,
      totalSolved: total,
      submissionsCount: windowed.length,
      acceptance: acc,
    };
  }, [overviewRange, submissions, easySolved, medSolved, hardSolved, solvedTotal, totalSubmissions, acceptanceRate]);

  const overviewShare = (n: number) => (overviewMetrics.totalSolved > 0 ? Math.round((n / overviewMetrics.totalSolved) * 100) : 0);

  // Heatmap generator respecting heatmapRange (12 vs 6 months)
  const heatmapWeekCount = heatmapRange === 'Past 6 Months' ? 26 : 52;
  const heatmapWeeks = useMemo(() => {
    const raw = analytics?.activity?.heatmap || [];
    const totalDays = heatmapWeekCount * 7;
    const days = [...raw];

    while (days.length < totalDays) {
      days.unshift({ date: '', count: 0, level: 0 });
    }
    const sliced = days.slice(-totalDays);

    const weeks = [];
    for (let w = 0; w < heatmapWeekCount; w++) {
      const weekDays = [];
      for (let d = 0; d < 7; d++) {
        const item = sliced[w * 7 + d] || { date: '', count: 0, level: 0 };
        weekDays.push(item);
      }
      weeks.push(weekDays);
    }
    return weeks;
  }, [analytics, heatmapWeekCount]);

  const heatmapTotal = useMemo(
    () =>
      heatmapWeeks.reduce(
        (sum, week) => sum + week.reduce((wSum, day) => wSum + (day.count || 0), 0),
        0,
      ),
    [heatmapWeeks],
  );

  const allMonthLabels = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const monthLabels = heatmapRange === 'Past 6 Months' ? allMonthLabels.slice(-6) : allMonthLabels;
  const dayLabels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  // SVG Radial circle helper (radius = 34, circum = 213.6)
  const renderCircleGauge = (pct: number, color: string, label: string, sub: string) => {
    const r = 34;
    const circum = 2 * Math.PI * r;
    const offset = circum - (pct / 100) * circum;

    return (
      <div className={styles.gaugeItem}>
        <div className={styles.gaugeCircleWrapper}>
          <svg className={styles.gaugeSvg} viewBox="0 0 86 86">
            <circle cx="43" cy="43" r={r} className={styles.gaugeBgCircle} />
            <circle
              cx="43"
              cy="43"
              r={r}
              className={styles.gaugeFillCircle}
              style={{
                stroke: color,
                strokeDasharray: circum,
                strokeDashoffset: offset,
              }}
            />
          </svg>
          <span className={styles.gaugeCenterText}>{pct}%</span>
        </div>
        <span className={styles.gaugeLabel}>{label}</span>
        <span className={styles.gaugeSubtext}>{sub}</span>
      </div>
    );
  };

  if (!isReady || !isAuthenticated || !user) {
    return (
      <IndividualShell activePage="Profile">
        <ProfileSkeleton />
      </IndividualShell>
    );
  }

  return (
    <IndividualShell activePage="Profile">
      <div className={styles.container}>

        {/* ══════════════════════════════════════════════════════════════════════
            1. HERO BANNER CARD
            ══════════════════════════════════════════════════════════════════════ */}
        <section className={styles.heroCard}>
          <div className={styles.heroLeft}>
            <div className={styles.avatarWrapper}>
              <div className={styles.avatar}>
                {user.profile_pic_url ? (
                  <img src={safeUrl(user.profile_pic_url)} alt={user.full_name} className={styles.avatarImg} onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = "none"; }} />
                ) : (
                  <span>{initials}</span>
                )}
              </div>
              <button
                type="button"
                className={styles.cameraBtn}
                title="Change Avatar"
                onClick={() => setIsEditModalOpen(true)}
              >
                <Camera size={14} />
              </button>
            </div>

            <div className={styles.heroMeta}>
              <div className={styles.heroNameRow}>
                <h1 className={styles.heroName}>{user.full_name || 'Platform Learner'}</h1>
                <span
                  className={isPro ? styles.proPlanBadge : styles.freePlanBadge}
                  title={isPro ? `Active ${activePlanLabel} Subscription` : activePlanLabel}
                >
                  {isPro ? <Crown size={12} /> : <Sparkles size={12} />}
                  <span>{heroPlanLabel}</span>
                </span>
                <button
                  type="button"
                  className={styles.editBtnMobile}
                  onClick={() => setIsEditModalOpen(true)}
                >
                  <Edit3 size={13} />
                  <span>Edit Profile</span>
                </button>
              </div>

              <div className={styles.handleBadgeRow}>
                <span className={styles.username}>
                  @{(showcase?.profile_slug || (user as { username?: string | null })?.username || user?.full_name || user?.email?.split('@')[0] || 'learner').toLowerCase().replace(/[^a-z0-9]/g, '') || 'learner'}
                </span>
                {user.role && user.role !== 'platform_user' && (
                  <span className={styles.roleBadge}>
                    <Sparkles size={12} />
                    {user.role}
                  </span>
                )}
              </div>

              {user.bio ? (
                <p className={styles.heroBio}>{user.bio}</p>
              ) : null}

              <div className={styles.metaRow}>
                <div className={styles.metaItem}>
                  <Calendar size={13} />
                  <span>
                    {user.created_at
                      ? `Joined ${new Date(user.created_at).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })}`
                      : 'Platform member'}
                  </span>
                </div>
                <div className={styles.metaItem}>
                  <Globe size={13} />
                  <span>{user.location || 'Global'}</span>
                </div>
                {safeUrl((user as unknown as { website?: string }).website || '') ? (
                  <a
                    href={safeUrl((user as unknown as { website: string }).website)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={styles.metaLink}
                    title="Visit Website"
                  >
                    <LinkIcon size={13} />
                    <span>{(user as unknown as { website: string }).website}</span>
                  </a>
                ) : null}
              </div>
            </div>
          </div>

          <div className={styles.heroRight}>
            <div
              className={styles.bannerBg}
              aria-hidden="true"
              style={{
                background: 'radial-gradient(circle at 80% 20%, rgba(124, 58, 237, 0.14), transparent 55%), radial-gradient(circle at 20% 80%, rgba(124, 58, 237, 0.10), transparent 55%)',
              }}
            />

            <button
              type="button"
              className={styles.editBtnTop}
              onClick={() => setIsEditModalOpen(true)}
            >
              <Edit3 size={13} />
              <span>Edit Profile</span>
            </button>

            <div className={styles.quoteCard}>
              <span className={styles.quoteIcon}>“</span>
              <p className={styles.quoteText}>
                Consistency turns problems into <span className={styles.quoteHighlight}>progress.</span>
              </p>
            </div>
          </div>
        </section>

        {/* ══════════════════════════════════════════════════════════════════════
            2. TOP QUICK STATS ROW
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab !== 'Billing' && (
          <section className={styles.statsGrid}>
            {/* Card 1: Total XP */}
            <div className={styles.statCard}>
              <div className={`${styles.statIconBox} ${styles.statIconBoxYellow}`}>
                <Zap size={22} />
              </div>
              <div className={styles.statInfo}>
                <div className={styles.statTopRow}>
                  <span className={styles.statValue}>{totalXp.toLocaleString()}</span>
                </div>
                <span className={styles.statLabel}>Total XP</span>
              </div>
            </div>

            {/* Card 2: Problems Solved */}
            <div className={styles.statCard}>
              <div className={`${styles.statIconBox} ${styles.statIconBoxGreen}`}>
                <CheckCircle2 size={22} />
              </div>
              <div className={styles.statInfo}>
                <div className={styles.statTopRow}>
                  <span className={styles.statValue}>{problemsSolved}</span>
                </div>
                <span className={styles.statLabel}>Unique Problems Solved</span>
              </div>
            </div>

            {/* Card 3: In Progress / Attempted */}
            <div className={styles.statCard}>
              <div className={`${styles.statIconBox} ${styles.statIconBoxPurple}`}>
                <Target size={22} />
              </div>
              <div className={styles.statInfo}>
                <div className={styles.statTopRow}>
                  <span className={styles.statValue}>{problemsAttempted}</span>
                </div>
                <span className={styles.statLabel}>Unsolved Attempts</span>
              </div>
            </div>

            {/* Card 4: Practice Submissions */}
            <div className={styles.statCard}>
              <div className={`${styles.statIconBox} ${styles.statIconBoxBlue}`}>
                <TrendingUp size={22} />
              </div>
              <div className={styles.statInfo}>
                <div className={styles.statTopRow}>
                  <span className={styles.statValue}>{totalSubmissions}</span>
                </div>
                <span className={styles.statLabel}>Total Submissions</span>
              </div>
            </div>
          </section>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            3. SUB-TABS NAVIGATION
            ══════════════════════════════════════════════════════════════════════ */}
        <nav className={styles.tabsNav} aria-label="Profile Sections">
          {(['Overview', 'Achievements', 'Activity', 'Preferences', 'Security', 'Billing'] as TabKey[]).map((tab) => (
            <button
              key={tab}
              type="button"
              className={`${styles.tabBtn} ${activeTab === tab ? styles.tabBtnActive : ''}`}
              onClick={() => setActiveTab(tab)}
            >
              {tab}
            </button>
          ))}
        </nav>

        {/* ══════════════════════════════════════════════════════════════════════
            4. TAB CONTENT: OVERVIEW
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Overview' && (
          <>
            {/* Top Row: Progress Overview + Activity Heatmap */}
            <div className={styles.overviewGrid}>
              {/* Progress Overview Card */}
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}>
                      <Sliders size={18} />
                    </div>
                    <div className={styles.cardHeaderText}>
                      <h3 className={styles.cardTitle}>Progress Overview</h3>
                      <p className={styles.cardSubtitle}>
                        {overviewRange === 'All Time'
                          ? 'Your all-time learning progress and performance'
                          : `Snapshot from your latest ${submissions.length} submissions (${overviewRange.toLowerCase()})`}
                      </p>
                    </div>
                  </div>
                  <select
                    className={styles.cardSelect}
                    value={overviewRange}
                    onChange={(e) => setOverviewRange(e.target.value)}
                    aria-label="Progress Overview Time Range"
                  >
                    <option>Last 30 Days</option>
                    <option>Last 90 Days</option>
                    <option>All Time</option>
                  </select>
                </div>

                <div className={styles.radialGaugesRow}>
                  {renderCircleGauge(overviewShare(overviewMetrics.easy), '#10b981', 'Easy', `${overviewMetrics.easy} solved`)}
                  {renderCircleGauge(overviewShare(overviewMetrics.med), '#f59e0b', 'Medium', `${overviewMetrics.med} solved`)}
                  {renderCircleGauge(overviewShare(overviewMetrics.hard), '#ef4444', 'Hard', `${overviewMetrics.hard} solved`)}
                  {renderCircleGauge(overviewMetrics.acceptance, '#7c3aed', 'Acceptance Rate', `${overviewMetrics.submissionsCount} submissions`)}
                </div>
              </div>

              {/* Activity Heatmap Card */}
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}>
                      <Calendar size={18} />
                    </div>
                    <div className={styles.cardHeaderText}>
                      <h3 className={styles.cardTitle}>Activity Heatmap</h3>
                      <p className={styles.cardSubtitle}>
                        {heatmapRange === 'Past 6 Months'
                          ? 'Your problem solving activity over the past 6 months'
                          : 'Your problem solving activity over the past year'}
                      </p>
                    </div>
                  </div>
                  <select
                    className={styles.cardSelect}
                    value={heatmapRange}
                    onChange={(e) => setHeatmapRange(e.target.value)}
                    aria-label="Activity Heatmap Time Range"
                  >
                    <option>Past 12 Months</option>
                    <option>Past 6 Months</option>
                  </select>
                </div>

                <div className={styles.heatmapContainer}>
                  <div className={styles.heatmapMonths}>
                    {monthLabels.map((m) => (
                      <span key={m}>{m}</span>
                    ))}
                  </div>

                  <div className={styles.heatmapGridWrapper}>
                    <div className={styles.heatmapDays}>
                      {dayLabels.map((d) => (
                        <span key={d}>{d}</span>
                      ))}
                    </div>

                    <div className={styles.heatmapCols}>
                      {heatmapWeeks.map((week, wIdx) => (
                        <div key={wIdx} className={styles.heatmapCol}>
                          {week.map((day, dIdx) => {
                            const lvlCls =
                              day.count === 0 ? styles.heatLvl0
                              : day.count <= 2 ? styles.heatLvl1
                              : day.count <= 5 ? styles.heatLvl2
                              : day.count <= 9 ? styles.heatLvl3
                              : styles.heatLvl4;

                            return (
                              <div
                                key={dIdx}
                                className={`${styles.heatmapCell} ${lvlCls}`}
                                title={day.date ? `${day.date}: ${day.count} problem${day.count === 1 ? '' : 's'} solved` : 'No activity'}
                                onMouseEnter={() => setHoveredCell({ date: day.date, count: day.count })}
                                onMouseLeave={() => setHoveredCell(null)}
                              />
                            );
                          })}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className={styles.heatmapFooter}>
                    <div className={styles.heatmapLegend}>
                      <span>Less</span>
                      <div className={styles.legendSquares}>
                        <div className={`${styles.legendSquare} ${styles.heatLvl0}`} />
                        <div className={`${styles.legendSquare} ${styles.heatLvl1}`} />
                        <div className={`${styles.legendSquare} ${styles.heatLvl2}`} />
                        <div className={`${styles.legendSquare} ${styles.heatLvl3}`} />
                        <div className={`${styles.legendSquare} ${styles.heatLvl4}`} />
                      </div>
                      <span>More</span>
                    </div>
                    <span>
                      {heatmapTotal} {heatmapTotal === 1 ? 'activity' : 'activities'} in{' '}
                      {heatmapRange === 'Past 6 Months' ? 'past 6 months' : 'past 12 months'}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Bottom Row: Recent Activity + Account Information */}
            <div className={styles.overviewBottomGrid}>
              {/* Recent Activity Card */}
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}>
                      <Clock size={18} />
                    </div>
                    <div>
                      <h3 className={styles.cardTitle}>Recent Activity</h3>
                      <p className={styles.cardSubtitle}>Your latest submissions and progress</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className={styles.cardActionLink}
                    onClick={() => setActiveTab('Activity')}
                  >
                    View All <ChevronRight size={14} />
                  </button>
                </div>

                <div className={styles.activityList}>
                  {recentList.length === 0 && (
                    <p style={{ margin: 0, padding: '18px 4px', fontSize: 13, color: '#9ca3af', textAlign: 'center' }}>
                      No submissions yet — solve your first problem to start your history.
                    </p>
                  )}
                  {recentList.map((item, idx) => (
                    <div key={idx} className={styles.activityRow}>
                      <div className={styles.activityRowLeft}>
                        {item.is_solved ? (
                          <CheckCircle2 size={16} className={styles.statusIconSolved} />
                        ) : (
                          <XCircle size={16} className={styles.statusIconAttempted} />
                        )}
                        <a
                          href={item.href}
                          className={styles.problemTitleLink}
                        >
                          {item.title}
                        </a>
                      </div>

                      <div className={styles.activityRowRight}>
                        <span className={`${styles.diffPill} ${
                          item.difficulty.toLowerCase() === 'easy' ? styles.diffEasy :
                          item.difficulty.toLowerCase() === 'medium' ? styles.diffMedium : styles.diffHard
                        }`}>
                          {item.difficulty}
                        </span>
                        <span className={styles.statusText}>{item.status}</span>
                        <span className={styles.timeAgo}>{item.timeAgo}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Account Information Card */}
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}>
                      <User size={18} />
                    </div>
                    <div>
                      <h3 className={styles.cardTitle}>Account Information</h3>
                      <p className={styles.cardSubtitle}>Manage your personal details and account info</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className={styles.cardActionLink}
                    onClick={() => setIsEditModalOpen(true)}
                  >
                    <Edit3 size={13} /> Edit
                  </button>
                </div>

                <div className={styles.infoRows}>
                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <User size={15} />
                      <span>Full Name</span>
                    </div>
                    <span className={styles.infoRowValue}>{user.full_name || 'Platform Learner'}</span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <Mail size={15} />
                      <span>Email Address</span>
                    </div>
                    <span className={styles.infoRowValue}>{user.email || '—'}</span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <User size={15} />
                      <span>Username</span>
                    </div>
                    <span className={styles.infoRowValue}>@{(showcase?.profile_slug || (user as { username?: string | null })?.username || user?.full_name || user?.email?.split('@')[0] || 'learner').toLowerCase().replace(/[^a-z0-9]/g, '') || 'learner'}</span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <Award size={15} />
                      <span>Account Type</span>
                    </div>
                    <span className={styles.roleBadge}>
                      <Sparkles size={11} />
                      {user.role === 'platform_user' ? 'Platform User' : (user.role || 'Member')}
                    </span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      {isPro ? <Crown size={15} /> : <CreditCard size={15} />}
                      <span>Subscription Plan</span>
                    </div>
                    <span className={isPro ? styles.proPlanBadge : styles.freePlanBadge}>
                      {isPro ? <Crown size={11} /> : <Sparkles size={11} />}
                      <span>{activePlanLabel}</span>
                    </span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <Calendar size={15} />
                      <span>Member Since</span>
                    </div>
                    <span className={styles.infoRowValue}>
                      {user.created_at
                        ? new Date(user.created_at).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
                        : '—'}
                    </span>
                  </div>

                  <div className={styles.infoRow}>
                    <div className={styles.infoRowLeft}>
                      <Globe size={15} />
                      <span>Location</span>
                    </div>
                    <span className={styles.infoRowValue}>{user.location || 'Global'}</span>
                  </div>
                </div>
              </div>
            </div>
          </>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            5. TAB CONTENT: ACHIEVEMENTS
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Achievements' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            {/* Standing banner */}
            <div className={styles.standingHero}>
              <div>
                <h2 style={{ margin: '0 0 6px', fontSize: 20, fontWeight: 800 }}>Platform Rating &amp; Standing</h2>
                <p style={{ margin: 0, fontSize: 13, opacity: 0.9 }}>
                  Based on algorithmic contest performance, difficulty weightings, and solve consistency.
                </p>
              </div>
              <div className={styles.standingHeroStats}>
                <div className={styles.standingStatItem}>
                  <h4>Rating</h4>
                  <p>{analytics?.standing?.rating ? Math.round(analytics.standing.rating) : '—'}</p>
                </div>
                <div className={styles.standingStatItem}>
                  <h4>Level</h4>
                  <p>{analytics?.standing?.level_name || 'Level 1'}</p>
                </div>
                <div className={styles.standingStatItem}>
                  <h4>Global Rank</h4>
                  <p>{analytics?.standing?.global_rank ? `#${analytics.standing.global_rank}` : '—'}</p>
                </div>
                <div className={styles.standingStatItem}>
                  <h4>Active Streak</h4>
                  <p>{analytics?.standing?.streak_days ?? 0} days</p>
                </div>
              </div>
            </div>

            {/* Public Showcase Toggle Card */}
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><Globe size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Public Showcase Profile</h3>
                    <p className={styles.cardSubtitle}>Share your badges, verified solved problems, and milestones with recruiters.</p>
                  </div>
                </div>
                <label className={styles.switch}>
                  <input
                    type="checkbox"
                    checked={showcase?.profile_public ?? false}
                    onChange={async (e) => {
                      const on = e.target.checked;
                      try {
                        const res = await platformUserService.toggleShowcase(on);
                        setShowcase(res);
                        toast.success(on ? 'Public showcase profile enabled.' : 'Public showcase profile set to private.');
                      } catch {
                        toast.error('Failed to update public showcase setting.');
                      }
                    }}
                  />
                  <span className={styles.slider} />
                </label>
              </div>

              {showcase?.profile_public ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, background: '#f8fafc', padding: '12px 16px', borderRadius: 10 }}>
                  <code style={{ fontSize: 13, color: '#334155', flex: 1 }}>
                    {typeof window !== 'undefined' ? window.location.origin : 'https://nexlab.io'}/u/{showcase?.profile_slug || 'platform-learner'}
                  </code>
                  <button
                    type="button"
                    className={styles.saveBtn}
                    style={{ margin: 0, padding: '7px 14px', fontSize: 12 }}
                    onClick={handleCopyShowcase}
                  >
                    {copiedLink ? <CheckCheck size={14} /> : <Copy size={14} />}
                    {copiedLink ? 'Copied!' : 'Copy Link'}
                  </button>
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, background: '#f8fafc', padding: '12px 16px', borderRadius: 10, color: '#475569', fontSize: 13 }}>
                  <Lock size={14} />
                  <span>Your public showcase link is currently disabled. Turn on the toggle above to share your profile.</span>
                </div>
              )}
            </div>

            {/* Badges Collection */}
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><Trophy size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Badges &amp; Milestones</h3>
                    <p className={styles.cardSubtitle}>Achievements earned through algorithmic dedication and speed.</p>
                  </div>
                </div>
                <span className={styles.roleBadge}>
                  {earnedBadgeIds.length} of {BADGE_DEFS.length} Unlocked
                </span>
              </div>

              <div className={styles.badgesGrid}>
                {BADGE_DEFS.map((b) => {
                  const earned = earnedBadgeIds.includes(b.id);
                  const earnedAt = earnedBadgeDates[b.id];
                  return (
                    <div
                      key={b.id}
                      className={styles.badgeCard}
                      style={{ opacity: earned ? 1 : 0.6, background: earned ? '#ffffff' : '#fafafa' }}
                    >
                      <div className={styles.badgeIconBox}>{getBadgeIcon(b.id, earned)}</div>
                      <div>
                        <h4 className={styles.badgeTitle}>{b.title}</h4>
                        <p className={styles.badgeDesc}>{b.desc}</p>
                        <span className={styles.badgeEarnedDate} style={{ color: earned ? '#7c3aed' : '#9ca3af' }}>
                          {earned ? (earnedAt ? new Date(earnedAt).toLocaleDateString() : 'Earned') : 'Locked'}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Verified Course Certificates */}
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><FileText size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Verified Certificates</h3>
                    <p className={styles.cardSubtitle}>Graduation credentials earned from completed interactive tracks.</p>
                  </div>
                </div>
              </div>

              <div className={styles.certList}>
                {courseCertificates.length === 0 && (
                  <p style={{ margin: 0, padding: '18px 4px', fontSize: 13, color: '#9ca3af', textAlign: 'center' }}>
                    No certificates yet — complete a course to earn your first verified certificate.
                  </p>
                )}
                {courseCertificates.map((c) => (
                  <div key={c.certificate_id || c.course_id} className={styles.certCard}>
                    <div>
                      <h4 style={{ margin: '0 0 3px', fontSize: 14, fontWeight: 700 }}>
                        {c.course_title || c.title || 'Course Certificate'}
                      </h4>
                      <p style={{ margin: '0 0 4px', fontSize: 11.5, color: '#6b7280' }}>
                        {c.completed_at ? `Completed ${new Date(c.completed_at).toLocaleDateString()}` : 'Completed'}
                      </p>
                      {c.certificate_id && <code style={{ fontSize: 10.5, color: '#7c3aed' }}>{c.certificate_id}</code>}
                    </div>
                    <button
                      type="button"
                      className={styles.certDownloadBtn}
                      onClick={async () => {
                        try {
                          const rawUrl = c.download_url || `/platform-user/courses/${c.course_id}/certificate`;
                          const apiPath = rawUrl.startsWith('/api/') ? rawUrl.slice(4) : rawUrl;
                          const resp = await apiClient.get(apiPath, { responseType: 'blob' });
                          const blobUrl = URL.createObjectURL(resp.data);
                          const a = document.createElement('a');
                          a.href = blobUrl;
                          a.download = `${(c.course_title || c.title || 'certificate').replace(/[^a-zA-Z0-9_-]+/g, '_')}.pdf`;
                          document.body.appendChild(a);
                          a.click();
                          a.remove();
                          URL.revokeObjectURL(blobUrl);
                        } catch {
                          toast.error('Unable to download certificate right now.');
                        }
                      }}
                    >
                      <Download size={13} /> PDF
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            6. TAB CONTENT: ACTIVITY
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Activity' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><Clock size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Full Submissions History</h3>
                    <p className={styles.cardSubtitle}>Complete log of your code submissions across problems.</p>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 8 }}>
                  {(['all', 'solved', 'attempted'] as const).map((filterKey) => (
                    <button
                      key={filterKey}
                      type="button"
                      style={{
                        padding: '6px 14px',
                        borderRadius: 8,
                        fontSize: 12.5,
                        fontWeight: 600,
                        border: '1px solid #e5e7eb',
                        background: activityFilter === filterKey ? '#7c3aed' : '#ffffff',
                        color: activityFilter === filterKey ? '#ffffff' : '#4b5563',
                        cursor: 'pointer'
                      }}
                      onClick={() => setActivityFilter(filterKey)}
                    >
                      {filterKey === 'all' ? 'All' : (filterKey === 'solved' ? 'Solved' : 'Attempted')}
                    </button>
                  ))}
                </div>
              </div>

              <div className={styles.tableWrapper}>
                <table className={styles.fullSubmissionsTable}>
                  <thead>
                    <tr>
                      <th>Status</th>
                      <th>Problem Title</th>
                      <th>Difficulty</th>
                      <th>Topic</th>
                      <th>Language</th>
                      <th>Test Cases</th>
                      <th>Runtime</th>
                      <th>XP</th>
                      <th>Submitted</th>
                    </tr>
                  </thead>
                  <tbody>
                    {submissions.length === 0 ? (
                      <tr>
                        <td colSpan={9} style={{ textAlign: 'center', padding: '36px 16px', color: '#9ca3af' }}>
                          No recent practice submissions found. Start solving problems in the Practice Library!
                        </td>
                      </tr>
                    ) : (
                      submissions
                        .filter((s) => {
                          if (activityFilter === 'solved') return s.is_solved;
                          if (activityFilter === 'attempted') return !s.is_solved;
                          return true;
                        })
                        .map((sub, i) => (
                          <tr key={sub.id || i}>
                            <td>
                              {sub.is_solved ? (
                                <span style={{ color: '#16a34a', display: 'flex', alignItems: 'center', gap: 5, fontWeight: 600 }}>
                                  <CheckCircle2 size={15} /> Accepted
                                </span>
                              ) : (
                                <span style={{ color: '#dc2626', display: 'flex', alignItems: 'center', gap: 5, fontWeight: 600 }}>
                                  <XCircle size={15} /> Attempted
                                </span>
                              )}
                            </td>
                            <td>
                              <a href={sub.href || (sub.slug ? `/practice/library/${sub.slug}` : '/practice/library')} style={{ color: '#111827', fontWeight: 600, textDecoration: 'none' }}>
                                {sub.title}
                              </a>
                            </td>
                            <td>
                              <span className={`${styles.diffPill} ${
                                sub.difficulty?.toLowerCase() === 'easy' ? styles.diffEasy :
                                sub.difficulty?.toLowerCase() === 'medium' ? styles.diffMedium : styles.diffHard
                              }`}>
                                {sub.difficulty}
                              </span>
                            </td>
                            <td style={{ color: '#6b7280' }}>{sub.nexlab_topic || 'Algorithms'}</td>
                            <td style={{ textTransform: 'capitalize', fontWeight: 500 }}>{sub.language || 'python'}</td>
                            <td>{sub.passed ?? 0} / {sub.total ?? 0}</td>
                            <td style={{ color: '#6b7280' }}>{sub.time_ms ? `${sub.time_ms}ms` : '—'}</td>
                            <td style={{ fontWeight: 700, color: '#f59e0b' }}>+{sub.xp_earned ?? 0} XP</td>
                            <td style={{ color: '#9ca3af' }}>{formatTimeAgo(sub.submitted_at)}</td>
                          </tr>
                        ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            7. TAB CONTENT: PREFERENCES
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Preferences' && (
          <div className={styles.sectionCard}>
            <div className={styles.cardHeader}>
              <div className={styles.cardHeaderLeft}>
                <div className={styles.headerIconBox}><Sliders size={18} /></div>
                <div>
                  <h3 className={styles.cardTitle}>Environment &amp; Learning Preferences</h3>
                  <p className={styles.cardSubtitle}>Customize your coding playground, AI assistant level, and alerts.</p>
                </div>
              </div>
            </div>

            <div className={styles.formGrid}>
              <div className={styles.formGroup}>
                <label className={styles.formLabel}>Default Programming Language</label>
                <select
                  className={styles.formInput}
                  value={prefLang}
                  onChange={(e) => setPrefLang(e.target.value)}
                >
                  <option value="python">Python 3 (Recommended)</option>
                  <option value="cpp">C++ (GCC 12)</option>
                  <option value="java">Java (OpenJDK 17)</option>
                  <option value="javascript">JavaScript (Node.js 20)</option>
                </select>
              </div>

              <div className={styles.formGroup}>
                <label className={styles.formLabel}>Code Editor Theme</label>
                <select
                  className={styles.formInput}
                  value={prefTheme}
                  onChange={(e) => setPrefTheme(e.target.value)}
                >
                  <option value="dark">NexLab Dark</option>
                  <option value="light">Sleek Clean Light</option>
                  <option value="monokai">Monokai Pro</option>
                </select>
              </div>

              <div className={styles.formGroup}>
                <label className={styles.formLabel}>Font Size</label>
                <select
                  className={styles.formInput}
                  value={prefFontSize}
                  onChange={(e) => setPrefFontSize(e.target.value)}
                >
                  <option value="13px">13px (Compact)</option>
                  <option value="14px">14px (Standard)</option>
                  <option value="16px">16px (Comfortable)</option>
                </select>
              </div>

              <div className={styles.formGroup}>
                <label className={styles.formLabel}>AI Hint Assistant Guidance</label>
                <select
                  className={styles.formInput}
                  value={prefAiLevel}
                  onChange={(e) => setPrefAiLevel(e.target.value)}
                >
                  <option value="socratic">Socratic (Conceptual hints only)</option>
                  <option value="balanced">Balanced (Step-by-step guidance)</option>
                  <option value="detailed">In-Depth (Code breakdown &amp; complexity)</option>
                </select>
              </div>
            </div>

            <div style={{ marginTop: 16 }}>
              <div className={styles.toggleRow}>
                <div className={styles.toggleInfo}>
                  <h4>Daily Practice Reminders</h4>
                  <p>Receive an alert when the new Daily Challenge problem goes live at 00:00 UTC.</p>
                </div>
                <label className={styles.switch}>
                  <input
                    type="checkbox"
                    checked={prefDailyNotif}
                    onChange={(e) => setPrefDailyNotif(e.target.checked)}
                  />
                  <span className={styles.slider} />
                </label>
              </div>

              <div className={styles.toggleRow}>
                <div className={styles.toggleInfo}>
                  <h4>Streak Protection Alerts</h4>
                  <p>Send an emergency email reminder if your streak is about to expire before midnight.</p>
                </div>
                <label className={styles.switch}>
                  <input
                    type="checkbox"
                    checked={prefStreakNotif}
                    onChange={(e) => setPrefStreakNotif(e.target.checked)}
                  />
                  <span className={styles.slider} />
                </label>
              </div>
            </div>

            {prefSavedToast && (
              <div className={`${styles.alertBox} ${styles.alertSuccess}`}>
                <CheckCircle2 size={16} /> Preferences saved on this device.
              </div>
            )}

            <button
              type="button"
              className={styles.saveBtn}
              onClick={() => {
                try {
                  localStorage.setItem('nexlab_prefs', JSON.stringify({
                    prefLang,
                    prefTheme,
                    prefFontSize,
                    prefAiLevel,
                    prefDailyNotif,
                    prefStreakNotif,
                  }));
                } catch { /* storage unavailable */ }
                setPrefSavedToast(true);
                setTimeout(() => setPrefSavedToast(false), 2500);
              }}
            >
              <Save size={15} /> Save Preferences (this device)
            </button>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            8. TAB CONTENT: SECURITY
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Security' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            {/* Change Password Card */}
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><Lock size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Change Password</h3>
                    <p className={styles.cardSubtitle}>Ensure your account is protected with a strong, distinct password.</p>
                  </div>
                </div>
              </div>

              <form onSubmit={handleChangePassword}>
                <div className={styles.formGrid}>
                  <div className={`${styles.formGroup} ${styles.formSpanFull}`}>
                    <label className={styles.formLabel}>Current Password</label>
                    <div style={{ position: 'relative' }}>
                      <input
                        type={showCurrentPw ? 'text' : 'password'}
                        className={styles.formInput}
                        style={{ width: '100%' }}
                        value={currentPw}
                        onChange={(e) => setCurrentPw(e.target.value)}
                        placeholder="••••••••••••"
                        required
                      />
                      <button
                        type="button"
                        aria-label={showCurrentPw ? 'Hide current password' : 'Show current password'}
                        style={{ position: 'absolute', right: 12, top: 12, background: 'none', border: 'none', cursor: 'pointer', color: '#64748b' }}
                        onClick={() => setShowCurrentPw(!showCurrentPw)}
                      >
                        {showCurrentPw ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>

                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>New Password</label>
                    <div style={{ position: 'relative' }}>
                      <input
                        type={showNewPw ? 'text' : 'password'}
                        className={styles.formInput}
                        style={{ width: '100%' }}
                        value={newPw}
                        onChange={(e) => setNewPw(e.target.value)}
                        placeholder="Min 8 chars"
                        required
                      />
                      <button
                        type="button"
                        aria-label={showNewPw ? 'Hide new password' : 'Show new password'}
                        style={{ position: 'absolute', right: 12, top: 12, background: 'none', border: 'none', cursor: 'pointer', color: '#64748b' }}
                        onClick={() => setShowNewPw(!showNewPw)}
                      >
                        {showNewPw ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>

                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Confirm New Password</label>
                    <div style={{ position: 'relative' }}>
                      <input
                        type={showConfirmPw ? 'text' : 'password'}
                        className={styles.formInput}
                        style={{ width: '100%' }}
                        value={confirmPw}
                        onChange={(e) => setConfirmPw(e.target.value)}
                        placeholder="Repeat new password"
                        required
                      />
                      <button
                        type="button"
                        aria-label={showConfirmPw ? 'Hide confirm password' : 'Show confirm password'}
                        style={{ position: 'absolute', right: 12, top: 12, background: 'none', border: 'none', cursor: 'pointer', color: '#64748b' }}
                        onClick={() => setShowConfirmPw(!showConfirmPw)}
                      >
                        {showConfirmPw ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>
                </div>

                {pwMsg && (
                  <div className={`${styles.alertBox} ${pwMsg.type === 'success' ? styles.alertSuccess : styles.alertError}`}>
                    {pwMsg.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                    {pwMsg.text}
                  </div>
                )}

                <button type="submit" className={styles.saveBtn} disabled={pwSaving}>
                  <Lock size={14} />
                  {pwSaving ? 'Updating…' : 'Update Password'}
                </button>
              </form>
            </div>

            {/* Two-Factor Authentication & Active Sessions */}
            <div className={styles.overviewBottomGrid}>
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}><ShieldCheck size={18} /></div>
                    <div>
                      <h3 className={styles.cardTitle}>Two-Factor Authentication</h3>
                      <p className={styles.cardSubtitle}>Require OTP verification for additional security.</p>
                    </div>
                  </div>
                  <label className={styles.switch}>
                    <input
                      type="checkbox"
                      checked={twoFactorEnabled}
                      disabled={toggling2FA}
                      onChange={handleToggle2FA}
                    />
                    <span className={styles.slider} />
                  </label>
                </div>
                <p style={{ fontSize: 13, color: '#4b5563', lineHeight: 1.5, margin: 0 }}>
                  Two-factor authentication adds an extra layer of protection by requiring your password and a 6-digit code from your TOTP authenticator app during logins.
                </p>
                  <span
                    className={styles.roleBadge}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 6,
                      marginTop: 14,
                      width: 'fit-content',
                      background: twoFactorEnabled ? '#ecfdf5' : '#f1f5f9',
                      color: twoFactorEnabled ? '#059669' : '#475569',
                      borderColor: twoFactorEnabled ? '#a7f3d0' : '#cbd5e1',
                    }}
                  >
                    {twoFactorEnabled ? (
                      <>
                        <ShieldCheck size={14} color="#059669" /> 2FA Currently Active
                      </>
                    ) : (
                      <>
                        <ShieldAlert size={14} color="#64748b" /> 2FA Disabled
                      </>
                    )}
                  </span>
              </div>

              <div className={styles.sectionCard}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardHeaderLeft}>
                    <div className={styles.headerIconBox}><Laptop size={18} /></div>
                    <div>
                      <h3 className={styles.cardTitle}>Active Sessions</h3>
                      <p className={styles.cardSubtitle}>Devices currently authenticated with your token.</p>
                    </div>
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 14px', background: '#f8fafc', borderRadius: 10 }}>
                  <div>
                    <h4 style={{ margin: '0 0 2px', fontSize: 13.5, fontWeight: 700 }}>This device</h4>
                    <p style={{ margin: 0, fontSize: 11.5, color: '#6b7280' }}>Current session · Active Now</p>
                  </div>
                  <span className={styles.statDelta} style={{ background: '#dcfce7', color: '#16a34a' }}>
                    Current Device
                  </span>
                </div>

                <div style={{ marginTop: 18, display: 'flex', gap: 10 }}>
                  <button
                    type="button"
                    className={styles.certDownloadBtn}
                    style={{ background: '#f1f5f9', color: '#334155', border: '1px solid #cbd5e1' }}
                    onClick={handleExportData}
                  >
                    <Download size={13} /> Export My Account Data
                  </button>
                  <button
                    type="button"
                    className={styles.certDownloadBtn}
                    style={{ background: '#fee2e2', color: '#b91c1c', border: '1px solid #fecaca' }}
                    onClick={async () => {
                      await authService.logout();
                      clearAuth();
                      router.push('/login');
                    }}
                  >
                    <LogOut size={13} /> Sign Out
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            9. TAB CONTENT: BILLING
            ══════════════════════════════════════════════════════════════════════ */}
        {activeTab === 'Billing' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            {hasPendingUpgrade && !isPro && (
              <div
                role="status"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  padding: '12px 16px',
                  borderRadius: 12,
                  background: '#fffbeb',
                  border: '1px solid #fde68a',
                  color: '#92400e',
                  fontSize: 13.5,
                  fontWeight: 600,
                }}
              >
                <Clock size={16} />
                <span>
                  Your NexLab Pro upgrade request is pending review.
                  {planRequests[0]?.billing_cycle ? ` (${planRequests[0].billing_cycle} billing)` : ''}
                  {' '}We will notify you by email once it is activated.
                </span>
              </div>
            )}

            {/* Top Billing Cycle & Active Status Bar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: 12,
                padding: '14px 18px',
                borderRadius: 14,
                background: '#ffffff',
                border: '1px solid #e2e8f0',
              }}
            >
              <div>
                <div style={{ fontSize: 15, fontWeight: 800, color: '#0f172a' }}>
                  Individual Subscription Plans
                </div>
                <div style={{ fontSize: 12.5, color: '#64748b', marginTop: 2 }}>
                  Current plan:{' '}
                  <strong style={{ color: '#7c3aed' }}>
                    {activePlanLabel}
                  </strong>
                  {renewalDateLabel ? ` · Renews ${renewalDateLabel}` : ' · Free Forever'}
                </div>
              </div>
              <div className={styles.billingCycleToggle} role="group" aria-label="Billing cycle">
                <button
                  type="button"
                  className={`${styles.cycleBtn} ${billingCycle === 'monthly' ? styles.cycleBtnActive : ''}`}
                  onClick={() => setBillingCycle('monthly')}
                >
                  Monthly
                </button>
                <button
                  type="button"
                  className={`${styles.cycleBtn} ${billingCycle === 'yearly' ? styles.cycleBtnActive : ''}`}
                  onClick={() => setBillingCycle('yearly')}
                >
                  Yearly <span style={{ color: billingCycle === 'yearly' ? '#bbf7d0' : '#059669', fontWeight: 800, marginLeft: 4 }}>Save up to 20%</span>
                </button>
              </div>
            </div>

            {upgradeMsg && (
              <div
                role="status"
                style={{
                  padding: '11px 16px',
                  borderRadius: 12,
                  fontSize: 13,
                  fontWeight: 600,
                  background: upgradeMsg.type === 'success' ? '#ecfdf5' : '#fef2f2',
                  border: `1px solid ${upgradeMsg.type === 'success' ? '#a7f3d0' : '#fecaca'}`,
                  color: upgradeMsg.type === 'success' ? '#047857' : '#b91c1c',
                }}
              >
                {upgradeMsg.text}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 18 }}>
              {[
                {
                  key: 'basic',
                  name: (basicPlan?.name && !/basic/i.test(basicPlan.name)) ? basicPlan.name : 'NexLab Platform Free',
                  badge: normalizedPlanKey === 'basic' ? 'Active Plan' : 'Free Tier',
                  sub: 'Free Forever',
                  monthly: 0,
                  yearlyTotal: 0,
                  aiQuota: freeAiQuota,
                  runsLimit: basicPlan?.daily_exec_runs_limit ?? 60,
                  features: basicPlan?.features?.length
                    ? basicPlan.features
                    : [
                        'Full access to curated courses & practice library',
                        `${freeAiQuota} AI Coach calls/day for hints & debugging`,
                        'Public developer portfolio & verified certificates',
                        'Daily challenges, quests & standard study plans',
                      ],
                  accent: '#475569',
                  highlight: false,
                },
                {
                  key: 'pro',
                  name: proPlan?.name || 'NexLab Pro',
                  badge: normalizedPlanKey === 'pro' ? 'Active Pro Plan' : 'Most Popular',
                  sub: billingCycle === 'yearly' ? `Save ₹${Math.max(0, proMonthlyPrice * 12 - proYearlyPrice).toLocaleString('en-IN')}/yr` : 'Billed monthly',
                  monthly: proMonthlyPrice,
                  yearlyTotal: proYearlyPrice,
                  aiQuota: proAiQuota,
                  runsLimit: proPlan?.daily_exec_runs_limit ?? 300,
                  features: proPlan?.features?.length
                    ? proPlan.features
                    : [
                        `${proAiQuota} AI Coach calls/day for deep code reviews`,
                        'All Pro curated study plans & company tracks',
                        'Priority sandbox execution & 300 runs/day',
                        'All 4 executive certificate styles & QR verification',
                      ],
                  accent: '#7c3aed',
                  highlight: true,
                },
                {
                  key: 'ultimate',
                  name: ultimatePlan?.name || 'NexLab Ultimate',
                  badge: normalizedPlanKey === 'ultimate' ? 'Active Ultimate' : 'Power Learners',
                  sub: billingCycle === 'yearly' ? `Save ₹${Math.max(0, ultimateMonthlyPrice * 12 - ultimateYearlyPrice).toLocaleString('en-IN')}/yr` : 'Billed monthly',
                  monthly: ultimateMonthlyPrice,
                  yearlyTotal: ultimateYearlyPrice,
                  aiQuota: ultimateAiQuota,
                  runsLimit: ultimatePlan?.daily_exec_runs_limit ?? 1000,
                  features: ultimatePlan?.features?.length
                    ? ultimatePlan.features
                    : [
                        `${ultimateAiQuota} AI Coach calls/day + interview coaching`,
                        '1,000 high-priority sandbox runs/day & 10 GB storage',
                        'Unlimited custom workspaces & mock assessments',
                        'Dedicated priority support & early feature access',
                      ],
                  accent: '#0f172a',
                  highlight: false,
                },
              ].map((tier) => {
                const isCurrent = normalizedPlanKey === tier.key;
                const priceDisplay =
                  tier.monthly === 0
                    ? '₹0'
                    : billingCycle === 'yearly'
                    ? `₹${Math.round(tier.yearlyTotal / 12).toLocaleString('en-IN')}`
                    : `₹${tier.monthly.toLocaleString('en-IN')}`;
                return (
                  <div
                    key={tier.key}
                    className={`${styles.sectionCard} ${isCurrent ? styles.planCardCurrent : ''}`}
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      border: tier.highlight && !isCurrent ? '1.5px solid #7c3aed' : undefined,
                      background: tier.highlight ? 'linear-gradient(155deg, #ffffff 0%, #f5f3ff 100%)' : '#ffffff',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                      <span
                        className={styles.roleBadge}
                        style={
                          isCurrent
                            ? { background: '#7c3aed', color: '#ffffff', border: 'none' }
                            : tier.highlight
                            ? { background: '#fef3c7', color: '#92400e', border: '1px solid #fde68a' }
                            : { background: '#f1f5f9', color: '#475569', border: '1px solid #cbd5e1' }
                        }
                      >
                        {isCurrent && <Crown size={12} />} {tier.badge}
                      </span>
                      <span style={{ fontSize: 11.5, color: tier.monthly > 0 && billingCycle === 'yearly' ? '#059669' : '#64748b', fontWeight: 700 }}>
                        {tier.sub}
                      </span>
                    </div>

                    <h3 style={{ fontSize: 20, fontWeight: 800, margin: '12px 0 0', color: '#0f172a' }}>{tier.name}</h3>
                    <div className={styles.planPrice}>
                      {priceDisplay} <span style={{ fontSize: 13.5, fontWeight: 500, color: '#64748b' }}>/ month</span>
                    </div>
                    {tier.monthly > 0 && billingCycle === 'yearly' && (
                      <div style={{ fontSize: 11.5, color: '#64748b', marginTop: -4, marginBottom: 6 }}>
                        Billed ₹{tier.yearlyTotal.toLocaleString('en-IN')} annually
                      </div>
                    )}

                    <div style={{ display: 'flex', gap: 8, margin: '8px 0 12px', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9' }}>
                        {tier.aiQuota} AI calls/day
                      </span>
                      <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 999, background: '#f1f5f9', color: '#334155' }}>
                        {tier.runsLimit} runs/day
                      </span>
                    </div>

                    <ul className={styles.planFeatures} style={{ flex: 1 }}>
                      {tier.features.slice(0, 5).map((feat, idx) => (
                        <li key={idx}>
                          <Check size={15} color={tier.highlight ? '#7c3aed' : '#16a34a'} /> {feat}
                        </li>
                      ))}
                    </ul>

                    {isCurrent ? (
                      <button
                        type="button"
                        disabled
                        style={{
                          padding: '10px 14px',
                          borderRadius: 10,
                          background: '#ede9fe',
                          color: '#7c3aed',
                          border: 'none',
                          fontWeight: 700,
                          cursor: 'default',
                          marginTop: 14,
                        }}
                      >
                        Current Active Plan
                      </button>
                    ) : tier.key === 'basic' ? (
                      <button
                        type="button"
                        disabled
                        style={{
                          padding: '10px 14px',
                          borderRadius: 10,
                          background: '#f1f5f9',
                          color: '#64748b',
                          border: 'none',
                          fontWeight: 700,
                          cursor: 'default',
                          marginTop: 14,
                        }}
                      >
                        Included Base Tier
                      </button>
                    ) : (
                      <button
                        type="button"
                        className={styles.saveBtn}
                        disabled={upgradeBusy || hasPendingUpgrade}
                        style={{ width: '100%', justifyContent: 'center', marginTop: 14 }}
                        onClick={async () => {
                          setUpgradeBusy(true);
                          setUpgradeMsg(null);
                          try {
                            const { data } = await apiClient.post('/platform-user/billing/upgrade-request', {
                              requested_plan: tier.key,
                              billing_cycle: billingCycle,
                            });
                            setUpgradeMsg({
                              type: 'success',
                              text: data.message || `${tier.name} upgrade request submitted! We will notify you once activated.`,
                            });
                            setHasPendingUpgrade(true);
                            const refreshed = await apiClient.get('/platform-user/billing/invoices').then((r) => r.data).catch(() => null);
                            if (refreshed) {
                              if (Array.isArray(refreshed.invoices)) setBillingInvoices(refreshed.invoices);
                              if (refreshed.subscription) setSubscription(refreshed.subscription);
                              if (Array.isArray(refreshed.requests)) setPlanRequests(refreshed.requests);
                              setHasPendingUpgrade(Boolean(refreshed.has_pending_upgrade));
                            }
                          } catch (err: unknown) {
                            const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error ?? 'Could not submit upgrade request.';
                            setUpgradeMsg({ type: 'error', text: msg });
                          } finally {
                            setUpgradeBusy(false);
                          }
                        }}
                      >
                        <Sparkles size={15} />
                        {hasPendingUpgrade
                          ? 'Upgrade Pending'
                          : upgradeBusy
                          ? 'Submitting…'
                          : `Request ${tier.name}`}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Billing Receipts & Payment Methods */}
            <div className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardHeaderLeft}>
                  <div className={styles.headerIconBox}><CreditCard size={18} /></div>
                  <div>
                    <h3 className={styles.cardTitle}>Invoices &amp; Upgrade Requests</h3>
                    <p className={styles.cardSubtitle}>Track your billing records and plan change requests.</p>
                  </div>
                </div>
              </div>

              <div className={styles.tableWrapper}>
                <table className={styles.fullSubmissionsTable}>
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Description</th>
                      <th>Amount</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {billingInvoices.length === 0 ? (
                      <tr>
                        <td colSpan={5} style={{ textAlign: 'center', color: '#475569', padding: '18px 8px', fontSize: 13 }}>
                          {isPro
                            ? 'No invoices recorded yet for your active Pro subscription.'
                            : 'No invoices yet — your account is on the free Platform tier.'}
                        </td>
                      </tr>
                    ) : (
                      billingInvoices.map((inv) => (
                        <tr key={inv.id}>
                          <td>{inv.date ? new Date(inv.date).toLocaleDateString() : '—'}</td>
                          <td>{inv.description}</td>
                          <td>{inv.amount}</td>
                          <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{inv.status}</td>
                          <td>
                            {inv.id ? (
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    const res = await apiClient.get(
                                      `/platform-user/billing/invoices/${encodeURIComponent(inv.id)}/download`,
                                      { responseType: 'text' },
                                    );
                                    const blob = new Blob([res.data], { type: 'text/html;charset=utf-8' });
                                    const url = URL.createObjectURL(blob);
                                    const opened = window.open(url, '_blank', 'noopener,noreferrer');
                                    if (!opened) {
                                      const a = document.createElement('a');
                                      a.href = url;
                                      a.download = `invoice-${inv.id}.html`;
                                      document.body.appendChild(a);
                                      a.click();
                                      a.remove();
                                    }
                                    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
                                  } catch {
                                    toast.error('Could not download invoice. Please try again.');
                                  }
                                }}
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: 5,
                                  padding: '5px 10px',
                                  fontSize: 12,
                                  fontWeight: 600,
                                  color: '#6d28d9',
                                  background: '#f5f3ff',
                                  border: '1px solid #ddd6fe',
                                  borderRadius: 7,
                                  cursor: 'pointer',
                                }}
                              >
                                <Download size={13} /> Download
                              </button>
                            ) : (
                              '—'
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════════
            10. EDIT PROFILE MODAL DIALOG
            ══════════════════════════════════════════════════════════════════════ */}
        {isEditModalOpen && (
          <div className={styles.modalOverlay} onClick={() => setIsEditModalOpen(false)}>
            <div className={styles.modalContent} onClick={(e) => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Edit Profile Information</h3>
                <button
                  type="button"
                  className={styles.modalCloseBtn}
                  aria-label="Close edit profile modal"
                  onClick={() => setIsEditModalOpen(false)}
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleSaveProfile} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>Full Name</label>
                  <input
                    type="text"
                    className={styles.formInput}
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                  />
                </div>

                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>About / Bio</label>
                  <textarea
                    className={styles.formTextarea}
                    value={editBio}
                    onChange={(e) => setEditBio(e.target.value)}
                    rows={3}
                  />
                </div>

                <div className={styles.formGrid}>
                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Phone Number</label>
                    <input
                      type="tel"
                      className={styles.formInput}
                      value={editPhone}
                      onChange={(e) => setEditPhone(e.target.value)}
                      placeholder="+91 98765 43210"
                    />
                  </div>

                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Location</label>
                    <input
                      type="text"
                      className={styles.formInput}
                      value={editLocation}
                      onChange={(e) => setEditLocation(e.target.value)}
                      placeholder="e.g. Bengaluru, India or Global"
                    />
                  </div>
                </div>

                <div className={styles.formGroup}>
                  <label className={styles.formLabel}>Personal Website / Portfolio</label>
                  <input
                    type="url"
                    className={styles.formInput}
                    value={editWebsite}
                    onChange={(e) => setEditWebsite(e.target.value)}
                    placeholder="https://..."
                  />
                </div>

                {editMsg && (
                  <div className={`${styles.alertBox} ${editMsg.type === 'success' ? styles.alertSuccess : styles.alertError}`}>
                    {editMsg.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                    {editMsg.text}
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 10 }}>
                  <button
                    type="button"
                    style={{
                      padding: '10px 18px',
                      borderRadius: 10,
                      background: '#f1f5f9',
                      border: 'none',
                      color: '#475569',
                      fontWeight: 600,
                      cursor: 'pointer'
                    }}
                    onClick={() => setIsEditModalOpen(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className={styles.saveBtn}
                    style={{ margin: 0 }}
                    disabled={editSaving}
                  >
                    <Save size={15} />
                    {editSaving ? 'Saving…' : 'Save Changes'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

      </div>
      <TwoFactorSetupModal
        open={twoFaModalOpen}
        secret={twoFaSecret}
        otpauthUri={twoFaUri}
        onClose={() => setTwoFaModalOpen(false)}
        onVerified={() => {
          setTwoFactorEnabled(true);
          if (user) {
            setUser({ ...user, two_factor_enabled: true });
          }
        }}
      />
    </IndividualShell>
  );
}
