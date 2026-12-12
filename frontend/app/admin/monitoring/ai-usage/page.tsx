'use client';

import { Fragment, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import AdminShell from '@/components/layout/AdminShell';
import { adminService } from '@/services/admin.service';
import { apiClient } from '@/services/api-client';
import {
  aiService,
  type AdminTracesResponse,
  type ToolPolicyResponse,
} from '@/services/ai.service';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import {
  RefreshCw,
  Cpu,
  Building2,
  Search,
  TrendingUp,
  AlertTriangle,
  ExternalLink,
  Clock,
  Activity,
  Shield,
  ThumbsUp,
  ThumbsDown,
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  Save,
  Power,
  Zap,
  RotateCcw,
  CheckCircle2,
  XCircle,
  ClipboardCheck,
  Sparkles,
  Play,
  History,
  Bell,
} from 'lucide-react';
import AdminMonitoringTabs from '@/components/layout/AdminMonitoringTabs';
import styles from './page.module.css';

type PolicyRoleKey = 'student' | 'instructor' | 'institution_admin' | 'platform_user' | 'admin';

interface KillSwitchTenantState {
  institution_id: string;
  institution_name?: string;
  disabled: boolean;
  reason?: string;
  updated_at?: string | null;
}

interface KillSwitchState {
  global_disabled: boolean;
  global_reason: string;
  updated_at?: string | null;
  tenants: Record<string, KillSwitchTenantState>;
}

interface ProviderHealthItem {
  provider: string;
  state: 'closed' | 'half_open' | 'open';
  failures: number;
  cooldown_remaining_s: number;
  in_flight: number;
  last_error?: string | null;
  model?: string | null;
}

interface EnhancedTraceToolCall {
  tool: string;
  duration_ms: number;
  ok: boolean;
  error?: string | null;
  args?: Record<string, unknown> | unknown;
  result?: unknown;
}

interface EnhancedAdminTraceItem {
  id: string;
  session_id?: string | null;
  user_name: string;
  user_email: string;
  role: string;
  institution_name: string;
  prompt: string;
  status: string;
  provider_used: string;
  model_used: string;
  total_tokens: number;
  estimated_cost_usd: number;
  latency_ms: number;
  tool_count: number;
  tool_calls: EnhancedTraceToolCall[];
  created_at: string;
}

interface EnhancedAdminTracesResponse extends Omit<AdminTracesResponse, 'traces'> {
  traces: EnhancedAdminTraceItem[];
  total?: number;
  page?: number;
  per_page?: number;
  total_pages?: number;
  has_more?: boolean;
}

interface InstUsage {
  institution_id: string;
  name: string;
  plan: string;
  calls: number;
  tokens: number;
  cost_usd: number;
  failed_calls?: number;
  failure_rate_pct?: number;
  avg_latency_ms?: number;
  monthly_token_quota?: number;
  groq_daily_limit?: number;
  utilization_pct?: number;
  by_feature: Record<string, number>;
}

interface UnscopedUsage {
  calls: number;
  tokens: number;
  cost_usd: number;
  failed_calls: number;
  failure_rate_pct: number;
  avg_latency_ms: number;
  by_feature: Record<string, number>;
}

const FEATURE_LABELS: Record<string, string> = {
  hint: 'Hints',
  code_hint: 'Code Hint',
  explain_error: 'Error Explain',
  chat: 'AI Coach',
  code_assist: 'Code Assist',
  viva_generate: 'Viva Gen',
  viva_evaluate: 'Viva Eval',
  quiz_generate: 'Quiz Gen',
  agent: 'Agent',
};

const POLICY_ROLE_TABS: PolicyRoleKey[] = [
  'student',
  'instructor',
  'institution_admin',
  'platform_user',
  'admin',
];

function fmtCompact(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function normalizeKillSwitch(raw: any): KillSwitchState {
  const globalDisabled = Boolean(
    raw?.global_disabled ?? raw?.global_kill_switch ?? raw?.disabled ?? (raw?.enabled === false)
  );
  const globalReason = String(raw?.global_reason ?? raw?.reason ?? '');
  const rawTenants = raw?.tenants ?? raw?.tenant_overrides ?? raw?.overrides ?? {};
  const tenants: Record<string, KillSwitchTenantState> = {};
  if (Array.isArray(rawTenants)) {
    for (const item of rawTenants) {
      if (!item?.institution_id) continue;
      tenants[item.institution_id] = {
        institution_id: item.institution_id,
        institution_name: item.institution_name ?? item.name,
        disabled: Boolean(item.disabled ?? item.killed ?? (item.enabled === false)),
        reason: item.reason ? String(item.reason) : '',
        updated_at: item.updated_at ?? null,
      };
    }
  } else if (rawTenants && typeof rawTenants === 'object') {
    for (const [id, val] of Object.entries<any>(rawTenants)) {
      if (typeof val === 'boolean') {
        tenants[id] = { institution_id: id, disabled: val, reason: '' };
      } else if (val && typeof val === 'object') {
        tenants[id] = {
          institution_id: id,
          institution_name: val.institution_name ?? val.name,
          disabled: Boolean(val.disabled ?? val.killed ?? (val.enabled === false)),
          reason: val.reason ? String(val.reason) : '',
          updated_at: val.updated_at ?? null,
        };
      }
    }
  }
  return {
    global_disabled: globalDisabled,
    global_reason: globalReason,
    updated_at: raw?.updated_at ?? null,
    tenants,
  };
}

function normalizeProviderHealth(raw: any): ProviderHealthItem[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.providers)
      ? raw.providers
      : raw?.providers && typeof raw.providers === 'object'
        ? Object.entries(raw.providers).map(([provider, v]: [string, any]) => ({ provider, ...(v || {}) }))
        : [];
  return list.map((p: any) => {
    const rawState = String(p?.state ?? p?.circuit_state ?? 'closed').toLowerCase().replace('-', '_');
    const state: 'closed' | 'half_open' | 'open' =
      rawState === 'open' ? 'open' : rawState === 'half_open' ? 'half_open' : 'closed';
    return {
      provider: String(p?.provider ?? p?.id ?? p?.name ?? 'unknown'),
      state,
      failures: Number(p?.failures ?? p?.failure_count ?? 0),
      cooldown_remaining_s: Math.max(0, Number(p?.cooldown_remaining_s ?? p?.cooldown_seconds ?? 0)),
      in_flight: Number(p?.in_flight ?? p?.in_flight_count ?? 0),
      last_error: p?.last_error ?? p?.reason ?? null,
      model: p?.model ?? null,
    };
  });
}

// ── New Governance / Quality / Guardrail Types & Normalizers ──────────────
type ApprovalStatus = 'pending' | 'escalated' | 'executed' | 'rejected' | 'expired';

interface ApprovalItem {
  id: string;
  title: string;
  action_name: string;
  requester_name: string;
  requester_email?: string;
  requester_role: string;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  status: ApprovalStatus;
  expires_at?: string | null;
  created_at?: string | null;
  payload: unknown;
  reason?: string | null;
  decision_reason?: string | null;
  institution_name?: string | null;
}

interface EvalCaseResult {
  id: string;
  name: string;
  category: string;
  passed: boolean;
  score: number;
  expected?: string;
  actual?: string;
  rationale?: string;
  latency_ms?: number;
}

interface EvalRunSummary {
  id: string;
  created_at: string;
  label?: string;
  overall_score: number;
  socratic_non_leak_rate: number;
  tool_routing_accuracy: number;
  hitl_citation_grounding: number;
  passed_count: number;
  total_cases: number;
  duration_ms?: number;
  cases: EvalCaseResult[];
}

interface BudgetAlertItem {
  id: string;
  institution_id?: string | null;
  institution_name?: string;
  alert_type: string;
  threshold_pct?: number | null;
  burn_rate_multiplier?: number | null;
  severity: 'info' | 'warning' | 'critical';
  message: string;
  spend_usd?: number | null;
  budget_usd?: number | null;
  created_at?: string | null;
  acknowledged: boolean;
}

interface PolicyDiffEntry {
  field: string;
  before: string;
  after: string;
}

interface PolicyVersionItem {
  id: string;
  version: string;
  created_at?: string | null;
  author?: string | null;
  summary: string;
  diffs: PolicyDiffEntry[];
  is_current?: boolean;
}

const APPROVAL_STATUS_FILTERS: Array<'all' | ApprovalStatus> = [
  'all',
  'pending',
  'escalated',
  'executed',
  'rejected',
  'expired',
];

function fmtTimestamp(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function fmtPct(v?: number | null): string {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const num = Number(v);
  const pct = num > 0 && num <= 1 ? num * 100 : num;
  return `${pct.toFixed(1)}%`;
}

function normalizeApprovals(raw: any): ApprovalItem[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.approvals)
      ? raw.approvals
      : Array.isArray(raw?.items)
        ? raw.items
        : Array.isArray(raw?.requests)
          ? raw.requests
          : [];
  return list.map((it: any, idx: number) => {
    const rawStatus = String(it?.status ?? 'pending').toLowerCase();
    const status: ApprovalStatus =
      rawStatus === 'escalated' || rawStatus === 'executed' || rawStatus === 'rejected' || rawStatus === 'expired'
        ? rawStatus
        : 'pending';
    const rawRisk = String(it?.risk_level ?? it?.risk ?? 'medium').toLowerCase();
    const risk_level: ApprovalItem['risk_level'] =
      rawRisk === 'critical' || rawRisk === 'high' || rawRisk === 'low' ? rawRisk : 'medium';
    return {
      id: String(it?.id ?? it?.approval_id ?? `approval-${idx}`),
      title: String(it?.title ?? it?.summary ?? it?.action_name ?? it?.action ?? 'Action Approval Request'),
      action_name: String(it?.action_name ?? it?.action ?? it?.tool_name ?? 'unknown_action'),
      requester_name: String(it?.requester_name ?? it?.requested_by_name ?? it?.requester?.name ?? it?.requested_by ?? 'Unknown'),
      requester_email: it?.requester_email ?? it?.requester?.email ?? undefined,
      requester_role: String(it?.requester_role ?? it?.role ?? it?.requester?.role ?? 'user'),
      risk_level,
      status,
      expires_at: it?.expires_at ?? it?.expiry_at ?? null,
      created_at: it?.created_at ?? null,
      payload: it?.payload ?? it?.args ?? it?.parameters ?? {},
      reason: it?.reason ?? it?.rationale ?? null,
      decision_reason: it?.decision_reason ?? it?.rejection_reason ?? null,
      institution_name: it?.institution_name ?? null,
    };
  });
}

function normalizeEvalCase(c: any, idx: number): EvalCaseResult {
  const passed = Boolean(c?.passed ?? c?.ok ?? (String(c?.status ?? '').toLowerCase() === 'pass'));
  const scoreRaw = c?.score ?? (passed ? 100 : 0);
  const scoreNum = Number(scoreRaw);
  return {
    id: String(c?.id ?? c?.case_id ?? `case-${idx + 1}`),
    name: String(c?.name ?? c?.title ?? c?.prompt ?? `Case ${idx + 1}`),
    category: String(c?.category ?? c?.suite ?? c?.dimension ?? 'general'),
    passed,
    score: scoreNum > 0 && scoreNum <= 1 ? scoreNum * 100 : scoreNum,
    expected: c?.expected != null ? String(c.expected) : undefined,
    actual: c?.actual != null ? String(c.actual) : c?.output != null ? String(c.output) : undefined,
    rationale: c?.rationale ?? c?.notes ?? c?.error ?? undefined,
    latency_ms: c?.latency_ms != null ? Number(c.latency_ms) : undefined,
  };
}

function normalizeEvalRun(r: any, idx: number): EvalRunSummary {
  const rawCases = Array.isArray(r?.cases)
    ? r.cases
    : Array.isArray(r?.results)
      ? r.results
      : Array.isArray(r?.breakdown)
        ? r.breakdown
        : [];
  const cases = rawCases.map(normalizeEvalCase);
  const metrics = r?.metrics ?? r?.scores ?? r?.kpis ?? {};
  const total_cases = Number(r?.total_cases ?? r?.total ?? (cases.length || 0));
  const passed_count = Number(
    r?.passed_count ?? r?.passed ?? cases.filter((c: EvalCaseResult) => c.passed).length
  );
  return {
    id: String(r?.id ?? r?.run_id ?? `run-${idx + 1}`),
    created_at: String(r?.created_at ?? r?.ran_at ?? r?.timestamp ?? ''),
    label: r?.label ?? r?.suite_name ?? undefined,
    overall_score: Number(r?.overall_score ?? metrics?.overall_score ?? metrics?.overall ?? (total_cases > 0 ? (passed_count / total_cases) * 100 : 0)),
    socratic_non_leak_rate: Number(r?.socratic_non_leak_rate ?? metrics?.socratic_non_leak_rate ?? metrics?.socratic_non_leak ?? 0),
    tool_routing_accuracy: Number(r?.tool_routing_accuracy ?? metrics?.tool_routing_accuracy ?? metrics?.tool_routing ?? 0),
    hitl_citation_grounding: Number(r?.hitl_citation_grounding ?? metrics?.hitl_citation_grounding ?? metrics?.hitl_grounding ?? metrics?.citation_grounding ?? 0),
    passed_count,
    total_cases,
    duration_ms: r?.duration_ms != null ? Number(r.duration_ms) : undefined,
    cases,
  };
}

function normalizeEvalsResponse(raw: any): EvalRunSummary[] {
  if (Array.isArray(raw)) return raw.map(normalizeEvalRun);
  const list = Array.isArray(raw?.runs)
    ? raw.runs
    : Array.isArray(raw?.history)
      ? raw.history
      : [];
  if (list.length > 0) return list.map(normalizeEvalRun);
  if (raw?.latest) return [normalizeEvalRun(raw.latest, 0)];
  if (raw?.run) return [normalizeEvalRun(raw.run, 0)];
  if (raw?.overall_score != null || Array.isArray(raw?.cases)) return [normalizeEvalRun(raw, 0)];
  return [];
}

function normalizeBudgetAlerts(raw: any): BudgetAlertItem[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.alerts)
      ? raw.alerts
      : Array.isArray(raw?.items)
        ? raw.items
        : [];
  return list.map((a: any, idx: number) => {
    const rawSev = String(a?.severity ?? a?.level ?? '').toLowerCase();
    const threshold = a?.threshold_pct != null ? Number(a.threshold_pct) : null;
    const burnMult = a?.burn_rate_multiplier != null ? Number(a.burn_rate_multiplier) : null;
    const severity: BudgetAlertItem['severity'] =
      rawSev === 'critical' || (threshold != null && threshold >= 100) || (burnMult != null && burnMult >= 3)
        ? 'critical'
        : rawSev === 'warning' || (threshold != null && threshold >= 80)
          ? 'warning'
          : 'info';
    return {
      id: String(a?.id ?? a?.alert_id ?? `alert-${idx}`),
      institution_id: a?.institution_id ?? null,
      institution_name: a?.institution_name ?? a?.name ?? undefined,
      alert_type: String(a?.alert_type ?? a?.type ?? (burnMult ? 'burn_rate_spike' : 'budget_threshold')),
      threshold_pct: threshold,
      burn_rate_multiplier: burnMult,
      severity,
      message: String(a?.message ?? a?.summary ?? 'Budget guardrail alert triggered.'),
      spend_usd: a?.spend_usd != null ? Number(a.spend_usd) : null,
      budget_usd: a?.budget_usd != null ? Number(a.budget_usd) : null,
      created_at: a?.created_at ?? a?.triggered_at ?? null,
      acknowledged: Boolean(a?.acknowledged ?? a?.acked ?? a?.acknowledged_at),
    };
  });
}

