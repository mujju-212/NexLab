'use client';
import Cookies from 'js-cookie';

const safeUrl = (value: string): string => {
  const url = (value || '').trim();
  if (!url) return '';
  const lower = url.toLowerCase();
  if (lower.includes('%2e%2e') || lower.includes('%5c')) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.startsWith('/\\') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';
import { toast } from '@/components/ui/toast';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  consumePendingOpen,
  setCopilotDisplayMode,
  setCopilotSidebarWidth,
  triggerStudioRefresh,
  useCopilotContextStore,
} from '@/lib/copilot-context';
import { useVoiceInput } from '@/hooks/useVoiceInput';
import { Eye, Layers, Mic, MicOff, PanelRight, Square, Wrench } from 'lucide-react';
import {
  Sparkles,
  Bot,
  Send,
  X,
  Maximize2,
  Minimize2,
  History,
  FileText,
  Globe,
  Upload,
  Check,
  Copy,
  CheckCircle2,
  AlertCircle,
  Shield,
  Loader2,
  Trash2,
  Calendar,
  UserPlus,
  Users,
  Building2,
  BookOpen,
  Plus,
  ExternalLink,
  Pin,
  PinOff,
  Pencil,
  ShieldCheck,
  Clock,
  Download,
  Code2,
  GraduationCap,
  TrendingUp,
  FlaskConical,
  Lock,
  MessageSquare,
  Zap,
  Brain,
  ThumbsUp,
  ThumbsDown,
  Image as ImageIcon,
  PlayCircle,
} from 'lucide-react';
import {
  aiService,
  type HarnessChatSession,
  type HarnessChatMessage,
  type HarnessDocument,
  type HarnessMemory,
  type HarnessNudge,
  type HarnessAsyncJob,
  type HarnessGeneratedDoc,
} from '@/services/ai.service';
import { useAuthStore } from '@/store/auth-store';
import { apiClient } from '@/services/api-client';
import styles from './copilot.module.css';
import { AgentRichMessage, PendingActionBody, SourceCitationPills } from './AgentRichBlocks';

/* ── Rich Action Configuration Map ── */
interface ActionMeta {
  label: string;
  badge: string;
  icon: React.ReactNode;
}

const ACTION_CONFIG: Record<string, ActionMeta> = {
  assign_subject_to_section: {
    label: 'Assign Subject to Section',
    badge: 'Curriculum',
    icon: <BookOpen size={15} color="#7c3aed" />,
  },
  update_user_token_quota: {
    label: 'Update User AI Token Quota',
    badge: 'AI Limits',
    icon: <Sparkles size={15} color="#059669" />,
  },
  update_ai_governance: {
    label: 'Update AI Governance Policy',
    badge: 'Governance',
    icon: <ShieldCheck size={15} color="#d97706" />,
  },
  institution_bulk_import_users_confirmed: {
    label: 'Bulk Import Cleaned Users',
    badge: 'Bulk Import',
    icon: <UserPlus size={15} color="#7c3aed" />,
  },
  platform_admin_safe_tenant_lifecycle: {
    label: 'Tenant Lifecycle Action',
    badge: 'Platform Ops',
    icon: <Shield size={15} color="#dc2626" />,
  },
  platform_admin_targeted_announcement: {
    label: 'Targeted Platform Announcement',
    badge: 'Broadcast',
    icon: <Sparkles size={15} color="#7c3aed" />,
  },
  platform_admin_billing_and_subscriptions: {
    label: 'Plan Upgrade Decision',
    badge: 'Billing',
    icon: <CheckCircle2 size={15} color="#059669" />,
  },
  platform_admin_manage_docker_envs: {
    label: 'Docker Environment Approval',
    badge: 'Runtime',
    icon: <Zap size={15} color="#7c3aed" />,
  },
  reschedule_or_cancel_session: {
    label: 'Reschedule / Cancel Lab Session',
    badge: 'Timetable',
    icon: <Clock size={15} color="#ea580c" />,
  },
  schedule_lab_session: {
    label: 'Book Lab Session',
    badge: 'Timetable',
    icon: <Calendar size={15} color="#7c3aed" />,
  },
  create_user: {
    label: 'Create User Account',
    badge: 'Identity',
    icon: <UserPlus size={15} color="#7c3aed" />,
  },
  update_user_status: {
    label: 'Update User Status / Role',
    badge: 'Identity',
    icon: <Users size={15} color="#6d28d9" />,
  },
  create_academic_department: {
    label: 'Create Academic Department',
    badge: 'Structure',
    icon: <Building2 size={15} color="#0891b2" />,
  },
  create_academic_section: {
    label: 'Create Academic Section',
    badge: 'Structure',
    icon: <Building2 size={15} color="#0891b2" />,
  },
  broadcast_announcement: {
    label: 'Broadcast Announcement',
    badge: 'Broadcast',
    icon: <Sparkles size={15} color="#9333ea" />,
  },
  draft_announcement: {
    label: 'Broadcast Announcement',
    badge: 'Broadcast',
    icon: <Sparkles size={15} color="#9333ea" />,
  },
  instructor_create_experiment: {
    label: 'Create Lab Experiment',
    badge: 'Experiment Authoring',
    icon: <FlaskConical size={15} color="#7c3aed" />,
  },
  instructor_add_test_cases: {
    label: 'Attach AI-Generated Test Cases',
    badge: 'Test Suite',
    icon: <Code2 size={15} color="#059669" />,
  },
  instructor_create_quiz_module: {
    label: 'Create Pre-Lab Quiz Module',
    badge: 'Assessment',
    icon: <BookOpen size={15} color="#7c3aed" />,
  },
  instructor_create_checkpoints: {
    label: 'Configure SPARK Checkpoints',
    badge: 'SPARK Pacing',
    icon: <TrendingUp size={15} color="#7c3aed" />,
  },
  instructor_live_session_control: {
    label: 'Live Session Conductor Control',
    badge: 'Live Classroom',
    icon: <Clock size={15} color="#ea580c" />,
  },
  instructor_bulk_autograde: {
    label: 'Bulk Auto-Grade Experiment Submissions',
    badge: 'Grading',
    icon: <GraduationCap size={15} color="#059669" />,
  },
  instructor_grant_extension: {
    label: 'Grant Student Deadline Extension',
    badge: 'Relief',
    icon: <Calendar size={15} color="#0891b2" />,
  },
  instructor_log_intervention: {
    label: 'Record At-Risk Student Intervention',
    badge: 'Mentoring',
    icon: <Users size={15} color="#9333ea" />,
  },
  admin_create_academic_year: {
    label: 'Create Academic Year',
    badge: 'Academic Setup',
    icon: <Calendar size={15} color="#7c3aed" />,
  },
  admin_create_batch: {
    label: 'Create Student Batch',
    badge: 'Academic Setup',
    icon: <Users size={15} color="#7c3aed" />,
  },
  admin_create_subject: {
    label: 'Create Curriculum Subject',
    badge: 'Catalog',
    icon: <BookOpen size={15} color="#059669" />,
  },
  admin_bulk_enroll_students: {
    label: 'Bulk Enroll Students into Section',
    badge: 'Enrollment',
    icon: <UserPlus size={15} color="#6d28d9" />,
  },
  admin_force_logout: {
    label: 'Force Revoke Active JWT Sessions',
    badge: 'Security',
    icon: <ShieldCheck size={15} color="#dc2626" />,
  },
  platform_provision_institution: {
    label: 'Provision New Institution Tenant',
    badge: 'Multi-Tenant',
    icon: <Building2 size={15} color="#7c3aed" />,
  },
  platform_update_tenant: {
    label: 'Update Institution Plan & Seat Cap',
    badge: 'Subscription',
    icon: <Building2 size={15} color="#059669" />,
  },
  platform_update_config: {
    label: 'Update Platform Configuration',
    badge: 'Platform Governance',
    icon: <ShieldCheck size={15} color="#dc2626" />,
  },
};

/* ── Role-Specific Branding & Prompt Suggestions ── */
interface RoleHarnessConfig {
  title: string;
  badgeText: string;
  launcherLabel: string;
  supportsAgentMode: boolean;
  socraticProtected: boolean;
  chatSubtitle: string;
  agentSubtitle: string;
  emptyChatTitle: string;
  emptyChatSub: string;
  emptyAgentTitle: string;
  emptyAgentSub: string;
  chatPlaceholder: string;
  agentPlaceholder: string;
  chatSuggestions: Array<{ icon: React.ReactNode; text: string }>;
  agentSuggestions: Array<{ icon: React.ReactNode; text: string }>;
}

const ROLE_CONFIGS: Record<string, RoleHarnessConfig> = {
  student: {
    title: 'NexLab Socratic AI',
    badgeText: 'Socratic Tutor',
    launcherLabel: 'Ask Socratic Tutor',
    supportsAgentMode: false,
    socraticProtected: true,
    chatSubtitle: '3-Level Hints · Code & Error Help · Self-Analytics',
    agentSubtitle: 'Study Sheet & Practice Builder',
    emptyChatTitle: 'Your Socratic Lab Tutor & Study Companion',
    emptyChatSub:
      'Get progressive hints without spoiling solutions, understand compiler errors, check your grades/attendance/SPARK score, or generate study sheets.',
    emptyAgentTitle: 'Study Sheet & Revision Generator',
    emptyAgentSub: 'Generate downloadable study sheets, flashcards, and practice recommendations.',
    chatPlaceholder: 'Ask for a hint, explain an error, or check grades...',
    agentPlaceholder: 'Generate a study sheet or practice plan...',
    chatSuggestions: [
      { icon: <Code2 size={13} />, text: 'Give me a Level 1 Socratic hint for my current lab code' },
      { icon: <Sparkles size={13} />, text: '/collection Build a 5-problem practice playlist in my account for my weakest topics' },
      { icon: <BookOpen size={13} />, text: '/playground Create a saved Python playground workspace for Two Pointers & Sliding Window' },
      { icon: <FileText size={13} />, text: '/studyplan Enroll me in a study plan and generate a 7-day revision sheet & flashcards' },
    ],
    agentSuggestions: [],
  },
  platform_user: {
    title: 'NexLab Coding Coach',
    badgeText: 'Self-Learner AI',
    launcherLabel: 'Ask AI Coach',
    supportsAgentMode: false,
    socraticProtected: true,
    chatSubtitle: 'Socratic Practice Coach · Skill Gaps · Study Plans',
    agentSubtitle: 'Study Plan Generator',
    emptyChatTitle: 'Your Personal Socratic Coding Coach',
    emptyChatSub:
      'Analyze your practice submissions, diagnose weak algorithm topics, get progressive hints without spoilers, and build custom study plans.',
    emptyAgentTitle: 'Personalized Study Plan Builder',
    emptyAgentSub: 'Create multi-day coding roadmaps and cheat sheets.',
    chatPlaceholder: 'Ask for a Socratic hint or 7-day study plan...',
    agentPlaceholder: 'Generate a study plan...',
    chatSuggestions: [
      { icon: <Sparkles size={13} />, text: '/collection Build a custom 5-problem playlist & bookmarks for my weakest topics' },
      { icon: <Code2 size={13} />, text: '/playground Create a saved Python playground session for Dynamic Programming' },
      { icon: <Calendar size={13} />, text: '/studyplan Enroll me in a study plan and build a 7-day coding roadmap' },
      { icon: <TrendingUp size={13} />, text: 'Show my solved practice stats, XP, and weakest algorithm topics' },
    ],
    agentSuggestions: [],
  },
  instructor: {
    title: 'NexLab Teaching Copilot',
    badgeText: 'v2.0 Instructor',
    launcherLabel: 'Teaching Copilot',
    supportsAgentMode: true,
    socraticProtected: false,
    chatSubtitle: 'Section Analytics · Error Clustering · At-Risk Detection',
    agentSubtitle: 'Experiment Authoring · Section Reports',
    emptyChatTitle: 'Section-Scoped Teaching & Lab Intelligence',
    emptyChatSub:
      'Analyze grades and attendance across your assigned sections, cluster common student code errors, identify at-risk students, or export reports.',
    emptyAgentTitle: 'Autonomous Experiment Authoring & Actions',
    emptyAgentSub: 'Propose and create new lab experiments with starter code or export section gradebooks.',
    chatPlaceholder: 'Ask about sections, errors, or lab content...',
    agentPlaceholder: 'e.g. "Create a Python BST experiment with 5 tests"...',
    chatSuggestions: [
      { icon: <FlaskConical size={13} />, text: '/experiment Create a complete experiment on "Binary Search Tree Operations" with interactive HTML visualizer, quiz, viva, test cases & SPARK checkpoints' },
      { icon: <BookOpen size={13} />, text: '/exam Create and publish a 45-minute mixed MCQ + Coding exam for my subject' },
      { icon: <GraduationCap size={13} />, text: '/autograde Auto-grade and publish all student submissions for my latest experiment' },
      { icon: <TrendingUp size={13} />, text: 'Show grade, attendance, and common submission error clusters across my sections' },
    ],
    agentSuggestions: [
      { icon: <FlaskConical size={13} />, text: '/experiment Build a complete experiment on "Stack & Queue Visualizer" with interactive HTML simulation, quiz, viva, test cases & checkpoints' },
      { icon: <Code2 size={13} />, text: 'Add an interactive HTML simulation block to my latest experiment and republish' },
      { icon: <BookOpen size={13} />, text: '/exam Create a 45-minute Mid-Sem Exam with 3 MCQs and 1 coding question' },
      { icon: <GraduationCap size={13} />, text: '/autograde Auto-grade all submissions for my latest experiment and grant a 3-day extension to struggling students' },
    ],
  },
  institution_admin: {
    title: 'NexLab AI Copilot',
    badgeText: 'v2.0 Admin',
    launcherLabel: 'Ask AI Copilot',
    supportsAgentMode: true,
    socraticProtected: false,
    chatSubtitle: '7-Domain Analytics · RAG Docs · Web Search',
    agentSubtitle: 'Autonomous Scheduling, Provisioning & Governance',
    emptyChatTitle: 'Ask Anything Across Your Institution',
    emptyChatSub:
      'Instant answers on sessions, instructor timetables, 7-domain analytics (Grades, Attendance, SPARK, AI Usage), or uploaded documents.',
    emptyAgentTitle: 'Autonomous Action Execution',
    emptyAgentSub:
      'Schedule lab sessions, create students/instructors, update token quotas, configure departments, and broadcast announcements.',
    chatPlaceholder: "Ask about sessions, analytics, or AI usage...",
    agentPlaceholder: 'e.g. "Schedule Python Lab tomorrow 10am"...',
    chatSuggestions: [
      { icon: <Sparkles size={13} />, text: '/setup Set up 2026-2027 CSE Department, CSE 2nd Year Batch, Sections A & B, Data Structures Lab, assign instructor, enroll students & schedule 8 weeks of sessions' },
      { icon: <Calendar size={13} />, text: '/schedule Create a recurring Tue/Thu 10:00 AM timetable for Section A across 8 weeks' },
      { icon: <TrendingUp size={13} />, text: 'Audit our academic catalog for unassigned subjects and show 7-domain analytics' },
      { icon: <FileText size={13} />, text: '/report Generate a NAAC/NBA Course Outcome attainment report in CSV' },
    ],
    agentSuggestions: [
      { icon: <Sparkles size={13} />, text: '/setup Execute full setup: CSE Dept, 2nd Year Batch, Sections A & B, Data Structures & OS Labs, enroll students & generate weekly sessions' },
      { icon: <Building2 size={13} />, text: 'Create a new subject "Compiler Design Lab" (code CS304L) and assign it to Section A' },
      { icon: <UserPlus size={13} />, text: 'Create a new instructor Dr. Vikram Nair (vikram@campus.edu) in CSE and assign to Section B' },
      { icon: <Calendar size={13} />, text: '/schedule Schedule weekly Tue/Thu 10 AM lab sessions for Section A for the next 8 weeks' },
    ],
  },
  admin: {
    title: 'NexLab Platform Copilot',
    badgeText: 'Super Admin',
    launcherLabel: 'Platform Copilot',
    supportsAgentMode: true,
    socraticProtected: false,
    chatSubtitle: 'Cross-Tenant Telemetry · Global AI Usage · Health',
    agentSubtitle: 'Global PlatformConfig & Tenant Governance',
    emptyChatTitle: 'Cross-Tenant Platform Operations',
    emptyChatSub: 'Inspect all institutions, active users by role, global AI token burn, and platform flags.',
    emptyAgentTitle: 'Platform Governance Actions',
    emptyAgentSub: 'Propose and confirm updates to global PlatformConfig settings.',
    chatPlaceholder: 'Ask about institutions, AI usage, or settings...',
    agentPlaceholder: 'e.g. "Update platform config ai_hints_enabled"...',
    chatSuggestions: [
      { icon: <Building2 size={13} />, text: 'Show global platform overview, user counts by role, and today’s AI token usage' },
      { icon: <Users size={13} />, text: 'List all institutions on the platform with their plan and user count' },
    ],
    agentSuggestions: [
      { icon: <ShieldCheck size={13} />, text: 'Propose updating PlatformConfig key ai_hints_enabled to true' },
    ],
  },
};

