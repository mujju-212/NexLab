'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  MinusCircle,
  Bot,
  Brain,
  CheckCircle2,
  Code2,
  Cpu,
  Database,
  Gauge,
  HardDrive,
  Loader2,
  Pause,
  Play,
  Plus,
  Radio,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldAlert,
  StopCircle,
  Ticket,
  Users,
  Video,
  XCircle,
  Zap,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { toast } from '@/components/ui/toast';
import { confirmDialog, promptDialog } from '@/components/ui/confirm';
import styles from './page.module.css';
import { apiClient } from '@/services/api-client';
import {
  adminGovernanceService,
  adminOpsService,
  adminService,
  type HostTelemetry,
  type JobsMonitor,
  type LiveSessionOpsRow,
  type PlatformIncidentsResponse,
} from '@/services/admin.service';

type MonitoringTab = 'health' | 'incidents' | 'ai' | 'sessions' | 'jobs';

interface HealthPayload {
  health: {
    database?: string;
    redis?: string;
    execution?: string;
    groq?: string;
    livekit?: { configured?: boolean; healthy?: boolean; status?: string };
    ai_providers?: Record<string, { configured?: boolean; healthy?: boolean; status?: string; cooldowns?: Record<string, number> }>;
    ai_cooldowns?: Record<string, number>;
  };
  latency_ms: number;
}

interface PricingRow {
  id: string;
  provider: string;
  model: string;
  prompt_cost_per_1m: number;
  completion_cost_per_1m: number;
  is_active?: boolean;
  updated_at?: string | null;
}

interface AgentRunRow {
  id: string;
  status?: string;
  user_name?: string;
  user_email?: string;
  institution_name?: string;
  provider?: string;
  model?: string;
  total_tokens?: number;
  steps?: number;
  duration_ms?: number;
  goal?: string;
  created_at?: string | null;
}

interface ExtendedJob {
  id: string;
  name?: string;
  trigger: string;
  schedule?: string;
  next_run: string | null;
  paused?: boolean;
  status?: string;
  last_manual_run?: string | null;
}

function StatusPill({ status }: { status?: string }) {
  const s = (status || 'unknown').toLowerCase();
  const isOk = s === 'online' || s === 'configured' || s === 'healthy' || s === 'scheduled' || s === 'completed' || s === 'succeeded' || s === 'active' || s === 'live';
  const isNeutral = s === 'not_configured' || s === 'not configured' || s === 'unconfigured' || s === 'disabled' || s === 'unknown';
  const isWarn = s === 'degraded' || s === 'paused' || s === 'pending' || s === 'warning';
  const style = isOk
    ? { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', Icon: CheckCircle2 }
    : isNeutral
      ? { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', Icon: MinusCircle }
      : isWarn
        ? { bg: '#fffbeb', color: '#b45309', border: '#fde68a', Icon: AlertTriangle }
        : { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', Icon: XCircle };
  const Icon = style.Icon;
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 5,
        padding: '3px 9px',
        borderRadius: 999,
        fontSize: 11,
        fontWeight: 700,
        textTransform: 'capitalize',
        whiteSpace: 'nowrap',
        flexShrink: 0,
        background: style.bg,
        color: style.color,
        border: `1px solid ${style.border}`,
      }}
    >
      <Icon size={12} style={{ flexShrink: 0 }} /> {s.replace(/_/g, ' ')}
    </span>
  );
}

function TelemetryBar({ percent, color }: { percent: number; color: string }) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  const barColor = clamped >= 85 ? '#ef4444' : clamped >= 70 ? '#f59e0b' : color;
  return (
    <div style={{ width: '100%', height: 8, borderRadius: 999, background: '#e2e8f0', overflow: 'hidden' }}>
      <div style={{ width: `${clamped}%`, height: '100%', borderRadius: 999, background: barColor, transition: 'width 0.3s ease' }} />
    </div>
  );
}