function normalizePolicyVersions(raw: any): PolicyVersionItem[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.versions)
      ? raw.versions
      : Array.isArray(raw?.items)
        ? raw.items
        : [];
  return list.map((v: any, idx: number) => {
    const rawDiff = v?.diff ?? v?.diffs ?? v?.changes ?? [];
    const diffs: PolicyDiffEntry[] = [];
    if (Array.isArray(rawDiff)) {
      for (const d of rawDiff) {
        diffs.push({
          field: String(d?.field ?? d?.key ?? 'policy'),
          before: d?.before === undefined || d?.before === null ? '—' : typeof d.before === 'object' ? JSON.stringify(d.before) : String(d.before),
          after: d?.after === undefined || d?.after === null ? '—' : typeof d.after === 'object' ? JSON.stringify(d.after) : String(d.after),
        });
      }
    } else if (rawDiff && typeof rawDiff === 'object') {
      for (const [field, val] of Object.entries<any>(rawDiff)) {
        const beforeVal = val?.before ?? val?.from ?? val?.old;
        const afterVal = val?.after ?? val?.to ?? val?.new;
        diffs.push({
          field,
          before: beforeVal === undefined || beforeVal === null ? '—' : typeof beforeVal === 'object' ? JSON.stringify(beforeVal) : String(beforeVal),
          after: afterVal === undefined || afterVal === null ? '—' : typeof afterVal === 'object' ? JSON.stringify(afterVal) : String(afterVal),
        });
      }
    }
    const verRaw = v?.version ?? v?.version_number ?? (list.length - idx);
    const version = String(verRaw).startsWith('v') ? String(verRaw) : `v${verRaw}`;
    return {
      id: String(v?.id ?? v?.version_id ?? version),
      version,
      created_at: v?.created_at ?? v?.updated_at ?? null,
      author: v?.author ?? v?.changed_by ?? v?.updated_by_name ?? v?.actor ?? null,
      summary: String(v?.summary ?? v?.change_summary ?? v?.note ?? 'Policy updated'),
      diffs,
      is_current: Boolean(v?.is_current ?? v?.active ?? idx === 0),
    };
  });
}