export interface AgentChatPanelProps {
  roleOverride?: string;
  pageContext?: Record<string, any>;
  hideLauncher?: boolean;
}

export default function AgentChatPanel({ roleOverride, pageContext, hideLauncher = false }: AgentChatPanelProps = {}) {
  const pathname = usePathname();
  const { user } = useAuthStore();

  // Resolve effective role from prop -> authStore -> URL path
  const effectiveRole = useMemo(() => {
    if (roleOverride) return roleOverride === 'platform_admin' ? 'admin' : roleOverride;
    if (user?.role) return user.role === 'platform_admin' ? 'admin' : user.role;
    if (pathname?.startsWith('/student')) return 'student';
    if (pathname?.startsWith('/practice')) return 'platform_user';
    if (pathname?.startsWith('/instructor')) return 'instructor';
    if (pathname?.startsWith('/admin')) return 'admin';
    return 'institution_admin';
  }, [roleOverride, user?.role, pathname]);

  const roleCfg = ROLE_CONFIGS[effectiveRole] || ROLE_CONFIGS.institution_admin;

  const [open, setOpen] = useState(false);
  const [aiQuota, setAiQuota] = useState<{
    plan_key?: string;
    tier_label: string;
    has_pro: boolean;
    ai_calls_used_today: number;
    ai_calls_daily_limit: number;
    ai_calls_remaining_today: number;
  } | null>(null);
  const [isExpanded, setIsExpanded] = useState(false);
  const [mode, setMode] = useState<'chat' | 'agent'>('chat');

  // Ensure student / platform_user stay in 'chat' mode
  useEffect(() => {
    if (!roleCfg.supportsAgentMode && mode !== 'chat') {
      setMode('chat');
    }
  }, [roleCfg.supportsAgentMode, mode]);

  // Conversation Threads & Messages
  const [sessions, setSessions] = useState<HarnessChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [showHistorySidebar, setShowHistorySidebar] = useState(false);
  const [messages, setMessages] = useState<HarnessChatMessage[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);

  // Session memory per mode so Knowledge & Analytics and Agent & Action Mode don't collide
  const activeSessionByMode = useRef<{ chat: string | null; agent: string | null }>({
    chat: null,
    agent: null,
  });
  const [historyFilter, setHistoryFilter] = useState<'all' | 'chat' | 'agent'>('all');

  // Composer State
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [webSearch, setWebSearch] = useState(false);
  const [thinkingPhase, setThinkingPhase] = useState(0);

  // Phase 4: VS Code-style Docked/Hover/Float state, Screen-Awareness, Live SSE & Voice
  const copilotStore = useCopilotContextStore();
  const displayMode = copilotStore.displayMode;
  const sidebarWidth = copilotStore.sidebarWidth;
  const voice = useVoiceInput();
  const [isResizing, setIsResizing] = useState(false);
  const [livePlanSteps, setLivePlanSteps] = useState<Array<{ id: string; title: string; status: string }>>([]);
  const [liveTools, setLiveTools] = useState<Array<{ id: string; tool: string; label: string; status: string; summary?: string; duration_ms?: number }>>([]);
  const [streamingText, setStreamingText] = useState('');
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const abortCtrlRef = useRef<AbortController | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const resizeCleanupRef = useRef<(() => void) | null>(null);
  const attachedImagesRef = useRef<Array<{ filename: string; mime_type: string; data_url: string }>>([]);

  useEffect(() => {
    return () => {
      try {
        abortCtrlRef.current?.abort();
      } catch {
        /* ignore */
      }
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
      if (resizeCleanupRef.current) {
        resizeCleanupRef.current();
        resizeCleanupRef.current = null;
      }
    };
  }, []);

  // Sync docked sidebar width CSS custom property so the main app shifts smoothly like VS Code
  useEffect(() => {
    if (typeof document === 'undefined' || typeof window === 'undefined') return;
    const apply = () => {
      const isDesktop = window.innerWidth >= 1024;
      const isDockedOpen = open && displayMode === 'docked' && !isExpanded && isDesktop;
      document.documentElement.setAttribute('data-copilot-docked', isDockedOpen ? 'true' : 'false');
      document.documentElement.style.setProperty('--copilot-docked-width', isDockedOpen ? `${sidebarWidth}px` : '0px');
      document.body.style.paddingRight = isDockedOpen ? `${sidebarWidth}px` : '';
      document.body.style.transition = 'padding-right 0.2s cubic-bezier(0.16, 1, 0.3, 1)';
      window.dispatchEvent(new CustomEvent('nexlab:copilot-state', { detail: { open: isDockedOpen, width: sidebarWidth } }));
    };
    apply();
    window.addEventListener('resize', apply);
    return () => {
      window.removeEventListener('resize', apply);
      document.documentElement.setAttribute('data-copilot-docked', 'false');
      document.documentElement.style.setProperty('--copilot-docked-width', '0px');
      document.body.style.paddingRight = '';
      window.dispatchEvent(new CustomEvent('nexlab:copilot-state', { detail: { open: false, width: 0 } }));
    };
  }, [open, displayMode, sidebarWidth, isExpanded]);

  // Listen for external openCopilotWithPrompt() calls (e.g. from ContentStudio toolbar)
  useEffect(() => {
    if (!copilotStore.pendingOpen) return;
    const req = copilotStore.pendingOpen;
    setOpen(true);
    if (req.mode && (req.mode === 'chat' || roleCfg.supportsAgentMode)) {
      setMode(req.mode);
    }
    if (req.prompt) {
      setInput(req.prompt);
    }
    consumePendingOpen();
  }, [copilotStore.pendingOpen, roleCfg.supportsAgentMode]);

  // 4px left-edge drag resize handler for Docked mode
  const startResize = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    if (resizeCleanupRef.current) {
      resizeCleanupRef.current();
    }
    setIsResizing(true);
    const onMove = (ev: MouseEvent) => {
      const nextW = window.innerWidth - ev.clientX;
      setCopilotSidebarWidth(nextW);
    };
    const onUp = () => {
      setIsResizing(false);
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      resizeCleanupRef.current = null;
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    resizeCleanupRef.current = onUp;
  }, []);

  const stopGeneration = useCallback(() => {
    try {
      abortCtrlRef.current?.abort();
    } catch {
      /* ignore */
    }
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (activeRunId) {
      aiService.cancelHarnessRun(activeRunId).catch(() => {});
    }
    setBusy(false);
  }, [activeRunId]);

  // Cycle reasoning phases smoothly while busy
  useEffect(() => {
    if (!busy) {
      setThinkingPhase(0);
      return;
    }
    const timer = setInterval(() => {
      setThinkingPhase(p => (p + 1) % 3);
    }, 2600);
    return () => clearInterval(timer);
  }, [busy]);

  // Documents & RAG
  const [documents, setDocuments] = useState<HarnessDocument[]>([]);
  const [attachedDoc, setAttachedDoc] = useState<HarnessDocument | null>(null);
  const [showDocsModal, setShowDocsModal] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [uploadScope, setUploadScope] = useState<'user' | 'institution'>('user');

  // Actions Execution & File Download
  const [executingActionId, setExecutingActionId] = useState<string | null>(null);
  const [queueingActionId, setQueueingActionId] = useState<string | null>(null);
  const [queuedApprovals, setQueuedApprovals] = useState<
    Record<string, { id: string; reference?: string; expires_at?: string | null; status?: string }>
  >({});
  const [downloadingDocId, setDownloadingDocId] = useState<string | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const handleCopyMessage = useCallback((msgId: string, text: string) => {
    const clean = (text || '').trim();
    if (!clean) return;
    const markCopied = () => {
      setCopiedMsgId(msgId);
      setTimeout(() => setCopiedMsgId((prev) => (prev === msgId ? null : prev)), 1800);
    };
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(clean).then(markCopied).catch(() => {
        try {
          const ta = document.createElement('textarea');
          ta.value = clean;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          ta.remove();
          markCopied();
        } catch {
          toast.error('Could not copy message.');
        }
      });
      return;
    }
    try {
      const ta = document.createElement('textarea');
      ta.value = clean;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      markCopied();
    } catch {
      toast.error('Could not copy message.');
    }
  }, []);
  const [isMobileViewport, setIsMobileViewport] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const syncViewport = () => setIsMobileViewport(window.innerWidth < 768);
    syncViewport();
    window.addEventListener('resize', syncViewport);
    return () => window.removeEventListener('resize', syncViewport);
  }, []);

  // Rename state
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState('');

  // ── v4 Harness State: Editable Confirmations, Nudges, Memory, Images, Async Jobs, Feedback ──
  const [editedPayloads, setEditedPayloads] = useState<Record<string, Record<string, any>>>({});
  const [nudges, setNudges] = useState<HarnessNudge[]>([]);
  const [dismissedNudges, setDismissedNudges] = useState<Record<string, boolean>>({});
  const [showMemoryModal, setShowMemoryModal] = useState(false);
  const [memories, setMemories] = useState<HarnessMemory[]>([]);
  const [loadingMemories, setLoadingMemories] = useState(false);
  const [newMemoryText, setNewMemoryText] = useState('');
  const [newMemoryCat, setNewMemoryCat] = useState<'preference' | 'goal' | 'learning_style' | 'workflow' | 'context'>('preference');
  const [attachedImages, setAttachedImages] = useState<Array<{ filename: string; mime_type: string; data_url: string }>>([]);
  useEffect(() => {
    attachedImagesRef.current = attachedImages;
  }, [attachedImages]);
  const [activeAsyncJob, setActiveAsyncJob] = useState<HarnessAsyncJob | null>(null);
  const [feedbackBusyId, setFeedbackBusyId] = useState<string | null>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);

  // v4: Load proactive nudges when panel opens
  useEffect(() => {
    if (!open) return;
    aiService.getHarnessNudges().then(setNudges).catch(() => {});
  }, [open, effectiveRole]);

  const loadMemories = useCallback(async () => {
    setLoadingMemories(true);
    try {
      const list = await aiService.listHarnessMemories();
      setMemories(list);
    } catch {
      // ignore
    } finally {
      setLoadingMemories(false);
    }
  }, []);

  useEffect(() => {
    if (showMemoryModal) loadMemories();
  }, [showMemoryModal, loadMemories]);

  // v4: Poll active background job until completed/failed
  useEffect(() => {
    if (!activeAsyncJob || activeAsyncJob.status === 'completed' || activeAsyncJob.status === 'failed') return;
    const timer = window.setInterval(async () => {
      try {
        const updated = await aiService.getHarnessAsyncJob(activeAsyncJob.id);
        setActiveAsyncJob(updated);
        if (updated.status === 'completed') {
          toast.success(`Background job completed: ${updated.title}`);
        } else if (updated.status === 'failed') {
          toast.error(updated.error_message || 'Background job failed.');
        }
      } catch {
        // ignore transient poll error
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeAsyncJob]);

  const handleAddMemory = async () => {
    const clean = newMemoryText.trim();
    if (!clean) return;
    try {
      const created = await aiService.createHarnessMemory({ content: clean, category: newMemoryCat });
      setMemories(prev => [created, ...prev]);
      setNewMemoryText('');
      toast.success('Saved to your AI long-term memory.');
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not save memory.');
    }
  };

  const handleToggleMemory = async (mem: HarnessMemory) => {
    try {
      const updated = await aiService.updateHarnessMemory(mem.id, { is_active: !mem.is_active });
      setMemories(prev => prev.map(m => (m.id === mem.id ? updated : m)));
    } catch {
      toast.error('Could not update memory.');
    }
  };

  const handleDeleteMemory = async (memId: string) => {
    try {
      await aiService.deleteHarnessMemory(memId);
      setMemories(prev => prev.filter(m => m.id !== memId));
      toast.success('Memory removed.');
    } catch {
      toast.error('Could not delete memory.');
    }
  };

  const handleAttachImageFile = (file: File) => {
    const allowedTypes = ['image/png', 'image/jpeg', 'image/webp'];
    if (!allowedTypes.includes(file.type)) {
      toast.error('Please select a PNG, JPEG, or WEBP image.');
      return;
    }
    if (file.size > 4 * 1024 * 1024) {
      toast.error('Image must be 4 MB or smaller.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || '');
      setAttachedImages(prev => [
        ...prev.slice(0, 3),
        { filename: file.name || 'pasted-image.png', mime_type: file.type, data_url: dataUrl },
      ]);
      toast.success(`Attached image: ${file.name || 'clipboard image'}`);
    };
    reader.readAsDataURL(file);
  };

  const handleComposerPaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.startsWith('image/')) {
        const f = items[i].getAsFile();
        if (f) {
          e.preventDefault();
          handleAttachImageFile(f);
          return;
        }
      }
    }
  };

  const handleFeedback = async (msg: HarnessChatMessage, rating: 'up' | 'down') => {
    if (feedbackBusyId === msg.id) return;
    const nextRating = msg.feedback_rating === rating ? null : rating;
    setFeedbackBusyId(msg.id);
    try {
      const updated = await aiService.submitMessageFeedback(msg.id, nextRating);
      setMessages(prev =>
        prev.map(m =>
          m.id === msg.id
            ? { ...m, feedback_rating: updated.feedback_rating, feedback_at: updated.feedback_at }
            : m
        )
      );
      if (nextRating) {
        toast.success(nextRating === 'up' ? 'Feedback recorded — thanks!' : 'Feedback recorded for Trace Inspector.');
      }
    } catch {
      toast.error('Could not save feedback.');
    } finally {
      setFeedbackBusyId(null);
    }
  };

  const handleLaunchBackgroundJob = async () => {
    const jobType =
      effectiveRole === 'instructor'
        ? 'bulk_autograde'
        : 'report_export';
    const title =
      effectiveRole === 'instructor'
        ? 'Background Bulk Autograde Scan'
        : 'Background Executive Analytics Report';
    try {
      const job = await aiService.createHarnessAsyncJob({ job_type: jobType, title });
      setActiveAsyncJob(job);
      toast.success(`Started background job: ${title}`);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not start background job.');
    }
  };

  const scrollRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);
  const activeSessionIdRef = useRef<string | null>(null);

  // Build live page_context payload from current route + optional prop
  const livePageContext = useMemo(() => {
    const ctx: Record<string, any> = {
      route: pathname || '/',
      ...(pageContext || {}),
      ...(copilotStore.screenContext || {}),
    };
    if (typeof window !== 'undefined') {
      const sp = new URLSearchParams(window.location.search);
      if (sp.get('experiment_id')) ctx.experiment_id = sp.get('experiment_id');
      if (sp.get('session_id')) ctx.session_id = sp.get('session_id');
      if (sp.get('section_id')) ctx.section_id = sp.get('section_id');
    }
    const parts = (pathname || '').split('/').filter(Boolean);
    if (parts[0] === 'practice' && parts[1] === 'library' && parts[2]) {
      ctx.problem_slug = parts[2];
    } else if (parts[0] === 'student' && parts[1] === 'practice' && parts[2]) {
      ctx.problem_slug = parts[2];
    }
    return ctx;
  }, [pathname, pageContext, copilotStore.screenContext]);

  // Auto-scroll on messages change (including after rich tables expand)
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const raf = requestAnimationFrame(() => {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    });
    return () => cancelAnimationFrame(raf);
  }, [messages, busy, open]);

  // ── External topbar toggle event ──
  useEffect(() => {
    const onToggle = () => setOpen(prev => !prev);
    window.addEventListener('nexlab:toggle-copilot', onToggle);
    return () => window.removeEventListener('nexlab:toggle-copilot', onToggle);
  }, []);

  // ── Keyboard shortcut: Ctrl+/ or Cmd+/ to toggle AI Harness; Escape to close ──
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === '/') {
        e.preventDefault();
        setOpen(prev => !prev);
        return;
      }
      if (e.key === 'Escape' && open) {
        if (renamingId) {
          setRenamingId(null);
        } else if (showMemoryModal) {
          setShowMemoryModal(false);
        } else if (showDocsModal) {
          setShowDocsModal(false);
        } else if (showHistorySidebar) {
          setShowHistorySidebar(false);
        } else {
          setOpen(false);
        }
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [open, renamingId, showMemoryModal, showDocsModal, showHistorySidebar]);

  // Detect if any modal or drawer overlay is active in the page to prevent obstructing modal actions
  const [hasActiveOverlay, setHasActiveOverlay] = useState(false);

  useEffect(() => {
    let rafId: number | null = null;
    const checkOverlays = () => {
      if (typeof document === 'undefined') return;
      const elements = document.querySelectorAll(
        '[class*="drawerOverlay"], [class*="modalOverlay"], [class*="confirmOverlay"], [class*="aiOverlay"], [class*="certModalOverlay"], [class*="drawerBackdrop"], [data-modal-overlay="true"], [aria-modal="true"]'
      );
      if (elements.length === 0) {
        setHasActiveOverlay(false);
        return;
      }
      for (let i = 0; i < elements.length; i++) {
        const el = elements[i] as HTMLElement;
        if (el.closest('[class*="copilotContainer"]')) continue;
        if (el.offsetParent !== null || el.getAttribute('aria-modal') === 'true') {
          setHasActiveOverlay(true);
          return;
        }
      }
      setHasActiveOverlay(false);
    };

    const throttledCheck = () => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(checkOverlays);
    };

    throttledCheck();

    const observer = new MutationObserver(throttledCheck);
    observer.observe(document.body, {
      childList: true,
    });

    window.addEventListener('animationend', throttledCheck, { passive: true });
    window.addEventListener('transitionend', throttledCheck, { passive: true });

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      observer.disconnect();
      window.removeEventListener('animationend', throttledCheck);
      window.removeEventListener('transitionend', throttledCheck);
    };
  }, [pathname]);

  // Load sessions and documents when opened
  useEffect(() => {
    if (open) {
      loadSessions(true);
      loadDocuments();
    }
  }, [open]);

  useEffect(() => {
    if (renamingId) renameInputRef.current?.focus();
  }, [renamingId]);

  const loadSessions = async (autoSelectFirst = false) => {
    try {
      const list = await aiService.listHarnessSessions();
      setSessions(list);
      if (autoSelectFirst && list.length > 0 && !activeSessionIdRef.current) {
        const match = list.find(s => (s.mode || 'chat') === mode) || list[0];
        selectSession(match.id);
      }
    } catch (err) {
      console.error('Failed to load AI harness sessions', err);
      toast.error('Failed to load conversation history.');
    }
  };

  const loadDocuments = async () => {
    try {
      const docs = await aiService.listHarnessDocuments();
      setDocuments(docs);
    } catch (err) {
      console.error('Failed to load RAG documents', err);
      toast.error('Failed to load knowledge base documents.');
    }
  };

  const selectSession = async (sessionId: string, explicitMode?: 'chat' | 'agent') => {
    activeSessionIdRef.current = sessionId;
    setActiveSessionId(sessionId);
    setLoadingMessages(true);
    try {
      const data = await aiService.getHarnessSession(sessionId);
      setMessages(data.messages || []);
      const sessionMode = explicitMode || (data.session?.mode as 'chat' | 'agent') || 'chat';
      if (roleCfg.supportsAgentMode) {
        setMode(sessionMode);
        activeSessionByMode.current[sessionMode] = sessionId;
      } else {
        activeSessionByMode.current['chat'] = sessionId;
      }
    } catch (err) {
      console.error('Failed to load session messages', err);
      toast.error('Failed to load conversation messages.');
    } finally {
      setLoadingMessages(false);
    }
  };

  const startNewConversation = () => {
    activeSessionByMode.current[mode] = null;
    activeSessionIdRef.current = null;
    setActiveSessionId(null);
    setMessages([]);
    setShowHistorySidebar(false);
  };

  const handleModeSwitch = async (newMode: 'chat' | 'agent') => {
    if (newMode === mode) return;
    // Save current active session for the outgoing mode
    activeSessionByMode.current[mode] = activeSessionId;
    setMode(newMode);

    // Look up remembered session for incoming mode
    const targetId = activeSessionByMode.current[newMode];
    if (targetId && sessions.some(s => s.id === targetId)) {
      await selectSession(targetId, newMode);
    } else {
      // Find the most recent session created in this mode
      const recent = sessions.find(s => (s.mode || 'chat') === newMode);
      if (recent) {
        await selectSession(recent.id, newMode);
      } else {
        // Clean slate for new mode so the user sees tailored suggestions
        activeSessionIdRef.current = null;
        setActiveSessionId(null);
        setMessages([]);
      }
    }
  };

  const deleteSession = async (e: React.MouseEvent, sessionId: string) => {
    e.stopPropagation();
    try {
      await aiService.deleteHarnessSession(sessionId);
      setSessions(prev => prev.filter(s => s.id !== sessionId));
      if (activeSessionByMode.current.chat === sessionId) activeSessionByMode.current.chat = null;
      if (activeSessionByMode.current.agent === sessionId) activeSessionByMode.current.agent = null;
      if (activeSessionIdRef.current === sessionId) {
        startNewConversation();
      }
    } catch (err) {
      console.error('Failed to delete session', err);
      toast.error('Failed to delete conversation.');
    }
  };

  const togglePin = async (e: React.MouseEvent, session: HarnessChatSession) => {
    e.stopPropagation();
    try {
      const updated = await aiService.updateHarnessSession(session.id, { is_pinned: !session.is_pinned });
      setSessions(prev =>
        prev
          .map(s => (s.id === session.id ? { ...s, is_pinned: updated.is_pinned } : s))
          .sort(
            (a, b) =>
              (b.is_pinned ? 1 : 0) - (a.is_pinned ? 1 : 0) ||
              new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
          )
      );
    } catch (err) {
      console.error('Failed to toggle pin', err);
      toast.error('Failed to update pin status.');
    }
  };

  const startRename = (e: React.MouseEvent, session: HarnessChatSession) => {
    e.stopPropagation();
    setRenamingId(session.id);
    setRenameText(session.title);
  };

  const commitRename = async (sessionId: string) => {
    const trimmed = renameText.trim();
    if (!trimmed) {
      setRenamingId(null);
      return;
    }
    try {
      const updated = await aiService.updateHarnessSession(sessionId, { title: trimmed });
      setSessions(prev => prev.map(s => (s.id === sessionId ? { ...s, title: updated.title } : s)));
    } catch (err) {
      console.error('Failed to rename session', err);
      toast.error('Failed to rename conversation.');
    } finally {
      setRenamingId(null);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const lower = file.name.toLowerCase();
    const allowed = ['.pdf', '.docx', '.xlsx', '.csv', '.md', '.txt', '.png', '.jpg', '.jpeg', '.webp'];
    if (!allowed.some(ext => lower.endsWith(ext))) {
      toast.error(`Supported document formats: ${allowed.join(', ')}`);
      return;
    }

    setUploadingDoc(true);
    try {
      const res = await aiService.uploadHarnessDocument(file, uploadScope);
      setDocuments(prev => [res.document, ...prev]);
      setAttachedDoc(res.document);
      setShowDocsModal(false);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Failed to upload and index document.');
    } finally {
      setUploadingDoc(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDeleteDocument = async (docId: string) => {
    try {
      await aiService.deleteHarnessDocument(docId);
      setDocuments(prev => prev.filter(d => d.id !== docId));
      if (attachedDoc?.id === docId) {
        setAttachedDoc(null);
      }
    } catch (err) {
      console.error('Failed to delete document', err);
      toast.error('Failed to delete document.');
    }
  };

  const handleDownloadGeneratedDoc = async (doc: HarnessGeneratedDoc) => {
    setDownloadingDocId(doc.id);
    try {
      await aiService.downloadGeneratedDocument(doc.id, `${doc.title}.${doc.format}`);
    } catch (err) {
      console.error('Failed to download generated document', err);
      toast.error('Failed to download generated document.');
    } finally {
      setDownloadingDocId(null);
    }
  };

  const sendMessage = useCallback(
    async (customPrompt?: string) => {
      const imagesToSend = customPrompt !== undefined ? [] : [...attachedImagesRef.current];
      const text = (customPrompt ?? input).trim();
      if ((!text && imagesToSend.length === 0) || busy) return;

      const hadCustomPrompt = customPrompt !== undefined;
      const previousDraft = hadCustomPrompt ? '' : input;
      if (!hadCustomPrompt) setInput('');
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }

      const tempUserMsg: HarnessChatMessage = {
        id: `tmp-${Date.now()}`,
        session_id: activeSessionId || 'pending',
        role: 'user',
        content: text || `[Attached ${imagesToSend.length} image${imagesToSend.length > 1 ? 's' : ''}]`,
        mode,
        created_at: new Date().toISOString(),
      };

      setMessages(prev => [...prev, tempUserMsg]);
      setBusy(true);

      setLivePlanSteps([]);
      setLiveTools([]);
      setStreamingText('');
      setActiveRunId(null);
      const ctrl = new AbortController();
      abortCtrlRef.current = ctrl;
      let acceptedByServer = false;

      try {
        const csrfToken = Cookies.get('csrf_access_token');
        const payload = {
          prompt: text,
          mode: roleCfg.supportsAgentMode ? mode : 'chat',
          session_id: activeSessionId || undefined,
          doc_id: attachedDoc?.id,
          web_search: webSearch,
          page_context: livePageContext,
          stream: true,
          ...(imagesToSend.length > 0 ? { attached_images: imagesToSend } : {}),
        };

        const rawResp = await fetch('/api/ai/harness/message', {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'text/event-stream',
            ...(csrfToken ? { 'X-CSRF-TOKEN': csrfToken } : {}),
          },
          body: JSON.stringify(payload),
          signal: ctrl.signal,
        });

        if (!rawResp.ok) {
          const errJson = await rawResp.json().catch(() => ({}));
          const errObj: any = new Error(errJson?.error || `HTTP ${rawResp.status}`);
          errObj.response = { status: rawResp.status, data: errJson };
          throw errObj;
        }

        acceptedByServer = true;
        if (imagesToSend.length > 0) {
          setAttachedImages([]);
          attachedImagesRef.current = [];
        }

        const ctype = rawResp.headers.get('content-type') || '';
        let finalData: any = null;
        let accText = '';
        let touchedAuthoring = false;

        if (ctype.includes('text/event-stream') && rawResp.body) {
          const reader = rawResp.body.getReader();
          const decoder = new TextDecoder();
          let buffer = '';

          const processSseBlock = (rawBlock: string) => {
            if (!rawBlock.trim()) return;
            let evName = 'message';
            const dataLines: string[] = [];
            for (const rawLine of rawBlock.split('\n')) {
              const ln = rawLine.replace(/\r$/, '');
              if (!ln || ln.startsWith(':')) continue;
              if (ln.startsWith('event:')) evName = ln.slice(6).trim();
              else if (ln.startsWith('data:')) {
                const value = ln.slice(5);
                dataLines.push(value.startsWith(' ') ? value.slice(1) : value);
              }
            }
            const dataStr = dataLines.join('\n').trim();
            if (!dataStr) return;
            let evData: any = {};
            try {
              evData = JSON.parse(dataStr);
            } catch {
              return;
            }

            if (evName === 'run_start') {
              if (evData.run_id) setActiveRunId(evData.run_id);
              if (evData.session_id) {
                activeSessionIdRef.current = evData.session_id;
                setActiveSessionId(evData.session_id);
                activeSessionByMode.current[mode] = evData.session_id;
              }
            } else if (evName === 'plan_update' && Array.isArray(evData.plan_steps || evData.steps)) {
              setLivePlanSteps(evData.plan_steps || evData.steps);
            } else if (evName === 'tool_start') {
              const tName = String(evData.tool || '');
              const stepId = String(evData.step_id || evData.id || `${Date.now()}-${Math.random()}`);
              if (tName.includes('experiment') || tName.includes('content') || tName.includes('test_case') || tName.includes('exam')) {
                touchedAuthoring = true;
              }
              setLiveTools(prev => [...prev, { id: stepId, tool: tName, label: evData.label || tName.replace(/_/g, ' '), status: 'running' }]);
            } else if (evName === 'tool_result') {
              const stepId = String(evData.step_id || evData.id || '');
              setLiveTools(prev =>
                prev.map(t =>
                  (stepId && t.id === stepId) || (!stepId && t.tool === evData.tool && t.status === 'running')
                    ? { ...t, status: evData.ok ? 'done' : 'error', summary: evData.summary, duration_ms: evData.duration_ms }
                    : t
                )
              );
            } else if (evName === 'token' && typeof (evData.delta ?? evData.text) === 'string') {
              accText += String(evData.delta ?? evData.text);
              setStreamingText(accText);
            } else if (evName === 'done') {
              finalData = evData;
            } else if (evName === 'error') {
              const errObj: any = new Error(evData.error || 'Harness stream error');
              errObj.response = { status: 500, data: evData };
              throw errObj;
            }
          };

          try {
            while (true) {
              const { value, done } = await reader.read();
              if (done) break;
              buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
              const blocks = buffer.split('\n\n');
              buffer = blocks.pop() || '';
              for (const block of blocks) {
                processSseBlock(block);
              }
            }
            // Flush decoder and any trailing SSE block without a final blank line
            buffer += decoder.decode().replace(/\r\n/g, '\n').replace(/\r/g, '\n');
            if (buffer.trim()) {
              processSseBlock(buffer);
            }
          } finally {
            try {
              await reader.cancel();
            } catch {
              /* ignore */
            }
            try {
              reader.releaseLock();
            } catch {
              /* ignore */
            }
          }
        } else {
          finalData = await rawResp.json();
        }

        const res = finalData;
        if (res) {
          if (res.success === false || res.error) {
            const errObj: any = new Error(res.error || 'Action execution returned an error.');
            errObj.response = { status: 500, data: { error: res.error || 'Action execution returned an error.' } };
            throw errObj;
          }

          const targetSessionId = res.session_id || activeSessionIdRef.current;
          if (targetSessionId) {
            activeSessionIdRef.current = targetSessionId;
            setActiveSessionId(targetSessionId);
            activeSessionByMode.current[mode] = targetSessionId;
            if (res.session_title) {
              setSessions(prev =>
                prev.map(s =>
                  s.id === targetSessionId
                    ? { ...s, title: res.session_title, updated_at: new Date().toISOString() }
                    : s
                )
              );
            }
            loadSessions(false);
          }

          if (res.assistant_message) {
            const assistantMsg = {
              ...res.assistant_message,
              ...(res.run_id ? { run_id: res.run_id } : {}),
            };
            setMessages(prev => {
              const withoutTemp = prev.filter(m => m.id !== tempUserMsg.id);
              return [...withoutTemp, res.user_message || tempUserMsg, assistantMsg];
            });
          }
          if (touchedAuthoring) {
            triggerStudioRefresh();
          }
        } else if (accText.trim()) {
          const partialMsg: HarnessChatMessage = {
            id: `partial-${Date.now()}`,
            session_id: activeSessionIdRef.current || activeSessionId || '',
            role: 'assistant',
            content: `${accText}\n\n*(Response stream ended before completion.)*`,
            mode,
            created_at: new Date().toISOString(),
          };
          setMessages(prev => [...prev.filter(m => m.id !== tempUserMsg.id), tempUserMsg, partialMsg]);
        }
        setStreamingText('');
      } catch (err: any) {
        const isAborted = err?.name === 'AbortError' || ctrl.signal.aborted;
        if (isAborted) {
          setStreamingText('');
          setMessages(prev => [
            ...prev.filter(m => m.id !== tempUserMsg.id),
            tempUserMsg,
            {
              id: `stopped-${Date.now()}`,
              session_id: activeSessionIdRef.current || activeSessionId || '',
              role: 'system',
              content: 'Generation stopped.',
              mode,
              created_at: new Date().toISOString(),
            },
          ]);
          return;
        }

        if (!acceptedByServer && !hadCustomPrompt) {
          setInput(curr => (curr ? curr : previousDraft));
        }

        const isTimeout = err?.code === 'ECONNABORTED' || err?.message?.toLowerCase().includes('timeout');
        const errorMsg =
          err?.response?.status === 403
            ? 'AI assistance is currently disabled by institution governance policy.'
            : err?.response?.status === 429
            ? 'Daily AI token limit reached. Resets at midnight UTC.'
            : isTimeout
            ? 'The AI task is still running in the background. I will check back and show the result as soon as it is saved.'
            : err?.response?.data?.error || 'Could not communicate with the AI assistant.';

        const errId = `err-${Date.now()}`;
        setMessages(prev => [
          ...prev.filter(m => m.id !== tempUserMsg.id),
          tempUserMsg,
          {
            id: errId,
            session_id: activeSessionId || '',
            role: 'system',
            content: `Error: ${errorMsg}`,
            mode,
            created_at: new Date().toISOString(),
          },
        ]);

        // Long agent tasks (e.g. building a complete experiment) can outlive the
        // HTTP wait even though the backend finishes and persists the answer.
        // Poll the session a few times and render the saved assistant message.
        if (isTimeout) {
          const sentAt = tempUserMsg.created_at;
          const startedAt = Date.now();
          const foundSessionId = activeSessionIdRef.current || activeSessionId || null;
          const renderAssistant = (msg: any, sid: string) => {
            const incoming: HarnessChatMessage = { ...msg, id: msg.id || `polled-${Date.now()}`, session_id: sid };
            setMessages(prev => (prev.some(m => m.id === incoming.id) ? prev : [...prev, incoming]));
            setMessages(prev => prev.filter(m => m.id !== errId));
            activeSessionIdRef.current = sid;
            setActiveSessionId(sid);
            activeSessionByMode.current[mode] = sid;
            loadSessions(false);
          };
          const poll = async () => {
            try {
              if (foundSessionId) {
                const data = await aiService.getHarnessSession(foundSessionId);
                const lastAssistant = [...(data.messages || [])].reverse().find(m => m.role === 'assistant');
                if (lastAssistant && (lastAssistant as any).created_at && new Date((lastAssistant as any).created_at).getTime() >= new Date(sentAt).getTime()) {
                  renderAssistant(lastAssistant, foundSessionId);
                  pollTimerRef.current = null;
                  return true;
                }
              } else {
                // New conversation: the session id only exists server-side.
                // Find a session that was updated after this message was sent.
                const list: HarnessChatSession[] = await aiService.listHarnessSessions();
                const fresh = list
                  .filter(s => new Date(s.updated_at || s.created_at || 0).getTime() >= new Date(sentAt).getTime())
                  .sort((a, b) => new Date(b.updated_at || 0).getTime() - new Date(a.updated_at || 0).getTime())[0];
                if (fresh) {
                  const data = await aiService.getHarnessSession(fresh.id);
                  const lastAssistant = [...(data.messages || [])].reverse().find(m => m.role === 'assistant');
                  const matchUser = (data.messages || []).some(m => m.role === 'user' && m.content === text);
                  if (lastAssistant && matchUser && (lastAssistant as any).created_at && new Date((lastAssistant as any).created_at).getTime() >= new Date(sentAt).getTime()) {
                    renderAssistant(lastAssistant, fresh.id);
                    pollTimerRef.current = null;
                    return true;
                  }
                }
              }
            } catch {
              /* keep polling */
            }
            if (Date.now() - startedAt < 240_000) {
              pollTimerRef.current = setTimeout(poll, 15_000);
            } else {
              pollTimerRef.current = null;
            }
            return false;
          };
          pollTimerRef.current = setTimeout(poll, 5_000);
        }
      } finally {
        if (abortCtrlRef.current === ctrl) {
          abortCtrlRef.current = null;
        }
        setBusy(false);
      }
    },
    [input, busy, activeSessionId, mode, attachedDoc, webSearch, roleCfg.supportsAgentMode, livePageContext]
  );

  const confirmAction = async (msg: HarnessChatMessage) => {
    if (!msg.pending_action || executingActionId === msg.id) return;
    setExecutingActionId(msg.id);

    try {
      const effectiveAction = editedPayloads[msg.id] || msg.pending_action;
      const runId = (msg as any).run_id || (effectiveAction as any)?.run_id;
      const previewDigest =
        (msg.pending_action as any)?.preview_digest ||
        (effectiveAction as any)?.preview_digest ||
        (msg as any)?.preview_digest;
      let res: any;
      if (runId) {
        const sanitizedFallbackArgs = (() => {
          const raw = { ...(effectiveAction || {}) } as Record<string, any>;
          delete raw.action;
          delete raw.requires_confirmation;
          delete raw.run_id;
          delete raw.preview_digest;
          delete raw.draft;
          return raw;
        })();
        res = await aiService.resumeHarnessRun(String(runId), {
          args: (effectiveAction as any)?.args || sanitizedFallbackArgs,
          approved: true,
          ...(previewDigest ? { preview_digest: String(previewDigest) } : {}),
        });
        if (res?.success === false || res?.error) {
          throw { response: { data: res } };
        }
      } else {
        res = await aiService.executeHarnessAction({
          action_payload: effectiveAction,
          message_id: msg.id,
        });
      }
      triggerStudioRefresh();

      // Build a full, chat-style answer from the execution result instead of a
      // single "done" line — the agent should report outcomes with the same
      // richness as chat-mode replies.
      const formatActionResult = (result: any): string => {
        if (!result) return 'Done.';
        const skip = new Set(['success', 'message', 'found_error']);
        const isIdKey = (k: string) => k === 'id' || k.endsWith('_id') || k.endsWith('_path') || k.endsWith('_count');
        const lines: string[] = [];
        if (result.message) lines.push(String(result.message));
        for (const [k, v] of Object.entries(result)) {
          if (skip.has(k) || isIdKey(k) || v == null || v === '') continue;
          const label = k.replace(/_/g, ' ');
          if (Array.isArray(v)) {
            if (!v.length) continue;
            const titles = v
              .slice(0, 5)
              .map((it: any) => (typeof it === 'string' ? it : it?.title || it?.name || it?.label))
              .filter(Boolean);
            lines.push(`- **${label}:** ${titles.length ? titles.join(', ') : `${v.length} item(s)`}`);
          } else if (typeof v === 'object') {
            const t = (v as any).title || (v as any).name;
            if (t) lines.push(`- **${label}:** ${t}`);
          } else {
            lines.push(`- **${label}:** ${String(v).slice(0, 200)}`);
          }
        }
        return lines.length ? lines.join('\n') : 'Done.';
      };

      setMessages(prev =>
        prev.map(m =>
          m.id === msg.id
            ? {
                ...m,
                applied: true,
                pending_action: null,
                content: `${m.content}\n\n---\n\n**Action Executed**\n\n${formatActionResult(res.result)}`,
              }
            : m
        )
      );
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Action execution failed.');
    } finally {
      setExecutingActionId(null);
    }
  };

  const cancelAction = async (msg: HarnessChatMessage) => {
    if (executingActionId === msg.id) return;
    setExecutingActionId(msg.id);
    try {
      const runId = (msg as any).run_id || (msg.pending_action as any)?.run_id;
      if (runId) {
        try {
          await aiService.cancelHarnessRun(String(runId), msg.id);
        } catch {
          // Still dismiss locally if run already expired/cancelled
        }
      }
      setMessages(prev =>
        prev.map(m =>
          m.id === msg.id
            ? {
                ...m,
                pending_action: null,
                content: `${m.content}\n\n*(Action proposal dismissed)*`,
              }
            : m
        )
      );
    } finally {
      setExecutingActionId(null);
    }
  };

  const canQueueForApproval =
    effectiveRole === 'institution_admin' ||
    effectiveRole === 'instructor' ||
    effectiveRole === 'admin' ||
    effectiveRole === 'platform_admin';

  const queueActionForApproval = async (msg: HarnessChatMessage, actionTitle: string) => {
    if (!msg.pending_action || queueingActionId === msg.id || queuedApprovals[msg.id]) return;
    setQueueingActionId(msg.id);
    try {
      const effectiveAction = (editedPayloads[msg.id] || msg.pending_action) as Record<string, any>;
      const sanitizedArgs = (() => {
        const raw = { ...(effectiveAction || {}) } as Record<string, any>;
        delete raw.action;
        delete raw.requires_confirmation;
        delete raw.run_id;
        delete raw.preview_digest;
        delete raw.draft;
        return raw;
      })();
      const previewDigest =
        (msg.pending_action as any)?.preview_digest ||
        effectiveAction?.preview_digest ||
        (msg as any)?.preview_digest;
      const runId = (msg as any).run_id || effectiveAction?.run_id;
      const created = await aiService.createApprovalRequest({
        action: String(effectiveAction?.action || (msg.pending_action as any)?.action || 'proposed_action'),
        title: String(effectiveAction?.title || actionTitle || 'Proposed Action'),
        summary: String(
          effectiveAction?.summary ||
            (msg.pending_action as any)?.summary ||
            (msg.content ? msg.content.slice(0, 280) : actionTitle)
        ),
        args: effectiveAction?.args && typeof effectiveAction.args === 'object' ? effectiveAction.args : sanitizedArgs,
        payload: effectiveAction,
        ...(previewDigest ? { preview_digest: String(previewDigest) } : {}),
        ...(msg.session_id || activeSessionId ? { session_id: msg.session_id || activeSessionId || undefined } : {}),
        ...(runId ? { run_id: String(runId) } : {}),
      });
      const shortRef = created?.reference || String(created?.id || '').slice(0, 8) || 'pending';
      setQueuedApprovals(prev => ({
        ...prev,
        [msg.id]: {
          id: String(created?.id || shortRef),
          reference: shortRef,
          expires_at: created?.expires_at || null,
          status: created?.status || 'pending',
        },
      }));
      toast.success(`Queued for Approval (#${shortRef})`);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not queue action for approval.');
    } finally {
      setQueueingActionId(null);
    }
  };

  const sortedSessions = useMemo(() => {
    return [...sessions].sort(
      (a, b) =>
        (b.is_pinned ? 1 : 0) - (a.is_pinned ? 1 : 0) ||
        new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    );
  }, [sessions]);

  const filteredSessions = useMemo(() => {
    if (historyFilter === 'all') return sortedSessions;
    return sortedSessions.filter(s => (s.mode || 'chat') === historyFilter);
  }, [sortedSessions, historyFilter]);

  const activeSuggestions =
    mode === 'agent' && roleCfg.supportsAgentMode ? roleCfg.agentSuggestions : roleCfg.chatSuggestions;

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    apiClient
      .get('/ai/harness/quota')
      .then((res) => {
        if (!cancelled && res.data && typeof res.data.ai_calls_daily_limit === 'number') {
          setAiQuota(res.data);
        }
      })
      .catch(() => { /* silent — quota badge is progressive enhancement */ });
    return () => { cancelled = true; };
  }, [open, messages.length]);

  const isDockedDesktop = open && displayMode === 'docked' && !isExpanded;
  const screenSeeingLabel =
    livePageContext.experiment_title ||
    livePageContext.exercise_title ||
    livePageContext.problem_title ||
    livePageContext.problem_slug ||
    livePageContext.page_title ||
    livePageContext.route ||
    'Workspace';

  return (
    <div
      className={`${styles.copilotContainer} ${open ? styles.copilotContainerOpen : ''} ${isDockedDesktop ? styles.copilotDockedContainer : ''} ${open && isMobileViewport ? 'inset-0 h-[100dvh] max-h-[100dvh]' : ''}`}
      data-display-mode={displayMode}
    >
      {/* ── Floating Launcher (avatar-style) ── */}
      {!open && !hasActiveOverlay && !hideLauncher && (
        <button
          onClick={() => setOpen(true)}
          className={styles.launcherBtn}
          aria-label={`Ask AI — ${roleCfg.launcherLabel}`}
          title={`${roleCfg.launcherLabel} — Ctrl+/`}
        >
          <Bot size={15} strokeWidth={2.2} />
          <span>Ask AI</span>
        </button>
      )}

      {/* ── Main Copilot / Harness Window ── */}
      {open && (
        <div
          className={`${styles.panelWindow} flex flex-col overflow-hidden ${
            isMobileViewport
              ? 'fixed inset-0 h-[100dvh] max-h-[100dvh] w-full max-w-full'
              : isExpanded
              ? styles.expandedWindow
              : displayMode === 'docked'
              ? `${styles.dockedWindow} h-[100dvh] max-h-[100dvh]`
              : displayMode === 'hover'
              ? styles.hoverWindow
              : styles.compactWindow
          }`}
          style={
            isMobileViewport
              ? {
                  inset: 0,
                  width: '100%',
                  maxWidth: '100vw',
                  height: '100dvh',
                  maxHeight: '100dvh',
                  borderRadius: 0,
                }
              : !isExpanded && displayMode === 'docked'
              ? { width: `${sidebarWidth}px`, height: '100dvh', maxHeight: '100dvh' }
              : undefined
          }
        >
          {!isExpanded && !isMobileViewport && displayMode === 'docked' && (
            <div
              className={`${styles.resizeHandle} ${isResizing ? styles.resizeHandleActive : ''}`}
              onMouseDown={startResize}
              title="Drag to resize sidebar"
              role="separator"
              aria-orientation="vertical"
            />
          )}
          {/* Header */}
          <div className={`${styles.header} shrink-0`} style={{ flexShrink: 0 }}>
            <div className={styles.headerTop}>
              <div className={styles.brandIcon}>
                <Bot size={19} strokeWidth={2.2} />
              </div>
              <div className={styles.titleArea}>
                <div className={styles.title}>
                  <span>{roleCfg.title}</span>
                  <span className={styles.badgeEnterprise}>{roleCfg.badgeText}</span>
                </div>
                <div className={styles.subtitle}>
                  {mode === 'chat' ? roleCfg.chatSubtitle : roleCfg.agentSubtitle}
                  <span className={styles.shortcutBadge}>
                    Ctrl+/
                  </span>
                </div>
              </div>

              <div className={styles.headerActions}>
                <button
                  onClick={() => setShowHistorySidebar(!showHistorySidebar)}
                  className={`${styles.iconBtn} ${showHistorySidebar ? styles.activeIconBtn : ''}`}
                  title="Conversation History"
                  aria-label="Conversation History"
                >
                  <History size={16} />
                </button>
                <button
                  onClick={() => setShowDocsModal(true)}
                  className={`${styles.iconBtn} ${attachedDoc ? styles.activeIconBtn : ''}`}
                  title="RAG Document Library (.pdf, .docx, .xlsx, .csv, .md)"
                  aria-label="RAG Document Library"
                >
                  <FileText size={16} />
                </button>
                <button
                  onClick={() => setShowMemoryModal(v => !v)}
                  className={`${styles.iconBtn} ${showMemoryModal ? styles.activeIconBtn : ''}`}
                  title="Manage AI Long-Term Memory"
                  aria-label="Manage AI Memory"
                  data-testid="open-ai-memory-btn"
                >
                  <Brain size={16} />
                </button>
                <button
                  onClick={() => {
                    setIsExpanded(false);
                    setCopilotDisplayMode(displayMode === 'docked' ? 'hover' : 'docked');
                  }}
                  className={`${styles.iconBtn} ${styles.expandBtn} ${displayMode === 'docked' && !isExpanded ? styles.activeIconBtn : ''}`}
                  title={displayMode === 'docked' ? 'Switch to Hover / Peek Drawer' : 'Dock as VS Code Sidebar'}
                  aria-label="Toggle Docked or Hover Mode"
                >
                  {displayMode === 'docked' ? <PanelRight size={16} /> : <Layers size={16} />}
                </button>
                <button
                  onClick={() => setIsExpanded(!isExpanded)}
                  className={`${styles.iconBtn} ${styles.expandBtn}`}
                  title={isExpanded ? 'Exit Full View' : 'Expand Full View'}
                  aria-label={isExpanded ? 'Exit Full View' : 'Expand Full View'}
                >
                  {isExpanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
                </button>
                <button onClick={() => setOpen(false)} className={styles.iconBtn} title="Close" aria-label="Close">
                  <X size={17} />
                </button>
              </div>
            </div>

            {/* Mode Switcher Tabs (or Socratic Contract Banner for Student / Free User) */}
            {roleCfg.supportsAgentMode ? (
              <div className={styles.modeSwitcher}>
                <button
                  onClick={() => handleModeSwitch('chat')}
                  className={`${styles.modeTab} ${mode === 'chat' ? styles.activeModeTab : ''}`}
                >
                  <Bot size={14} />
                  <span>Knowledge &amp; Analytics</span>
                </button>
                <button
                  onClick={() => handleModeSwitch('agent')}
                  className={`${styles.modeTab} ${mode === 'agent' ? styles.activeModeTab : ''}`}
                >
                  <Sparkles size={14} />
                  <span>Agent &amp; Action Mode</span>
                </button>
              </div>
            ) : (
              <div className={styles.socraticBanner}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                  <Lock size={12} /> Socratic Learning Contract Active — Guided Hints &amp; Study Tools
                </span>
                <span className={styles.socraticRoute} style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>
                  {(() => {
                    if (livePageContext.experiment_title) return livePageContext.experiment_title;
                    if (livePageContext.page_title) return livePageContext.page_title;
                    if (livePageContext.problem_slug) return String(livePageContext.problem_slug).replace(/-/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase());
                    const r = String(livePageContext.route || '/');
                    const cleaned = r.split('/').filter(Boolean).filter((seg: string) => !/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(seg));
                    return cleaned.length ? cleaned.map((s: string) => s.replace(/-/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase())).join(' › ') : 'Workspace';
                  })()}
                </span>
              </div>
            )}
            <div className={styles.screenContextBar} data-testid="copilot-screen-context">
              <div className={styles.screenContextPill} title={`Agent sees: ${screenSeeingLabel}`}>
                <span className={styles.screenContextDot} />
                <Eye size={12} />
                <span>Seeing: {screenSeeingLabel}</span>
              </div>
              {livePageContext.language && (
                <span style={{ fontSize: 10.5, fontWeight: 700, padding: '1px 6px', borderRadius: 999, background: '#ede9fe', color: '#5b21b6' }}>
                  {String(livePageContext.language).toUpperCase()}
                </span>
              )}
              {aiQuota && (
                <span
                  data-testid="copilot-quota-badge"
                  title={`${aiQuota.tier_label || 'Plan'}: ${aiQuota.ai_calls_used_today} of ${aiQuota.ai_calls_daily_limit} daily AI messages used`}
                  style={{
                    marginLeft: 'auto',
                    fontSize: 10.5,
                    fontWeight: 700,
                    padding: '2px 7px',
                    borderRadius: 999,
                    whiteSpace: 'nowrap',
                    background: aiQuota.ai_calls_remaining_today <= 2 ? '#fef2f2' : '#f5f3ff',
                    color: aiQuota.ai_calls_remaining_today <= 2 ? '#b91c1c' : '#5b21b6',
                    border: `1px solid ${aiQuota.ai_calls_remaining_today <= 2 ? '#fecaca' : '#ddd6fe'}`,
                  }}
                >
                  {aiQuota.plan_key === 'platform_admin' ? `${aiQuota.ai_calls_used_today} today · Platform Admin` : `${aiQuota.ai_calls_used_today}/${aiQuota.ai_calls_daily_limit} today · ${aiQuota.tier_label ? aiQuota.tier_label.replace(' Plan', '') : (aiQuota.has_pro ? 'Pro' : 'Free')}`}
                </span>
              )}
            </div>
          </div>

          {/* Body Container */}
          <div className={`${styles.bodyContainer} flex flex-1 min-h-0 overflow-hidden`} style={{ minHeight: 0 }}>
            {/* History Sidebar */}
            {showHistorySidebar && (
              <>
                <div
                  className={styles.historyBackdrop}
                  onClick={() => setShowHistorySidebar(false)}
                  aria-hidden="true"
                />
                <div className={styles.historySidebar}>
                <div className={styles.sidebarHeader}>
                  <span className={styles.sidebarTitle}>Past Chats</span>
                  <button onClick={() => setShowHistorySidebar(false)} className={styles.iconBtn}>
                    <X size={14} />
                  </button>
                </div>
                <button onClick={startNewConversation} className={styles.newChatBtn}>
                  <Plus size={14} /> New Conversation
                </button>
                {roleCfg.supportsAgentMode && (
                  <div className={styles.sidebarFilterBar}>
                    <button
                      className={`${styles.sidebarFilterBtn} ${historyFilter === 'all' ? styles.sidebarFilterBtnActive : ''}`}
                      onClick={() => setHistoryFilter('all')}
                    >
                      All ({sessions.length})
                    </button>
                    <button
                      className={`${styles.sidebarFilterBtn} ${historyFilter === 'chat' ? styles.sidebarFilterBtnActive : ''}`}
                      onClick={() => setHistoryFilter('chat')}
                    >
                      Knowledge ({sessions.filter(s => (s.mode || 'chat') === 'chat').length})
                    </button>
                    <button
                      className={`${styles.sidebarFilterBtn} ${historyFilter === 'agent' ? styles.sidebarFilterBtnActive : ''}`}
                      onClick={() => setHistoryFilter('agent')}
                    >
                      Agent ({sessions.filter(s => s.mode === 'agent').length})
                    </button>
                  </div>
                )}
                <div className={styles.sessionList}>
                  {filteredSessions.length === 0 && (
                    <div style={{ padding: '16px 12px', fontSize: 12, color: '#9ca3af', textAlign: 'center' }}>
                      No {historyFilter === 'all' ? '' : historyFilter} sessions recorded.
                    </div>
                  )}
                  {filteredSessions.map(s => (
                    <div
                      key={s.id}
                      onClick={() => {
                        selectSession(s.id);
                        if (!isExpanded) setShowHistorySidebar(false);
                      }}
                      className={`${styles.sessionItem} ${activeSessionId === s.id ? styles.activeSessionItem : ''}`}
                    >
                      <div style={{ minWidth: 0, flex: 1 }}>
                        {renamingId === s.id ? (
                          <input
                            ref={renameInputRef}
                            className={styles.renameInput}
                            value={renameText}
                            onChange={e => setRenameText(e.target.value)}
                            onBlur={() => commitRename(s.id)}
                            onKeyDown={e => {
                              if (e.key === 'Enter') commitRename(s.id);
                              if (e.key === 'Escape') setRenamingId(null);
                            }}
                            onClick={e => e.stopPropagation()}
                            placeholder="Thread title..."
                            autoFocus
                          />
                        ) : (
                          <>
                            <div className={styles.sessionTitle}>
                              {s.is_pinned && (
                                <span className={styles.pinnedBadge}>
                                  <Pin size={9} /> Pinned
                                </span>
                              )}
                              <span>{s.title}</span>
                            </div>
                            <div className={styles.sessionMeta}>
                              {new Date(s.updated_at).toLocaleDateString('en-US', {
                                month: 'short',
                                day: 'numeric',
                              })}{' '}
                              ·{' '}
                              <span
                                className={
                                  (s.mode || 'chat') === 'agent' ? styles.agentModeBadge : styles.chatModeBadge
                                }
                                style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                              >
                                {(s.mode || 'chat') === 'agent' ? (
                                  <>
                                    <Sparkles size={10} /> AGENT
                                  </>
                                ) : (
                                  <>
                                    <MessageSquare size={10} /> KNOWLEDGE
                                  </>
                                )}
                              </span>
                            </div>
                          </>
                        )}
                      </div>
                      <div className={styles.sessionActions}>
                        <button
                          onClick={e => togglePin(e, s)}
                          className={`${styles.sessionActionBtn} ${s.is_pinned ? styles.activePinned : ''}`}
                          title={s.is_pinned ? 'Unpin thread' : 'Pin thread to top'}
                        >
                          {s.is_pinned ? <PinOff size={13} /> : <Pin size={13} />}
                        </button>
                        <button
                          onClick={e => startRename(e, s)}
                          className={styles.sessionActionBtn}
                          title="Rename thread"
                        >
                          <Pencil size={13} />
                        </button>
                        <button
                          onClick={e => deleteSession(e, s.id)}
                          className={`${styles.sessionActionBtn} ${styles.dangerBtn}`}
                          title="Delete thread"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              </>
            )}

            {/* Multi-Format Document Management Drawer */}
            {showDocsModal && (
              <div className={styles.docDrawer}>
                <div className={styles.docDrawerHeader}>
                  <div>
                    <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: '#1f2937' }}>
                      Knowledge Base &amp; RAG Index
                    </h3>
                    <p style={{ margin: '2px 0 0', fontSize: 12, color: '#6b7280' }}>
                      Upload PDFs, Word (.docx), Excel (.xlsx), CSV, or Markdown notes for grounded Q&amp;A.
                    </p>
                  </div>
                  <button onClick={() => setShowDocsModal(false)} className={styles.iconBtn}>
                    <X size={16} />
                  </button>
                </div>

                <div style={{ marginBottom: 14 }}>
                  {(effectiveRole === 'institution_admin' || effectiveRole === 'admin' || effectiveRole === 'platform_admin') && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                      <span style={{ fontSize: 11.5, fontWeight: 600, color: '#4b5563' }}>Visibility:</span>
                      <button
                        type="button"
                        onClick={() => setUploadScope('user')}
                        style={{
                          fontSize: 11.5, padding: '4px 10px', borderRadius: 999, cursor: 'pointer',
                          border: uploadScope === 'user' ? '1px solid #7c3aed' : '1px solid #e5e7eb',
                          background: uploadScope === 'user' ? '#f5f3ff' : '#fff',
                          color: uploadScope === 'user' ? '#6d28d9' : '#4b5563',
                          fontWeight: uploadScope === 'user' ? 700 : 500,
                        }}
                      >
                        Private (only me)
                      </button>
                      <button
                        type="button"
                        onClick={() => setUploadScope('institution')}
                        style={{
                          fontSize: 11.5, padding: '4px 10px', borderRadius: 999, cursor: 'pointer',
                          border: uploadScope === 'institution' ? '1px solid #7c3aed' : '1px solid #e5e7eb',
                          background: uploadScope === 'institution' ? '#f5f3ff' : '#fff',
                          color: uploadScope === 'institution' ? '#6d28d9' : '#4b5563',
                          fontWeight: uploadScope === 'institution' ? 700 : 500,
                        }}
                      >
                        Share with Institution
                      </button>
                    </div>
                  )}
                  <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleFileUpload}
                    accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.png,.jpg,.jpeg,.webp"
                    style={{ display: 'none' }}
                  />
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    disabled={uploadingDoc}
                    className={styles.confirmBtn}
                    style={{ background: '#7c3aed' }}
                  >
                    {uploadingDoc ? (
                      <>
                        <Loader2 size={14} className="animate-spin" /> Indexing Document...
                      </>
                    ) : (
                      <>
                        <Upload size={14} /> Upload Document (.pdf, .docx, .xlsx, .csv, .md)
                      </>
                    )}
                  </button>
                </div>

                <div className={styles.docGrid}>
                  {documents.length === 0 && (
                    <div style={{ textAlign: 'center', padding: '40px 16px', color: '#9ca3af' }}>
                      <FileText size={36} style={{ margin: '0 auto 10px', opacity: 0.5 }} />
                      <p style={{ margin: 0, fontSize: 13, fontWeight: 600 }}>No documents uploaded yet</p>
                      <p style={{ margin: '4px 0 0', fontSize: 12 }}>
                        Upload lab manuals, syllabi, or study notes to query them with AI.
                      </p>
                    </div>
                  )}

                  {documents.map(doc => (
                    <div key={doc.id} className={styles.docCard}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <FileText size={20} color="#7c3aed" />
                        <div>
                          <div style={{ fontSize: 13, fontWeight: 700, color: '#1f2937' }}>{doc.filename}</div>
                          <div style={{ fontSize: 11, color: '#6b7280' }}>
                            {(doc.doc_type || 'pdf').toUpperCase()} · {doc.page_count} sections ·{' '}
                            {doc.chunk_count} chunks · {Math.round(doc.file_size / 1024)} KB
                          </div>
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <button
                          onClick={() => {
                            setAttachedDoc(attachedDoc?.id === doc.id ? null : doc);
                            setShowDocsModal(false);
                          }}
                          className={styles.pillToggle}
                          style={
                            attachedDoc?.id === doc.id
                              ? { background: '#7c3aed', color: '#fff', borderColor: '#7c3aed' }
                              : {}
                          }
                        >
                          {attachedDoc?.id === doc.id ? 'Attached' : 'Attach for RAG'}
                        </button>
                        <button
                          onClick={() => handleDeleteDocument(doc.id)}
                          className={styles.iconBtn}
                          title="Delete document"
                        >
                          <Trash2 size={14} color="#ef4444" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Chat Canvas */}
            <div className={`${styles.chatCanvas} flex flex-1 min-h-0 flex-col overflow-hidden`} style={{ minHeight: 0 }}>
              {/* v4 Structured Long-Term Memory Drawer */}
              {showMemoryModal && (
                <div
                  data-testid="ai-memory-drawer"
                  role="dialog"
                  aria-modal="true"
                  aria-label="AI Long-Term Memory"
                  style={{
                    margin: '8px 14px 4px',
                    padding: '12px 14px',
                    borderRadius: 12,
                    border: '1px solid #ddd6fe',
                    background: '#faf5ff',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 8,
                    maxHeight: 240,
                    overflowY: 'auto',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 800, color: '#5b21b6' }}>
                      <Brain size={14} /> AI Long-Term Memory ({memories.filter(m => m.is_active).length} active)
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowMemoryModal(false)}
                      aria-label="Close AI Long-Term Memory"
                      style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: '#64748b' }}
                    >
                      <X size={14} />
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <select
                      value={newMemoryCat}
                      onChange={e => setNewMemoryCat(e.target.value as any)}
                      style={{ fontSize: 11, padding: '5px 6px', borderRadius: 7, border: '1px solid #c4b5fd', background: '#fff' }}
                    >
                      <option value="preference">Preference</option>
                      <option value="goal">Goal</option>
                      <option value="learning_style">Learning Style</option>
                      <option value="workflow">Workflow</option>
                    </select>
                    <input
                      value={newMemoryText}
                      onChange={e => setNewMemoryText(e.target.value)}
                      onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); handleAddMemory(); } }}
                      placeholder="e.g. Prefer Python 3 examples with Big-O notes..."
                      data-testid="ai-memory-input"
                      style={{ flex: 1, fontSize: 12, padding: '5px 8px', borderRadius: 7, border: '1px solid #c4b5fd', background: '#fff' }}
                    />
                    <button
                      type="button"
                      onClick={handleAddMemory}
                      data-testid="ai-memory-add-btn"
                      style={{ padding: '5px 10px', borderRadius: 7, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 11.5, fontWeight: 700, cursor: 'pointer' }}
                    >
                      Save
                    </button>
                  </div>
                  {loadingMemories ? (
                    <div style={{ fontSize: 11.5, color: '#64748b' }}>Loading saved memories…</div>
                  ) : memories.length === 0 ? (
                    <div style={{ fontSize: 11.5, color: '#64748b' }}>No saved memories yet. Add a preference or goal above so the AI remembers it across chats.</div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                      {memories.map(mem => (
                        <div
                          key={mem.id}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 8,
                            padding: '6px 8px',
                            borderRadius: 8,
                            background: '#fff',
                            border: '1px solid #e9d5ff',
                            opacity: mem.is_active ? 1 : 0.55,
                          }}
                        >
                          <div style={{ fontSize: 11.5, color: '#1e293b', flex: 1 }}>
                            <span style={{ fontSize: 10, fontWeight: 700, color: '#7c3aed', textTransform: 'uppercase', marginRight: 5 }}>
                              [{mem.category}]
                            </span>
                            {mem.content}
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            <button
                              type="button"
                              onClick={() => handleToggleMemory(mem)}
                              style={{ fontSize: 10.5, fontWeight: 700, padding: '2px 6px', borderRadius: 5, border: '1px solid #ddd6fe', background: mem.is_active ? '#f5f3ff' : '#f1f5f9', color: '#6d28d9', cursor: 'pointer' }}
                            >
                              {mem.is_active ? 'Active' : 'Paused'}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteMemory(mem.id)}
                              aria-label="Delete memory"
                              style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer', padding: 2 }}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* v4 Proactive Event-Driven Nudges Strip */}
              {nudges.filter(n => !dismissedNudges[n.id]).length > 0 && (
                <div
                  data-testid="ai-proactive-nudges"
                  className={styles.nudgeStrip}
                >
                  {nudges.filter(n => !dismissedNudges[n.id]).slice(0, 3).map(n => (
                    <div
                      key={n.id}
                      className={styles.nudgePill}
                      style={{
                        border: n.severity === 'warning' ? '1px solid #fde68a' : '1px solid #ddd6fe',
                        background: n.severity === 'warning' ? '#fffbeb' : '#f5f3ff',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => sendMessage(n.prompt)}
                        title={n.description}
                        className={styles.nudgeBtn}
                        style={{
                          color: n.severity === 'warning' ? '#92400e' : '#5b21b6',
                        }}
                      >
                        <Zap size={11} style={{ flexShrink: 0 }} />
                        <span style={{ flexShrink: 0 }}>{n.badge}:</span>
                        <span className={styles.nudgeTitle}>{n.title}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setDismissedNudges(prev => ({ ...prev, [n.id]: true }))}
                        aria-label="Dismiss nudge"
                        className={styles.nudgeDismissBtn}
                      >
                        <X size={10} />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* v4 Async Background Job Live Progress Card */}
              {activeAsyncJob && (
                <div
                  data-testid="ai-async-job-card"
                  style={{
                    margin: '6px 14px 2px',
                    padding: '9px 12px',
                    borderRadius: 10,
                    border: '1px solid #c4b5fd',
                    background: '#f5f3ff',
                    fontSize: 12,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 }}>
                    <span style={{ fontWeight: 700, color: '#4c1d95', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      {activeAsyncJob.status === 'completed' ? <CheckCircle2 size={13} color="#059669" /> : <Loader2 size={13} className="animate-spin" color="#7c3aed" />}
                      {activeAsyncJob.title}
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ fontSize: 11, fontWeight: 700, color: '#6d28d9' }}>{activeAsyncJob.progress_pct}%</span>
                      <button
                        type="button"
                        onClick={() => setActiveAsyncJob(null)}
                        style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: '#94a3b8' }}
                      >
                        <X size={12} />
                      </button>
                    </div>
                  </div>
                  <div style={{ height: 5, borderRadius: 99, background: '#ddd6fe', overflow: 'hidden', marginBottom: 4 }}>
                    <div
                      style={{
                        height: '100%',
                        width: `${activeAsyncJob.progress_pct}%`,
                        background: activeAsyncJob.status === 'failed' ? '#ef4444' : activeAsyncJob.status === 'completed' ? '#10b981' : '#7c3aed',
                        transition: 'width 0.3s ease',
                      }}
                    />
                  </div>
                  <div style={{ fontSize: 11, color: '#475569' }}>{activeAsyncJob.step_message}</div>
                </div>
              )}

              <div ref={scrollRef} className={`${styles.messageStream} flex-1 min-h-0 overflow-y-auto`} style={{ minHeight: 0 }}>
                {loadingMessages && (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 8,
                      padding: 30,
                      color: '#7c3aed',
                    }}
                  >
                    <Loader2 size={18} className="animate-spin" /> Loading session...
                  </div>
                )}

                {/* Empty State / Role-Tailored Suggestions */}
                {!loadingMessages && messages.length === 0 && (
                  <div className={styles.emptyState}>
                    <div className={styles.emptyIconArea}>
                      {mode === 'chat' ? <Bot size={28} /> : <Sparkles size={28} />}
                    </div>
                    <h3 className={styles.emptyTitle}>
                      {mode === 'chat' ? roleCfg.emptyChatTitle : roleCfg.emptyAgentTitle}
                    </h3>
                    <p className={styles.emptySubtitle}>
                      {mode === 'chat' ? roleCfg.emptyChatSub : roleCfg.emptyAgentSub}
                    </p>

                    <div className={styles.suggestionGrid}>
                      {activeSuggestions.map((s, idx) => (
                        <button key={idx} onClick={() => sendMessage(s.text)} className={styles.suggestionChip}>
                          <span className={styles.suggestionIconWrap}>{s.icon}</span>
                          <span className={styles.suggestionText}>{s.text}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Messages Feed */}
                {messages.map((m, i) => (
                  <div
                    key={m.id || i}
                    className={`${styles.messageRow} ${
                      m.role === 'user'
                        ? styles.userMessageRow
                        : m.role === 'system'
                        ? styles.systemMessageRow
                        : styles.assistantMessageRow
                    }`}
                  >
                    {/* Assistant identity badge */}
                    {m.role === 'assistant' && (
                      <div className={styles.assistantHeader}>
                        <div className={styles.assistantAvatar}>
                          <Sparkles size={11} strokeWidth={2.5} />
                        </div>
                        <span className={styles.assistantName}>{roleCfg.title}</span>
                      </div>
                    )}

                    {/* Tool Badges */}
                    {m.tool_calls && m.tool_calls.length > 0 && (
                      <div className={styles.toolBadgesContainer}>
                        {m.tool_calls.map((tc, tcIdx) => (
                          <div key={tcIdx} className={styles.toolBadge}>
                            <Zap size={11} color="#eab308" />
                            <span>{String(tc.tool || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Bubble Content */}
                    <div
                      className={
                        m.role === 'user'
                          ? styles.userBubble
                          : m.role === 'system'
                          ? styles.systemBubble
                          : styles.assistantBubble
                      }
                    >
                      {m.role === 'assistant' ? (
                        <AgentRichMessage content={m.content} onSelectFollowup={(q) => sendMessage(q)} />
                      ) : (
                        <div style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>
                      )}

                      {/* Generated Document Download Card */}
                      {m.generated_doc && (() => {
                        const docFmt = (m.generated_doc.format || 'file').toUpperCase();
                        const fmtPalette =
                          docFmt === 'PDF'
                            ? { bg: 'rgba(225, 29, 72, 0.07)', border: 'rgba(225, 29, 72, 0.24)', color: '#e11d48', badgeBg: 'rgba(225, 29, 72, 0.12)' }
                            : docFmt === 'XLSX'
                            ? { bg: 'rgba(5, 150, 105, 0.07)', border: 'rgba(5, 150, 105, 0.24)', color: '#059669', badgeBg: 'rgba(5, 150, 105, 0.12)' }
                            : docFmt === 'CSV'
                            ? { bg: 'rgba(2, 132, 199, 0.07)', border: 'rgba(2, 132, 199, 0.24)', color: '#0284c7', badgeBg: 'rgba(2, 132, 199, 0.12)' }
                            : { bg: 'rgba(124, 58, 237, 0.08)', border: 'rgba(124, 58, 237, 0.22)', color: '#7c3aed', badgeBg: 'rgba(124, 58, 237, 0.12)' };
                        const sizeBytes = (m.generated_doc as { file_size_bytes?: number }).file_size_bytes;
                        const sizeLabel =
                          sizeBytes && sizeBytes > 0
                            ? sizeBytes >= 1024
                              ? ` · ${(sizeBytes / 1024).toFixed(1)} KB`
                              : ` · ${sizeBytes} B`
                            : '';
                        return (
                          <div
                            data-testid="generated-doc-card"
                            style={{
                              marginTop: 10,
                              padding: '10px 12px',
                              borderRadius: 10,
                              background: fmtPalette.bg,
                              border: `1px solid ${fmtPalette.border}`,
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                              gap: 10,
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
                              <div
                                style={{
                                  width: 34,
                                  height: 34,
                                  borderRadius: 8,
                                  background: fmtPalette.badgeBg,
                                  color: fmtPalette.color,
                                  display: 'flex',
                                  alignItems: 'center',
                                  justifyContent: 'center',
                                  flexShrink: 0,
                                  fontSize: 10,
                                  fontWeight: 800,
                                  letterSpacing: '0.02em',
                                }}
                              >
                                {docFmt.slice(0, 4)}
                              </div>
                              <div style={{ minWidth: 0 }}>
                                <div style={{ fontSize: 12, fontWeight: 700, color: '#1f2937', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                  {m.generated_doc.title}.{m.generated_doc.format}
                                </div>
                                <div style={{ fontSize: 10, color: '#6b7280' }}>
                                  AI Generated Deliverable · {docFmt}{sizeLabel}
                                </div>
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={() => handleDownloadGeneratedDoc(m.generated_doc!)}
                              disabled={downloadingDocId === m.generated_doc.id}
                              className={styles.confirmBtn}
                              style={{ padding: '5px 10px', fontSize: 11, flexShrink: 0 }}
                            >
                              {downloadingDocId === m.generated_doc.id ? (
                                <>
                                  <Loader2 size={12} className="animate-spin" /> Downloading...
                                </>
                              ) : (
                                <>
                                  <Download size={12} /> Download
                                </>
                              )}
                            </button>
                          </div>
                        );
                      })()}

                      {/* Action Preview Card */}
                      {m.pending_action &&
                        !m.applied &&
                        (() => {
                          const payload = m.pending_action;
                          if (!payload) return null;
                          const actionMeta = ACTION_CONFIG[payload.action] || {
                            label: 'Proposed Action Confirmation',
                            badge: 'Action',
                            icon: <AlertCircle size={15} color="#9333ea" />,
                          };

                          const entries = Object.entries(payload).filter(([k]) => {
                            if (['action', 'requires_confirmation', 'draft'].includes(k)) return false;
                            if (k.endsWith('_id') && payload[k.replace('_id', '_name')]) return false;
                            if (k === 'user_id' && payload.full_name) return false;
                            return true;
                          });

                          return (
                            <div className={styles.actionCard}>
                              <div className={styles.actionCardHeader}>
                                <div className={styles.actionHeaderTitle}>
                                  {actionMeta.icon}
                                  <span>{actionMeta.label}</span>
                                </div>
                                <span className={styles.actionBadgeType}>{actionMeta.badge}</span>
                              </div>

                              <PendingActionBody
                                payload={payload}
                                editable={true}
                                onChangePayload={updated => setEditedPayloads(prev => ({ ...prev, [m.id]: updated }))}
                              />

                              <div className={styles.actionFooter} style={{ flexWrap: 'wrap' }}>
                                {queuedApprovals[m.id] ? (
                                  <span
                                    data-testid="queued-for-approval-badge"
                                    style={{
                                      display: 'inline-flex',
                                      alignItems: 'center',
                                      gap: 5,
                                      fontSize: 11.5,
                                      fontWeight: 700,
                                      color: '#5b21b6',
                                      background: '#f5f3ff',
                                      border: '1px solid #c4b5fd',
                                      padding: '5px 10px',
                                      borderRadius: 8,
                                      marginRight: 'auto',
                                    }}
                                  >
                                    <Clock size={12} />
                                    Queued for Approval (#{queuedApprovals[m.id].reference || queuedApprovals[m.id].id.slice(0, 8)})
                                    {queuedApprovals[m.id].expires_at && (
                                      <span style={{ fontWeight: 500, color: '#6d28d9' }}>
                                        · Expires {new Date(queuedApprovals[m.id].expires_at!).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                                      </span>
                                    )}
                                  </span>
                                ) : (
                                  canQueueForApproval && (
                                    <button
                                      type="button"
                                      onClick={() => queueActionForApproval(m, actionMeta.label)}
                                      disabled={executingActionId === m.id || queueingActionId === m.id}
                                      className={styles.cancelBtn}
                                      data-testid="queue-for-approval-btn"
                                      style={{
                                        borderColor: '#c4b5fd',
                                        color: '#6d28d9',
                                        background: '#faf5ff',
                                        marginRight: 'auto',
                                      }}
                                    >
                                      {queueingActionId === m.id ? (
                                        <>
                                          <Loader2 size={13} className="animate-spin" /> Queueing...
                                        </>
                                      ) : (
                                        <>
                                          <ShieldCheck size={13} /> Send to Approval Queue
                                        </>
                                      )}
                                    </button>
                                  )
                                )}
                                <button
                                  onClick={() => cancelAction(m)}
                                  disabled={executingActionId === m.id || queueingActionId === m.id}
                                  className={styles.cancelBtn}
                                >
                                  <X size={13} /> Dismiss
                                </button>
                                <button
                                  onClick={() => confirmAction(m)}
                                  disabled={executingActionId === m.id || queueingActionId === m.id || Boolean(queuedApprovals[m.id])}
                                  className={styles.confirmBtn}
                                >
                                  {executingActionId === m.id ? (
                                    <>
                                      <Loader2 size={13} className="animate-spin" /> Executing...
                                    </>
                                  ) : (
                                    <>
                                      <Check size={13} /> Confirm &amp; Apply
                                    </>
                                  )}
                                </button>
                              </div>
                            </div>
                          );
                        })()}

                      {/* Applied Status Badge */}
                      {m.applied && (
                        <div style={{ marginTop: 8 }}>
                          <span className={styles.appliedBadge}>
                            <CheckCircle2 size={13} /> Executed &amp; Recorded in Audit Log
                          </span>
                        </div>
                      )}

                      {/* v4 Assistant Action Bar: Copy full message + Feedback Loop (Thumbs Up / Down -> Trace Inspector) */}
                      {m.role === 'assistant' && Boolean(m.content?.trim()) && (
                        <div
                          data-testid="message-feedback-bar"
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 8,
                            marginTop: 8,
                            paddingTop: 6,
                            borderTop: '1px solid rgba(124,58,237,0.08)',
                          }}
                        >
                          <button
                            type="button"
                            onClick={() => handleCopyMessage(String(m.id || m.content.slice(0, 24)), m.content)}
                            aria-label="Copy message"
                            data-testid="copy-message-btn"
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 4,
                              padding: '2px 8px',
                              borderRadius: 6,
                              border: copiedMsgId === String(m.id || m.content.slice(0, 24)) ? '1px solid #10b981' : '1px solid #e2e8f0',
                              background: copiedMsgId === String(m.id || m.content.slice(0, 24)) ? '#ecfdf5' : 'transparent',
                              color: copiedMsgId === String(m.id || m.content.slice(0, 24)) ? '#059669' : '#64748b',
                              fontSize: 10.5,
                              fontWeight: 600,
                              cursor: 'pointer',
                            }}
                          >
                            {copiedMsgId === String(m.id || m.content.slice(0, 24)) ? (
                              <>
                                <Check size={11} /> Copied
                              </>
                            ) : (
                              <>
                                <Copy size={11} /> Copy
                              </>
                            )}
                          </button>
                          {m.id && !String(m.id).startsWith('temp-') && !String(m.id).startsWith('local-') && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                              <span style={{ fontSize: 10.5, color: '#94a3b8' }}>Helpful?</span>
                              <button
                                type="button"
                                onClick={() => handleFeedback(m, 'up')}
                                disabled={feedbackBusyId === m.id}
                                aria-label="Thumbs up"
                                data-testid="feedback-thumbs-up"
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: 3,
                                  padding: '2px 7px',
                                  borderRadius: 6,
                                  border: m.feedback_rating === 'up' ? '1px solid #10b981' : '1px solid #e2e8f0',
                                  background: m.feedback_rating === 'up' ? '#ecfdf5' : 'transparent',
                                  color: m.feedback_rating === 'up' ? '#059669' : '#64748b',
                                  fontSize: 11,
                                  cursor: 'pointer',
                                }}
                              >
                                <ThumbsUp size={11} />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleFeedback(m, 'down')}
                                disabled={feedbackBusyId === m.id}
                                aria-label="Thumbs down"
                                data-testid="feedback-thumbs-down"
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: 3,
                                  padding: '2px 7px',
                                  borderRadius: 6,
                                  border: m.feedback_rating === 'down' ? '1px solid #f43f5e' : '1px solid #e2e8f0',
                                  background: m.feedback_rating === 'down' ? '#fff1f2' : 'transparent',
                                  color: m.feedback_rating === 'down' ? '#e11d48' : '#64748b',
                                  fontSize: 11,
                                  cursor: 'pointer',
                                }}
                              >
                                <ThumbsDown size={11} />
                              </button>
                            </div>
                          )}
                        </div>
                      )}

                      {/* Sources / Citations Drawer */}
                      {m.sources && m.sources.length > 0 && (
                        <SourceCitationPills sources={m.sources} />
                      )}
                    </div>
                  </div>
                ))}

                {/* Live SSE Plan Checklist, Tool Timeline & Streaming Preview */}
                {busy && (livePlanSteps.length > 0 || liveTools.length > 0 || streamingText) && (
                  <div className={`${styles.messageRow} ${styles.assistantMessageRow}`}>
                    <div style={{ width: '100%' }}>
                      {livePlanSteps.length > 0 && (
                        <div className={styles.livePlanCard}>
                          <div className={styles.livePlanHeader}>
                            <span>Execution Plan</span>
                            <span>{livePlanSteps.filter(s => s.status === 'completed').length}/{livePlanSteps.length}</span>
                          </div>
                          {livePlanSteps.map(step => (
                            <div key={step.id} className={styles.livePlanStep}>
                              <span style={{ color: step.status === 'completed' ? '#16a34a' : step.status === 'in_progress' ? '#7c3aed' : '#94a3b8' }}>
                                {step.status === 'completed' ? '✓' : step.status === 'in_progress' ? '●' : '○'}
                              </span>
                              <span>{step.title}</span>
                            </div>
                          ))}
                        </div>
                      )}
                      {liveTools.length > 0 && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginBottom: 8 }}>
                          {liveTools.map(t => (
                            <div key={t.id} className={styles.liveToolRow}>
                              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 600 }}>
                                <Wrench size={12} color="#7c3aed" />
                                {t.label}
                              </span>
                              <span style={{ fontSize: 11, color: t.status === 'done' ? '#16a34a' : t.status === 'error' ? '#dc2626' : '#7c3aed' }}>
                                {t.status === 'running' ? 'Running…' : t.status === 'done' ? `${t.duration_ms || 0}ms` : 'Error'}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                      {streamingText && (
                        <div className={styles.assistantBubble} style={{ whiteSpace: 'pre-wrap' }}>
                          {streamingText}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* Thinking / Busy Indicator */}
                {busy && !streamingText && (
                  <div className={`${styles.messageRow} ${styles.assistantMessageRow}`}>
                    <div className={styles.thinkingCard}>
                      <div className={styles.thinkingMainRow}>
                        <div className={styles.aiOrb}>
                          <Sparkles size={16} />
                        </div>
                        <div className={styles.thinkingContent}>
                          <div className={styles.thinkingTitleRow}>
                            <span className={styles.thinkingText}>{roleCfg.title} Thinking</span>
                            <div className={styles.thinkingWave}>
                              <span className={styles.waveDot} />
                              <span className={styles.waveDot} />
                              <span className={styles.waveDot} />
                            </div>
                          </div>
                          <span className={styles.thinkingSub}>
                            {thinkingPhase === 0
                              ? 'Inspecting live workspace & role context...'
                              : thinkingPhase === 1
                              ? 'Running role-scoped tools & database queries...'
                              : 'Synthesizing grounded response...'}
                          </span>
                        </div>
                      </div>
                      <div className={styles.thinkingProgressBar} />
                    </div>
                  </div>
                )}
              </div>

              {/* Composer */}
              <div
                className={`${styles.composerArea} shrink-0 pb-[max(0.75rem,env(safe-area-inset-bottom))]`}
                style={{ flexShrink: 0, paddingBottom: 'max(0.75rem, env(safe-area-inset-bottom))' }}
              >
                <div className={styles.composerTopBar}>
                  <div className={styles.pillToggleGroup}>
                    <button
                      onClick={() => setWebSearch(!webSearch)}
                      className={`${styles.pillToggle} ${webSearch ? styles.pillToggleActive : ''}`}
                      title="Toggle live Web Search"
                    >
                      <Globe size={12} />
                      <span>{webSearch ? 'Web: Active' : 'Web Search'}</span>
                    </button>

                    {attachedDoc ? (
                      <div className={styles.pdfChip}>
                        <FileText size={11} />
                        <span>{attachedDoc.filename}</span>
                        <button
                          onClick={() => setAttachedDoc(null)}
                          style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 0 }}
                        >
                          <X size={11} />
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setShowDocsModal(true)}
                        className={styles.pillToggle}
                        title="Attach Document for RAG (.pdf, .docx, .xlsx, .csv, .md, .png, .jpg)"
                      >
                        <FileText size={12} />
                        <span>Attach Doc</span>
                      </button>
                    )}

                    <input
                      ref={imageInputRef}
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      style={{ display: 'none' }}
                      onChange={e => {
                        const f = e.target.files?.[0];
                        if (f) handleAttachImageFile(f);
                        e.target.value = '';
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => imageInputRef.current?.click()}
                      className={`${styles.pillToggle} ${attachedImages.length > 0 ? styles.pillToggleActive : ''}`}
                      title="Attach or paste image screenshot/diagram (PNG, JPEG, WEBP)"
                      data-testid="attach-image-btn"
                    >
                      <ImageIcon size={12} />
                      <span>{attachedImages.length > 0 ? `Image (${attachedImages.length})` : 'Image'}</span>
                    </button>

                    {roleCfg.supportsAgentMode && (
                      <button
                        type="button"
                        onClick={handleLaunchBackgroundJob}
                        className={styles.pillToggle}
                        title="Run heavy workflow as an async background job with live progress"
                        data-testid="launch-async-job-btn"
                      >
                        <PlayCircle size={12} />
                        <span>Async Job</span>
                      </button>
                    )}
                  </div>

                  <div className={styles.composerHint}>
                    Press <strong>Enter</strong> to send
                  </div>
                </div>

                  {attachedImages.length > 0 && (
                    <div
                      data-testid="attached-images-strip"
                      style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 6, width: '100%' }}
                    >
                      {attachedImages.map((img, i) => (
                        <div
                          key={i}
                          style={{
                            position: 'relative',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 5,
                            padding: '3px 7px',
                            borderRadius: 8,
                            border: '1px solid #ddd6fe',
                            background: '#f5f3ff',
                            fontSize: 11,
                          }}
                        >
                          <img src={img.data_url} alt={img.filename} style={{ width: 24, height: 24, borderRadius: 4, objectFit: 'cover' }} />
                          <span style={{ maxWidth: 110, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{img.filename}</span>
                          <button
                            type="button"
                            onClick={() => setAttachedImages(prev => prev.filter((_, idx) => idx !== i))}
                            style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 0, color: '#64748b' }}
                          >
                            <X size={11} />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                <form
                  onSubmit={e => {
                    e.preventDefault();
                    sendMessage();
                  }}
                  className={styles.composerForm}
                >
                  <textarea
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onPaste={handleComposerPaste}
                    onKeyDown={e => {
                      if (e.nativeEvent.isComposing || (e as any).keyCode === 229) return;
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        sendMessage();
                      }
                    }}
                    placeholder={mode === 'chat' ? roleCfg.chatPlaceholder : roleCfg.agentPlaceholder}
                    rows={1}
                    className={styles.composerTextarea}
                  />

                  <button
                    type="button"
                    onClick={() => {
                      if (!voice.supported) {
                        toast.info('Voice input requires a browser supporting Web Speech API.');
                        return;
                      }
                      if (voice.listening) voice.stop();
                      else voice.start(transcript => setInput(prev => (prev ? `${prev} ${transcript}` : transcript)));
                    }}
                    className={`${styles.micBtn} ${voice.listening ? styles.micBtnActive : ''}`}
                    title={!voice.supported ? 'Voice input requires Chrome, Edge, or Safari' : voice.listening ? 'Stop voice input' : 'Voice input (speech to text)'}
                    aria-label="Voice input"
                    disabled={busy || !voice.supported}
                    style={!voice.supported ? { opacity: 0.4, cursor: 'not-allowed' } : undefined}
                  >
                    {voice.listening ? <MicOff size={15} /> : <Mic size={15} />}
                  </button>

                  {busy ? (
                    <button
                      type="button"
                      onClick={stopGeneration}
                      className={styles.stopBtn}
                      title="Stop generating"
                      aria-label="Stop generating"
                    >
                      <Square size={14} />
                    </button>
                  ) : (
                    <button
                      type="submit"
                      disabled={!input.trim() && attachedImages.length === 0}
                      className={styles.sendBtn}
                      aria-label="Send"
                    >
                      <Send size={16} />
                    </button>
                  )}
                </form>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
