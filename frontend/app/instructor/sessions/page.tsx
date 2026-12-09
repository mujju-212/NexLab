'use client';

const formatSectionLabel = (name?: string | null) => { if (!name) return 'Section —'; return /^section\s+/i.test(name.trim()) ? name.trim() : `Section ${name.trim()}`; };

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import InstructorShell from '@/components/layout/InstructorShell';
import { sessionService } from '@/services/session.service';
import { experimentService } from '@/services/experiment.service';
import { experienceService } from '@/services/experience.service';
import { examService, type Exam } from '@/services/exam.service';
import type { SessionProctorPolicy } from '@/types';
import { confirmDialog } from '@/components/ui/confirm';
import {
  Plus, Search, Calendar, Radio, Clock, CheckCircle2, AlertTriangle,
  Code, Database, FileText, ChevronLeft, ChevronRight, ChevronUp, ChevronDown, X, Play, ArrowRight,
  ShieldCheck, Lock, RotateCcw, BrainCircuit, Users, Eye, Edit3, Ban, Filter as FilterIcon,
  Sparkles, Check, Save, Sliders, Shield, Award, Activity, Trash2, Layers, BookOpen, AlertCircle, RefreshCw,
} from 'lucide-react';
import styles from './sessions.module.css';

interface EnrichedSession {
  id: string;
  experiment_id: string;
  section_subject_id: string;
  scheduled_at: string | null;
  started_at: string | null;
  ended_at: string | null;
  duration_minutes: number;
  gate_score_threshold: number;
  late_join_window_min: number;
  catchup_enabled: boolean;
  catchup_deadline: string | null;
  focus_ml_enabled: boolean;
  lockdown_enabled: boolean;
  status: 'scheduled' | 'active' | 'ended' | 'cancelled';
  jitsi_room_name: string | null;
  room?: string | null;
  title?: string | null;
  experiment_title: string;
  subject_name: string | null;
  subject_code?: string | null;
  section_name: string | null;
  student_count: number;
  attended_count?: number;
  students_online_count?: number;
  submissions_count?: number;
  avg_score?: number | null;
  proctor_policy?: SessionProctorPolicy;
  attention_flags_count?: number;
}

interface InstructorExperiment {
  id: string;
  title: string;
  subject_id?: string;
  is_published: boolean;
}

type FilterTab = 'All Sessions' | 'Live' | 'Upcoming' | 'Completed' | 'Attention' | 'Cancelled';
type EditModalTab = 'basic' | 'assessment' | 'monitoring' | 'attendance';

const toLocalDateTimeInput = (iso: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

const fullDateTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true
  }) : '—';

const getCountdownString = (scheduledAt: string | null) => {
  if (!scheduledAt) return '—';
  const ts = new Date(scheduledAt).getTime();
  if (!Number.isFinite(ts)) return '—';
  const diffMs = ts - Date.now();
  if (diffMs <= 0) return 'Starting soon';
  const mins = Math.floor(diffMs / (1000 * 60));
  const hours = Math.floor(mins / 60);
  const days = Math.floor(hours / 24);

  if (days > 0) return `Starts in ${days} day${days > 1 ? 's' : ''}`;
  if (hours > 0) return `Starts in ${hours}h ${mins % 60}m`;
  return `Starts in ${mins} min${mins > 1 ? 's' : ''}`;
};

function SessionsPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [noticeDismissed, setNoticeDismissed] = useState(false);
  const showNoActiveLiveNotice = !noticeDismissed && searchParams?.get('notice') === 'no-active-live';

  // ── react-query loader helpers (mirrors admin/sessions pattern) ───────────────
  const SESSIONS_STALE_MS = 30 * 1000;

  const cachedFetch = <T,>(key: unknown[], fn: () => Promise<T>) =>
    queryClient.fetchQuery<T>({
      queryKey: ['instructor', 'sessions', ...key],
      queryFn: fn,
      staleTime: SESSIONS_STALE_MS,
    });

  const invalidateSessions = () =>
    queryClient.invalidateQueries({ queryKey: ['instructor', 'sessions'] });

  const [sessions, setSessions] = useState<EnrichedSession[]>([]);
  const [timedExams, setTimedExams] = useState<Exam[]>([]);
  const [activeTab, setActiveTab] = useState<FilterTab>('All Sessions');
  const [searchQuery, setSearchQuery] = useState('');
  const [viewMode, setViewMode] = useState<'list' | 'calendar'>('list');
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Dropdown filters
  const [sectionFilter, setSectionFilter] = useState('all');
  const [expFilter, setExpFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortOrder, setSortOrder] = useState('newest');
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  // Modal & Drawer states
  const [selectedDrawerSession, setSelectedDrawerSession] = useState<EnrichedSession | null>(null);
  const [editSession, setEditSession] = useState<EnrichedSession | null>(null);
  const [activeEditTab, setActiveEditTab] = useState<EditModalTab>('basic');
  const [experiments, setExperiments] = useState<InstructorExperiment[]>([]);

  // Edit Form Fields
  const [editTitle, setEditTitle] = useState('');
  const [editExpId, setEditExpId] = useState('');
  const [editScheduledAt, setEditScheduledAt] = useState('');
  const [editDuration, setEditDuration] = useState(60);
  const [editGate, setEditGate] = useState(70);
  const [editLateJoin, setEditLateJoin] = useState(10);
  const [editCatchup, setEditCatchup] = useState(false);
  const [editCatchupDeadline, setEditCatchupDeadline] = useState('');
  const [editLockdown, setEditLockdown] = useState(false);
  const [editFocus, setEditFocus] = useState(false);
  const [editProctor, setEditProctor] = useState<SessionProctorPolicy>({
    lockdown_fullscreen: false,
    block_copy_paste: false,
    block_tab_switch: false,
    plagiarism_scan: false,
    focus_ml: false,
    webcam_required: false,
  });
  const [savingEdit, setSavingEdit] = useState(false);
  const [editConflict, setEditConflict] = useState<string | null>(null);

  // Calendar Week state
  const [weekOffset, setWeekOffset] = useState(0);

  const toast3 = (msg: string) => { setToast(msg); setTimeout(() => setToast(null), 3000); };

  // ── Loader — single deduplicated react-query cache ──────────────────────────
  const load = async (forceRefresh = false) => {
    setLoading(true);
    setFetchError(null);
    try {
      if (forceRefresh) {
        await queryClient.invalidateQueries({ queryKey: ['instructor', 'sessions'] });
      }
      const [data, examsList] = await Promise.all([
        cachedFetch(['all', 200], () => sessionService.list({ per_page: 200 })),
        examService.listExams().catch(() => [] as Exam[]),
      ]);
      setSessions(data.sessions ?? []);
      setTimedExams(Array.isArray(examsList) ? examsList.filter(e => !e.is_archived) : []);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      setFetchError(e?.response?.data?.error ?? 'Could not load sessions. Please check your connection and try again.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openEditModal = (s: EnrichedSession) => {
    setEditSession(s);
    setActiveEditTab('basic');
    setEditConflict(null);
    setEditTitle(s.title || s.experiment_title || '');
    setEditExpId(s.experiment_id || '');
    setEditScheduledAt(toLocalDateTimeInput(s.scheduled_at));
    setEditDuration(s.duration_minutes || 60);
    setEditGate(s.gate_score_threshold || 70);
    setEditLateJoin(s.late_join_window_min || 10);
    setEditCatchup(s.catchup_enabled || false);
    setEditCatchupDeadline(toLocalDateTimeInput(s.catchup_deadline));
    const pp = s.proctor_policy;
    const ld = pp ? Boolean(pp.lockdown_fullscreen) : Boolean(s.lockdown_enabled);
    const fm = pp ? Boolean(pp.focus_ml) : Boolean(s.focus_ml_enabled);
    setEditLockdown(ld);
    setEditFocus(fm);
    setEditProctor({
      lockdown_fullscreen: ld,
      block_copy_paste: Boolean(pp?.block_copy_paste),
      block_tab_switch: Boolean(pp?.block_tab_switch),
      plagiarism_scan: Boolean(pp?.plagiarism_scan),
      focus_ml: fm,
      webcam_required: Boolean(pp?.webcam_required),
    });

    experimentService.listMine()
      .then(res => setExperiments((res as InstructorExperiment[]) ?? []))
      .catch(() => toast3('Could not load experiments list.'));
  };

  const handleCancelSession = async (s: EnrichedSession) => {
    const ok = await confirmDialog({
      title: 'Cancel session?',
      message: `Cancel "${s.title || s.experiment_title}"? Enrolled students will be notified.`,
      confirmLabel: 'Cancel Session',
      danger: true,
    });
    if (!ok) return;
    setBusyId(s.id);
    try {
      await sessionService.cancel(s.id, 'Cancelled by instructor');
      toast3('Session cancelled.');
      setSelectedDrawerSession(null);
      invalidateSessions();
      await load();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast3(e?.response?.data?.error ?? 'Failed to cancel session.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteSession = async (s: EnrichedSession) => {
    const ok = await confirmDialog({
      title: 'Delete session permanently?',
      message: `Permanently delete "${s.title || s.experiment_title}"? This action cannot be undone.`,
      confirmLabel: 'Delete Permanently',
      danger: true,
    });
    if (!ok) return;
    setBusyId(s.id);
    try {
      await sessionService.delete(s.id);
      toast3('Session deleted.');
      setSelectedDrawerSession(null);
      invalidateSessions();
      await load();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast3(e?.response?.data?.error ?? 'Failed to delete session.');
    } finally {
      setBusyId(null);
    }
  };

  const saveEditSession = async (forceOverlap = false) => {
    if (!editSession) return;
    setSavingEdit(true);
    setEditConflict(null);
    try {
      const selectedExp = experiments.find(e => e.id === editExpId);
      const updatedTitle = editTitle.trim() || selectedExp?.title || editSession.experiment_title;

      const payload: Record<string, unknown> = {
        title: updatedTitle,
        experiment_id: editExpId || null,
        scheduled_at: editScheduledAt ? new Date(editScheduledAt).toISOString() : undefined,
        duration_minutes: Number(editDuration),
        gate_score_threshold: Number(editGate),
        late_join_window_min: Number(editLateJoin),
        catchup_enabled: editCatchup,
        catchup_deadline: editCatchup && editCatchupDeadline ? new Date(editCatchupDeadline).toISOString() : null,
        lockdown_enabled: editLockdown,
        focus_ml_enabled: editFocus,
        proctor_policy: {
          ...editProctor,
          lockdown_fullscreen: editLockdown,
          focus_ml: editFocus,
        },
      };
      if (forceOverlap) {
        payload.force_overlap = true;
      }

      await experienceService.patchSession(editSession.id, payload);
      toast3('Session configuration saved!');
      setEditSession(null);
      setEditConflict(null);
      invalidateSessions();
      await load();
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: { error?: string } } };
      const msg = e?.response?.data?.error ?? 'Failed to save session updates.';
      if (e?.response?.status === 409) {
        setEditConflict(msg);
      } else {
        toast3(msg);
      }
    } finally {
      setSavingEdit(false);
    }
  };

  const startSession = async (id: string) => {
    setBusyId(id);
    try {
      await sessionService.start(id);
      toast3('Session started — students can now join.');
      invalidateSessions();
      load();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast3(e?.response?.data?.error ?? 'Could not start session.');
    } finally {
      setBusyId(null);
    }
  };

  const endSession = async (id: string) => {
    setBusyId(id);
    try {
      await sessionService.end(id);
      toast3('Session ended — grades will be finalized automatically.');
      invalidateSessions();
      load();
    } catch {
      toast3('Could not end session.');
    } finally {
      setBusyId(null);
    }
  };

  // Metrics calculation (purely real data)
  const totalCount = sessions.length;
  const liveCount = sessions.filter(s => s.status === 'active' || (s.status as string) === 'live').length;
  const upcomingCount = sessions.filter(s => s.status === 'scheduled').length;
  const completedCount = sessions.filter(s => s.status === 'ended').length;
  const cancelledCount = sessions.filter(s => s.status === 'cancelled').length;
  const attentionCount = sessions.filter(s => (s.attention_flags_count ?? 0) > 0).length;

  // Filtered lists
  const filteredSessions = useMemo(() => {
    return sessions.filter(s => {
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchSessionTitle = (s.title || '').toLowerCase().includes(q);
        const matchTitle = (s.experiment_title || '').toLowerCase().includes(q);
        const matchSubject = (s.subject_name || '').toLowerCase().includes(q);
        const matchSection = (s.section_name || '').toLowerCase().includes(q);
        if (!matchSessionTitle && !matchTitle && !matchSubject && !matchSection) return false;
      }
      if (sectionFilter !== 'all' && s.section_name !== sectionFilter) return false;
      if (expFilter !== 'all' && s.experiment_id !== expFilter) return false;
      if (statusFilter !== 'all') {
        if (statusFilter === 'active') {
          if (s.status !== 'active' && (s.status as string) !== 'live') return false;
        } else if (s.status !== statusFilter) {
          return false;
        }
      }
      return true;
    }).sort((a, b) => {
      const dateA = new Date(a.scheduled_at || a.started_at || 0).getTime();
      const dateB = new Date(b.scheduled_at || b.started_at || 0).getTime();
      return sortOrder === 'oldest' ? dateA - dateB : dateB - dateA;
    });
  }, [sessions, searchQuery, sectionFilter, expFilter, statusFilter, sortOrder]);

  // Filter options derived from the instructor's real sessions — no hardcoded
  // section/experiment names.
  const sectionOptions = useMemo(
    () => Array.from(new Set(sessions.map(s => s.section_name).filter(Boolean))) as string[],
    [sessions],
  );
  const experimentOptions = useMemo(() => {
    const map = new Map<string, string>();
    sessions.forEach(s => {
      if (s.experiment_id) map.set(s.experiment_id, s.experiment_title || 'Untitled experiment');
    });
    return Array.from(map.entries());
  }, [sessions]);

  const liveSessions = useMemo(() => filteredSessions.filter(s => s.status === 'active' || (s.status as string) === 'live'), [filteredSessions]);
  const upcomingSessions = useMemo(() => filteredSessions.filter(s => s.status === 'scheduled'), [filteredSessions]);
  const completedSessions = useMemo(() => filteredSessions.filter(s => s.status === 'ended'), [filteredSessions]);
  const cancelledSessions = useMemo(() => filteredSessions.filter(s => s.status === 'cancelled'), [filteredSessions]);
  const attentionSessions = useMemo(() => filteredSessions.filter(s => (s.attention_flags_count ?? 0) > 0), [filteredSessions]);

  const clearFilters = () => {
    setSearchQuery('');
    setSectionFilter('all');
    setExpFilter('all');
    setStatusFilter('all');
    setActiveTab('All Sessions');
  };

  // Calendar dates computation
  const calendarDays = useMemo(() => {
    const days = [];
    const baseDate = new Date();
    baseDate.setDate(baseDate.getDate() + (weekOffset * 7));
    const dayOfWeek = baseDate.getDay();
    const mondayOffset = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
    const monday = new Date(baseDate);
    monday.setDate(baseDate.getDate() + mondayOffset);

    for (let i = 0; i < 7; i++) {
      const d = new Date(monday);
      d.setDate(monday.getDate() + i);
      days.push(d);
    }
    return days;
  }, [weekOffset]);

  return (
    <InstructorShell activePage="Sessions">
      <div className={styles.container}>
        {toast && (
          <div style={{
            position: 'fixed', bottom: 24, right: 24, zIndex: 300,
            background: '#111827', color: '#fff', padding: '12px 20px',
            borderRadius: 12, fontSize: 14, fontWeight: 600,
            boxShadow: '0 8px 24px rgba(0,0,0,0.25)'
          }}>
            {toast}
          </div>
        )}

        {/* ═══ Header Section ═══ */}
        <div className={styles.topBar}>
          <div className={styles.topTitleGroup}>
            <h1 className={styles.pageTitle}>Lab Sessions</h1>
            <p className={styles.pageSubtitle}>
              Control center for your live, upcoming, and completed laboratory sessions.
            </p>
          </div>
          <button className={styles.scheduleBtn} onClick={() => router.push('/instructor/sessions/schedule')}>
            <Plus size={16} strokeWidth={2.5} /> Schedule Session
          </button>
        </div>

        {/* ═══ Error Banner ═══ */}
        {fetchError && (
          <div className={styles.errorBanner} role="alert">
            <span className={styles.errorBannerLeft}>
              <AlertCircle size={16} />
              <span>{fetchError}</span>
            </span>
            <button type="button" className={styles.retryBtn} onClick={() => load(true)}>
              <RefreshCw size={13} /> Retry
            </button>
          </div>
        )}

        {showNoActiveLiveNotice && (
          <div
            role="status"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
              padding: '10px 14px',
              marginBottom: 14,
              borderRadius: 10,
              background: '#f5f3ff',
              border: '1px solid #ddd6fe',
              color: '#5b21b6',
              fontSize: 13,
              fontWeight: 500,
            }}
          >
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <AlertCircle size={16} style={{ flexShrink: 0, color: '#7c3aed' }} />
              <span>No active live lab session is currently running. Start a scheduled session below or schedule a new one.</span>
            </span>
            <button
              type="button"
              onClick={() => setNoticeDismissed(true)}
              aria-label="Dismiss notice"
              style={{
                background: 'transparent',
                border: 'none',
                color: '#1e3a8a',
                cursor: 'pointer',
                padding: 4,
                display: 'inline-flex',
                alignItems: 'center',
              }}
            >
              <X size={15} />
            </button>
          </div>
        )}

        {/* ═══ 1. Top-Level Session Overview KPI Cards ═══ */}
        <div className={styles.metricsGrid}>
          <div className={styles.metricCard}>
            <div className={styles.metricHeader}>
              <div className={`${styles.iconBox} ${styles.iconPurple}`}>
                <Calendar size={20} strokeWidth={2} />
              </div>
            </div>
            <div className={styles.metricVal}>{loading ? '—' : totalCount}</div>
            <div className={styles.metricBody}>
              <span className={styles.metricLabel}>Total Sessions</span>
              <span className={styles.metricSub}>Across all your sections</span>
            </div>
          </div>

          <div className={styles.metricCard}>
            <div className={styles.metricHeader}>
              <div className={`${styles.iconBox} ${styles.iconRed}`}>
                <Radio size={20} strokeWidth={2} />
              </div>
            </div>
            <div className={styles.metricVal}>{loading ? '—' : liveCount}</div>
            <div className={styles.metricBody}>
              <span className={styles.metricLabel}>Live Now</span>
              <span className={styles.metricSub}>{liveCount > 0 ? 'Active in laboratory' : 'No active sessions'}</span>
            </div>
          </div>

          <div className={styles.metricCard}>
            <div className={styles.metricHeader}>
              <div className={`${styles.iconBox} ${styles.iconBlue}`}>
                <Clock size={20} strokeWidth={2} />
              </div>
            </div>
            <div className={styles.metricVal}>{loading ? '—' : upcomingCount}</div>
            <div className={styles.metricBody}>
              <span className={styles.metricLabel}>Upcoming</span>
              <span className={styles.metricSub}>{upcomingCount > 0 ? 'Scheduled sessions' : 'No upcoming sessions'}</span>
            </div>
          </div>

          <div className={styles.metricCard}>
            <div className={styles.metricHeader}>
              <div className={`${styles.iconBox} ${styles.iconGreen}`}>
                <CheckCircle2 size={20} strokeWidth={2} />
              </div>
            </div>
            <div className={styles.metricVal}>{loading ? '—' : completedCount}</div>
            <div className={styles.metricBody}>
              <span className={styles.metricLabel}>Completed</span>
              <span className={styles.metricSub}>{completedCount > 0 ? 'Concluded sessions' : 'No completed sessions'}</span>
            </div>
          </div>

          <div className={styles.metricCard}>
            <div className={styles.metricHeader}>
              <div className={`${styles.iconBox} ${styles.iconOrange}`}>
                <AlertTriangle size={20} strokeWidth={2} />
              </div>
            </div>
            <div className={styles.metricVal}>{loading ? '—' : attentionCount}</div>
            <div className={styles.metricBody}>
              <span className={styles.metricLabel}>Need Attention</span>
              <span className={styles.metricSub}>Students flagged</span>
            </div>
          </div>
        </div>

        {/* ═══ Filter & View Controls Toolbar ═══ */}
        <div className={styles.controlsBlock}>
          <div className={styles.tabAndToggleRow}>
            {/* Filter Tabs */}
            <div className={styles.filterTabs}>
              {(['All Sessions', 'Live', 'Upcoming', 'Completed', 'Cancelled', 'Attention'] as FilterTab[]).map(tab => {
                const countMap: Record<FilterTab, number> = {
                  'All Sessions': totalCount,
                  'Live': liveCount,
                  'Upcoming': upcomingCount,
                  'Completed': completedCount,
                  'Cancelled': cancelledCount,
                  'Attention': attentionCount,
                };
                const isSelected = activeTab === tab;
                return (
                  <button
                    key={tab}
                    className={`${styles.filterTab} ${isSelected ? styles.filterTabActive : ''}`}
                    onClick={() => setActiveTab(tab)}
                  >
                    {tab} ({loading ? '—' : countMap[tab]})
                  </button>
                );
              })}
            </div>

            {/* 7. View Mode Toggle (List | Calendar) */}
            <div className={styles.viewToggle}>
              <button
                className={`${styles.viewBtn} ${viewMode === 'list' ? styles.viewBtnActive : ''}`}
                onClick={() => setViewMode('list')}
              >
                <FilterIcon size={14} /> List View
              </button>
              <button
                className={`${styles.viewBtn} ${viewMode === 'calendar' ? styles.viewBtnActive : ''}`}
                onClick={() => setViewMode('calendar')}
              >
                <Calendar size={14} /> Calendar View
              </button>
            </div>
          </div>

          {/* Mobile Filter Scope Toggle Bar */}
          <div
            className={styles.mobileFilterBar}
            onClick={() => setMobileFiltersOpen(prev => !prev)}
          >
            <span className={styles.mobileFilterBarText}>
              <FilterIcon size={14} /> Search & Filters
              {(sectionFilter !== 'all' || expFilter !== 'all' || statusFilter !== 'all' || searchQuery) && (
                <span className={styles.mobileFilterBadge}>
                  {(sectionFilter !== 'all' ? 1 : 0) + (expFilter !== 'all' ? 1 : 0) + (statusFilter !== 'all' ? 1 : 0) + (searchQuery ? 1 : 0)}
                </span>
              )}
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, fontWeight: 700, color: 'var(--primary)' }}>
              {mobileFiltersOpen ? (<>Hide <ChevronUp size={14} /></>) : (<>Show Filters <ChevronDown size={14} /></>)}
            </span>
          </div>

          {/* Search & Dropdown Row */}
          <div className={`${styles.searchAndDropdownsRow} ${mobileFiltersOpen ? styles.mobileFiltersOpen : ''}`}>
            <div className={styles.searchBox}>
              <Search size={16} color="#9ca3af" />
              <input
                type="text"
                className={styles.searchInput}
                placeholder="Search sessions, experiments or classes..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
              />
            </div>

            <select
              className={styles.dropdownSelect}
              value={sectionFilter}
              onChange={e => setSectionFilter(e.target.value)}
            >
              <option value="all">Class / Section</option>
              {sectionOptions.map(name => (
                <option key={name} value={name}>{formatSectionLabel(name)}</option>
              ))}
            </select>

            <select
              className={styles.dropdownSelect}
              value={expFilter}
              onChange={e => setExpFilter(e.target.value)}
            >
              <option value="all">Experiment</option>
              {experimentOptions.map(([id, title]) => (
                <option key={id} value={id}>{title}</option>
              ))}
            </select>

            <select
              className={styles.dropdownSelect}
              value={statusFilter}
              onChange={e => setStatusFilter(e.target.value)}
            >
              <option value="all">Status</option>
              <option value="active">Live</option>
              <option value="scheduled">Upcoming</option>
              <option value="ended">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select>

            {(searchQuery || sectionFilter !== 'all' || expFilter !== 'all' || statusFilter !== 'all' || activeTab !== 'All Sessions') && (
              <button className={styles.clearBtn} onClick={clearFilters}>
                Clear
              </button>
            )}

            <select
              className={`${styles.dropdownSelect} ${styles.sortSelect}`}
              value={sortOrder}
              onChange={e => setSortOrder(e.target.value)}
            >
              <option value="newest">Sort by: Date (Newest)</option>
              <option value="oldest">Sort by: Date (Oldest)</option>
            </select>
          </div>
        </div>

        {/* ═══ LOADING SKELETON ═══ */}
        {loading ? (
          <div className={styles.cardList} aria-busy="true" aria-label="Loading sessions">
            {[0, 1, 2].map(i => (
              <div key={i} className={styles.skeletonCard}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 16, flex: 1 }}>
                  <div className={styles.skeletonBar} style={{ width: 48, height: 48, borderRadius: 14, flexShrink: 0 }} />
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, flex: 1, maxWidth: 340 }}>
                    <div className={styles.skeletonBar} style={{ width: '70%', height: 18 }} />
                    <div className={styles.skeletonBar} style={{ width: '48%', height: 13 }} />
                    <div className={styles.skeletonBar} style={{ width: '85%', height: 12 }} />
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 10 }}>
                  <div className={styles.skeletonBar} style={{ width: 120, height: 38, borderRadius: 10 }} />
                  <div className={styles.skeletonBar} style={{ width: 96, height: 38, borderRadius: 10 }} />
                </div>
              </div>
            ))}
          </div>
        ) : viewMode === 'calendar' ? (
          <div className={styles.calendarContainer}>
            <div className={styles.calendarNavRow}>
              <div className={styles.calendarNavLeft}>
                <button className={styles.navArrowBtn} onClick={() => setWeekOffset(w => w - 1)}>
                  <ChevronLeft size={16} />
                </button>
                <h2 className={styles.calendarTitle}>
                  {calendarDays[0].toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} – {calendarDays[6].toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
                </h2>
                <button className={styles.navArrowBtn} onClick={() => setWeekOffset(w => w + 1)}>
                  <ChevronRight size={16} />
                </button>
                <button className={styles.todayBtn} onClick={() => setWeekOffset(0)}>
                  Today
                </button>
              </div>

              <div className={styles.calendarLegend}>
                <span className={styles.legendPill}><span className={styles.dotRed} /> Live Session</span>
                <span className={styles.legendPill}><span className={styles.dotBlue} /> Upcoming Session</span>
                <span className={styles.legendPill}><span className={styles.dotGreen} /> Completed Session</span>
                <span className={styles.legendPill}><span style={{ width: 8, height: 8, borderRadius: '50%', background: '#d97706', display: 'inline-block' }} /> Timed Exam</span>
              </div>
            </div>

            <div className={styles.calendarGrid}>
              {calendarDays.map((day, idx) => {
                const isToday = new Date().toDateString() === day.toDateString();
                const daySessions = filteredSessions.filter(s => {
                  if (!s.scheduled_at) return false;
                  return new Date(s.scheduled_at).toDateString() === day.toDateString();
                });
                const dayExams = timedExams.filter(ex => {
                  const anchor = ex.available_from || ex.due_at;
                  if (!anchor) return false;
                  return new Date(anchor).toDateString() === day.toDateString();
                });

                return (
                  <div key={idx} className={styles.calendarDayCol}>
                    <div className={`${styles.calendarDayHeader} ${isToday ? styles.todayHeader : ''}`}>
                      <span className={styles.dayName}>{day.toLocaleDateString('en-US', { weekday: 'short' })}</span>
                      <span className={styles.dayDate}>{day.getDate()}</span>
                    </div>

                    <div className={styles.calendarSlotList}>
                      {daySessions.length > 0 || dayExams.length > 0 ? (
                        <>
                          {daySessions.map(s => {
                            const isLive = s.status === 'active' || (s.status as string) === 'live';
                            const isUpcoming = s.status === 'scheduled';
                            return (
                              <div
                                key={s.id}
                                className={`${styles.calItem} ${isLive ? styles.calItemLive : isUpcoming ? styles.calItemUpcoming : styles.calItemCompleted}`}
                                onClick={() => setSelectedDrawerSession(s)}
                              >
                                <div className={styles.calItemTime}>
                                  <Clock size={11} /> {new Date(s.scheduled_at || Date.now()).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true })}
                                </div>
                                <div className={styles.calItemTitle}>{s.title || s.experiment_title}</div>
                                <div className={styles.calItemMeta}>
                                  {formatSectionLabel(s.section_name)} · {s.duration_minutes} min
                                </div>
                              </div>
                            );
                          })}
                          {dayExams.map(ex => {
                            const anchor = ex.available_from || ex.due_at;
                            return (
                              <div
                                key={`exam-${ex.id}`}
                                className={styles.calItem}
                                style={{ background: '#fffbeb', borderLeft: '3px solid #d97706', cursor: 'pointer' }}
                                onClick={() => router.push(`/instructor/exams/${ex.id}/edit?tab=live`)}
                              >
                                <div className={styles.calItemTime} style={{ color: '#b45309' }}>
                                  <Award size={11} /> {anchor ? new Date(anchor).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true }) : 'Timed Exam'}
                                </div>
                                <div className={styles.calItemTitle}>{ex.title}</div>
                                <div className={styles.calItemMeta} style={{ color: '#92400e' }}>
                                  Timed Exam · {ex.duration_minutes} min{ex.subject_code ? ` · ${ex.subject_code}` : ''}
                                </div>
                              </div>
                            );
                          })}
                        </>
                      ) : (
                        <div style={{ fontSize: 11, color: '#94a3b8', fontStyle: 'italic', textAlign: 'center', marginTop: 20 }}>
                          No sessions
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ) : (

          /* ═══ VIEW 2: HIGH-DENSITY CARD LIST VIEW ═══ */
          <div className={styles.cardList}>

            {/* ── SECTION 1: LIVE SESSIONS ── */}
            {activeTab === 'Live' ? (
              <>
                <div className={styles.sectionHeader}>
                  <span className={styles.redDot} />
                  <span>Live Sessions ({liveSessions.length})</span>
                </div>

                {liveSessions.length > 0 ? (
                  liveSessions.map(s => (
                    <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                      <div className={styles.cardLeft}>
                        <div className={`${styles.typeIconBox} ${styles.bgGreenSoft}`}>
                          <Code size={22} strokeWidth={2.2} />
                        </div>
                        <div className={styles.cardMainInfo}>
                          <div className={styles.titleRow}>
                            <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                            <span className={styles.liveBadge}>
                              <span className={styles.livePulse} /> LIVE
                            </span>
                          </div>
                          <p className={styles.subMeta}>
                            {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                          </p>
                          <div className={styles.detailsRow}>
                            <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.started_at || s.scheduled_at)}</span>
                            <span>·</span>
                            <span>{s.duration_minutes} min</span>
                            <span>·</span>
                            <span>Gate {s.gate_score_threshold}%</span>
                          </div>
                          <div className={styles.featureBadges}>
                            {s.lockdown_enabled && <span className={styles.featPill}><Lock size={12} /> Browser Lockdown</span>}
                            {s.focus_ml_enabled && <span className={styles.featPill}><BrainCircuit size={12} /> Focus Monitoring</span>}
                            <span className={styles.featPill}><ShieldCheck size={12} /> Auto-grading</span>
                            <span className={styles.featPill}><Sparkles size={12} /> Live Room</span>
                          </div>
                        </div>
                      </div>

                      <div className={styles.middleStatsPanel}>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>{(s.students_online_count ?? s.attended_count ?? 0)} / {s.student_count || 0}</span>
                          <span className={styles.metricSub}>Students Active</span>
                          <div className={styles.progressBarTrack}>
                            <div
                              className={styles.progressBarFill}
                              style={{
                                width: `${s.student_count ? Math.min(100, Math.round(((s.students_online_count ?? s.attended_count ?? 0) / s.student_count) * 100)) : 0}%`,
                              }}
                            />
                          </div>
                        </div>
                        <div className={styles.statCol}>
                          <span className={styles.statPillOrange} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            <span className={styles.statusDotAmber} /> {s.focus_ml_enabled ? 'Focus Tracking On' : 'Standard Session'}
                          </span>
                        </div>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>{s.submissions_count ?? 0}</span>
                          <span className={styles.metricSub}>Submissions</span>
                        </div>
                      </div>

                      <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                        <button
                          className={styles.conductorBtn}
                          onClick={() => router.push(`/instructor/sessions/${s.id}/live`)}
                        >
                          Open Conductor <ArrowRight size={14} />
                        </button>
                        <button
                          className={styles.endBtn}
                          disabled={busyId === s.id}
                          onClick={() => endSession(s.id)}
                        >
                          End Session
                        </button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className={styles.emptyContainer}>
                    <div className={styles.emptyIconBox}>
                      <Radio size={24} />
                    </div>
                    <h2 className={styles.emptyTitle}>No Live Sessions</h2>
                    <p className={styles.emptyDesc}>There are currently no active laboratory sessions running.</p>
                    <button className={styles.scheduleBtn} onClick={() => router.push('/instructor/sessions/schedule')}>
                      <Plus size={16} /> Schedule Session
                    </button>
                  </div>
                )}
              </>
            ) : activeTab === 'All Sessions' && liveSessions.length > 0 ? (
              <>
                <div className={styles.sectionHeader}>
                  <span className={styles.redDot} />
                  <span>Live Sessions ({liveSessions.length})</span>
                </div>
                {liveSessions.map(s => (
                  <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                    <div className={styles.cardLeft}>
                      <div className={`${styles.typeIconBox} ${styles.bgGreenSoft}`}>
                        <Code size={22} strokeWidth={2.2} />
                      </div>
                      <div className={styles.cardMainInfo}>
                        <div className={styles.titleRow}>
                          <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                          <span className={styles.liveBadge}>
                            <span className={styles.livePulse} /> LIVE
                          </span>
                        </div>
                        <p className={styles.subMeta}>
                          {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                        </p>
                        <div className={styles.detailsRow}>
                          <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.started_at || s.scheduled_at)}</span>
                          <span>·</span>
                          <span>{s.duration_minutes} min</span>
                          <span>·</span>
                          <span>Gate {s.gate_score_threshold}%</span>
                        </div>
                        <div className={styles.featureBadges}>
                          {s.lockdown_enabled && <span className={styles.featPill}><Lock size={12} /> Browser Lockdown</span>}
                          {s.focus_ml_enabled && <span className={styles.featPill}><BrainCircuit size={12} /> Focus Monitoring</span>}
                          <span className={styles.featPill}><ShieldCheck size={12} /> Auto-grading</span>
                          <span className={styles.featPill}><Sparkles size={12} /> Live Room</span>
                        </div>
                      </div>
                    </div>

                    <div className={styles.middleStatsPanel}>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>{(s.students_online_count ?? s.attended_count ?? 0)} / {s.student_count || 0}</span>
                        <span className={styles.metricSub}>Students Active</span>
                        <div className={styles.progressBarTrack}>
                          <div
                            className={styles.progressBarFill}
                            style={{
                              width: `${s.student_count ? Math.min(100, Math.round(((s.students_online_count ?? s.attended_count ?? 0) / s.student_count) * 100)) : 0}%`,
                            }}
                          />
                        </div>
                      </div>
                      <div className={styles.statCol}>
                        {(s.attention_flags_count ?? 0) > 0 ? (
                          <span className={styles.statPillOrange} style={{ background: '#fee2e2', color: '#b91c1c', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            <span className={styles.statusDotRed} /> {s.attention_flags_count} Alert{(s.attention_flags_count ?? 0) === 1 ? '' : 's'}
                          </span>
                        ) : (
                          <span className={styles.statPillOrange} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            <span className={styles.statusDotAmber} /> {s.focus_ml_enabled ? 'Focus Tracking On' : 'Standard Session'}
                          </span>
                        )}
                      </div>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>{s.submissions_count ?? 0}</span>
                        <span className={styles.metricSub}>Submissions</span>
                      </div>
                    </div>

                    <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                      <button
                        className={styles.conductorBtn}
                        onClick={() => router.push(`/instructor/sessions/${s.id}/live`)}
                      >
                        Open Conductor <ArrowRight size={14} />
                      </button>
                      <button
                        className={styles.endBtn}
                        disabled={busyId === s.id}
                        onClick={() => endSession(s.id)}
                      >
                        End Session
                      </button>
                    </div>
                  </div>
                ))}
              </>
            ) : null}

            {/* ── SECTION 2: UPCOMING SESSIONS ── */}
            {activeTab === 'Upcoming' ? (
              <>
                <div className={styles.sectionHeader}>
                  <Clock size={16} className={styles.blueClockIcon} />
                  <span>Upcoming Sessions ({upcomingSessions.length})</span>
                </div>

                {upcomingSessions.length > 0 ? (
                  upcomingSessions.map(s => (
                    <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                      <div className={styles.cardLeft}>
                        <div className={`${styles.typeIconBox} ${styles.bgBlueSoft}`}>
                          <Database size={22} strokeWidth={2.2} />
                        </div>
                        <div className={styles.cardMainInfo}>
                          <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                          <p className={styles.subMeta}>
                            {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                          </p>
                          <div className={styles.detailsRow}>
                            <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.scheduled_at)}</span>
                            <span>·</span>
                            <span>{s.duration_minutes} min</span>
                            <span>·</span>
                            <span>Gate {s.gate_score_threshold}%</span>
                          </div>
                          <div className={styles.featureBadges}>
                            {s.lockdown_enabled && <span className={styles.featPill}><Lock size={12} /> Browser Lockdown</span>}
                            {s.focus_ml_enabled && <span className={styles.featPill}><BrainCircuit size={12} /> Focus Monitoring</span>}
                          </div>
                        </div>
                      </div>

                      <div className={styles.countdownBox}>
                        <span className={styles.countdownLabel}>Starts in</span>
                        <span className={styles.countdownTime}>{getCountdownString(s.scheduled_at).replace('Starts in ', '')}</span>
                      </div>

                      <div className={styles.studentsGroup}>
                        <div className={styles.studentsText}>
                          <span className={styles.registeredCount}>{s.student_count || 0}</span>
                          <span className={styles.registeredSub}>Registered Students</span>
                        </div>
                      </div>

                      <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                        <button className={styles.outlineBtn} onClick={() => openEditModal(s)}>
                          <Edit3 size={13} /> Edit
                        </button>
                        <button
                          className={styles.purpleOutlineBtn}
                          disabled={busyId === s.id}
                          onClick={() => startSession(s.id)}
                        >
                          <Play size={13} /> Start Early
                        </button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className={styles.emptyContainer}>
                    <div className={styles.emptyIconBox}>
                      <Clock size={24} />
                    </div>
                    <h2 className={styles.emptyTitle}>No Upcoming Sessions</h2>
                    <p className={styles.emptyDesc}>You have no upcoming sessions scheduled on your calendar.</p>
                    <button className={styles.scheduleBtn} onClick={() => router.push('/instructor/sessions/schedule')}>
                      <Plus size={16} /> Schedule Session
                    </button>
                  </div>
                )}
              </>
            ) : activeTab === 'All Sessions' && upcomingSessions.length > 0 ? (
              <>
                <div className={styles.sectionHeader}>
                  <Clock size={16} className={styles.blueClockIcon} />
                  <span>Upcoming Sessions ({upcomingSessions.length})</span>
                </div>
                {upcomingSessions.map(s => (
                  <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                    <div className={styles.cardLeft}>
                      <div className={`${styles.typeIconBox} ${styles.bgBlueSoft}`}>
                        <Database size={22} strokeWidth={2.2} />
                      </div>
                      <div className={styles.cardMainInfo}>
                        <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                        <p className={styles.subMeta}>
                          {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                        </p>
                        <div className={styles.detailsRow}>
                          <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.scheduled_at)}</span>
                          <span>·</span>
                          <span>{s.duration_minutes} min</span>
                          <span>·</span>
                          <span>Gate {s.gate_score_threshold}%</span>
                        </div>
                        <div className={styles.featureBadges}>
                          {s.lockdown_enabled && <span className={styles.featPill}><Lock size={12} /> Browser Lockdown</span>}
                          {s.focus_ml_enabled && <span className={styles.featPill}><BrainCircuit size={12} /> Focus Monitoring</span>}
                        </div>
                      </div>
                    </div>

                    <div className={styles.countdownBox}>
                      <span className={styles.countdownLabel}>Starts in</span>
                      <span className={styles.countdownTime}>{getCountdownString(s.scheduled_at).replace('Starts in ', '')}</span>
                    </div>

                    <div className={styles.studentsGroup}>
                      <div className={styles.studentsText}>
                        <span className={styles.registeredCount}>{s.student_count || 0}</span>
                        <span className={styles.registeredSub}>Registered Students</span>
                      </div>
                    </div>

                    <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                      <button className={styles.outlineBtn} onClick={() => openEditModal(s)}>
                        <Edit3 size={13} /> Edit
                      </button>
                      <button
                        className={styles.purpleOutlineBtn}
                        disabled={busyId === s.id}
                        onClick={() => startSession(s.id)}
                      >
                        <Play size={13} /> Start Early
                      </button>
                    </div>
                  </div>
                ))}
              </>
            ) : null}

            {/* ── SECTION 3: COMPLETED SESSIONS ── */}
            {activeTab === 'Completed' ? (
              <>
                <div className={styles.sectionHeader}>
                  <CheckCircle2 size={16} className={styles.greenCheckIcon} />
                  <span>Completed Sessions ({completedSessions.length})</span>
                </div>

                {completedSessions.length > 0 ? (
                  completedSessions.map(s => (
                    <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                      <div className={styles.cardLeft}>
                        <div className={`${styles.typeIconBox} ${styles.bgGreenSoft}`}>
                          <FileText size={22} strokeWidth={2.2} />
                        </div>
                        <div className={styles.cardMainInfo}>
                          <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                          <p className={styles.subMeta}>
                            {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                          </p>
                          <div className={styles.detailsRow}>
                            <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.ended_at || s.scheduled_at)}</span>
                            <span>·</span>
                            <span>{s.duration_minutes} min</span>
                            <span>·</span>
                            <span>Gate {s.gate_score_threshold}%</span>
                          </div>
                        </div>
                      </div>

                      <div className={styles.middleStatsPanel}>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>{s.attended_count ?? 0} / {s.student_count || 0}</span>
                          <span className={styles.metricSub}>Attended</span>
                          <div className={styles.progressBarTrack}>
                            <div className={styles.progressBarFill} style={{ width: `${s.student_count ? Math.min(100, Math.round(((s.attended_count ?? 0) / s.student_count) * 100)) : 0}%` }} />
                          </div>
                        </div>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>{s.submissions_count ?? 0}</span>
                          <span className={styles.metricSub}>Submitted</span>
                        </div>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>{s.avg_score != null ? `${Math.round(s.avg_score)}%` : '—'}</span>
                          <span className={styles.metricSub}>Avg. Score</span>
                        </div>
                        <div className={styles.statCol}>
                          <span className={styles.statVal}>
                            {!s.room || /^vlab-[0-9a-f-]+$/i.test(s.room) ? 'Virtual Lab' : s.room}
                          </span>
                          <span className={styles.metricSub}>Venue</span>
                        </div>
                      </div>

                      <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                        <button
                          className={styles.outlineBtn}
                          onClick={() => setSelectedDrawerSession(s)}
                        >
                          <Eye size={13} /> View Summary
                        </button>
                        <button
                          className={styles.purpleOutlineBtn}
                          onClick={() => router.push('/instructor/grading')}
                        >
                          <Check size={13} /> Grade
                        </button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className={styles.emptyContainer}>
                    <div className={styles.emptyIconBox}>
                      <CheckCircle2 size={24} />
                    </div>
                    <h2 className={styles.emptyTitle}>No Completed Sessions</h2>
                    <p className={styles.emptyDesc}>Completed laboratory sessions will appear here once ended.</p>
                  </div>
                )}
              </>
            ) : activeTab === 'All Sessions' && completedSessions.length > 0 ? (
              <>
                <div className={styles.sectionHeader}>
                  <CheckCircle2 size={16} className={styles.greenCheckIcon} />
                  <span>Completed Sessions ({completedSessions.length})</span>
                </div>
                {completedSessions.map(s => (
                  <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                    <div className={styles.cardLeft}>
                      <div className={`${styles.typeIconBox} ${styles.bgGreenSoft}`}>
                        <FileText size={22} strokeWidth={2.2} />
                      </div>
                      <div className={styles.cardMainInfo}>
                        <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                        <p className={styles.subMeta}>
                          {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)}
                        </p>
                        <div className={styles.detailsRow}>
                          <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.ended_at || s.scheduled_at)}</span>
                          <span>·</span>
                          <span>{s.duration_minutes} min</span>
                          <span>·</span>
                          <span>Gate {s.gate_score_threshold}%</span>
                        </div>
                      </div>
                    </div>

                    <div className={styles.middleStatsPanel}>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>{s.attended_count ?? 0} / {s.student_count || 0}</span>
                        <span className={styles.metricSub}>Attended</span>
                        <div className={styles.progressBarTrack}>
                          <div className={styles.progressBarFill} style={{ width: `${s.student_count ? Math.min(100, Math.round(((s.attended_count ?? 0) / s.student_count) * 100)) : 0}%` }} />
                        </div>
                      </div>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>{s.submissions_count ?? 0}</span>
                        <span className={styles.metricSub}>Submitted</span>
                      </div>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>{s.avg_score != null ? `${Math.round(s.avg_score)}%` : '—'}</span>
                        <span className={styles.metricSub}>Avg. Score</span>
                      </div>
                      <div className={styles.statCol}>
                        <span className={styles.statVal}>
                          {!s.room || /^vlab-[0-9a-f-]+$/i.test(s.room) ? 'Virtual Lab' : s.room}
                        </span>
                        <span className={styles.metricSub}>Venue</span>
                      </div>
                    </div>

                    <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                      <button
                        className={styles.outlineBtn}
                        onClick={() => setSelectedDrawerSession(s)}
                      >
                        <Eye size={13} /> View Summary
                      </button>
                      <button
                        className={styles.purpleOutlineBtn}
                        onClick={() => router.push('/instructor/grading')}
                      >
                        <Check size={13} /> Grade
                      </button>
                    </div>
                  </div>
                ))}
              </>
            ) : null}

            {/* ── SECTION 4: ATTENTION / FLAGGED SESSIONS ── */}
            {activeTab === 'Attention' && attentionSessions.length > 0 && (
              <>
                <div className={styles.sectionHeader}>
                  <AlertTriangle size={16} style={{ color: '#dc2626' }} />
                  <span>Needs Attention ({attentionSessions.length})</span>
                </div>
                {attentionSessions.map(s => (
                  <div key={s.id} className={styles.sessionCard} onClick={() => setSelectedDrawerSession(s)}>
                    <div className={styles.cardLeft}>
                      <div className={`${styles.typeIconBox} ${styles.bgDangerSoft}`}>
                        <AlertTriangle size={20} strokeWidth={2.2} />
                      </div>
                      <div className={styles.cardMainInfo}>
                        <div className={styles.titleRow}>
                          <h2 className={styles.cardTitle}>{s.title || s.experiment_title}</h2>
                          <span className={styles.liveBadge} style={{ background: '#fee2e2', color: '#b91c1c' }}>
                            {s.attention_flags_count} Proctor Alert{(s.attention_flags_count ?? 0) === 1 ? '' : 's'}
                          </span>
                        </div>
                        <p className={styles.subMeta}>
                          {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)} · {s.status.toUpperCase()}
                        </p>
                        <div className={styles.detailsRow}>
                          <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.started_at || s.scheduled_at)}</span>
                          <span>·</span>
                          <span>{s.duration_minutes} min</span>
                        </div>
                      </div>
                    </div>
                    <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                      {(s.status === 'active' || (s.status as string) === 'live') ? (
                        <button className={styles.conductorBtn} onClick={() => router.push(`/instructor/sessions/${s.id}/live`)}>
                          Open Conductor <ArrowRight size={14} />
                        </button>
                      ) : (
                        <button className={styles.outlineBtn} onClick={() => setSelectedDrawerSession(s)}>
                          <Eye size={13} /> Review Flags
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </>
            )}

            {/* ── CANCELLED SESSIONS SECTION ── */}
            {(activeTab === 'All Sessions' || activeTab === 'Cancelled') && cancelledSessions.length > 0 && (
              <>
                <h2 className={styles.sectionHeading} style={{ color: '#64748b' }}>
                  <Ban size={16} /> Cancelled Sessions ({cancelledSessions.length})
                </h2>
                {cancelledSessions.map(s => (
                  <div
                    key={s.id}
                    className={styles.sessionCard}
                    style={{ opacity: 0.78 }}
                    onClick={() => setSelectedDrawerSession(s)}
                  >
                    <div className={styles.cardLeft}>
                      <div className={styles.cardInfo}>
                        <div className={styles.titleRow}>
                          <h3 className={styles.expTitle} style={{ textDecoration: 'line-through', color: '#475569' }}>
                            {s.title || s.experiment_title}
                          </h3>
                          <span className={styles.liveBadge} style={{ background: '#f1f5f9', color: '#475569', border: '1px solid #cbd5e1' }}>
                            Cancelled
                          </span>
                        </div>
                        <p className={styles.subMeta}>
                          {s.subject_name || 'General Lab'} · {formatSectionLabel(s.section_name)} · {s.title || s.experiment_title}
                        </p>
                        <div className={styles.detailsRow}>
                          <span className={styles.detailItem}><Clock size={13} /> {fullDateTime(s.scheduled_at)}</span>
                          <span>·</span>
                          <span>{s.duration_minutes} min</span>
                        </div>
                      </div>
                    </div>
                    <div className={styles.cardActions} onClick={e => e.stopPropagation()}>
                      <button className={styles.outlineBtn} onClick={() => setSelectedDrawerSession(s)}>
                        <Eye size={13} /> View Details
                      </button>
                    </div>
                  </div>
                ))}
              </>
            )}

            {/* ── EMPTY STATE FOR ALL SESSIONS, CANCELLED, OR ATTENTION ── */}
            {((activeTab === 'All Sessions' && liveSessions.length === 0 && upcomingSessions.length === 0 && completedSessions.length === 0 && cancelledSessions.length === 0) || (activeTab === 'Cancelled' && cancelledSessions.length === 0) || (activeTab === 'Attention' && attentionSessions.length === 0)) && (
              <div className={styles.emptyContainer}>
                <div className={styles.emptyIconBox}>
                  {activeTab === 'Attention' ? <AlertTriangle size={24} /> : <BookOpen size={24} />}
                </div>
                <h2 className={styles.emptyTitle}>
                  {activeTab === 'Attention' ? 'No Flagged Sessions' : 'No Sessions Found'}
                </h2>
                <p className={styles.emptyDesc}>
                  {activeTab === 'Attention'
                    ? 'There are currently no active sessions with proctoring or focus alerts.'
                    : searchQuery || sectionFilter !== 'all' || expFilter !== 'all' || statusFilter !== 'all'
                    ? 'No sessions match your filter criteria.'
                    : 'You have no laboratory sessions scheduled yet.'}
                </p>
                {searchQuery || sectionFilter !== 'all' || expFilter !== 'all' || statusFilter !== 'all' ? (
                  <button className={styles.clearBtn} onClick={clearFilters}>
                    Clear Filters
                  </button>
                ) : (
                  <button className={styles.scheduleBtn} onClick={() => router.push('/instructor/sessions/schedule')}>
                    <Plus size={16} /> Schedule Session
                  </button>
                )}
              </div>
            )}

          </div>
        )}

        {/* ═══ 6. SESSION DETAILS OVERVIEW DRAWER ═══ */}
        {selectedDrawerSession && (
          <div className={styles.drawerOverlay} onClick={() => setSelectedDrawerSession(null)}>
            <div className={styles.drawerContainer} onClick={e => e.stopPropagation()}>
              <div className={styles.drawerHeader}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6, flexWrap: 'wrap' }}>
                    <h2 className={styles.drawerTitle}>{selectedDrawerSession.experiment_title}</h2>
                    {selectedDrawerSession.status === 'active' && (
                      <span className={styles.liveBadge}><span className={styles.livePulse} /> LIVE</span>
                    )}
                    {selectedDrawerSession.status === 'scheduled' && <span className={styles.featPill}>UPCOMING</span>}
                    {selectedDrawerSession.status === 'ended' && <span className={styles.featPill} style={{ background: '#dcfce7', color: '#16a34a' }}>COMPLETED</span>}
                    {selectedDrawerSession.status === 'cancelled' && <span className={styles.featPill} style={{ background: '#fee2e2', color: '#dc2626' }}>CANCELLED</span>}
                  </div>
                  <p className={styles.drawerSub}>
                    {selectedDrawerSession.subject_name || 'General Lab'} · {formatSectionLabel(selectedDrawerSession.section_name)}
                  </p>
                </div>
                <button className={styles.closeBtn} onClick={() => setSelectedDrawerSession(null)}>
                  <X size={16} />
                </button>
              </div>

              <div className={styles.drawerBody}>
                {/* Section A: Session Configuration */}
                <div className={styles.drawerCardBlock}>
                  <h4 className={styles.drawerBlockTitle}><BookOpen size={14} /> Session Configuration Overview</h4>
                  <div className={styles.detailGrid}>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Scheduled Date & Time</span>
                      <span className={styles.tileValue}>{fullDateTime(selectedDrawerSession.scheduled_at)}</span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Duration</span>
                      <span className={styles.tileValue}>{selectedDrawerSession.duration_minutes} Minutes</span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Gate Score Threshold</span>
                      <span className={styles.tileValue}>{selectedDrawerSession.gate_score_threshold}% (Informational)</span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Late Join Window</span>
                      <span className={styles.tileValue}>{selectedDrawerSession.late_join_window_min} Minutes</span>
                    </div>
                  </div>
                </div>

                {/* Section B: Proctored Security Controls */}
                <div className={styles.drawerCardBlock}>
                  <h4 className={styles.drawerBlockTitle}><Shield size={14} /> Security & Environment Rules</h4>
                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 4 }}>
                    {selectedDrawerSession.lockdown_enabled ? (
                      <span className={styles.featPill} style={{ background: '#fee2e2', color: '#dc2626' }}><Lock size={12} /> Browser Lockdown Active</span>
                    ) : (
                      <span className={styles.featPill} style={{ background: '#f3f4f6' }}>Standard Browser</span>
                    )}

                    {selectedDrawerSession.focus_ml_enabled ? (
                      <span className={styles.featPill} style={{ background: 'var(--primary-tint)', color: 'var(--primary)' }}><BrainCircuit size={12} /> AI Focus Monitoring Active</span>
                    ) : (
                      <span className={styles.featPill} style={{ background: '#f3f4f6' }}>Focus ML Off</span>
                    )}

                    {selectedDrawerSession.catchup_enabled && (
                      <span className={styles.featPill} style={{ background: '#fef3c7', color: '#b45309' }}><RotateCcw size={12} /> Catch-up Lab Allowed</span>
                    )}
                  </div>
                </div>

                {/* Section C: Live / Post-Session Telemetry */}
                <div className={styles.drawerCardBlock}>
                  <h4 className={styles.drawerBlockTitle}><Activity size={14} /> Session Performance Telemetry</h4>
                  <div className={styles.detailGrid}>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Enrolled Headcount</span>
                      <span className={styles.tileValue}>{selectedDrawerSession.student_count || 0} Students</span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Attendance</span>
                      <span className={styles.tileValue}>
                        {selectedDrawerSession.attended_count ?? 0} / {selectedDrawerSession.student_count || 0} Attended
                        {selectedDrawerSession.student_count ? ` (${Math.round(((selectedDrawerSession.attended_count ?? 0) / selectedDrawerSession.student_count) * 100)}%)` : ''}
                      </span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Code Submissions</span>
                      <span className={styles.tileValue}>{selectedDrawerSession.submissions_count ?? 0} Final Submissions</span>
                    </div>
                    <div className={styles.detailTile}>
                      <span className={styles.tileLabel}>Class Average Score</span>
                      <span className={styles.tileValue}>
                        {selectedDrawerSession.avg_score != null ? `${Math.round(selectedDrawerSession.avg_score)}%` : '—'}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Section D: Operational Actions */}
                <div className={styles.actionRow} style={{ marginTop: 'auto', borderTop: 'none' }}>
                  {selectedDrawerSession.status === 'active' && (
                    <button
                      className={styles.conductorBtn}
                      style={{ width: '100%', justifyContent: 'center' }}
                      onClick={() => router.push(`/instructor/sessions/${selectedDrawerSession.id}/live`)}
                    >
                      Launch Conductor Dashboard <ArrowRight size={16} />
                    </button>
                  )}
                  {selectedDrawerSession.status === 'scheduled' && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, width: '100%' }}>
                      <button
                        className={styles.conductorBtn}
                        style={{ width: '100%', justifyContent: 'center' }}
                        onClick={() => {
                          setSelectedDrawerSession(null);
                          openEditModal(selectedDrawerSession);
                        }}
                      >
                        <Edit3 size={16} /> Edit Full Session Configuration
                      </button>
                      <div style={{ display: 'flex', gap: 8, width: '100%' }}>
                        <button
                          type="button"
                          className={styles.purpleOutlineBtn}
                          style={{ flex: 1, justifyContent: 'center', borderColor: '#f59e0b', color: '#b45309' }}
                          onClick={() => handleCancelSession(selectedDrawerSession)}
                        >
                          <Ban size={15} /> Cancel Session
                        </button>
                        <button
                          type="button"
                          className={styles.purpleOutlineBtn}
                          style={{ flex: 1, justifyContent: 'center', borderColor: '#ef4444', color: '#dc2626' }}
                          onClick={() => handleDeleteSession(selectedDrawerSession)}
                        >
                          <Trash2 size={15} /> Delete
                        </button>
                      </div>
                    </div>
                  )}
                  {selectedDrawerSession.status === 'ended' && (
                    <button
                      className={styles.purpleOutlineBtn}
                      style={{ width: '100%', justifyContent: 'center' }}
                      onClick={() => router.push('/instructor/grading')}
                    >
                      <Check size={16} /> Grade Submissions & Reports
                    </button>
                  )}
                  {selectedDrawerSession.status === 'cancelled' && (
                    <button
                      type="button"
                      className={styles.endBtn}
                      style={{ width: '100%', justifyContent: 'center' }}
                      disabled={busyId === selectedDrawerSession.id}
                      onClick={() => handleDeleteSession(selectedDrawerSession)}
                    >
                      <Trash2 size={15} /> Delete Cancelled Session
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ═══ 9. FULL SECTIONED EDIT SESSION MODAL ═══ */}
        {editSession && (
          <div className={styles.modalOverlay} onClick={() => { setEditSession(null); setEditConflict(null); }}>
            <div className={styles.modalCard} onClick={e => e.stopPropagation()} style={{ maxWidth: 640 }}>
              <div className={styles.modalHeader}>
                <div>
                  <h2 className={styles.modalTitle}>Session Configuration</h2>
                  <p style={{ fontSize: 13, color: '#64748b', margin: '2px 0 0 0' }}>
                    Configure assessment, monitoring, and attendance rules for {editSession.experiment_title}
                  </p>
                </div>
                <button className={styles.closeBtn} onClick={() => { setEditSession(null); setEditConflict(null); }}><X size={16} /></button>
              </div>

              {/* 4 Multi-section Tabs */}
              <div className={styles.modalTabsNav}>
                <button
                  className={`${styles.modalTabBtn} ${activeEditTab === 'basic' ? styles.modalTabActive : ''}`}
                  onClick={() => setActiveEditTab('basic')}
                >
                  <BookOpen size={14} /> 1. Session Setup
                </button>
                <button
                  className={`${styles.modalTabBtn} ${activeEditTab === 'assessment' ? styles.modalTabActive : ''}`}
                  onClick={() => setActiveEditTab('assessment')}
                >
                  <Award size={14} /> 2. Assessment
                </button>
                <button
                  className={`${styles.modalTabBtn} ${activeEditTab === 'monitoring' ? styles.modalTabActive : ''}`}
                  onClick={() => setActiveEditTab('monitoring')}
                >
                  <Shield size={14} /> 3. Monitoring
                </button>
                <button
                  className={`${styles.modalTabBtn} ${activeEditTab === 'attendance' ? styles.modalTabActive : ''}`}
                  onClick={() => setActiveEditTab('attendance')}
                >
                  <Clock size={14} /> 4. Attendance
                </button>
              </div>

              {/* Tab 1: Basic Session Setup */}
              {activeEditTab === 'basic' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Session Title</label>
                    <input
                      type="text"
                      className={styles.input}
                      value={editTitle}
                      onChange={e => setEditTitle(e.target.value)}
                      placeholder="e.g. Python Fundamentals — Quiz Lab"
                    />
                  </div>

                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Attached Experiment</label>
                    <select
                      className={styles.select}
                      value={editExpId}
                      onChange={e => setEditExpId(e.target.value)}
                    >
                      <option value="">Choose experiment from library...</option>
                      {experiments.map(e => (
                        <option key={e.id} value={e.id}>
                          {e.title} {e.is_published ? '' : '(Draft)'}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className={styles.formRow}>
                    <div className={styles.formGroup}>
                      <label className={styles.formLabel}>Scheduled Date & Time</label>
                      <input
                        type="datetime-local"
                        className={styles.input}
                        value={editScheduledAt}
                        onChange={e => { setEditScheduledAt(e.target.value); setEditConflict(null); }}
                      />
                    </div>

                    <div className={styles.formGroup}>
                      <label className={styles.formLabel}>Duration (minutes)</label>
                      <input
                        type="number"
                        className={styles.input}
                        value={editDuration}
                        onChange={e => { setEditDuration(Number(e.target.value)); setEditConflict(null); }}
                        min={15}
                        max={300}
                      />
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 2: Assessment & Submission Rules */}
              {activeEditTab === 'assessment' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Pre-Lab Quiz Gate Score Threshold (%)</label>
                    <input
                      type="number"
                      className={styles.input}
                      value={editGate}
                      onChange={e => setEditGate(Number(e.target.value))}
                      min={0}
                      max={100}
                    />
                    <span style={{ fontSize: 12, color: '#64748b' }}>
                      Informational only — shown to students before joining, never blocks entry.
                    </span>
                  </div>

                  <div style={{ padding: '12px 14px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 12.5, color: '#475569' }}>
                    Automated test-case evaluation and Viva Voce rules are configured per experiment inside the Experiment Studio.
                  </div>
                </div>
              )}

              {/* Tab 3: Security & Monitoring (all 6 persisted ProctorPolicy toggles) */}
              {activeEditTab === 'monitoring' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div className={styles.checkboxGroup}>
                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editLockdown}
                        onChange={e => {
                          const v = e.target.checked;
                          setEditLockdown(v);
                          setEditProctor(p => ({ ...p, lockdown_fullscreen: v }));
                        }}
                      />
                      Lockdown Fullscreen Mode (Require fullscreen during lab)
                    </label>

                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editProctor.block_copy_paste}
                        onChange={e => setEditProctor(p => ({ ...p, block_copy_paste: e.target.checked }))}
                      />
                      Block Copy / Paste (Log and block clipboard actions)
                    </label>

                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editProctor.block_tab_switch}
                        onChange={e => setEditProctor(p => ({ ...p, block_tab_switch: e.target.checked }))}
                      />
                      Block Tab Switch (Raise proctor alerts on window blur)
                    </label>

                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editProctor.plagiarism_scan}
                        onChange={e => setEditProctor(p => ({ ...p, plagiarism_scan: e.target.checked }))}
                      />
                      Plagiarism Scan (Run post-session similarity analysis)
                    </label>

                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editFocus}
                        onChange={e => {
                          const v = e.target.checked;
                          setEditFocus(v);
                          setEditProctor(p => ({ ...p, focus_ml: v }));
                        }}
                      />
                      AI Focus Score & ML Behavioral Monitoring
                    </label>

                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editProctor.webcam_required}
                        onChange={e => setEditProctor(p => ({ ...p, webcam_required: e.target.checked }))}
                      />
                      Webcam Required (Require camera feed verification)
                    </label>
                  </div>
                </div>
              )}

              {/* Tab 4: Attendance & Catch-Up */}
              {activeEditTab === 'attendance' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <div className={styles.formGroup}>
                    <label className={styles.formLabel}>Late Join Grace Window (minutes)</label>
                    <input
                      type="number"
                      className={styles.input}
                      value={editLateJoin}
                      onChange={e => setEditLateJoin(Number(e.target.value))}
                      min={0}
                      max={60}
                    />
                    <span style={{ fontSize: 12, color: '#64748b' }}>
                      Students joining after this duration will be automatically marked &apos;Late&apos;.
                    </span>
                  </div>

                  <div className={styles.checkboxGroup}>
                    <label className={styles.checkboxLabel}>
                      <input
                        type="checkbox"
                        className={styles.checkbox}
                        checked={editCatchup}
                        onChange={e => setEditCatchup(e.target.checked)}
                      />
                      Allow Asynchronous Catch-Up Session Access
                    </label>
                    {editCatchup && (
                      <div className={styles.formGroup} style={{ marginTop: 6 }}>
                        <label className={styles.formLabel}>Catch-Up Deadline</label>
                        <input
                          type="datetime-local"
                          className={styles.input}
                          value={editCatchupDeadline}
                          onChange={e => setEditCatchupDeadline(e.target.value)}
                        />
                        <span style={{ fontSize: 12, color: '#64748b' }}>
                          Missed students can complete the lab asynchronously until this date and time.
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* 409 Schedule Overlap Conflict Banner */}
              {editConflict && (
                <div className={styles.conflictBanner} role="alert">
                  <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8, flex: 1 }}>
                    <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                    <span>{editConflict}</span>
                  </div>
                  <button
                    type="button"
                    className={styles.retryBtn}
                    style={{ borderColor: '#f59e0b', color: '#92400e' }}
                    disabled={savingEdit}
                    onClick={() => saveEditSession(true)}
                  >
                    Save Anyway
                  </button>
                </div>
              )}

              {/* Action Buttons */}
              <div className={styles.actionRow}>
                <button className={styles.outlineBtn} onClick={() => { setEditSession(null); setEditConflict(null); }}>Cancel</button>
                <button className={styles.conductorBtn} onClick={() => saveEditSession(false)} disabled={savingEdit}>
                  <Save size={14} /> {savingEdit ? 'Saving...' : 'Save Configuration'}
                </button>
              </div>
            </div>
          </div>
        )}

      </div>
    </InstructorShell>
  );
}

export default function SessionsPage() {
  return (
    <Suspense fallback={<div style={{ padding: 24, color: '#64748b' }}>Loading sessions…</div>}>
      <SessionsPageContent />
    </Suspense>
  );
}