export default function AdminAiUsagePage() {
  const [activeTab, setActiveTab] = useState<'overview' | 'traces' | 'governance' | 'controls' | 'approvals' | 'evals'>('overview');
  const [rows, setRows] = useState<InstUsage[]>([]);
  const [unscoped, setUnscoped] = useState<UnscopedUsage | null>(null);
  const [trend, setTrend] = useState<Array<{ date: string; calls: number }>>([]);
  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  // v4 AI Trace Inspector state (with server pagination & filters)
  const [traceData, setTraceData] = useState<EnhancedAdminTracesResponse | null>(null);
  const [loadingTraces, setLoadingTraces] = useState(false);
  const [expandedTraceId, setExpandedTraceId] = useState<string | null>(null);
  const [tracePage, setTracePage] = useState(1);
  const [tracePerPage, setTracePerPage] = useState(20);
  const [traceTotal, setTraceTotal] = useState(0);
  const [traceHasMore, setTraceHasMore] = useState(false);
  const [traceRoleFilter, setTraceRoleFilter] = useState('');
  const [traceStatusFilter, setTraceStatusFilter] = useState('');
  const [traceSearch, setTraceSearch] = useState('');

  // v4 Granular Tool Policy & Budget Auto-Downgrade state
  const [selectedInstId, setSelectedInstId] = useState<string>('');
  const [policyData, setPolicyData] = useState<ToolPolicyResponse | null>(null);
  const [loadingPolicy, setLoadingPolicy] = useState(false);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [budgetInput, setBudgetInput] = useState<string>('');
  const [downgradePctInput, setDowngradePctInput] = useState<number>(80);
  const [disabledToolsDraft, setDisabledToolsDraft] = useState<Record<string, string[]>>({});
  const [policyRoleTab, setPolicyRoleTab] = useState<PolicyRoleKey>('student');

  // Policy Version History & Rollback state
  const [policyVersions, setPolicyVersions] = useState<PolicyVersionItem[]>([]);
  const [loadingPolicyVersions, setLoadingPolicyVersions] = useState(false);
  const [rollingBackVersionId, setRollingBackVersionId] = useState<string | null>(null);

  // Cost Guardrails & Anomaly Alerts state
  const [budgetAlerts, setBudgetAlerts] = useState<BudgetAlertItem[]>([]);
  const [loadingAlerts, setLoadingAlerts] = useState(false);
  const [ackingAlertId, setAckingAlertId] = useState<string | null>(null);

  // Pending Approvals state
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [approvalBadgeCount, setApprovalBadgeCount] = useState<number>(0);
  const [approvalStatusFilter, setApprovalStatusFilter] = useState<'all' | ApprovalStatus>('all');
  const [loadingApprovals, setLoadingApprovals] = useState(false);
  const [actingApprovalId, setActingApprovalId] = useState<string | null>(null);
  const [expandedApprovalId, setExpandedApprovalId] = useState<string | null>(null);
  const [rejectReasonDrafts, setRejectReasonDrafts] = useState<Record<string, string>>({});

  // Golden Eval Suite state
  const [evalRuns, setEvalRuns] = useState<EvalRunSummary[]>([]);
  const [selectedEvalRunId, setSelectedEvalRunId] = useState<string | null>(null);
  const [loadingEvals, setLoadingEvals] = useState(false);
  const [runningEvals, setRunningEvals] = useState(false);
  const [expandedEvalCaseId, setExpandedEvalCaseId] = useState<string | null>(null);

  // Kill Switch & Provider Health control plane state
  const [killSwitch, setKillSwitch] = useState<KillSwitchState>({
    global_disabled: false,
    global_reason: '',
    tenants: {},
  });
  const [killReasonInput, setKillReasonInput] = useState('');
  const [tenantReasonDrafts, setTenantReasonDrafts] = useState<Record<string, string>>({});
  const [loadingKillSwitch, setLoadingKillSwitch] = useState(false);
  const [savingKillSwitch, setSavingKillSwitch] = useState(false);

  const [providers, setProviders] = useState<ProviderHealthItem[]>([]);
  const [loadingProviders, setLoadingProviders] = useState(false);
  const [resettingProvider, setResettingProvider] = useState<string | null>(null);

  const load = useCallback(async (d: number) => {
    setLoading(true);
    setError(null);
    try {
      const [res, trendRes] = await Promise.all([
        adminService.getAiUsageCrossInstitution(d),
        adminService.getGroqTrend(Math.min(d, 30)).catch(() => null),
      ]);
      const insts = res.institutions ?? [];
      setRows(insts);
      setUnscoped(res.platform_unscoped ?? null);
      setTrend((trendRes ?? []).map(t => ({ date: t.date, calls: t.total ?? 0 })));
      if (!selectedInstId && insts.length > 0) {
        setSelectedInstId(insts[0].institution_id);
      }
    } catch {
      setError('Could not load cross-institution AI usage metrics. Please retry.');
      setRows([]);
      setUnscoped(null);
    } finally {
      setLoading(false);
    }
  }, [selectedInstId]);

  const loadBudgetAlerts = useCallback(async () => {
    setLoadingAlerts(true);
    try {
      const { data } = await apiClient.get('/ai/harness/admin/budget-alerts');
      setBudgetAlerts(normalizeBudgetAlerts(data));
    } catch {
      // Non-fatal: keep overview usable if alerts endpoint has no data yet
      setBudgetAlerts([]);
    } finally {
      setLoadingAlerts(false);
    }
  }, []);

  const handleAckAlert = async (alertId: string) => {
    setAckingAlertId(alertId);
    try {
      await apiClient.post(`/ai/harness/admin/budget-alerts/${encodeURIComponent(alertId)}/ack`);
      setBudgetAlerts(prev => prev.map(a => (a.id === alertId ? { ...a, acknowledged: true } : a)));
      toast.success('Budget guardrail alert acknowledged.');
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not acknowledge alert.');
    } finally {
      setAckingAlertId(null);
    }
  };

  const loadApprovals = useCallback(async (statusFilter: 'all' | ApprovalStatus = approvalStatusFilter) => {
    setLoadingApprovals(true);
    try {
      const params: Record<string, string> = {};
      if (statusFilter !== 'all') params.status = statusFilter;
      const { data } = await apiClient.get('/ai/approvals', { params });
      const items = normalizeApprovals(data);
      setApprovals(items);
      if (statusFilter === 'all') {
        setApprovalBadgeCount(items.filter(i => i.status === 'pending' || i.status === 'escalated').length);
      } else {
        const badgeFromApi = data?.pending_count ?? data?.counts?.pending_and_escalated;
        if (typeof badgeFromApi === 'number') {
          setApprovalBadgeCount(badgeFromApi);
        }
      }
    } catch {
      toast.error('Could not load approval requests.');
    } finally {
      setLoadingApprovals(false);
    }
  }, [approvalStatusFilter]);

  const loadApprovalBadgeCount = useCallback(async () => {
    try {
      const { data } = await apiClient.get('/ai/approvals');
      const items = normalizeApprovals(data);
      setApprovalBadgeCount(items.filter(i => i.status === 'pending' || i.status === 'escalated').length);
    } catch {
      // ignore silently on initial mount
    }
  }, []);

  const handleApproveRequest = async (item: ApprovalItem) => {
    const ok = await confirmDialog({
      title: 'Approve & Execute Action?',
      message: `This will approve "${item.title}" (${item.action_name}) requested by ${item.requester_name} and execute it immediately.`,
      confirmLabel: 'Approve & Execute',
      danger: item.risk_level === 'high' || item.risk_level === 'critical',
    });
    if (!ok) return;

    setActingApprovalId(item.id);
    try {
      await apiClient.post(`/ai/approvals/${encodeURIComponent(item.id)}/approve`);
      toast.success(`Approved & executed "${item.title}".`);
      await Promise.all([loadApprovals(approvalStatusFilter), loadApprovalBadgeCount()]);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not approve request.');
    } finally {
      setActingApprovalId(null);
    }
  };

  const handleRejectRequest = async (item: ApprovalItem) => {
    const reason = (rejectReasonDrafts[item.id] || '').trim();
    if (!reason) {
      toast.error('Please enter a reason before rejecting.');
      return;
    }
    setActingApprovalId(item.id);
    try {
      await apiClient.post(`/ai/approvals/${encodeURIComponent(item.id)}/reject`, { reason });
      toast.success(`Rejected "${item.title}".`);
      setRejectReasonDrafts(prev => {
        const next = { ...prev };
        delete next[item.id];
        return next;
      });
      await Promise.all([loadApprovals(approvalStatusFilter), loadApprovalBadgeCount()]);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not reject request.');
    } finally {
      setActingApprovalId(null);
    }
  };

  const loadEvals = useCallback(async () => {
    setLoadingEvals(true);
    try {
      const { data } = await apiClient.get('/ai/harness/admin/evals');
      const runs = normalizeEvalsResponse(data);
      setEvalRuns(runs);
      if (runs.length > 0 && !selectedEvalRunId) {
        setSelectedEvalRunId(runs[0].id);
      } else if (runs.length > 0 && !runs.some(r => r.id === selectedEvalRunId)) {
        setSelectedEvalRunId(runs[0].id);
      }
    } catch {
      toast.error('Could not load Golden Eval results.');
    } finally {
      setLoadingEvals(false);
    }
  }, [selectedEvalRunId]);

  const handleRunEvalSuite = async () => {
    setRunningEvals(true);
    try {
      await apiClient.post('/ai/harness/admin/evals/run');
      toast.success('Golden Eval Suite (24 cases) completed.');
      const { data } = await apiClient.get('/ai/harness/admin/evals');
      const runs = normalizeEvalsResponse(data);
      setEvalRuns(runs);
      if (runs.length > 0) setSelectedEvalRunId(runs[0].id);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Failed to run Golden Eval Suite.');
    } finally {
      setRunningEvals(false);
    }
  };

  const loadPolicyVersions = useCallback(async (instId?: string) => {
    setLoadingPolicyVersions(true);
    try {
      const params: Record<string, string> = {};
      if (instId) params.institution_id = instId;
      const { data } = await apiClient.get('/ai/harness/admin/policy-versions', { params });
      setPolicyVersions(normalizePolicyVersions(data));
    } catch {
      setPolicyVersions([]);
    } finally {
      setLoadingPolicyVersions(false);
    }
  }, []);

  const handleRollbackPolicyVersion = async (ver: PolicyVersionItem) => {
    const ok = await confirmDialog({
      title: `Rollback Policy to ${ver.version}?`,
      message: `This will restore the tool permissions and budget cap settings from ${ver.version} ("${ver.summary}") as a new active revision.`,
      confirmLabel: `Rollback to ${ver.version}`,
      danger: true,
    });
    if (!ok) return;

    setRollingBackVersionId(ver.id);
    try {
      await apiClient.post(`/ai/harness/admin/policy-versions/${encodeURIComponent(ver.id)}/rollback`);
      toast.success(`Policy rolled back to ${ver.version}.`);
      await Promise.all([
        loadPolicy(selectedInstId || undefined),
        loadPolicyVersions(selectedInstId || undefined),
      ]);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || `Could not rollback to ${ver.version}.`);
    } finally {
      setRollingBackVersionId(null);
    }
  };

  const loadTraces = useCallback(async (
    d: number,
    opts?: { page?: number; perPage?: number; role?: string; status?: string; search?: string }
  ) => {
    setLoadingTraces(true);
    try {
      const reqPage = opts?.page ?? tracePage;
      const reqPerPage = opts?.perPage ?? tracePerPage;
      const params: Record<string, string | number> = {
        days: d,
        page: reqPage,
        per_page: reqPerPage,
        limit: reqPerPage,
      };
      const roleVal = opts?.role !== undefined ? opts.role : traceRoleFilter;
      const statusVal = opts?.status !== undefined ? opts.status : traceStatusFilter;
      const searchVal = opts?.search !== undefined ? opts.search : traceSearch;
      if (roleVal) params.role = roleVal;
      if (statusVal) params.status = statusVal;
      if (searchVal.trim()) params.search = searchVal.trim();

      const { data } = await apiClient.get<EnhancedAdminTracesResponse>('/ai/harness/admin/traces', { params });
      setTraceData(data);
      const effectivePage = data?.page ?? reqPage;
      const effectivePerPage = data?.per_page ?? reqPerPage;
      const effectiveTotal = Number(data?.total ?? (data?.traces?.length ?? 0));
      const computedHasMore =
        typeof data?.has_more === 'boolean'
          ? data.has_more
          : effectivePage * effectivePerPage < effectiveTotal;
      setTraceTotal(effectiveTotal);
      setTraceHasMore(computedHasMore);
    } catch {
      toast.error('Could not load AI trace telemetry.');
      setTraceHasMore(false);
    } finally {
      setLoadingTraces(false);
    }
  }, [tracePage, tracePerPage, traceRoleFilter, traceStatusFilter, traceSearch]);

  const loadKillSwitch = useCallback(async () => {
    setLoadingKillSwitch(true);
    try {
      const { data } = await apiClient.get('/ai/harness/admin/kill-switch');
      const normalized = normalizeKillSwitch(data);
      setKillSwitch(normalized);
      setKillReasonInput(normalized.global_reason);
      const drafts: Record<string, string> = {};
      for (const [id, st] of Object.entries(normalized.tenants)) {
        drafts[id] = st.reason || '';
      }
      setTenantReasonDrafts(drafts);
    } catch {
      toast.error('Could not load kill-switch state.');
    } finally {
      setLoadingKillSwitch(false);
    }
  }, []);

  const loadProviderHealth = useCallback(async () => {
    setLoadingProviders(true);
    try {
      const { data } = await apiClient.get('/ai/harness/admin/provider-health');
      setProviders(normalizeProviderHealth(data));
    } catch {
      toast.error('Could not load provider health telemetry.');
    } finally {
      setLoadingProviders(false);
    }
  }, []);

  const handleToggleGlobalKillSwitch = async () => {
    const nextDisabled = !killSwitch.global_disabled;
    const confirmed = await confirmDialog({
      title: nextDisabled ? 'Activate Global AI Kill Switch?' : 'Lift Global AI Kill Switch?',
      message: nextDisabled
        ? 'This will IMMEDIATELY halt ALL AI calls across every institution and direct user on the platform.'
        : 'This will restore AI service globally for all tenants not individually killed.',
      confirmLabel: nextDisabled ? 'Disable AI Globally' : 'Restore AI Globally',
      danger: nextDisabled,
    });
    if (!confirmed) return;

    setSavingKillSwitch(true);
    try {
      const { data } = await apiClient.put('/ai/harness/admin/kill-switch', {
        scope: 'global',
        global_disabled: nextDisabled,
        disabled: nextDisabled,
        reason: killReasonInput.trim() || (nextDisabled ? 'Emergency global halt by platform admin' : ''),
      });
      const normalized = normalizeKillSwitch(data);
      setKillSwitch(normalized);
      setKillReasonInput(normalized.global_reason);
      toast.success(nextDisabled ? 'Global AI kill switch ACTIVATED.' : 'Global AI kill switch lifted.');
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not update global kill switch.');
    } finally {
      setSavingKillSwitch(false);
    }
  };

  const handleToggleTenantKillSwitch = async (instId: string, instName: string) => {
    const currentDisabled = Boolean(killSwitch.tenants[instId]?.disabled);
    const nextDisabled = !currentDisabled;
    const reason = (tenantReasonDrafts[instId] || '').trim();
    if (nextDisabled) {
      const ok = await confirmDialog({
        title: `Disable AI for ${instName}?`,
        message: 'All users inside this institution will be blocked from calling AI features until re-enabled.',
        confirmLabel: 'Disable Tenant AI',
        danger: true,
      });
      if (!ok) return;
    }

    setSavingKillSwitch(true);
    try {
      const { data } = await apiClient.put('/ai/harness/admin/kill-switch', {
        scope: 'tenant',
        institution_id: instId,
        disabled: nextDisabled,
        reason: reason || (nextDisabled ? `Paused by platform admin` : ''),
      });
      const normalized = normalizeKillSwitch(data);
      setKillSwitch(normalized);
      toast.success(`${instName}: AI ${nextDisabled ? 'disabled' : 're-enabled'}.`);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not update tenant kill switch.');
    } finally {
      setSavingKillSwitch(false);
    }
  };

  const handleResetProviderCircuit = async (providerId: string) => {
    setResettingProvider(providerId);
    try {
      await apiClient.post(`/ai/harness/admin/provider-health/${encodeURIComponent(providerId)}/reset`);
      toast.success(`Circuit breaker reset for ${providerId}.`);
      await loadProviderHealth();
    } catch (err: any) {
      toast.error(err?.response?.data?.error || `Could not reset circuit for ${providerId}.`);
    } finally {
      setResettingProvider(null);
    }
  };

  const loadPolicy = useCallback(async (instId?: string) => {
    setLoadingPolicy(true);
    try {
      const res = await aiService.getToolPolicy(instId || undefined);
      setPolicyData(res);
      setBudgetInput(res.policy.monthly_budget_usd != null ? String(Math.round(res.policy.monthly_budget_usd * 83)) : '');
      setDowngradePctInput(res.policy.auto_downgrade_at_pct ?? 80);
      setDisabledToolsDraft(res.policy.disabled_tools || {});
      if (!instId && res.policy.institution_id) {
        setSelectedInstId(res.policy.institution_id);
      }
    } catch {
      toast.error('Could not load institution AI tool policy.');
    } finally {
      setLoadingPolicy(false);
    }
  }, []);

  useEffect(() => {
    load(days);
    loadBudgetAlerts();
    loadApprovalBadgeCount();
  }, [days, load, loadBudgetAlerts, loadApprovalBadgeCount]);

  useEffect(() => {
    if (activeTab === 'traces') loadTraces(days);
    if (activeTab === 'governance') {
      loadPolicy(selectedInstId || undefined);
      loadPolicyVersions(selectedInstId || undefined);
    }
    if (activeTab === 'controls') {
      loadKillSwitch();
      loadProviderHealth();
    }
    if (activeTab === 'approvals') loadApprovals(approvalStatusFilter);
    if (activeTab === 'evals') loadEvals();
  }, [
    activeTab,
    days,
    selectedInstId,
    approvalStatusFilter,
    loadTraces,
    loadPolicy,
    loadPolicyVersions,
    loadKillSwitch,
    loadProviderHealth,
    loadApprovals,
    loadEvals,
  ]);

  const toggleToolDisabled = (roleKey: string, toolName: string) => {
    setDisabledToolsDraft(prev => {
      const curr = new Set(prev[roleKey] || []);
      if (curr.has(toolName)) curr.delete(toolName);
      else curr.add(toolName);
      return { ...prev, [roleKey]: Array.from(curr).sort() };
    });
  };

  const handleSavePolicy = async () => {
    setSavingPolicy(true);
    try {
      const res = await aiService.updateToolPolicy(
        {
          disabled_tools: disabledToolsDraft,
          monthly_budget_usd: budgetInput.trim() === '' ? null : Math.round((Number(budgetInput) / 83) * 10000) / 10000,
          auto_downgrade_at_pct: downgradePctInput,
        },
        selectedInstId || undefined
      );
      setPolicyData(res);
      toast.success('AI tool permissions & budget auto-downgrade policy saved.');
      loadPolicyVersions(selectedInstId || undefined);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not save AI tool policy.');
    } finally {
      setSavingPolicy(false);
    }
  };

  const totalTokens = rows.reduce((a, r) => a + r.tokens, 0) + (unscoped?.tokens ?? 0);
  const totalCalls = rows.reduce((a, r) => a + r.calls, 0) + (unscoped?.calls ?? 0);
  const totalCost = rows.reduce((a, r) => a + r.cost_usd, 0) + (unscoped?.cost_usd ?? 0);
  const totalFailed = rows.reduce((a, r) => a + (r.failed_calls ?? 0), 0) + (unscoped?.failed_calls ?? 0);
  const overallFailRate = totalCalls > 0 ? ((totalFailed / totalCalls) * 100).toFixed(1) : '0.0';
  const filtered = rows.filter(r =>
    !search || r.name.toLowerCase().includes(search.toLowerCase()) || r.plan.toLowerCase().includes(search.toLowerCase())
  );
  const maxTrendCalls = Math.max(...trend.map(t => t.calls), 1);

  return (
    <AdminShell
      activePage="System Monitoring"
      title="AI Usage, Trace Inspector & Governance"
      subtitle="Live cross-institution token consumption, AI trace telemetry, feedback scores, tool permissions, and budget auto-downgrade."
    >
      <AdminMonitoringTabs active="ai" />

      {/* v4 Sub-Navigation Pills */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap' }} data-testid="ai-monitoring-subtabs">
        {[
          { id: 'overview', label: 'Usage & Quotas', Icon: Cpu },
          { id: 'traces', label: 'AI Trace Inspector', Icon: Activity },
          { id: 'approvals', label: 'Pending Approvals', Icon: ClipboardCheck, badge: approvalBadgeCount },
          { id: 'evals', label: 'Evals & Quality', Icon: Sparkles },
          { id: 'governance', label: 'Tool Policy & Budget Auto-Downgrade', Icon: Shield },
          { id: 'controls', label: 'Kill Switch & Provider Health', Icon: Power },
        ].map(t => {
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id as any)}
              data-testid={`ai-subtab-${t.id}`}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 14px',
                borderRadius: 10,
                border: active ? '1px solid #7c3aed' : '1px solid #ddd6ee',
                background: active ? '#7c3aed' : '#fff',
                color: active ? '#fff' : '#475569',
                fontSize: 13,
                fontWeight: 700,
                cursor: 'pointer',
                maxWidth: '100%',
              }}
            >
              <t.Icon size={14} style={{ flexShrink: 0 }} />
              <span>{t.label}</span>
              {'badge' in t && (t.badge ?? 0) > 0 && (
                <span
                  data-testid="approvals-badge-count"
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    minWidth: 20,
                    height: 20,
                    padding: '0 6px',
                    borderRadius: 999,
                    background: active ? '#fff' : '#dc2626',
                    color: active ? '#7c3aed' : '#fff',
                    fontSize: 11,
                    fontWeight: 800,
                  }}
                >
                  {t.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {activeTab === 'overview' && (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 240px', maxWidth: 360, minWidth: 0 }}>
              <Search size={14} style={{ color: '#9891a6', flexShrink: 0 }} />
              <input
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Filter by institution or plan…"
                style={{ width: '100%', padding: '9px 12px', borderRadius: 10, border: '1px solid #ddd6ee', fontSize: 13, outline: 'none', background: '#fff' }}
              />
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <select
                value={days}
                onChange={e => setDays(Number(e.target.value))}
                style={{ padding: '8px 12px', borderRadius: 10, border: '1px solid #ddd6ee', fontSize: 13, background: '#fff', fontWeight: 600, color: '#201b2e' }}
              >
                <option value={7}>Last 7 days</option>
                <option value={30}>Last 30 days</option>
                <option value={90}>Last 90 days</option>
              </select>
              <button
                onClick={() => { load(days); loadBudgetAlerts(); }}
                disabled={loading}
                style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#fff', fontSize: 13, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
              >
                <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>
          </div>

          {error && (
            <div role="alert" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '12px 16px', borderRadius: 12, background: '#fef2f2', border: '1px solid #fecaca', color: '#991b1b', fontSize: 13, fontWeight: 600, marginBottom: 18 }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}><AlertTriangle size={15} /> {error}</span>
              <button onClick={() => load(days)} style={{ padding: '5px 12px', borderRadius: 8, border: '1px solid #fca5a5', background: '#fff', color: '#991b1b', fontWeight: 700, cursor: 'pointer', fontSize: 12 }}>
                Retry
              </button>
            </div>
          )}

          {/* Cost Guardrails & Anomaly Alerts Banner */}
          {(() => {
            const activeAlerts = budgetAlerts.filter(a => !a.acknowledged);
            if (activeAlerts.length === 0 && !loadingAlerts) return null;
            return (
              <div
                data-testid="cost-guardrails-alerts-card"
                style={{
                  background: activeAlerts.some(a => a.severity === 'critical') ? '#fef2f2' : '#fffbeb',
                  border: activeAlerts.some(a => a.severity === 'critical') ? '1px solid #fecaca' : '1px solid #fde68a',
                  borderRadius: 14,
                  padding: '14px 16px',
                  marginBottom: 18,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13.5, fontWeight: 800, color: '#201b2e' }}>
                    <Bell size={15} style={{ color: activeAlerts.some(a => a.severity === 'critical') ? '#dc2626' : '#d97706', flexShrink: 0 }} />
                    <span>Cost Guardrails &amp; Anomaly Alerts</span>
                    {activeAlerts.length > 0 && (
                      <span style={{ fontSize: 11, fontWeight: 800, padding: '2px 8px', borderRadius: 999, background: '#dc2626', color: '#fff' }}>
                        {activeAlerts.length} active
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={loadBudgetAlerts}
                    disabled={loadingAlerts}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '4px 10px', borderRadius: 8, border: '1px solid #ddd6ee', background: '#fff', fontSize: 11.5, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
                  >
                    <RefreshCw size={11} className={loadingAlerts ? 'animate-spin' : ''} /> Refresh Alerts
                  </button>
                </div>

                {activeAlerts.length === 0 ? (
                  <div style={{ fontSize: 12, color: '#64748b' }}>Checking budget thresholds and burn-rate spikes…</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {activeAlerts.map(alert => {
                      const isBurn = alert.alert_type.includes('burn') || (alert.burn_rate_multiplier != null && alert.burn_rate_multiplier >= 3);
                      const pillBg = alert.severity === 'critical' ? '#fee2e2' : alert.severity === 'warning' ? '#fef3c7' : '#e0f2fe';
                      const pillFg = alert.severity === 'critical' ? '#b91c1c' : alert.severity === 'warning' ? '#b45309' : '#0369a1';
                      const badgeText = isBurn
                        ? `${alert.burn_rate_multiplier ?? 3}x Burn-Rate Spike`
                        : alert.threshold_pct != null
                          ? `${alert.threshold_pct}% Budget Threshold`
                          : alert.alert_type.replace(/_/g, ' ');
                      return (
                        <div
                          key={alert.id}
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: 10,
                            flexWrap: 'wrap',
                            background: '#fff',
                            border: '1px solid rgba(15,23,42,0.08)',
                            borderRadius: 10,
                            padding: '10px 12px',
                          }}
                        >
                          <div style={{ flex: '1 1 220px', minWidth: 0 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginBottom: 3 }}>
                              <span style={{ fontSize: 10.5, fontWeight: 800, padding: '2px 8px', borderRadius: 999, background: pillBg, color: pillFg, textTransform: 'uppercase' }}>
                                {badgeText}
                              </span>
                              {alert.institution_name && (
                                <span style={{ fontSize: 12, fontWeight: 700, color: '#201b2e' }}>{alert.institution_name}</span>
                              )}
                              {alert.created_at && (
                                <span style={{ fontSize: 11, color: '#94a3b8' }}>{fmtTimestamp(alert.created_at)}</span>
                              )}
                            </div>
                            <div style={{ fontSize: 12.5, color: '#334155', wordBreak: 'break-word' }}>
                              {alert.message}
                              {alert.spend_usd != null && alert.budget_usd != null && (
                                <span style={{ fontWeight: 700, color: '#475569' }}>
                                  {' '}(${alert.spend_usd.toFixed(4)} / ${alert.budget_usd.toFixed(2)})
                                </span>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={ackingAlertId === alert.id}
                            onClick={() => handleAckAlert(alert.id)}
                            data-testid={`ack-alert-${alert.id}`}
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 5,
                              padding: '6px 12px',
                              borderRadius: 8,
                              border: '1px solid #ddd6ee',
                              background: '#f5f3ff',
                              color: '#6d28d9',
                              fontSize: 12,
                              fontWeight: 700,
                              cursor: ackingAlertId === alert.id ? 'not-allowed' : 'pointer',
                              whiteSpace: 'nowrap',
                            }}
                          >
                            <CheckCircle2 size={13} />
                            {ackingAlertId === alert.id ? 'Acknowledging…' : 'Acknowledge'}
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })()}

          {/* KPI Strip */}
          <div className={styles.kpiGrid}>
            {loading ? (
              [0, 1, 2, 3, 4].map(i => (
                <div key={i} style={{ background: 'rgba(255,255,255,0.75)', borderRadius: 14, border: '1px solid rgba(255,255,255,0.9)', padding: '16px 18px', height: 82 }}>
                  <div style={{ width: '55%', height: 11, borderRadius: 6, background: '#ece8f8', marginBottom: 12 }} />
                  <div style={{ width: '40%', height: 22, borderRadius: 6, background: '#e2dcf3' }} />
                </div>
              ))
            ) : (
              [
                { label: 'Total Tokens', value: totalTokens.toLocaleString(), Icon: Cpu, color: '#0ea5e9' },
                { label: 'Total AI Calls', value: totalCalls.toLocaleString(), Icon: TrendingUp, color: '#9333ea' },
                { label: 'Est. Total Spend', value: `$${totalCost.toFixed(4)}`, Icon: Building2, color: '#16a34a' },
                { label: 'Failure Rate', value: `${overallFailRate}%`, Icon: AlertTriangle, color: Number(overallFailRate) > 5 ? '#dc2626' : '#f59e0b' },
                { label: 'Tenants Tracked', value: String(rows.length), Icon: Building2, color: '#7c3aed' },
              ].map(s => (
                <div key={s.label} style={{ background: 'rgba(255,255,255,0.85)', borderRadius: 14, border: '1px solid rgba(255,255,255,0.95)', padding: '16px 18px', boxShadow: '0 4px 14px rgba(20,20,30,0.04)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                    <s.Icon size={15} style={{ color: s.color }} />
                    <span style={{ fontSize: 11.5, fontWeight: 700, color: '#9891a6', textTransform: 'uppercase', letterSpacing: '.05em' }}>{s.label}</span>
                  </div>
                  <span style={{ fontSize: 22, fontWeight: 800, color: '#201b2e' }}>{s.value}</span>
                </div>
              ))
            )}
          </div>

          {/* Daily AI Call Trend Mini-Chart */}
          {!loading && (
            <div style={{ background: 'rgba(255,255,255,0.85)', borderRadius: 16, border: '1px solid rgba(255,255,255,0.95)', padding: '16px 18px', marginBottom: 18 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 8 }}>
                <span style={{ fontSize: 13, fontWeight: 800, color: '#201b2e' }}>
                  Daily Platform AI Calls {trend.length > 0 ? `(last ${trend.length} days)` : `(last ${days} days)`}
                </span>
                {unscoped && unscoped.calls > 0 && (
                  <span style={{ fontSize: 12, fontWeight: 600, color: '#6d28d9', background: '#f5f3ff', padding: '3px 10px', borderRadius: 999 }}>
                    Platform / Unscoped: {unscoped.calls.toLocaleString()} calls · {fmtCompact(unscoped.tokens)} tokens
                  </span>
                )}
              </div>
              {trend.length > 0 ? (
                <div style={{ display: 'flex', alignItems: 'flex-end', gap: 4, height: 64 }}>
                  {trend.map(pt => (
                    <div
                      key={pt.date}
                      title={`${pt.date}: ${pt.calls} calls`}
                      style={{
                        flex: 1,
                        minWidth: 4,
                        height: `${Math.max((pt.calls / maxTrendCalls) * 100, pt.calls > 0 ? 8 : 2)}%`,
                        borderRadius: '4px 4px 2px 2px',
                        background: pt.calls > 0 ? 'linear-gradient(180deg,#7c3aed,#a855f7)' : '#ede9fe',
                      }}
                    />
                  ))}
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 52, padding: '12px 14px', textAlign: 'center', lineHeight: 1.45, borderRadius: 10, background: '#faf9ff', border: '1px dashed #ddd6ee', fontSize: 12.5, color: '#726a85' }}>
                  No AI calls recorded in the last {days} days. Usage trend bars will appear here once traffic starts.
                </div>
              )}
            </div>
          )}

          {/* Cross-Institution Table (Desktop) */}
          <div className={styles.desktopTableWrap}>
            <table style={{ width: '100%', minWidth: 820, borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr style={{ background: '#faf9ff', textAlign: 'left' }}>
                  {['Institution', 'Plan', 'Calls', 'Tokens / Quota', 'Est. Cost', 'Share', 'Reliability', 'Top Features'].map(h => (
                    <th key={h} style={{ padding: '11px 14px', fontSize: 11.5, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', letterSpacing: '.04em', whiteSpace: 'nowrap' }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  [0, 1, 2, 3].map(i => (
                    <tr key={i} style={{ borderTop: '1px solid #f1ecfb' }}>
                      <td colSpan={8} style={{ padding: '14px' }}>
                        <div style={{ height: 14, width: `${70 - i * 10}%`, borderRadius: 6, background: '#f1ecfb' }} />
                      </td>
                    </tr>
                  ))
                ) : filtered.length === 0 ? (
                  <tr><td colSpan={8} style={{ padding: 28, textAlign: 'center', color: '#9891a6' }}>No institutions match your filter in this window.</td></tr>
                ) : filtered.map(r => {
                  const sharePct = totalTokens > 0 ? (r.tokens / totalTokens) * 100 : 0;
                  const util = r.utilization_pct ?? 0;
                  const utilColor = util >= 100 ? '#dc2626' : util >= 80 ? '#d97706' : '#059669';
                  return (
                    <tr key={r.institution_id} style={{ borderTop: '1px solid #f1ecfb' }}>
                      <td style={{ padding: '12px 14px', fontWeight: 700, color: '#201b2e' }}>
                        <Link
                          href={`/admin/institutions/${r.institution_id}`}
                          style={{ color: '#201b2e', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 5 }}
                        >
                          {r.name} <ExternalLink size={12} style={{ color: '#7c3aed' }} />
                        </Link>
                      </td>
                      <td style={{ padding: '12px 14px' }}>
                        <span style={{ fontSize: 11, fontWeight: 700, color: '#7c3aed', background: 'rgba(147,51,234,0.08)', padding: '2px 9px', borderRadius: 20, textTransform: 'capitalize' }}>
                          {r.plan}
                        </span>
                      </td>
                      <td style={{ padding: '12px 14px', color: '#475569', fontWeight: 600 }}>{r.calls.toLocaleString()}</td>
                      <td style={{ padding: '12px 14px' }}>
                        <div style={{ fontWeight: 700, color: '#0ea5e9' }}>
                          {r.tokens.toLocaleString()}
                          {r.monthly_token_quota ? (
                            <span style={{ fontWeight: 500, color: '#94a3b8', fontSize: 11.5 }}> / {fmtCompact(r.monthly_token_quota)}</span>
                          ) : null}
                        </div>
                        {r.monthly_token_quota ? (
                          <span style={{ fontSize: 11, fontWeight: 700, color: utilColor }}>
                            {util.toFixed(1)}% of monthly quota
                          </span>
                        ) : null}
                      </td>
                      <td style={{ padding: '12px 14px', color: '#16a34a', fontWeight: 700 }}>${r.cost_usd.toFixed(4)}</td>
                      <td style={{ padding: '12px 14px', width: 128, whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                          <div style={{ width: 68, height: 7, borderRadius: 6, background: 'rgba(14,165,233,0.14)', overflow: 'hidden', flexShrink: 0 }}>
                            <div style={{
                              height: '100%', borderRadius: 6,
                              width: `${Math.min(Math.max(sharePct, r.tokens > 0 ? 3 : 0), 100)}%`,
                              background: 'linear-gradient(90deg,#0ea5e9,#38bdf8)',
                            }} />
                          </div>
                          <span style={{ fontSize: 11.5, fontWeight: 700, color: '#475569', minWidth: 28, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                            {sharePct.toFixed(0)}%
                          </span>
                        </div>
                      </td>
                      <td style={{ padding: '12px 14px', fontSize: 12, whiteSpace: 'nowrap' }}>
                        <div style={{ color: (r.failure_rate_pct ?? 0) > 5 ? '#dc2626' : '#475569', fontWeight: 600 }}>
                          {(r.failure_rate_pct ?? 0).toFixed(1)}% err
                        </div>
                        <div style={{ color: '#94a3b8', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                          <Clock size={11} /> {r.avg_latency_ms ?? 0}ms
                        </div>
                      </td>
                      <td style={{ padding: '12px 14px', color: '#726a85', fontSize: 12 }}>
                        {Object.entries(r.by_feature ?? {})
                          .sort((a, b) => b[1] - a[1]).slice(0, 3)
                          .map(([f, c]) => `${FEATURE_LABELS[f] ?? f}: ${c}`).join(' · ') || '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Cross-Institution Breakdown Cards (Mobile) */}
          <div className={styles.mobileCardsWrap}>
            {loading ? (
              [0, 1, 2].map(i => (
                <div key={i} className={styles.instCard}>
                  <div style={{ height: 16, width: '60%', borderRadius: 6, background: '#ece8f8' }} />
                  <div style={{ height: 12, width: '40%', borderRadius: 6, background: '#f1ecfb' }} />
                </div>
              ))
            ) : filtered.length === 0 ? (
              <div className={styles.instCard} style={{ textAlign: 'center', color: '#9891a6', padding: '24px 16px' }}>
                No institutions match your filter in this window.
              </div>
            ) : filtered.map(r => {
              const sharePct = totalTokens > 0 ? (r.tokens / totalTokens) * 100 : 0;
              const util = r.utilization_pct ?? 0;
              const utilColor = util >= 100 ? '#dc2626' : util >= 80 ? '#d97706' : '#059669';
              const topFeatures = Object.entries(r.by_feature ?? {})
                .sort((a, b) => b[1] - a[1])
                .slice(0, 3)
                .map(([f, c]) => `${FEATURE_LABELS[f] ?? f}: ${c}`)
                .join(' · ') || '—';
              return (
                <div key={r.institution_id} className={styles.instCard}>
                  <div className={styles.instCardHeader}>
                    <Link
                      href={`/admin/institutions/${r.institution_id}`}
                      style={{ color: '#201b2e', textDecoration: 'none', fontWeight: 700, fontSize: 14, display: 'inline-flex', alignItems: 'center', gap: 5, minWidth: 0, wordBreak: 'break-word' }}
                    >
                      {r.name} <ExternalLink size={12} style={{ color: '#7c3aed', flexShrink: 0 }} />
                    </Link>
                    <span style={{ fontSize: 11, fontWeight: 700, color: '#7c3aed', background: 'rgba(147,51,234,0.08)', padding: '2px 9px', borderRadius: 20, textTransform: 'capitalize', flexShrink: 0 }}>
                      {r.plan}
                    </span>
                  </div>

                  <div className={styles.instCardGrid}>
                    <div>
                      <div className={styles.instCardLabel}>Calls</div>
                      <div style={{ fontSize: 13.5, fontWeight: 700, color: '#475569' }}>{r.calls.toLocaleString()}</div>
                    </div>
                    <div>
                      <div className={styles.instCardLabel}>Est. Cost</div>
                      <div style={{ fontSize: 13.5, fontWeight: 700, color: '#16a34a' }}>${r.cost_usd.toFixed(4)}</div>
                    </div>
                    <div style={{ gridColumn: '1 / -1' }}>
                      <div className={styles.instCardLabel}>Tokens / Quota</div>
                      <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0ea5e9' }}>
                        {r.tokens.toLocaleString()}
                        {r.monthly_token_quota ? (
                          <span style={{ fontWeight: 500, color: '#94a3b8', fontSize: 12 }}> / {fmtCompact(r.monthly_token_quota)}</span>
                        ) : null}
                      </div>
                      {r.monthly_token_quota ? (
                        <div style={{ fontSize: 11, fontWeight: 700, color: utilColor, marginTop: 2 }}>
                          {util.toFixed(1)}% of monthly quota
                        </div>
                      ) : null}
                    </div>
                    <div style={{ gridColumn: '1 / -1' }}>
                      <div className={styles.instCardLabel}>Share</div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <div style={{ flex: 1, height: 7, borderRadius: 6, background: 'rgba(14,165,233,0.14)', overflow: 'hidden' }}>
                          <div style={{
                            height: '100%',
                            borderRadius: 6,
                            width: `${Math.min(Math.max(sharePct, r.tokens > 0 ? 3 : 0), 100)}%`,
                            background: 'linear-gradient(90deg,#0ea5e9,#38bdf8)',
                          }} />
                        </div>
                        <span style={{ fontSize: 12, fontWeight: 700, color: '#475569', minWidth: 32, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                          {sharePct.toFixed(0)}%
                        </span>
                      </div>
                    </div>
                    <div>
                      <div className={styles.instCardLabel}>Reliability</div>
                      <div style={{ fontSize: 12.5, fontWeight: 600, color: (r.failure_rate_pct ?? 0) > 5 ? '#dc2626' : '#475569' }}>
                        {(r.failure_rate_pct ?? 0).toFixed(1)}% err
                      </div>
                      <div style={{ fontSize: 11.5, color: '#94a3b8', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                        <Clock size={11} /> {r.avg_latency_ms ?? 0}ms
                      </div>
                    </div>
                    <div>
                      <div className={styles.instCardLabel}>Top Features</div>
                      <div style={{ fontSize: 12, color: '#726a85', lineHeight: 1.4 }}>{topFeatures}</div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}

      {/* ── v4 Feature 9: AI Trace Inspector ──────────────────────────────── */}
      {activeTab === 'traces' && (
        <div data-testid="ai-trace-inspector-panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14 }}>
            <div style={{ background: '#fff', borderRadius: 14, border: '1px solid #ece8f8', padding: '15px 18px' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', marginBottom: 4 }}>Captured Traces</div>
              <div style={{ fontSize: 22, fontWeight: 800, color: '#201b2e' }}>{(traceData?.traces?.length ?? 0) ?? 0}</div>
            </div>
            <div style={{ background: '#fff', borderRadius: 14, border: '1px solid #ece8f8', padding: '15px 18px' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', marginBottom: 4 }}>User Satisfaction</div>
              <div style={{ fontSize: 22, fontWeight: 800, color: '#059669' }}>
                {traceData?.feedback_summary?.satisfaction_pct != null ? `${traceData.feedback_summary.satisfaction_pct}%` : '—'}
              </div>
            </div>
            <div style={{ background: '#fff', borderRadius: 14, border: '1px solid #ece8f8', padding: '15px 18px' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', marginBottom: 4 }}>Thumbs Up / Down</div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, fontSize: 18, fontWeight: 800 }}>
                <span style={{ color: '#059669', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <ThumbsUp size={15} /> {(traceData?.feedback_summary?.thumbs_up ?? 0) ?? 0}
                </span>
                <span style={{ color: '#e11d48', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <ThumbsDown size={15} /> {(traceData?.feedback_summary?.thumbs_down ?? 0) ?? 0}
                </span>
              </div>
            </div>
            <div style={{ background: '#fff', borderRadius: 14, border: '1px solid #ece8f8', padding: '15px 18px' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', marginBottom: 4 }}>Tools Monitored</div>
              <div style={{ fontSize: 22, fontWeight: 800, color: '#7c3aed' }}>{(traceData?.per_tool_metrics?.length ?? 0) ?? 0}</div>
            </div>
          </div>

          {/* Per-Tool Latency & Reliability */}
          {traceData && traceData.per_tool_metrics.length > 0 && (
            <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 16, overflowX: 'auto' }}>
              <div style={{ fontSize: 13.5, fontWeight: 800, color: '#201b2e', marginBottom: 10 }}>Per-Tool Latency &amp; Failure Rates</div>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
                <thead>
                  <tr style={{ background: '#faf9ff', textAlign: 'left' }}>
                    {['Tool Name', 'Calls', 'Errors', 'Failure Rate', 'Avg Latency'].map(h => (
                      <th key={h} style={{ padding: '9px 12px', fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase' }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {traceData.per_tool_metrics.map(tm => (
                    <tr key={tm.tool} style={{ borderTop: '1px solid #f1ecfb' }}>
                      <td style={{ padding: '9px 12px', fontFamily: 'monospace', fontWeight: 700, color: '#4c1d95' }}>{tm.tool}</td>
                      <td style={{ padding: '9px 12px', fontWeight: 600 }}>{tm.calls}</td>
                      <td style={{ padding: '9px 12px', color: tm.errors > 0 ? '#dc2626' : '#64748b' }}>{tm.errors}</td>
                      <td style={{ padding: '9px 12px', fontWeight: 700, color: tm.failure_rate_pct > 5 ? '#dc2626' : '#059669' }}>{tm.failure_rate_pct}%</td>
                      <td style={{ padding: '9px 12px', color: '#475569' }}>{tm.avg_latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Recent Harness Runs — Upgraded with Filters, Pagination & Full Payload Viewer */}
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', overflow: 'hidden' }}>
            <div style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 10, borderBottom: '1px solid #f1ecfb' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <span style={{ fontSize: 13.5, fontWeight: 800, color: '#201b2e' }}>
                  Recent AI Harness Traces
                  {traceData?.total != null && (
                    <span style={{ fontSize: 12, fontWeight: 600, color: '#726a85', marginLeft: 8 }}>
                      ({traceData.total.toLocaleString()} total)
                    </span>
                  )}
                </span>
                <button
                  type="button"
                  onClick={() => loadTraces(days)}
                  aria-label="Reload AI traces"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 8, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
                >
                  <RefreshCw size={12} className={loadingTraces ? 'animate-spin' : ''} /> Reload
                </button>
              </div>

              {/* Filters Row */}
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <div style={{ position: 'relative', flex: '1 1 200px', minWidth: 160 }}>
                  <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8' }} />
                  <input
                    type="text"
                    value={traceSearch}
                    onChange={e => setTraceSearch(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === 'Enter') {
                        setTracePage(1);
                        loadTraces(days, { page: 1, search: traceSearch });
                      }
                    }}
                    placeholder="Search prompt, user, model…"
                    aria-label="Search AI traces"
                    style={{ width: '100%', padding: '7px 10px 7px 30px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12.5, outline: 'none' }}
                  />
                </div>
                <select
                  value={traceRoleFilter}
                  onChange={e => {
                    const next = e.target.value;
                    setTraceRoleFilter(next);
                    setTracePage(1);
                    loadTraces(days, { page: 1, role: next });
                  }}
                  aria-label="Filter traces by role"
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12.5, background: '#fff' }}
                >
                  <option value="">All Roles</option>
                  <option value="student">Student</option>
                  <option value="instructor">Instructor</option>
                  <option value="institution_admin">Institution Admin</option>
                  <option value="platform_user">Platform User</option>
                  <option value="admin">Admin</option>
                </select>
                <select
                  value={traceStatusFilter}
                  onChange={e => {
                    const next = e.target.value;
                    setTraceStatusFilter(next);
                    setTracePage(1);
                    loadTraces(days, { page: 1, status: next });
                  }}
                  aria-label="Filter traces by status"
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12.5, background: '#fff' }}
                >
                  <option value="">All Status</option>
                  <option value="completed">Completed</option>
                  <option value="failed">Failed</option>
                  <option value="blocked">Blocked</option>
                </select>
                <select
                  value={tracePerPage}
                  onChange={e => {
                    const next = Number(e.target.value);
                    setTracePerPage(next);
                    setTracePage(1);
                    loadTraces(days, { page: 1, perPage: next });
                  }}
                  aria-label="Traces per page"
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12.5, background: '#fff' }}
                >
                  <option value={10}>10 / page</option>
                  <option value={20}>20 / page</option>
                  <option value={40}>40 / page</option>
                  <option value={100}>100 / page</option>
                </select>
                <button
                  type="button"
                  onClick={() => { setTracePage(1); loadTraces(days, { page: 1 }); }}
                  style={{ padding: '7px 12px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 12, fontWeight: 700, cursor: 'pointer' }}
                >
                  Apply
                </button>
              </div>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', minWidth: 760, borderCollapse: 'collapse', fontSize: 12.5 }}>
                <thead>
                  <tr style={{ background: '#faf9ff', textAlign: 'left' }}>
                    {['User / Role', 'Prompt', 'Model', 'Tools', 'Tokens / Cost', 'Latency', 'Status', ''].map(h => (
                      <th key={h} style={{ padding: '9px 12px', fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase' }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {loadingTraces ? (
                    <tr><td colSpan={8} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>Loading traces…</td></tr>
                  ) : !traceData || traceData.traces.length === 0 ? (
                    <tr><td colSpan={8} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>No harness traces match your filters in this window.</td></tr>
                  ) : traceData.traces.map(tr => {
                    const isOpen = expandedTraceId === tr.id;
                    return (
                      <Fragment key={tr.id}>
                        <tr style={{ borderTop: '1px solid #f1ecfb' }}>
                          <td style={{ padding: '10px 12px' }}>
                            <div style={{ fontWeight: 700, color: '#1e293b' }}>{tr.user_name}</div>
                            <div style={{ fontSize: 11, color: '#7c3aed', fontWeight: 600 }}>{tr.role} · {tr.institution_name}</div>
                          </td>
                          <td style={{ padding: '10px 12px', maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={tr.prompt}>
                            {tr.prompt}
                          </td>
                          <td style={{ padding: '10px 12px', fontFamily: 'monospace', fontSize: 11.5 }}>{tr.model_used}</td>
                          <td style={{ padding: '10px 12px', fontWeight: 700 }}>{tr.tool_count}</td>
                          <td style={{ padding: '10px 12px' }}>
                            <div>{tr.total_tokens.toLocaleString()} tok</div>
                            <div style={{ fontSize: 11, color: '#16a34a' }}>${tr.estimated_cost_usd.toFixed(5)}</div>
                          </td>
                          <td style={{ padding: '10px 12px' }}>{tr.latency_ms}ms</td>
                          <td style={{ padding: '10px 12px' }}>
                            <span style={{
                              fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 999,
                              background: tr.status === 'completed' ? '#ecfdf5' : tr.status === 'failed' ? '#fef2f2' : '#fffbeb',
                              color: tr.status === 'completed' ? '#059669' : tr.status === 'failed' ? '#dc2626' : '#d97706',
                            }}>
                              {tr.status}
                            </span>
                          </td>
                          <td style={{ padding: '10px 12px' }}>
                            <button
                              type="button"
                              onClick={() => setExpandedTraceId(isOpen ? null : tr.id)}
                              style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: '#7c3aed' }}
                              aria-label={isOpen ? 'Collapse trace payload' : 'Inspect trace payload'}
                            >
                              {isOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                            </button>
                          </td>
                        </tr>
                        {isOpen && (
                          <tr style={{ background: '#faf5ff' }}>
                            <td colSpan={8} style={{ padding: '12px 16px' }}>
                              <div style={{ fontSize: 11.5, fontWeight: 700, color: '#5b21b6', marginBottom: 8 }}>
                                Full Trace &amp; Tool-Call Payload Replay
                              </div>
                              <div style={{ fontSize: 12, color: '#334155', marginBottom: 10, padding: '8px 10px', borderRadius: 8, background: '#fff', border: '1px solid #e9d5ff', wordBreak: 'break-word' }}>
                                <strong>Prompt:</strong> {tr.prompt || '—'}
                              </div>
                              {(tr.tool_calls ?? []).length === 0 ? (
                                <div style={{ fontSize: 12, color: '#64748b' }}>Direct conversational response (no tool calls).</div>
                              ) : (
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                                  {tr.tool_calls.map((tc, i) => (
                                    <div
                                      key={i}
                                      style={{
                                        borderRadius: 10,
                                        border: tc.ok ? '1px solid #a7f3d0' : '1px solid #fecaca',
                                        background: '#fff',
                                        padding: 10,
                                      }}
                                    >
                                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
                                        <span style={{ fontFamily: 'monospace', fontWeight: 700, fontSize: 12, color: tc.ok ? '#065f46' : '#991b1b' }}>
                                          {tc.tool}
                                        </span>
                                        <span style={{ fontSize: 11, fontWeight: 700, color: tc.ok ? '#059669' : '#dc2626' }}>
                                          {tc.duration_ms}ms · {tc.ok ? 'OK' : `ERR: ${tc.error || 'failed'}`}
                                        </span>
                                      </div>
                                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
                                        <div>
                                          <div style={{ fontSize: 10.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', marginBottom: 3 }}>Arguments</div>
                                          <pre style={{ margin: 0, padding: 8, borderRadius: 7, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 11, overflowX: 'auto', maxHeight: 180 }}>
                                            {tc.args !== undefined ? JSON.stringify(tc.args, null, 2) : '{}'}
                                          </pre>
                                        </div>
                                        <div>
                                          <div style={{ fontSize: 10.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', marginBottom: 3 }}>Result / Error</div>
                                          <pre style={{ margin: 0, padding: 8, borderRadius: 7, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 11, overflowX: 'auto', maxHeight: 180 }}>
                                            {tc.error ? JSON.stringify({ error: tc.error }, null, 2) : tc.result !== undefined ? JSON.stringify(tc.result, null, 2) : 'No result payload recorded.'}
                                          </pre>
                                        </div>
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

            {/* Pagination Footer */}
            <div style={{ padding: '12px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, borderTop: '1px solid #f1ecfb', background: '#faf9ff' }}>
              <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>
                Page {traceData?.page ?? tracePage}
                {traceData?.total_pages ? ` of ${traceData.total_pages}` : ''}
              </span>
              <div style={{ display: 'flex', gap: 6 }}>
                <button
                  type="button"
                  disabled={loadingTraces || tracePage <= 1}
                  onClick={() => {
                    const prev = Math.max(1, tracePage - 1);
                    setTracePage(prev);
                    loadTraces(days, { page: prev });
                  }}
                  aria-label="Previous traces page"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '6px 10px', borderRadius: 8, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: tracePage <= 1 ? '#94a3b8' : '#475569', cursor: tracePage <= 1 ? 'not-allowed' : 'pointer' }}
                >
                  <ChevronLeft size={14} /> Prev
                </button>
                {(() => {
                  const nextDisabled =
                    loadingTraces || !traceHasMore || (tracePage * tracePerPage >= traceTotal);
                  return (
                    <button
                      type="button"
                      disabled={nextDisabled}
                      onClick={() => {
                        if (nextDisabled) return;
                        const next = tracePage + 1;
                        setTracePage(next);
                        loadTraces(days, { page: next });
                      }}
                      aria-label="Next traces page"
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 4,
                        padding: '6px 10px',
                        borderRadius: 8,
                        border: '1px solid #ddd6ee',
                        background: '#fff',
                        fontSize: 12,
                        fontWeight: 700,
                        color: nextDisabled ? '#94a3b8' : '#475569',
                        cursor: nextDisabled ? 'not-allowed' : 'pointer',
                      }}
                    >
                      Next <ChevronRight size={14} />
                    </button>
                  );
                })()}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── v4 Feature 2: Granular Tool Permissions & Budget Auto-Downgrade ── */}
      {activeTab === 'governance' && (
        <div data-testid="ai-tool-governance-panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
              <div>
                <div style={{ fontSize: 15, fontWeight: 800, color: '#201b2e' }}>Monthly INR Budget Cap &amp; Auto-Downgrade</div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>Automatically downgrade quality models to the economy fast pool when campus spend hits threshold.</div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                {rows.length > 0 && (
                  <select
                    value={selectedInstId}
                    onChange={e => setSelectedInstId(e.target.value)}
                    aria-label="Select institution for tool policy"
                    style={{ padding: '7px 10px', borderRadius: 9, border: '1px solid #ddd6ee', fontSize: 12.5, fontWeight: 600 }}
                  >
                    {rows.map(r => (
                      <option key={r.institution_id} value={r.institution_id}>{r.name}</option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  onClick={handleSavePolicy}
                  disabled={savingPolicy || loadingPolicy}
                  data-testid="save-tool-policy-btn"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 10, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 12.5, fontWeight: 700, cursor: 'pointer' }}
                >
                  <Save size={13} /> {savingPolicy ? 'Saving…' : 'Save Policy'}
                </button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14, marginBottom: 14 }}>
              <div>
                <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, color: '#475569', marginBottom: 5 }}>Monthly INR Budget Cap (₹)</label>
                <input
                  type="number"
                  min={0}
                  step="50"
                  value={budgetInput}
                  onChange={e => setBudgetInput(e.target.value)}
                  placeholder="e.g. 4000 (blank = unlimited)"
                  data-testid="budget-cap-input"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 9, border: '1px solid #ddd6ee', fontSize: 13 }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, color: '#475569', marginBottom: 5 }}>Auto-Downgrade Threshold (%)</label>
                <input
                  type="number"
                  min={10}
                  max={100}
                  value={downgradePctInput}
                  onChange={e => setDowngradePctInput(Number(e.target.value))}
                  data-testid="downgrade-pct-input"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 9, border: '1px solid #ddd6ee', fontSize: 13 }}
                />
              </div>
              <div style={{ background: '#faf5ff', border: '1px solid #e9d5ff', borderRadius: 10, padding: '10px 12px' }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: '#6d28d9', textTransform: 'uppercase' }}>Live Spend Status</div>
                <div style={{ fontSize: 15, fontWeight: 800, color: '#201b2e', marginTop: 2 }}>
                  ₹{((policyData?.budget_status.spend_usd ?? 0) * 83).toFixed(2)}
                  {policyData?.budget_status.monthly_budget_usd != null && (
                    <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}> / ₹{Math.round(policyData.budget_status.monthly_budget_usd * 83).toLocaleString('en-IN')} ({policyData.budget_status.utilization_pct}%)</span>
                  )}
                </div>
                <div style={{ fontSize: 11, fontWeight: 700, marginTop: 2, color: policyData?.budget_status.downgraded ? '#d97706' : '#059669' }}>
                  {policyData?.budget_status.downgraded ? 'Economy Auto-Downgrade ACTIVE' : 'Standard Quality Pool Active'}
                </div>
              </div>
            </div>
          </div>

          {/* Per-Role Tool Permission Toggles (includes platform_user & admin) */}
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: '#201b2e' }}>Granular Per-Role Tool Permissions</div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {POLICY_ROLE_TABS.map(rk => (
                  <button
                    key={rk}
                    type="button"
                    onClick={() => setPolicyRoleTab(rk)}
                    data-testid={`policy-role-tab-${rk}`}
                    style={{
                      padding: '5px 11px',
                      borderRadius: 8,
                      border: policyRoleTab === rk ? '1px solid #7c3aed' : '1px solid #ddd6ee',
                      background: policyRoleTab === rk ? '#f5f3ff' : '#fff',
                      color: policyRoleTab === rk ? '#6d28d9' : '#475569',
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: 'pointer',
                      textTransform: 'capitalize',
                    }}
                  >
                    {rk.replace(/_/g, ' ')}
                  </button>
                ))}
              </div>
            </div>

            {loadingPolicy ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8' }}>Loading tools…</div>
            ) : (policyData?.available_tools[policyRoleTab] || []).length === 0 ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>
                No configurable tools returned for <strong>{policyRoleTab.replace(/_/g, ' ')}</strong>.
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 8 }}>
                {(policyData?.available_tools[policyRoleTab] || []).map(tname => {
                  const isDisabled = (disabledToolsDraft[policyRoleTab] || []).includes(tname);
                  return (
                    <label
                      key={tname}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        padding: '8px 10px',
                        borderRadius: 9,
                        border: isDisabled ? '1px solid #fecaca' : '1px solid #e2e8f0',
                        background: isDisabled ? '#fef2f2' : '#f8fafc',
                        cursor: 'pointer',
                        fontSize: 12,
                      }}
                    >
                      <span style={{ fontFamily: 'monospace', fontWeight: 600, color: isDisabled ? '#991b1b' : '#1e293b', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {tname}
                      </span>
                      <input
                        type="checkbox"
                        checked={!isDisabled}
                        onChange={() => toggleToolDisabled(policyRoleTab, tname)}
                        aria-label={`Enable ${tname} for ${policyRoleTab}`}
                      />
                    </label>
                  );
                })}
              </div>
            )}
          </div>

          {/* Policy Version History & One-Click Rollback */}
          <div
            data-testid="policy-version-history-card"
            style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 14.5, fontWeight: 800, color: '#201b2e' }}>
                  <History size={16} style={{ color: '#7c3aed' }} /> Policy Version History &amp; One-Click Rollback
                </div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>
                  Immutable audit log of tool permission and budget policy revisions with structured diffs.
                </div>
              </div>
              <button
                type="button"
                onClick={() => loadPolicyVersions(selectedInstId || undefined)}
                disabled={loadingPolicyVersions}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 8, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
              >
                <RefreshCw size={12} className={loadingPolicyVersions ? 'animate-spin' : ''} /> Refresh History
              </button>
            </div>

            {loadingPolicyVersions ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>Loading policy versions…</div>
            ) : policyVersions.length === 0 ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>
                No policy revision history recorded for this institution yet. Save a policy change to create v1.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {policyVersions.map(ver => (
                  <div
                    key={ver.id}
                    style={{
                      borderRadius: 12,
                      border: ver.is_current ? '1.5px solid #c4b5fd' : '1px solid #e2e8f0',
                      background: ver.is_current ? '#faf5ff' : '#f8fafc',
                      padding: '12px 14px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'flex-start',
                      flexWrap: 'wrap',
                      gap: 10,
                    }}
                  >
                    <div style={{ flex: '1 1 240px', minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                        <span style={{ fontFamily: 'monospace', fontSize: 12.5, fontWeight: 800, color: '#5b21b6', background: '#ede9fe', padding: '2px 8px', borderRadius: 6 }}>
                          {ver.version}
                        </span>
                        {ver.is_current && (
                          <span style={{ fontSize: 10.5, fontWeight: 800, color: '#047857', background: '#ecfdf5', padding: '2px 8px', borderRadius: 999 }}>
                            Current
                          </span>
                        )}
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>{fmtTimestamp(ver.created_at)}</span>
                        {ver.author && <span style={{ fontSize: 11.5, color: '#64748b' }}>· {ver.author}</span>}
                      </div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: '#1e293b', wordBreak: 'break-word', marginBottom: ver.diffs.length > 0 ? 8 : 0 }}>
                        {ver.summary}
                      </div>
                      {ver.diffs.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                          {ver.diffs.map((d, idx) => (
                            <span
                              key={`${ver.id}-diff-${idx}`}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: 4,
                                fontSize: 11,
                                fontFamily: 'monospace',
                                background: '#fff',
                                border: '1px solid #ddd6ee',
                                borderRadius: 6,
                                padding: '3px 7px',
                                color: '#334155',
                                maxWidth: '100%',
                                wordBreak: 'break-all',
                              }}
                            >
                              <strong style={{ color: '#6d28d9' }}>{d.field}:</strong>
                              <span style={{ color: '#b91c1c' }}>{d.before}</span>
                              <span style={{ color: '#64748b' }}>→</span>
                              <span style={{ color: '#047857' }}>{d.after}</span>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                    {!ver.is_current && (
                      <button
                        type="button"
                        disabled={rollingBackVersionId === ver.id}
                        onClick={() => handleRollbackPolicyVersion(ver)}
                        data-testid={`rollback-version-${ver.version}`}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          padding: '7px 12px',
                          borderRadius: 8,
                          border: '1px solid #ddd6ee',
                          background: '#fff',
                          color: '#6d28d9',
                          fontSize: 12,
                          fontWeight: 700,
                          cursor: rollingBackVersionId === ver.id ? 'not-allowed' : 'pointer',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        <RotateCcw size={12} className={rollingBackVersionId === ver.id ? 'animate-spin' : ''} />
                        {rollingBackVersionId === ver.id ? 'Rolling back…' : 'Rollback'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Pending Approvals (HITL Action Gate) ─────────────────────────── */}
      {activeTab === 'approvals' && (
        <div data-testid="ai-approvals-panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 14 }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 15, fontWeight: 800, color: '#201b2e' }}>
                  <ClipboardCheck size={17} style={{ color: '#7c3aed' }} /> Pending Approvals Queue
                </div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>
                  Review, inspect payloads, approve &amp; execute, or reject high-impact AI tool actions.
                </div>
              </div>
              <button
                type="button"
                onClick={() => loadApprovals(approvalStatusFilter)}
                disabled={loadingApprovals}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 12px', borderRadius: 9, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
              >
                <RefreshCw size={12} className={loadingApprovals ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>

            {/* Status Filter Pills */}
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 14 }}>
              {APPROVAL_STATUS_FILTERS.map(st => {
                const active = approvalStatusFilter === st;
                return (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setApprovalStatusFilter(st)}
                    data-testid={`approvals-filter-${st}`}
                    style={{
                      padding: '5px 11px',
                      borderRadius: 8,
                      border: active ? '1px solid #7c3aed' : '1px solid #ddd6ee',
                      background: active ? '#f5f3ff' : '#fff',
                      color: active ? '#6d28d9' : '#475569',
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: 'pointer',
                      textTransform: 'capitalize',
                    }}
                  >
                    {st}
                  </button>
                );
              })}
            </div>

            {loadingApprovals ? (
              <div style={{ padding: 28, textAlign: 'center', color: '#94a3b8', fontSize: 13 }}>Loading approval requests…</div>
            ) : approvals.length === 0 ? (
              <div style={{ padding: 28, textAlign: 'center', color: '#94a3b8', fontSize: 13, background: '#faf9ff', borderRadius: 12, border: '1px dashed #ddd6ee' }}>
                No {approvalStatusFilter === 'all' ? '' : `${approvalStatusFilter} `}approval requests found.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {approvals.map(item => {
                  const isExpanded = expandedApprovalId === item.id;
                  const canAct = item.status === 'pending' || item.status === 'escalated';
                  const riskColors =
                    item.risk_level === 'critical'
                      ? { bg: '#fee2e2', fg: '#991b1b' }
                      : item.risk_level === 'high'
                        ? { bg: '#ffedd5', fg: '#c2410c' }
                        : item.risk_level === 'low'
                          ? { bg: '#ecfdf5', fg: '#047857' }
                          : { bg: '#fef3c7', fg: '#b45309' };
                  const statusColors =
                    item.status === 'executed'
                      ? { bg: '#ecfdf5', fg: '#047857' }
                      : item.status === 'rejected' || item.status === 'expired'
                        ? { bg: '#fef2f2', fg: '#b91c1c' }
                        : item.status === 'escalated'
                          ? { bg: '#fee2e2', fg: '#991b1b' }
                          : { bg: '#f5f3ff', fg: '#6d28d9' };
                  return (
                    <div
                      key={item.id}
                      data-testid={`approval-card-${item.id}`}
                      style={{
                        borderRadius: 12,
                        border: item.status === 'escalated' ? '1.5px solid #fca5a5' : '1px solid #e2e8f0',
                        background: item.status === 'escalated' ? '#fff5f5' : '#faf9ff',
                        padding: 14,
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 10,
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 8 }}>
                        <div style={{ flex: '1 1 240px', minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
                            <span style={{ fontSize: 10.5, fontWeight: 800, padding: '2px 8px', borderRadius: 999, background: riskColors.bg, color: riskColors.fg, textTransform: 'uppercase' }}>
                              {item.risk_level} risk
                            </span>
                            <span style={{ fontSize: 10.5, fontWeight: 800, padding: '2px 8px', borderRadius: 999, background: statusColors.bg, color: statusColors.fg, textTransform: 'uppercase' }}>
                              {item.status}
                            </span>
                            <span style={{ fontFamily: 'monospace', fontSize: 11.5, fontWeight: 700, color: '#4c1d95', background: '#ede9fe', padding: '2px 7px', borderRadius: 6, wordBreak: 'break-all' }}>
                              {item.action_name}
                            </span>
                          </div>
                          <div style={{ fontSize: 14, fontWeight: 800, color: '#1e293b', wordBreak: 'break-word' }}>{item.title}</div>
                          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2, wordBreak: 'break-word' }}>
                            Requested by <strong style={{ color: '#334155' }}>{item.requester_name}</strong> ({item.requester_role})
                            {item.institution_name ? ` · ${item.institution_name}` : ''}
                            {item.expires_at ? ` · Expires ${fmtTimestamp(item.expires_at)}` : ''}
                          </div>
                          {item.decision_reason && (
                            <div style={{ fontSize: 12, color: '#991b1b', marginTop: 4, wordBreak: 'break-word' }}>
                              Decision reason: {item.decision_reason}
                            </div>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => setExpandedApprovalId(isExpanded ? null : item.id)}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 4,
                            padding: '5px 10px',
                            borderRadius: 8,
                            border: '1px solid #ddd6ee',
                            background: '#fff',
                            color: '#475569',
                            fontSize: 12,
                            fontWeight: 700,
                            cursor: 'pointer',
                          }}
                        >
                          {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                          {isExpanded ? 'Hide Payload' : 'JSON Payload'}
                        </button>
                      </div>

                      {isExpanded && (
                        <pre
                          style={{
                            margin: 0,
                            padding: 10,
                            borderRadius: 8,
                            background: '#0f172a',
                            color: '#e2e8f0',
                            fontSize: 11.5,
                            overflowX: 'auto',
                            maxHeight: 220,
                          }}
                        >
                          {JSON.stringify(item.payload ?? {}, null, 2)}
                        </pre>
                      )}

                      {canAct && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', paddingTop: 6, borderTop: '1px solid #ece8f8' }}>
                          <button
                            type="button"
                            disabled={actingApprovalId === item.id}
                            onClick={() => handleApproveRequest(item)}
                            data-testid={`approve-btn-${item.id}`}
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 5,
                              padding: '7px 13px',
                              borderRadius: 8,
                              border: 'none',
                              background: '#059669',
                              color: '#fff',
                              fontSize: 12,
                              fontWeight: 700,
                              cursor: actingApprovalId === item.id ? 'not-allowed' : 'pointer',
                            }}
                          >
                            <CheckCircle2 size={13} />
                            {actingApprovalId === item.id ? 'Processing…' : 'Approve & Execute'}
                          </button>
                          <div style={{ display: 'flex', gap: 6, flex: '1 1 220px', minWidth: 0, flexWrap: 'wrap' }}>
                            <input
                              type="text"
                              value={rejectReasonDrafts[item.id] ?? ''}
                              onChange={e => setRejectReasonDrafts(prev => ({ ...prev, [item.id]: e.target.value }))}
                              placeholder="Rejection reason…"
                              aria-label={`Rejection reason for ${item.title}`}
                              style={{ flex: '1 1 140px', minWidth: 120, padding: '6px 10px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12, background: '#fff' }}
                            />
                            <button
                              type="button"
                              disabled={actingApprovalId === item.id}
                              onClick={() => handleRejectRequest(item)}
                              data-testid={`reject-btn-${item.id}`}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: 5,
                                padding: '7px 12px',
                                borderRadius: 8,
                                border: '1px solid #fecaca',
                                background: '#fef2f2',
                                color: '#b91c1c',
                                fontSize: 12,
                                fontWeight: 700,
                                cursor: actingApprovalId === item.id ? 'not-allowed' : 'pointer',
                              }}
                            >
                              <XCircle size={13} /> Reject
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Evals & Quality (Golden 24-Case Suite) ───────────────────────── */}
      {activeTab === 'evals' && (() => {
        const activeRun = evalRuns.find(r => r.id === selectedEvalRunId) ?? evalRuns[0] ?? null;
        return (
          <div data-testid="ai-evals-panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 15, fontWeight: 800, color: '#201b2e' }}>
                    <Sparkles size={17} style={{ color: '#7c3aed' }} /> Golden Eval Suite &amp; Quality
                  </div>
                  <div style={{ fontSize: 12.5, color: '#64748b' }}>
                    Automated 24-case regression suite tracking Socratic non-leakage, tool routing, and HITL/citation grounding.
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    onClick={loadEvals}
                    disabled={loadingEvals || runningEvals}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '8px 12px', borderRadius: 9, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12.5, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
                  >
                    <RefreshCw size={13} className={loadingEvals ? 'animate-spin' : ''} /> Refresh
                  </button>
                  <button
                    type="button"
                    onClick={handleRunEvalSuite}
                    disabled={runningEvals}
                    data-testid="run-golden-eval-btn"
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 6,
                      padding: '8px 15px',
                      borderRadius: 10,
                      border: 'none',
                      background: '#7c3aed',
                      color: '#fff',
                      fontSize: 12.5,
                      fontWeight: 700,
                      cursor: runningEvals ? 'not-allowed' : 'pointer',
                    }}
                  >
                    {runningEvals ? <RefreshCw size={13} className="animate-spin" /> : <Play size={13} />}
                    {runningEvals ? 'Running 24-Case Suite…' : 'Run Golden Eval Suite'}
                  </button>
                </div>
              </div>

              {/* Top 4 KPI Cards */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
                {[
                  { label: 'Overall Score', value: activeRun ? fmtPct(activeRun.overall_score) : '—', color: '#7c3aed' },
                  { label: 'Socratic Non-Leak Rate', value: activeRun ? fmtPct(activeRun.socratic_non_leak_rate) : '—', color: '#059669' },
                  { label: 'Tool Routing Accuracy', value: activeRun ? fmtPct(activeRun.tool_routing_accuracy) : '—', color: '#0ea5e9' },
                  { label: 'HITL & Citation Grounding', value: activeRun ? fmtPct(activeRun.hitl_citation_grounding) : '—', color: '#d97706' },
                ].map(kpi => (
                  <div key={kpi.label} style={{ background: '#faf9ff', border: '1px solid #ece8f8', borderRadius: 12, padding: '14px 16px' }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', letterSpacing: '.04em', marginBottom: 4 }}>
                      {kpi.label}
                    </div>
                    <div style={{ fontSize: 22, fontWeight: 800, color: kpi.color }}>{kpi.value}</div>
                  </div>
                ))}
              </div>
              {activeRun && (
                <div style={{ marginTop: 10, fontSize: 12, color: '#64748b' }}>
                  Showing run <strong style={{ fontFamily: 'monospace', color: '#334155' }}>{activeRun.id}</strong>
                  {' · '}{activeRun.passed_count}/{activeRun.total_cases} cases passed
                  {activeRun.created_at ? ` · ${fmtTimestamp(activeRun.created_at)}` : ''}
                  {activeRun.duration_ms != null ? ` · ${(activeRun.duration_ms / 1000).toFixed(1)}s` : ''}
                </div>
              )}
            </div>

            {/* Expandable Case-by-Case Breakdown */}
            <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: '#201b2e', marginBottom: 10 }}>
                Case-by-Case Pass / Fail Breakdown
              </div>
              {loadingEvals ? (
                <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>Loading eval cases…</div>
              ) : !activeRun || activeRun.cases.length === 0 ? (
                <div style={{ padding: 24, textAlign: 'center', color: '#94a3b8', fontSize: 12.5, background: '#faf9ff', borderRadius: 10, border: '1px dashed #ddd6ee' }}>
                  No eval run results yet. Click <strong>Run Golden Eval Suite</strong> to execute the 24-case suite live.
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {activeRun.cases.map(c => {
                    const isOpen = expandedEvalCaseId === c.id;
                    return (
                      <div
                        key={c.id}
                        style={{
                          borderRadius: 10,
                          border: c.passed ? '1px solid #bbf7d0' : '1px solid #fecaca',
                          background: c.passed ? '#f0fdf4' : '#fef2f2',
                          overflow: 'hidden',
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setExpandedEvalCaseId(isOpen ? null : c.id)}
                          style={{
                            width: '100%',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: 8,
                            padding: '10px 12px',
                            border: 'none',
                            background: 'transparent',
                            cursor: 'pointer',
                            textAlign: 'left',
                            flexWrap: 'wrap',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 200px', minWidth: 0 }}>
                            {c.passed ? (
                              <CheckCircle2 size={15} style={{ color: '#059669', flexShrink: 0 }} />
                            ) : (
                              <XCircle size={15} style={{ color: '#dc2626', flexShrink: 0 }} />
                            )}
                            <span style={{ fontSize: 12.5, fontWeight: 700, color: '#1e293b', wordBreak: 'break-word' }}>
                              {c.name}
                            </span>
                            <span style={{ fontSize: 10.5, fontWeight: 700, color: '#6d28d9', background: '#ede9fe', padding: '2px 7px', borderRadius: 999, flexShrink: 0 }}>
                              {c.category}
                            </span>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
                            <span style={{ fontSize: 12, fontWeight: 800, color: c.passed ? '#047857' : '#b91c1c' }}>
                              {fmtPct(c.score)}
                            </span>
                            {isOpen ? <ChevronUp size={14} style={{ color: '#64748b' }} /> : <ChevronDown size={14} style={{ color: '#64748b' }} />}
                          </div>
                        </button>
                        {isOpen && (
                          <div style={{ padding: '10px 12px', borderTop: '1px solid rgba(15,23,42,0.06)', background: '#fff', fontSize: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
                            {c.expected && <div style={{ wordBreak: 'break-word' }}><strong>Expected:</strong> {c.expected}</div>}
                            {c.actual && <div style={{ wordBreak: 'break-word' }}><strong>Actual:</strong> {c.actual}</div>}
                            {c.rationale && <div style={{ color: '#475569', wordBreak: 'break-word' }}><strong>Rationale:</strong> {c.rationale}</div>}
                            {c.latency_ms != null && <div style={{ color: '#64748b' }}>Latency: {c.latency_ms}ms</div>}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Historical Runs Table */}
            {evalRuns.length > 0 && (
              <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', overflow: 'hidden' }}>
                <div style={{ padding: '14px 18px', fontSize: 14, fontWeight: 800, color: '#201b2e', borderBottom: '1px solid #f1ecfb' }}>
                  Historical Eval Runs
                </div>
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', minWidth: 640, borderCollapse: 'collapse', fontSize: 12.5 }}>
                    <thead>
                      <tr style={{ background: '#faf9ff', textAlign: 'left' }}>
                        {['Timestamp', 'Run ID', 'Passed', 'Overall', 'Socratic Non-Leak', 'Tool Routing', 'HITL & Citation'].map(h => (
                          <th key={h} style={{ padding: '9px 12px', fontSize: 11, fontWeight: 700, color: '#726a85', textTransform: 'uppercase', whiteSpace: 'nowrap' }}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {evalRuns.map(run => {
                        const selected = activeRun?.id === run.id;
                        return (
                          <tr
                            key={run.id}
                            onClick={() => setSelectedEvalRunId(run.id)}
                            style={{
                              borderTop: '1px solid #f1ecfb',
                              background: selected ? '#faf5ff' : '#fff',
                              cursor: 'pointer',
                            }}
                          >
                            <td style={{ padding: '9px 12px', whiteSpace: 'nowrap', color: '#475569' }}>{fmtTimestamp(run.created_at)}</td>
                            <td style={{ padding: '9px 12px', fontFamily: 'monospace', fontWeight: 700, color: '#5b21b6' }}>{run.id}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 700 }}>{run.passed_count} / {run.total_cases}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 800, color: '#7c3aed' }}>{fmtPct(run.overall_score)}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 700, color: '#059669' }}>{fmtPct(run.socratic_non_leak_rate)}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 700, color: '#0ea5e9' }}>{fmtPct(run.tool_routing_accuracy)}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 700, color: '#d97706' }}>{fmtPct(run.hitl_citation_grounding)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        );
      })()}

      {/* ── Control Plane: Global/Tenant Kill Switch & Provider Health Circuit-Breakers ── */}
      {activeTab === 'controls' && (
        <div data-testid="ai-control-plane-panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Global Kill Switch */}
          <div style={{
            background: killSwitch.global_disabled ? '#fef2f2' : '#fff',
            borderRadius: 16,
            border: killSwitch.global_disabled ? '1.5px solid #fca5a5' : '1px solid #ece8f8',
            padding: 18,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
              <div style={{ flex: '1 1 260px', minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <Power size={17} style={{ color: killSwitch.global_disabled ? '#dc2626' : '#059669' }} />
                  <span style={{ fontSize: 15, fontWeight: 800, color: '#201b2e' }}>Global AI Kill Switch</span>
                  <span style={{
                    fontSize: 11,
                    fontWeight: 800,
                    padding: '2px 9px',
                    borderRadius: 999,
                    background: killSwitch.global_disabled ? '#fee2e2' : '#ecfdf5',
                    color: killSwitch.global_disabled ? '#b91c1c' : '#047857',
                  }}>
                    {killSwitch.global_disabled ? 'HALTED GLOBALLY' : 'OPERATIONAL'}
                  </span>
                </div>
                <p style={{ margin: '6px 0 0', fontSize: 12.5, color: '#64748b' }}>
                  Immediately block or restore all LLM and tool-harness calls across every tenant on the platform.
                </p>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={loadKillSwitch}
                  disabled={loadingKillSwitch}
                  aria-label="Refresh kill switch status"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 11px', borderRadius: 9, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
                >
                  <RefreshCw size={12} className={loadingKillSwitch ? 'animate-spin' : ''} /> Refresh
                </button>
                <button
                  type="button"
                  onClick={handleToggleGlobalKillSwitch}
                  disabled={savingKillSwitch || loadingKillSwitch}
                  data-testid="global-kill-switch-btn"
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '8px 14px',
                    borderRadius: 10,
                    border: 'none',
                    background: killSwitch.global_disabled ? '#059669' : '#dc2626',
                    color: '#fff',
                    fontSize: 12.5,
                    fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  <Power size={13} />
                  {killSwitch.global_disabled ? 'Lift Global Kill Switch' : 'Activate Global Kill Switch'}
                </button>
              </div>
            </div>

            <div style={{ marginTop: 12 }}>
              <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, color: '#475569', marginBottom: 4 }}>
                Global Status Reason (shown to users/auditors)
              </label>
              <input
                type="text"
                value={killReasonInput}
                onChange={e => setKillReasonInput(e.target.value)}
                placeholder="e.g. Emergency incident investigation or upstream outage"
                aria-label="Global kill switch reason"
                style={{ width: '100%', padding: '8px 11px', borderRadius: 9, border: '1px solid #ddd6ee', fontSize: 13, background: '#fff' }}
              />
            </div>
          </div>

          {/* Per-Tenant Kill Switch Controls */}
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
            <div style={{ fontSize: 14.5, fontWeight: 800, color: '#201b2e', marginBottom: 4 }}>Per-Tenant Kill Switches</div>
            <div style={{ fontSize: 12.5, color: '#64748b', marginBottom: 12 }}>
              Pause or restore AI access for individual institutions without impacting other tenants.
            </div>
            {rows.length === 0 && Object.keys(killSwitch.tenants).length === 0 ? (
              <div style={{ padding: 18, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>
                No institutions available yet.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {rows.map(r => {
                  const st = killSwitch.tenants[r.institution_id];
                  const isDisabled = Boolean(st?.disabled);
                  return (
                    <div
                      key={r.institution_id}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: 10,
                        padding: '10px 12px',
                        borderRadius: 11,
                        border: isDisabled ? '1px solid #fecaca' : '1px solid #e2e8f0',
                        background: isDisabled ? '#fef2f2' : '#f8fafc',
                      }}
                    >
                      <div style={{ flex: '1 1 200px', minWidth: 0 }}>
                        <div style={{ fontWeight: 700, fontSize: 13, color: '#1e293b', wordBreak: 'break-word' }}>{r.name}</div>
                        <div style={{ fontSize: 11, color: isDisabled ? '#b91c1c' : '#047857', fontWeight: 700 }}>
                          {isDisabled ? `DISABLED${st?.reason ? ` — ${st.reason}` : ''}` : 'Active'}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', flex: '1 1 260px', justifyContent: 'flex-end' }}>
                        <input
                          type="text"
                          value={tenantReasonDrafts[r.institution_id] ?? st?.reason ?? ''}
                          onChange={e => setTenantReasonDrafts(prev => ({ ...prev, [r.institution_id]: e.target.value }))}
                          placeholder="Reason (optional)"
                          aria-label={`Kill switch reason for ${r.name}`}
                          style={{ flex: '1 1 140px', minWidth: 120, maxWidth: 240, padding: '6px 9px', borderRadius: 8, border: '1px solid #ddd6ee', fontSize: 12, background: '#fff' }}
                        />
                        <button
                          type="button"
                          disabled={savingKillSwitch}
                          onClick={() => handleToggleTenantKillSwitch(r.institution_id, r.name)}
                          aria-label={`${isDisabled ? 'Enable' : 'Disable'} AI for ${r.name}`}
                          style={{
                            padding: '6px 12px',
                            borderRadius: 8,
                            border: 'none',
                            background: isDisabled ? '#059669' : '#dc2626',
                            color: '#fff',
                            fontSize: 12,
                            fontWeight: 700,
                            cursor: 'pointer',
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {isDisabled ? 'Re-enable AI' : 'Disable AI'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Provider Health & Circuit-Breaker Panel */}
          <div style={{ background: '#fff', borderRadius: 16, border: '1px solid #ece8f8', padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 15, fontWeight: 800, color: '#201b2e' }}>
                  <Zap size={16} style={{ color: '#7c3aed' }} /> Provider Health &amp; Circuit-Breakers
                </div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>Live circuit state, failure counts, cooldown timers, in-flight requests, and manual reset.</div>
              </div>
              <button
                type="button"
                onClick={loadProviderHealth}
                disabled={loadingProviders}
                aria-label="Refresh provider health"
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 11px', borderRadius: 9, border: '1px solid #ddd6ee', background: '#fff', fontSize: 12, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
              >
                <RefreshCw size={12} className={loadingProviders ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>

            {loadingProviders ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8' }}>Loading provider health…</div>
            ) : providers.length === 0 ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>
                No provider circuit telemetry reported yet.
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 12 }}>
                {providers.map(p => {
                  const badgeStyle =
                    p.state === 'open'
                      ? { label: 'Open', bg: '#fee2e2', fg: '#b91c1c', border: '#fecaca' }
                      : p.state === 'half_open'
                        ? { label: 'Half-Open', bg: '#fef3c7', fg: '#b45309', border: '#fde68a' }
                        : { label: 'Closed', bg: '#ecfdf5', fg: '#047857', border: '#a7f3d0' };
                  return (
                    <div
                      key={p.provider}
                      style={{
                        borderRadius: 12,
                        border: `1px solid ${badgeStyle.border}`,
                        background: '#fff',
                        padding: 14,
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 10,
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontFamily: 'monospace', fontWeight: 800, fontSize: 13.5, color: '#1e293b' }}>{p.provider}</div>
                          {p.model && <div style={{ fontSize: 11, color: '#64748b', wordBreak: 'break-all' }}>{p.model}</div>}
                        </div>
                        <span style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 4,
                          fontSize: 11,
                          fontWeight: 800,
                          padding: '3px 9px',
                          borderRadius: 999,
                          background: badgeStyle.bg,
                          color: badgeStyle.fg,
                          flexShrink: 0,
                        }}>
                          {p.state === 'closed' ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
                          {badgeStyle.label}
                        </span>
                      </div>

                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 8, fontSize: 12 }}>
                        <div>
                          <div style={{ fontSize: 10, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Failures</div>
                          <div style={{ fontWeight: 800, color: p.failures > 0 ? '#dc2626' : '#1e293b' }}>{p.failures}</div>
                        </div>
                        <div>
                          <div style={{ fontSize: 10, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Cooldown</div>
                          <div style={{ fontWeight: 800, color: p.cooldown_remaining_s > 0 ? '#d97706' : '#1e293b' }}>
                            {p.cooldown_remaining_s > 0 ? `${Math.round(p.cooldown_remaining_s)}s` : '0s'}
                          </div>
                        </div>
                        <div>
                          <div style={{ fontSize: 10, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>In-Flight</div>
                          <div style={{ fontWeight: 800, color: '#1e293b' }}>{p.in_flight}</div>
                        </div>
                      </div>

                      {p.last_error && (
                        <div style={{ fontSize: 11, color: '#991b1b', background: '#fef2f2', padding: '6px 8px', borderRadius: 7, wordBreak: 'break-word' }}>
                          {p.last_error}
                        </div>
                      )}

                      <button
                        type="button"
                        disabled={resettingProvider === p.provider}
                        onClick={() => handleResetProviderCircuit(p.provider)}
                        aria-label={`Reset circuit breaker for ${p.provider}`}
                        style={{
                          marginTop: 'auto',
                          display: 'inline-flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          gap: 6,
                          padding: '7px 10px',
                          borderRadius: 8,
                          border: '1px solid #ddd6ee',
                          background: '#faf5ff',
                          color: '#6d28d9',
                          fontSize: 12,
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        <RotateCcw size={12} className={resettingProvider === p.provider ? 'animate-spin' : ''} />
                        {resettingProvider === p.provider ? 'Resetting…' : 'Reset Circuit'}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </AdminShell>
  );
}