export default function MonitoringPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<MonitoringTab>('health');

  // Incidents filter state
  const [incStatus, setIncStatus] = useState<string>('all');
  const [incSeverity, setIncSeverity] = useState<string>('all');
  const [incSource, setIncSource] = useState<string>('all');

  useEffect(() => {
    const rawTab = new URLSearchParams(window.location.search).get('tab');
    if (rawTab === 'health' || rawTab === 'incidents' || rawTab === 'ai' || rawTab === 'sessions' || rawTab === 'jobs') {
      setTab(rawTab);
    }
  }, []);

  // New/Edit pricing row state
  const [newProvider, setNewProvider] = useState('groq');
  const [newModel, setNewModel] = useState('');
  const [newPromptCost, setNewPromptCost] = useState('0.00');
  const [newCompletionCost, setNewCompletionCost] = useState('0.00');

  const healthQuery = useQuery<HealthPayload>({
    queryKey: ['admin-health'],
    queryFn: async () => {
      const start = performance.now();
      const { data } = await apiClient.get<HealthPayload['health'] extends object ? { health: HealthPayload['health'] } : never>('/admin/health');
      return { health: data.health, latency_ms: Math.round(performance.now() - start) };
    },
    refetchInterval: 60_000,
  });

  const incidentsCountQuery = useQuery<PlatformIncidentsResponse>({
    queryKey: ['admin-incidents-counts'],
    queryFn: () => adminOpsService.listIncidents({ page: 1, per_page: 1 }),
    refetchInterval: 30_000,
  });

  const incidentsQuery = useQuery<PlatformIncidentsResponse>({
    queryKey: ['admin-incidents', { incStatus, incSeverity, incSource }],
    queryFn: () => adminOpsService.listIncidents({
      status: incStatus !== 'all' ? incStatus : undefined,
      severity: incSeverity !== 'all' ? incSeverity : undefined,
      source: incSource !== 'all' ? incSource : undefined,
      page: 1,
      per_page: 50,
    }),
    enabled: tab === 'incidents',
    refetchInterval: tab === 'incidents' ? 30_000 : false,
  });

  const telemetryQuery = useQuery<HostTelemetry>({
    queryKey: ['admin-host-telemetry'],
    queryFn: () => adminService.getHostTelemetry(),
    enabled: tab === 'health',
    refetchInterval: tab === 'health' ? 30_000 : false,
    retry: 1,
  });

  const pricingQuery = useQuery<PricingRow[]>({
    queryKey: ['admin-ai-pricing'],
    queryFn: async () => {
      const { data } = await apiClient.get<{ pricing: PricingRow[] }>('/admin/ai/pricing');
      return data.pricing ?? [];
    },
    enabled: tab === 'ai',
  });

  const runsQuery = useQuery<{ runs: AgentRunRow[]; total: number }>({
    queryKey: ['admin-ai-agent-runs'],
    queryFn: async () => {
      const { data } = await apiClient.get<{ runs: AgentRunRow[]; total: number }>('/admin/ai/agent-runs', {
        params: { page: 1, per_page: 25 },
      });
      return data;
    },
    enabled: tab === 'ai',
  });

  const topUsersQuery = useQuery({
    queryKey: ['admin-ai-top-users'],
    queryFn: () => adminOpsService.getAIUsageByUsers({ days: 30, limit: 15 }),
    enabled: tab === 'ai',
  });

  const sessionsQuery = useQuery<{ sessions: LiveSessionOpsRow[] }>({
    queryKey: ['admin-ops-live-sessions'],
    queryFn: () => adminOpsService.getLiveSessions(),
    enabled: tab === 'sessions',
    refetchInterval: tab === 'sessions' ? 15_000 : false,
  });

  const jobsQuery = useQuery<JobsMonitor>({
    queryKey: ['admin-jobs'],
    queryFn: () => adminGovernanceService.getJobsMonitor(),
    enabled: tab === 'jobs',
  });

  const acknowledgeMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.acknowledgeIncident(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents'] });
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents-counts'] });
      toast.success('Incident acknowledged.');
    },
    onError: () => toast.error('Could not acknowledge incident.'),
  });

  const resolveMutation = useMutation({
    mutationFn: ({ id, note }: { id: string; note?: string }) => adminOpsService.resolveIncident(id, note),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents'] });
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents-counts'] });
      toast.success('Incident resolved.');
    },
    onError: () => toast.error('Could not resolve incident.'),
  });

  const reopenMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.reopenIncident(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents'] });
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents-counts'] });
      toast.success('Incident reopened.');
    },
    onError: () => toast.error('Could not reopen incident.'),
  });

  const createTicketMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.createTicketFromIncident(id),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ['admin-incidents'] });
      toast.success(res.already_linked
        ? `Already linked to ticket #${res.ticket.ticket_number}.`
        : `Created support ticket #${res.ticket.ticket_number}.`);
    },
    onError: () => toast.error('Could not create support ticket from incident.'),
  });

  const upsertPricingMutation = useMutation({
    mutationFn: async (payload: { id?: string; provider?: string; model?: string; prompt_cost_per_1m: number; completion_cost_per_1m: number; is_active?: boolean }) => {
      if (payload.id) {
        const { id, ...rest } = payload;
        const { data } = await apiClient.patch(`/admin/ai/pricing/${id}`, rest);
        return data;
      }
      const { data } = await apiClient.post('/admin/ai/pricing', payload);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-ai-pricing'] });
      setNewModel('');
      setNewPromptCost('0.00');
      setNewCompletionCost('0.00');
      toast.success('AI model pricing saved.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save pricing.';
      toast.error(msg);
    },
  });

  const forceEndMutation = useMutation({
    mutationFn: async (sessionId: string) => adminOpsService.forceEndLiveSession(sessionId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-ops-live-sessions'] });
      toast.success('Live session ended.');
    },
    onError: () => toast.error('Could not end live session.'),
  });

  const runJobMutation = useMutation({
    mutationFn: async (jobId: string) => adminOpsService.runJobNow(jobId),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-jobs'] });
      toast.success(`Job ${res.job_id}: ${res.status}`);
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Failed to trigger job.';
      toast.error(msg);
    },
  });

  const toggleJobMutation = useMutation({
    mutationFn: async (jobId: string) => adminOpsService.toggleJob(jobId),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-jobs'] });
      toast.success(`Job ${res.job_id} is now ${res.paused ? 'paused' : 'active'}.`);
    },
    onError: () => toast.error('Failed to toggle job state.'),
  });

  const health = healthQuery.data?.health;
  const latency = healthQuery.data?.latency_ms;
  const aiProviders = health?.ai_providers ?? {};
  const coreServices = [
    { key: 'database', label: 'Primary Database', desc: 'PostgreSQL / SQLAlchemy primary data store.', status: health?.database, Icon: Database },
    { key: 'redis', label: 'Redis Cache / Queue', desc: 'In-memory cache, rate limits, and pub/sub.', status: health?.redis, Icon: Server },
    { key: 'execution', label: 'Execution Engine (Live Runner)', desc: 'Live Docker sandbox daemon health & container runner.', status: health?.execution, Icon: Code2 },
    { key: 'livekit', label: 'LiveKit Media', desc: 'Real-time audio/video classroom signaling.', status: health?.livekit?.status || (health?.livekit?.configured ? 'configured' : 'not_configured'), Icon: Video },
  ];

  const providerList = [
    { key: 'groq', label: 'Groq' },
    { key: 'deepseek', label: 'DeepSeek' },
    { key: 'openrouter', label: 'OpenRouter' },
    { key: 'gemini', label: 'Gemini' },
  ];

  const incidentCounts = incidentsQuery.data?.counts ?? incidentsCountQuery.data?.counts ?? {
    open: 0,
    acknowledged: 0,
    resolved: 0,
    critical_open: 0,
  };

  const tabs: { id: MonitoringTab; label: string; Icon: typeof Activity; badge?: number }[] = [
    { id: 'health', label: 'Health & Providers', Icon: Activity },
    { id: 'incidents', label: 'Live Incidents', Icon: ShieldAlert, badge: incidentCounts.open > 0 ? incidentCounts.open : undefined },
    { id: 'ai', label: 'AI Gateway, Pricing & Agent Runs', Icon: Brain },
    { id: 'sessions', label: 'Live Sessions & Execution', Icon: Radio },
    { id: 'jobs', label: 'Background Jobs', Icon: Cpu },
  ];

  const handleRefresh = () => {
    if (tab === 'health') {
      void healthQuery.refetch();
      void telemetryQuery.refetch();
    }
    if (tab === 'incidents') {
      void incidentsQuery.refetch();
      void incidentsCountQuery.refetch();
    }
    if (tab === 'ai') {
      void pricingQuery.refetch();
      void runsQuery.refetch();
      void topUsersQuery.refetch();
    }
    if (tab === 'sessions') void sessionsQuery.refetch();
    if (tab === 'jobs') void jobsQuery.refetch();
  };

  return (
    <AdminShell activePage="System Monitoring">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, paddingBottom: 80 }}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
              System Monitoring & AI Ops
            </h1>
            <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
              Live infrastructure health, AI provider routing & pricing, active classroom sessions, and scheduled jobs.
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {health && (() => {
              const dbStatus = String(health.database ?? '').toLowerCase();
              const redisStatus = String(health.redis ?? '').toLowerCase();
              const execStatus = String(health.execution ?? '').toLowerCase();
              const isDown = (s: string) => ['offline', 'down', 'error', 'unhealthy', 'disconnected', 'failed'].includes(s);
              const isDegraded = (s: string) => ['offline', 'disabled', 'down', 'error', 'unhealthy', 'degraded', 'not_configured', 'disconnected', 'failed'].includes(s);
              const overall = isDown(dbStatus)
                ? { label: 'Critical', bg: '#fef2f2', border: '#fecaca', color: '#b91c1c', dot: '#ef4444' }
                : (isDegraded(redisStatus) || isDegraded(execStatus) || (latency != null && latency > 1500))
                ? { label: 'Degraded', bg: '#fffbeb', border: '#fde68a', color: '#b45309', dot: '#f59e0b' }
                : { label: 'Healthy', bg: '#ecfdf5', border: '#a7f3d0', color: '#047857', dot: '#10b981' };
              return (
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 6,
                    fontSize: 12,
                    color: overall.color,
                    background: overall.bg,
                    border: `1px solid ${overall.border}`,
                    borderRadius: 999,
                    padding: '5px 10px',
                    fontWeight: 700,
                    whiteSpace: 'nowrap',
                  }}
                >
                  <span style={{ width: 7, height: 7, borderRadius: '50%', background: overall.dot, flexShrink: 0 }} />
                  {overall.label}
                </span>
              );
            })()}
            {latency != null && (
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: 12,
                  color: '#475569',
                  background: '#f8fafc',
                  border: '1px solid #cbd5e1',
                  borderRadius: 999,
                  padding: '5px 10px',
                  fontWeight: 600,
                  whiteSpace: 'nowrap',
                  fontVariantNumeric: 'tabular-nums',
                }}
              >
                API: {latency} ms
              </span>
            )}
            <button
              type="button"
              onClick={handleRefresh}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 13px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
            >
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {/* Tab Bar */}
        <div className={styles.subTabsRow}>
          {tabs.map((t) => {
            const active = tab === t.id;
            const Icon = t.Icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={styles.subTabBtn}
                style={{
                  border: `1px solid ${active ? '#7c3aed' : '#e2e8f0'}`,
                  background: active ? '#7c3aed' : '#ffffff',
                  color: active ? '#ffffff' : '#475569',
                }}
              >
                <Icon size={14} /> {t.label}
                {t.badge != null && t.badge > 0 && (
                  <span
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      minWidth: 18,
                      height: 18,
                      padding: '0 6px',
                      borderRadius: 999,
                      fontSize: 10.5,
                      fontWeight: 700,
                      background: active ? '#ffffff' : '#fef2f2',
                      color: active ? '#7c3aed' : '#b91c1c',
                      border: active ? 'none' : '1px solid #fecaca',
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {t.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Tab: Live Incidents */}
        {tab === 'incidents' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {/* Severity KPI Strip */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: 12 }}>
              {[
                { label: 'Open', value: incidentCounts.open, color: '#b45309', bg: '#fffbeb', border: '#fde68a' },
                { label: 'Critical Open', value: incidentCounts.critical_open, color: '#b91c1c', bg: '#fef2f2', border: '#fecaca' },
                { label: 'Acknowledged', value: incidentCounts.acknowledged, color: '#6d28d9', bg: '#f5f3ff', border: '#ddd6fe' },
                { label: 'Resolved', value: incidentCounts.resolved, color: '#047857', bg: '#ecfdf5', border: '#a7f3d0' },
              ].map((kpi) => (
                <div
                  key={kpi.label}
                  style={{
                    background: '#ffffff',
                    border: `1px solid ${kpi.value > 0 && kpi.label === 'Critical Open' ? '#fca5a5' : '#e2e8f0'}`,
                    borderRadius: 12,
                    padding: '14px 16px',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                  }}
                >
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: '#475569' }}>{kpi.label}</div>
                    <div style={{ fontSize: 24, fontWeight: 800, color: kpi.value > 0 ? kpi.color : '#0f172a', marginTop: 2, fontVariantNumeric: 'tabular-nums' }}>
                      {kpi.value}
                    </div>
                  </div>
                  <span style={{ padding: '4px 10px', borderRadius: 999, fontSize: 11, fontWeight: 700, background: kpi.bg, color: kpi.color, border: `1px solid ${kpi.border}` }}>
                    Live
                  </span>
                </div>
              ))}
            </div>

            {/* Filters */}
            <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
              <div style={{ padding: '12px 16px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                  <select
                    aria-label="Filter incidents by status"
                    value={incStatus}
                    onChange={(e) => setIncStatus(e.target.value)}
                    style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}
                  >
                    <option value="all">All Statuses</option>
                    <option value="open">Open</option>
                    <option value="acknowledged">Acknowledged</option>
                    <option value="resolved">Resolved</option>
                  </select>
                  <select
                    aria-label="Filter incidents by severity"
                    value={incSeverity}
                    onChange={(e) => setIncSeverity(e.target.value)}
                    style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}
                  >
                    <option value="all">All Severities</option>
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                  <select
                    aria-label="Filter incidents by source"
                    value={incSource}
                    onChange={(e) => setIncSource(e.target.value)}
                    style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}
                  >
                    <option value="all">All Sources</option>
                    <option value="http_500">HTTP 500</option>
                    <option value="docker_runner">Docker Runner</option>
                    <option value="docker_daemon">Docker Daemon</option>
                    <option value="ai_provider">AI Provider</option>
                    <option value="ai_quota">AI Quota</option>
                    <option value="exam_session">Exam Session</option>
                    <option value="host_resource">Host Resource</option>
                    <option value="job_failure">Job Failure</option>
                  </select>
                </div>
                <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>
                  {incidentsQuery.data?.total ?? 0} total incident{(incidentsQuery.data?.total ?? 0) === 1 ? '' : 's'}
                </span>
              </div>

              {incidentsQuery.isLoading ? (
                <div style={{ padding: 24 }}>
                  <RouteSkeleton label="Loading live incidents…" variant="table" />
                </div>
              ) : incidentsQuery.isError ? (
                <div style={{ padding: 36, textAlign: 'center', color: '#b91c1c', fontSize: 13 }}>
                  Could not load platform incidents.
                </div>
              ) : (incidentsQuery.data?.incidents ?? []).length === 0 ? (
                <div style={{ padding: 48, textAlign: 'center' }}>
                  <CheckCircle2 size={28} color="#059669" style={{ margin: '0 auto 10px' }} />
                  <div style={{ fontSize: 14.5, fontWeight: 700, color: '#0f172a' }}>No incidents match these filters</div>
                  <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#475569' }}>All monitored systems look quiet right now.</p>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  {(incidentsQuery.data?.incidents ?? []).map((inc) => {
                    const sev = (inc.severity || 'high').toLowerCase();
                    const sevStyle = sev === 'critical'
                      ? { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' }
                      : sev === 'high'
                        ? { bg: '#fff7ed', color: '#c2410c', border: '#fed7aa' }
                        : sev === 'medium'
                          ? { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe' }
                          : { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1' };
                    const st = (inc.status || 'open').toLowerCase();
                    const stStyle = st === 'resolved'
                      ? { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' }
                      : st === 'acknowledged'
                        ? { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe' }
                        : { bg: '#fffbeb', color: '#b45309', border: '#fde68a' };
                    const metaEntries = Object.entries(inc.metadata || {}).slice(0, 6);
                    return (
                      <article
                        key={inc.id}
                        style={{
                          padding: '16px 18px',
                          borderBottom: '1px solid #f1f5f9',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 10,
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: 5, minWidth: 0, flex: 1 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                              <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', background: sevStyle.bg, color: sevStyle.color, border: `1px solid ${sevStyle.border}` }}>
                                {sev}
                              </span>
                              <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: '#f1f5f9', color: '#334155', fontFamily: 'JetBrains Mono, monospace' }}>
                                {inc.source}
                              </span>
                              <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, textTransform: 'capitalize', background: stStyle.bg, color: stStyle.color, border: `1px solid ${stStyle.border}` }}>
                                {st}
                              </span>
                              <span style={{ fontSize: 11.5, fontWeight: 700, color: '#475569', fontVariantNumeric: 'tabular-nums' }}>
                                ×{inc.occurrence_count} occurrence{inc.occurrence_count === 1 ? '' : 's'}
                              </span>
                            </div>
                            <h3 style={{ margin: 0, fontSize: 14.5, fontWeight: 700, color: '#0f172a' }}>{inc.title}</h3>
                            {inc.detail && (
                              <p style={{ margin: 0, fontSize: 12.5, color: '#334155', lineHeight: 1.45, whiteSpace: 'pre-wrap' }}>
                                {inc.detail}
                              </p>
                            )}
                          </div>
                          <div style={{ fontSize: 11.5, color: '#64748b', textAlign: 'right', whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }}>
                            <div>First: {inc.first_seen_at ? new Date(inc.first_seen_at).toLocaleString() : '—'}</div>
                            <div>Last: {inc.last_seen_at ? new Date(inc.last_seen_at).toLocaleString() : '—'}</div>
                          </div>
                        </div>

                        {metaEntries.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, padding: '8px 10px', borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 11.5, fontFamily: 'JetBrains Mono, monospace', color: '#334155' }}>
                            {metaEntries.map(([k, v]) => (
                              <span key={k}>
                                <strong style={{ color: '#64748b' }}>{k}:</strong>{' '}
                                {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                              </span>
                            ))}
                          </div>
                        )}

                        {inc.status === 'resolved' && inc.resolution_note && (
                          <div style={{ fontSize: 12, color: '#047857', background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: 8, padding: '7px 10px' }}>
                            <strong>Resolution note:</strong> {inc.resolution_note}
                          </div>
                        )}

                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                          {inc.linked_ticket_id ? (
                            <Link
                              href={`/admin/support?ticket=${encodeURIComponent(inc.linked_ticket_id)}`}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: '1px solid #ddd6fe', background: '#f5f3ff', color: '#5b21b6', fontSize: 12, fontWeight: 600, textDecoration: 'none' }}
                            >
                              <Ticket size={13} /> View Linked Ticket
                            </Link>
                          ) : (
                            <button
                              type="button"
                              disabled={createTicketMutation.isPending}
                              onClick={() => createTicketMutation.mutate(inc.id)}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              <Ticket size={13} /> Create Support Ticket
                            </button>
                          )}

                          {st === 'open' && (
                            <button
                              type="button"
                              disabled={acknowledgeMutation.isPending}
                              onClick={() => acknowledgeMutation.mutate(inc.id)}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: '1px solid #ddd6fe', background: '#f5f3ff', color: '#6d28d9', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              Acknowledge
                            </button>
                          )}

                          {st !== 'resolved' ? (
                            <button
                              type="button"
                              disabled={resolveMutation.isPending}
                              onClick={async () => {
                                const note = await promptDialog({
                                  title: 'Resolve incident?',
                                  message: `Mark "${inc.title}" as resolved.`,
                                  label: 'Resolution note (optional)',
                                  placeholder: 'e.g. Restarted worker container / quota adjusted…',
                                  confirmLabel: 'Resolve',
                                  required: false,
                                });
                                if (note === null) return;
                                resolveMutation.mutate({ id: inc.id, note });
                              }}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              <CheckCircle2 size={13} /> Resolve
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={reopenMutation.isPending}
                              onClick={() => reopenMutation.mutate(inc.id)}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              <RotateCcw size={13} /> Reopen
                            </button>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        )}

        {/* Tab 1: Health & Providers */}
        {tab === 'health' && (
          healthQuery.isLoading ? (
            <RouteSkeleton label="Checking platform health…" variant="dashboard" />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <section>
                <h2 style={{ margin: '0 0 10px', fontSize: 14, fontWeight: 700, color: '#0f172a', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Core Infrastructure
                </h2>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 14 }}>
                  {coreServices.map((svc) => {
                    const Icon = svc.Icon;
                    return (
                      <div key={svc.key} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 10 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#f5f3ff', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                            <Icon size={18} />
                          </div>
                          <StatusPill status={svc.status} />
                        </div>
                        <div>
                          <div style={{ fontSize: 15, fontWeight: 700, color: '#0f172a' }}>{svc.label}</div>
                          <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#475569', lineHeight: 1.45 }}>{svc.desc}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Host Compute & Execution Telemetry */}
              <section>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 8, flexWrap: 'wrap' }}>
                  <h2 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: '#0f172a', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    Host Compute &amp; Execution Telemetry
                  </h2>
                  {telemetryQuery.isFetching && (
                    <span style={{ fontSize: 11.5, color: '#64748b' }}>Updating…</span>
                  )}
                </div>
                {telemetryQuery.isLoading ? (
                  <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 20, fontSize: 13, color: '#64748b' }}>
                    Loading host telemetry…
                  </div>
                ) : telemetryQuery.isError || !telemetryQuery.data ? (
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, fontSize: 13, color: '#64748b', display: 'flex', alignItems: 'center', gap: 8 }}>
                    <AlertTriangle size={15} color="#64748b" />
                    <span>Host telemetry endpoint is currently unavailable.</span>
                  </div>
                ) : (() => {
                  const t = telemetryQuery.data;
                  const host = t.host ?? t;
                  const pool = (t as unknown as { exec_admission?: Record<string, unknown> }).exec_admission ?? t.execution_pool ?? t.admission ?? {};
                  const cpuPct = Number(host.cpu_percent ?? 0);
                  const cpuCount = host.cpu_count != null ? Number(host.cpu_count) : null;
                  const memUsedMb = Number(host.memory_used_mb ?? 0);
                  const memTotalMb = Number(host.memory_total_mb ?? 0);
                  const memPct = host.memory_percent != null
                    ? Number(host.memory_percent)
                    : memTotalMb > 0 ? (memUsedMb / memTotalMb) * 100 : 0;
                  const diskUsedGb = Number(host.disk_used_gb ?? 0);
                  const diskTotalGb = Number(host.disk_total_gb ?? 0);
                  const diskPct = host.disk_percent != null
                    ? Number(host.disk_percent)
                    : diskTotalGb > 0 ? (diskUsedGb / diskTotalGb) * 100 : 0;
                  const loadAvg = Array.isArray(host.load_avg) ? host.load_avg : [];
                  const activeRuns = Number(pool.active_runs ?? 0);
                  const maxConcurrent = Number(pool.max_concurrent || pool.max_global || 8);
                  const queuedRuns = Number(pool.queued_runs ?? 0);
                  const poolPct = maxConcurrent > 0 ? (activeRuns / maxConcurrent) * 100 : 0;
                  const perInstEntries = Object.entries((pool.per_institution_active ?? {}) as Record<string, number>);
                  return (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: 14 }}>
                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                              <Cpu size={15} color="#7c3aed" /> Host CPU
                            </span>
                            <span style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                              {cpuPct.toFixed(1)}%
                            </span>
                          </div>
                          <TelemetryBar percent={cpuPct} color="#7c3aed" />
                          <div style={{ fontSize: 11.5, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                            {cpuCount != null ? `${cpuCount} vCPU cores` : 'Logical cores'}
                            {loadAvg.length > 0 ? ` · Load ${loadAvg.map((v) => Number(v).toFixed(2)).join(' / ')}` : ''}
                          </div>
                        </div>

                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                              <Server size={15} color="#6d28d9" /> Memory
                            </span>
                            <span style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                              {memPct.toFixed(1)}%
                            </span>
                          </div>
                          <TelemetryBar percent={memPct} color="#0284c7" />
                          <div style={{ fontSize: 11.5, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                            {memTotalMb > 0
                              ? `${memUsedMb >= 1024 ? `${(memUsedMb / 1024).toFixed(1)} GB` : `${Math.round(memUsedMb)} MB`} / ${(memTotalMb / 1024).toFixed(1)} GB`
                              : 'Memory metrics unavailable'}
                          </div>
                        </div>

                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                              <HardDrive size={15} color="#059669" /> Disk Usage
                            </span>
                            <span style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                              {diskPct.toFixed(1)}%
                            </span>
                          </div>
                          <TelemetryBar percent={diskPct} color="#059669" />
                          <div style={{ fontSize: 11.5, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                            {diskTotalGb > 0
                              ? `${diskUsedGb.toFixed(1)} GB / ${diskTotalGb.toFixed(1)} GB`
                              : 'Disk metrics unavailable'}
                          </div>
                        </div>

                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                              <Gauge size={15} color="#7c3aed" /> Execution Pool
                            </span>
                            <span style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                              {activeRuns}{maxConcurrent > 0 ? ` / ${maxConcurrent}` : ''}
                            </span>
                          </div>
                          <TelemetryBar percent={poolPct} color="#7c3aed" />
                          <div style={{ fontSize: 11.5, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                            {queuedRuns} queued · {perInstEntries.length} active tenant{perInstEntries.length === 1 ? '' : 's'}
                          </div>
                        </div>

                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                              <Database size={15} color="#0f766e" /> DB Pool
                            </span>
                            <span style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                              {(() => {
                                const dp = (t as unknown as { db_pool?: { checked_out?: number | null; size?: number | null; status?: string } }).db_pool;
                                if (dp && dp.size != null) return `${dp.checked_out ?? 0} / ${dp.size}`;
                                return 'Healthy';
                              })()}
                            </span>
                          </div>
                          <TelemetryBar percent={(() => {
                            const dp = (t as unknown as { db_pool?: { checked_out?: number | null; size?: number | null } }).db_pool;
                            if (dp && dp.size && dp.size > 0) return ((dp.checked_out ?? 0) / dp.size) * 100;
                            return 12;
                          })()} color="#0f766e" />
                          <div style={{ fontSize: 11.5, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                            Primary SQLAlchemy connection pool
                          </div>
                        </div>
                      </div>

                      {perInstEntries.length > 0 && (
                        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 14, display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                          <span style={{ fontSize: 12, fontWeight: 700, color: '#475569' }}>Active runs by institution:</span>
                          {perInstEntries.map(([instKey, count]) => (
                            <span key={instKey} style={{ padding: '3px 9px', borderRadius: 999, background: '#f5f3ff', border: '1px solid #ddd6fe', color: '#5b21b6', fontSize: 11.5, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                              {instKey}: {count}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })()}
              </section>

              <section>
                <h2 style={{ margin: '0 0 10px', fontSize: 14, fontWeight: 700, color: '#0f172a', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  AI Providers (Configured in Backend)
                </h2>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
                  {providerList.map((p) => {
                    const info = aiProviders[p.key];
                    const cooldownKeys = Object.keys(info?.cooldowns || {});
                    return (
                      <div key={p.key} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 8 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                            <Zap size={16} color="#7c3aed" style={{ flexShrink: 0 }} />
                            <strong style={{ fontSize: 14.5, color: '#0f172a', whiteSpace: 'nowrap' }}>{p.label}</strong>
                          </div>
                          <StatusPill status={info?.status || 'not_configured'} />
                        </div>
                        <div style={{ fontSize: 12, color: '#475569' }}>
                          {cooldownKeys.length > 0
                            ? `Active cooldowns: ${cooldownKeys.join(', ')}`
                            : 'No active rate-limit cooldowns'}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            </div>
          )
        )}

        {/* Tab 2: AI Gateway, Pricing & Agent Runs */}
        {tab === 'ai' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            {/* Pricing Table */}
            <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
              <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>AI Model Pricing (INR per 1M Tokens)</h2>
                  <p style={{ margin: '2px 0 0', fontSize: 12, color: '#475569' }}>Add or toggle active pricing records used for cost attribution.</p>
                </div>
              </div>

              <div style={{ padding: '12px 18px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                <select
                  value={newProvider}
                  onChange={(e) => setNewProvider(e.target.value)}
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                >
                  <option value="groq">groq</option>
                  <option value="deepseek">deepseek</option>
                  <option value="openrouter">openrouter</option>
                  <option value="gemini">gemini</option>
                </select>
                <input
                  type="text"
                  value={newModel}
                  onChange={(e) => setNewModel(e.target.value)}
                  placeholder="Model ID (e.g. llama-3.3-70b-versatile)"
                  style={{ flex: '1 1 200px', padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                />
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  value={newPromptCost}
                  onChange={(e) => setNewPromptCost(e.target.value)}
                  placeholder="Input ₹/1M"
                  style={{ width: 110, padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                />
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  value={newCompletionCost}
                  onChange={(e) => setNewCompletionCost(e.target.value)}
                  placeholder="Output ₹/1M"
                  style={{ width: 110, padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                />
                <button
                  type="button"
                  disabled={upsertPricingMutation.isPending || !newModel.trim()}
                  onClick={() => upsertPricingMutation.mutate({
                    provider: newProvider,
                    model: newModel.trim(),
                    prompt_cost_per_1m: (Number(newPromptCost) || 0) / 83,
                    completion_cost_per_1m: (Number(newCompletionCost) || 0) / 83,
                    is_active: true,
                  })}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 12px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                >
                  <Plus size={14} /> Add Model
                </button>
              </div>

              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                      <th style={{ padding: '10px 16px' }}>Provider</th>
                      <th style={{ padding: '10px 14px' }}>Model</th>
                      <th style={{ padding: '10px 14px' }}>Input ₹/1M</th>
                      <th style={{ padding: '10px 14px' }}>Output ₹/1M</th>
                      <th style={{ padding: '10px 14px' }}>Status</th>
                      <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pricingQuery.isLoading ? (
                      <tr><td colSpan={6} style={{ padding: 20, textAlign: 'center', color: '#475569' }}>Loading pricing…</td></tr>
                    ) : (pricingQuery.data ?? []).length === 0 ? (
                      <tr><td colSpan={6} style={{ padding: 20, textAlign: 'center', color: '#64748b' }}>No pricing rows found.</td></tr>
                    ) : (
                      (pricingQuery.data ?? []).map((row) => (
                        <tr key={row.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                          <td style={{ padding: '10px 16px', fontWeight: 600, textTransform: 'capitalize', color: '#0f172a' }}>{row.provider}</td>
                          <td style={{ padding: '10px 14px', fontFamily: 'JetBrains Mono, monospace', fontSize: 12, color: '#334155' }}>{row.model}</td>
                          <td style={{ padding: '10px 14px', color: '#0f172a' }}>₹{(Number(row.prompt_cost_per_1m ?? 0) * 83).toFixed(2)}</td>
                          <td style={{ padding: '10px 14px', color: '#0f172a' }}>₹{(Number(row.completion_cost_per_1m ?? 0) * 83).toFixed(2)}</td>
                          <td style={{ padding: '10px 14px' }}><StatusPill status={row.is_active !== false ? 'active' : 'paused'} /></td>
                          <td style={{ padding: '10px 14px', textAlign: 'right' }}>
                            <button
                              type="button"
                              onClick={() => upsertPricingMutation.mutate({
                                id: row.id,
                                prompt_cost_per_1m: Number(row.prompt_cost_per_1m ?? 0),
                                completion_cost_per_1m: Number(row.completion_cost_per_1m ?? 0),
                                is_active: !(row.is_active !== false),
                              })}
                              style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid #cbd5e1', background: '#fff', fontSize: 11.5, fontWeight: 600, color: '#334155', cursor: 'pointer' }}
                            >
                              {row.is_active !== false ? 'Disable' : 'Enable'}
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Agent Runs + Top AI Users */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 360px), 1fr))', gap: 16 }}>
              <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
                <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0', display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Bot size={16} color="#7c3aed" />
                  <h2 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: '#0f172a' }}>Recent AI Agent Runs</h2>
                </div>
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
                    <thead>
                      <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11, textTransform: 'uppercase' }}>
                        <th style={{ padding: '9px 14px' }}>User</th>
                        <th style={{ padding: '9px 12px' }}>Status</th>
                        <th style={{ padding: '9px 12px' }}>Tokens</th>
                        <th style={{ padding: '9px 12px' }}>When</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runsQuery.isLoading ? (
                        <tr><td colSpan={4} style={{ padding: 18, textAlign: 'center', color: '#475569' }}>Loading runs…</td></tr>
                      ) : (runsQuery.data?.runs ?? []).length === 0 ? (
                        <tr><td colSpan={4} style={{ padding: 18, textAlign: 'center', color: '#64748b' }}>No agent runs recorded.</td></tr>
                      ) : (
                        (runsQuery.data?.runs ?? []).map((r) => (
                          <tr key={r.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                            <td style={{ padding: '9px 14px' }}>
                              <div style={{ fontWeight: 600, color: '#0f172a' }}>{r.user_name || 'User'}</div>
                              <div style={{ fontSize: 11, color: '#64748b' }}>{r.institution_name || 'Platform'}</div>
                            </td>
                            <td style={{ padding: '9px 12px' }}><StatusPill status={r.status} /></td>
                            <td style={{ padding: '9px 12px', color: '#0f172a' }}>{Number(r.total_tokens ?? 0).toLocaleString()}</td>
                            <td style={{ padding: '9px 12px', color: '#64748b', whiteSpace: 'nowrap' }}>
                              {r.created_at ? new Date(r.created_at).toLocaleString() : '—'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
                <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0', display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Users size={16} color="#7c3aed" />
                  <h2 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: '#0f172a' }}>Top AI Consumers (30d)</h2>
                </div>
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
                    <thead>
                      <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11, textTransform: 'uppercase' }}>
                        <th style={{ padding: '9px 14px' }}>User</th>
                        <th style={{ padding: '9px 12px' }}>Calls</th>
                        <th style={{ padding: '9px 12px' }}>Tokens</th>
                        <th style={{ padding: '9px 12px' }}>Est. Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {topUsersQuery.isLoading ? (
                        <tr><td colSpan={4} style={{ padding: 18, textAlign: 'center', color: '#475569' }}>Loading usage…</td></tr>
                      ) : (topUsersQuery.data?.users ?? []).length === 0 ? (
                        <tr><td colSpan={4} style={{ padding: 18, textAlign: 'center', color: '#64748b' }}>No AI usage in the last 30 days.</td></tr>
                      ) : (
                        (topUsersQuery.data?.users ?? []).map((u) => (
                          <tr key={u.user_id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                            <td style={{ padding: '9px 14px' }}>
                              <div style={{ fontWeight: 600, color: '#0f172a' }}>{u.full_name || u.email || 'User'}</div>
                              <div style={{ fontSize: 11, color: '#64748b' }}>{u.institution_name || 'Direct User'}</div>
                            </td>
                            <td style={{ padding: '9px 12px', color: '#0f172a' }}>{u.calls.toLocaleString()}</td>
                            <td style={{ padding: '9px 12px', color: '#0f172a' }}>{u.tokens.toLocaleString()}</td>
                            <td style={{ padding: '9px 12px', fontWeight: 600, color: '#047857' }}>${Number(u.cost_usd ?? 0).toFixed(4)}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          </div>
        )}

        {/* Tab 3: Live Sessions & Execution */}
        {tab === 'sessions' && (
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Active LiveKit & Lab Sessions</h2>
                <p style={{ margin: '2px 0 0', fontSize: 12, color: '#475569' }}>Cross-tenant emergency stop console for active classroom sessions.</p>
              </div>
              <span style={{ fontSize: 12, fontWeight: 700, color: '#7c3aed', background: '#f5f3ff', padding: '4px 10px', borderRadius: 999 }}>
                {(sessionsQuery.data?.sessions ?? []).length} active
              </span>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                    <th style={{ padding: '10px 16px' }}>Session</th>
                    <th style={{ padding: '10px 14px' }}>Institution</th>
                    <th style={{ padding: '10px 14px' }}>Status</th>
                    <th style={{ padding: '10px 14px' }}>Started</th>
                    <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {sessionsQuery.isLoading ? (
                    <tr><td colSpan={5} style={{ padding: 24, textAlign: 'center', color: '#475569' }}>Loading live sessions…</td></tr>
                  ) : (sessionsQuery.data?.sessions ?? []).length === 0 ? (
                    <tr><td colSpan={5} style={{ padding: 36, textAlign: 'center', color: '#64748b' }}>No active live sessions right now.</td></tr>
                  ) : (
                    (sessionsQuery.data?.sessions ?? []).map((s) => (
                      <tr key={s.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '11px 16px', fontWeight: 600, color: '#0f172a' }}>
                          {s.title || s.id.slice(0, 12)}
                        </td>
                        <td style={{ padding: '11px 14px', color: '#475569' }}>{s.institution_name || 'Unknown'}</td>
                        <td style={{ padding: '11px 14px' }}><StatusPill status={s.status} /></td>
                        <td style={{ padding: '11px 14px', color: '#64748b', whiteSpace: 'nowrap' }}>
                          {s.started_at ? new Date(s.started_at).toLocaleString() : '—'}
                        </td>
                        <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                          <button
                            type="button"
                            disabled={forceEndMutation.isPending}
                            onClick={async () => {
                              const ok = await confirmDialog({
                                title: 'Force end live session?',
                                message: `Immediately terminate session "${s.title || s.id}" for ${s.institution_name || 'this institution'}? This action is audited.`,
                                confirmLabel: 'Force End',
                                danger: true,
                              });
                              if (ok) forceEndMutation.mutate(s.id);
                            }}
                            style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 7, border: '1px solid #fecaca', background: '#fef2f2', color: '#b91c1c', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                          >
                            <StopCircle size={13} /> Force End
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Tab 4: Background Jobs */}
        {tab === 'jobs' && (
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Scheduled & Background Jobs</h2>
                <p style={{ margin: '2px 0 0', fontSize: 12, color: '#475569' }}>Trigger jobs immediately or pause/resume scheduler execution.</p>
              </div>
              <StatusPill status={jobsQuery.data?.scheduler_running ? 'active' : 'paused'} />
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                    <th style={{ padding: '10px 16px' }}>Job ID</th>
                    <th style={{ padding: '10px 14px' }}>Schedule</th>
                    <th style={{ padding: '10px 14px' }}>Next Run</th>
                    <th style={{ padding: '10px 14px' }}>Status</th>
                    <th style={{ padding: '10px 14px', textAlign: 'right' }}>Controls</th>
                  </tr>
                </thead>
                <tbody>
                  {jobsQuery.isLoading ? (
                    <tr><td colSpan={5} style={{ padding: 24, textAlign: 'center', color: '#475569' }}><Loader2 size={16} className="animate-spin" style={{ margin: '0 auto' }} /></td></tr>
                  ) : ((jobsQuery.data?.jobs ?? []) as ExtendedJob[]).length === 0 ? (
                    <tr><td colSpan={5} style={{ padding: 36, textAlign: 'center', color: '#64748b' }}>No jobs registered in the current scheduler process.</td></tr>
                  ) : (
                    ((jobsQuery.data?.jobs ?? []) as ExtendedJob[]).map((j) => (
                      <tr key={j.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '11px 16px', fontWeight: 600, color: '#0f172a', fontFamily: 'JetBrains Mono, monospace', fontSize: 12 }}>{j.id}</td>
                        <td style={{ padding: '11px 14px', color: '#475569', fontSize: 12 }}>{j.trigger}</td>
                        <td style={{ padding: '11px 14px', color: '#64748b', fontSize: 12, whiteSpace: 'nowrap' }}>
                          {j.next_run ? new Date(j.next_run).toLocaleString() : '—'}
                        </td>
                        <td style={{ padding: '11px 14px' }}><StatusPill status={j.paused ? 'paused' : 'scheduled'} /></td>
                        <td style={{ padding: '11px 14px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <div style={{ display: 'inline-flex', gap: 6 }}>
                            <button
                              type="button"
                              disabled={runJobMutation.isPending}
                              onClick={() => runJobMutation.mutate(j.id)}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              <Play size={12} /> Run Now
                            </button>
                            <button
                              type="button"
                              disabled={toggleJobMutation.isPending}
                              onClick={() => toggleJobMutation.mutate(j.id)}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#fff', color: '#0f172a', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                            >
                              {j.paused ? <><Play size={12} /> Resume</> : <><Pause size={12} /> Pause</>}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </AdminShell>
  );
}
