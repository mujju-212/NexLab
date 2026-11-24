'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Download,
  Flag,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Trash2,
  UserX,
  X,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import TablePagination from '@/components/ui/TablePagination';
import { toast } from '@/components/ui/toast';
import { apiClient } from '@/services/api-client';
import {
  adminGovernanceService,
  adminOpsService,
  adminService,
  downloadAdminBlob,
  type AuditLogEntry,
  type ExportJobRow,
} from '@/services/admin.service';

type SecurityTab = 'audit' | 'integrity' | 'gdpr' | 'flags';

interface EscalationRow {
  id: string;
  type: 'proctor' | 'plagiarism';
  institution_id?: string | null;
  institution_name?: string;
  severity?: string;
  status?: string;
  event_type?: string;
  student_name?: string;
  student_a_name?: string;
  student_b_name?: string;
  similarity_pct?: number;
  timestamp?: string | null;
}

interface EscalationsResponse {
  escalations: EscalationRow[];
  total: number;
  counts?: { proctor_high: number; plagiarism_unresolved: number; total: number };
  page: number;
  per_page: number;
}

const FLAG_LABELS: Record<string, { label: string; desc: string }> = {
  ai_enabled: { label: 'AI Platform Master Switch', desc: 'Enable or disable all AI features globally.' },
  ai_agent_enabled: { label: 'AI Autonomous Agent', desc: 'Allow multi-step AI agent runs and tool calls.' },
  ai_hints_enabled: { label: 'AI Hints & Feedback', desc: 'Allow AI-generated hints during lab sessions.' },
  code_execution_enabled: { label: 'Code Execution Engine', desc: 'Allow sandboxed Docker code execution.' },
  livekit_enabled: { label: 'LiveKit Classrooms', desc: 'Enable live audio/video classroom sessions.' },
  proctoring_enabled: { label: 'Exam Proctoring', desc: 'Enable automated proctor event capture.' },
  plagiarism_enabled: { label: 'Plagiarism Detection', desc: 'Enable code similarity scanning.' },
  allow_self_registration: { label: 'Self Registration', desc: 'Allow new users/institutions to self-register.' },
};

function severityPill(sev?: string | null) {
  const s = (sev || 'info').toLowerCase();
  if (s === 'critical' || s === 'high') return { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' };
  if (s === 'medium' || s === 'warning' || s === 'warn') return { bg: '#fffbeb', color: '#b45309', border: '#fde68a' };
  if (s === 'info') return { bg: '#eff6ff', color: '#1d4ed8', border: '#bfdbfe' };
  return { bg: '#f8fafc', color: '#475569', border: '#cbd5e1' };
}

export default function SecurityPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<SecurityTab>('audit');

  // Audit Log filters
  const [days, setDays] = useState(30);
  const [auditPage, setAuditPage] = useState(1);
  const [actionFilter, setActionFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [selectedEvent, setSelectedEvent] = useState<AuditLogEntry | null>(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  // Integrity filters
  const [integrityType, setIntegrityType] = useState<'all' | 'proctor' | 'plagiarism'>('all');
  const [integrityPage, setIntegrityPage] = useState(1);

  // GDPR state
  const [gdprUserId, setGdprUserId] = useState('');
  const [gdprReason, setGdprReason] = useState('GDPR right-to-erasure request');
  const [eraseConfirmModal, setEraseConfirmModal] = useState(false);
  const [typedConfirm, setTypedConfirm] = useState('');

  useEffect(() => {
    if (!selectedEvent && !eraseConfirmModal) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (eraseConfirmModal) setEraseConfirmModal(false);
        else if (selectedEvent) setSelectedEvent(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedEvent, eraseConfirmModal]);

  const auditQuery = useQuery({
    queryKey: ['admin-audit-logs', { days, auditPage, actionFilter, severityFilter }],
    queryFn: () => adminService.getAuditLogs({
      days,
      page: auditPage,
      action: actionFilter || undefined,
      severity: severityFilter || undefined,
    }),
    enabled: tab === 'audit',
  });

  const auditSummaryQuery = useQuery({
    queryKey: ['admin-audit-summary', days],
    queryFn: () => adminService.getAuditLogSummary(days),
    enabled: tab === 'audit',
  });

  const integrityQuery = useQuery<EscalationsResponse>({
    queryKey: ['admin-integrity-escalations', { integrityType, integrityPage }],
    queryFn: async () => {
      const { data } = await apiClient.get<EscalationsResponse>('/admin/integrity/escalations', {
        params: { type: integrityType, page: integrityPage, per_page: 20 },
      });
      return data;
    },
    enabled: tab === 'integrity',
  });

  const exportsQuery = useQuery<{ jobs: ExportJobRow[] }>({
    queryKey: ['admin-gdpr-exports'],
    queryFn: () => adminGovernanceService.listExports(),
    enabled: tab === 'gdpr',
  });

  const flagsQuery = useQuery<{ features: Record<string, boolean> }>({
    queryKey: ['admin-governance-features'],
    queryFn: () => adminOpsService.getGovernanceFeatures(),
    enabled: tab === 'flags',
  });

  const toggleFlagMutation = useMutation({
    mutationFn: async ({ flag, value }: { flag: string; value: boolean }) =>
      adminOpsService.updateGovernanceFeatures({ [flag]: value }),
    onSuccess: (_res, vars) => {
      queryClient.invalidateQueries({ queryKey: ['admin-governance-features'] });
      toast.success(`${vars.flag.replace(/_/g, ' ')} ${vars.value ? 'enabled' : 'disabled'}.`);
    },
    onError: () => toast.error('Failed to update feature flag.'),
  });

  const createExportMutation = useMutation({
    mutationFn: async (uid: string) => adminGovernanceService.createExport(uid, 'gdpr'),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-gdpr-exports'] });
      toast.success('GDPR export job queued/created.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not create export.';
      toast.error(msg);
    },
  });

  const eraseMutation = useMutation({
    mutationFn: async ({ uid, reason }: { uid: string; reason: string }) => {
      const { data } = await apiClient.post(`/admin/users/${uid}/gdpr-erase`, {
        confirm: true,
        reason,
      });
      return data;
    },
    onSuccess: () => {
      setEraseConfirmModal(false);
      setTypedConfirm('');
      setGdprUserId('');
      toast.success('User PII anonymized and account deactivated.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'GDPR erase failed.';
      toast.error(msg);
    },
  });

  const handleExportAuditCsv = async () => {
    setExportingCsv(true);
    try {
      const params = new URLSearchParams({ days: String(days) });
      if (actionFilter) params.set('action', actionFilter);
      if (severityFilter) params.set('severity', severityFilter);
      await downloadAdminBlob(
        `/admin/governance/audit-logs/export?${params.toString()}`,
        `nexlab_audit_logs_${days}d_${new Date().toISOString().slice(0, 10)}.csv`,
      );
      toast.success('Audit log CSV downloaded.');
    } catch {
      toast.error('Failed to export audit CSV.');
    } finally {
      setExportingCsv(false);
    }
  };

  const tabs: { id: SecurityTab; label: string; Icon: typeof ClipboardList }[] = [
    { id: 'audit', label: 'Audit Log', Icon: ClipboardList },
    { id: 'integrity', label: 'Integrity Escalations', Icon: ShieldAlert },
    { id: 'gdpr', label: 'GDPR & Data Rights', Icon: UserX },
    { id: 'flags', label: 'Feature Flags & Governance', Icon: Flag },
  ];

  const actionOptions = Object.keys(auditSummaryQuery.data?.summary || {}).sort();
  const auditLogs = auditQuery.data?.logs ?? [];
  const auditTotal = auditQuery.data?.total ?? 0;

  return (
    <AdminShell activePage="Security & Audit">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, paddingBottom: 80 }}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
              Security & Audit
            </h1>
            <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
              Platform-wide audit trail, cross-tenant integrity escalations, GDPR data rights, and governance feature flags.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              if (tab === 'audit') void auditQuery.refetch();
              if (tab === 'integrity') void integrityQuery.refetch();
              if (tab === 'gdpr') void exportsQuery.refetch();
              if (tab === 'flags') void flagsQuery.refetch();
            }}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 13px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
          >
            <RefreshCw size={14} /> Refresh
          </button>
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', borderBottom: '1px solid #e2e8f0', paddingBottom: 10 }}>
          {tabs.map((t) => {
            const active = tab === t.id;
            const Icon = t.Icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '8px 14px',
                  borderRadius: 8,
                  border: `1px solid ${active ? '#4f46e5' : '#e2e8f0'}`,
                  background: active ? '#4f46e5' : '#ffffff',
                  color: active ? '#ffffff' : '#475569',
                  fontSize: 12.5,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Icon size={14} /> {t.label}
              </button>
            );
          })}
        </div>

        {/* Tab 1: Audit Log */}
        {tab === 'audit' && (
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '12px 16px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                {[7, 30, 90].map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => { setDays(d); setAuditPage(1); }}
                    style={{
                      padding: '6px 11px',
                      borderRadius: 7,
                      border: `1px solid ${days === d ? '#4f46e5' : '#cbd5e1'}`,
                      background: days === d ? '#eef2ff' : '#ffffff',
                      color: days === d ? '#4338ca' : '#475569',
                      fontSize: 12,
                      fontWeight: 600,
                      cursor: 'pointer',
                    }}
                  >
                    {d}d
                  </button>
                ))}
                <select
                  value={actionFilter}
                  onChange={(e) => { setActionFilter(e.target.value); setAuditPage(1); }}
                  style={{ padding: '6px 10px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                >
                  <option value="">All Actions</option>
                  {actionOptions.map((a) => (
                    <option key={a} value={a}>{a}</option>
                  ))}
                </select>
                <select
                  value={severityFilter}
                  onChange={(e) => { setSeverityFilter(e.target.value); setAuditPage(1); }}
                  style={{ padding: '6px 10px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                >
                  <option value="">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
              <button
                type="button"
                disabled={exportingCsv}
                onClick={() => void handleExportAuditCsv()}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 13px', borderRadius: 8, border: 'none', background: '#4f46e5', color: '#fff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
              >
                {exportingCsv ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                Export CSV
              </button>
            </div>

            {auditQuery.isLoading ? (
              <div style={{ padding: 18 }}><RouteSkeleton label="Loading audit log…" variant="table" /></div>
            ) : auditLogs.length === 0 ? (
              <div style={{ padding: 40, textAlign: 'center', color: '#64748b', fontSize: 13 }}>No audit log entries match the selected filters.</div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                      <th style={{ padding: '10px 14px' }}>Timestamp</th>
                      <th style={{ padding: '10px 12px' }}>Action</th>
                      <th style={{ padding: '10px 12px' }}>Actor</th>
                      <th style={{ padding: '10px 12px' }}>Severity</th>
                      <th style={{ padding: '10px 14px' }}>Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.map((log) => {
                      const sev = severityPill(log.severity);
                      return (
                        <tr
                          key={log.id}
                          onClick={() => setSelectedEvent(log)}
                          style={{ borderBottom: '1px solid #f1f5f9', cursor: 'pointer' }}
                        >
                          <td style={{ padding: '10px 14px', fontSize: 12, color: '#64748b', whiteSpace: 'nowrap', fontFamily: 'JetBrains Mono, monospace' }}>
                            {log.created_at ? new Date(log.created_at).toLocaleString() : '—'}
                          </td>
                          <td style={{ padding: '10px 12px', fontFamily: 'JetBrains Mono, monospace', fontSize: 12, color: '#0f172a', fontWeight: 600 }}>
                            {log.action}
                          </td>
                          <td style={{ padding: '10px 12px', color: '#0f172a' }}>
                            <div style={{ fontWeight: 600 }}>{log.actor_name}</div>
                            <div style={{ fontSize: 11, color: '#64748b' }}>{log.actor_email || log.actor_role || 'system'}</div>
                          </td>
                          <td style={{ padding: '10px 12px' }}>
                            <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'uppercase', background: sev.bg, color: sev.color, border: `1px solid ${sev.border}` }}>
                              {log.severity || 'low'}
                            </span>
                          </td>
                          <td style={{ padding: '10px 14px', color: '#475569', maxWidth: 320, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {log.detail || (log.target_type ? `${log.target_type}: ${log.target_id}` : '—')}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            <TablePagination
              page={auditPage}
              totalItems={auditTotal}
              pageSize={50}
              onPageChange={setAuditPage}
              itemLabel="events"
            />
          </section>
        )}

        {/* Tab 2: Integrity Escalations */}
        {tab === 'integrity' && (
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '12px 16px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
              <div style={{ display: 'flex', gap: 6 }}>
                {(['all', 'proctor', 'plagiarism'] as const).map((k) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => { setIntegrityType(k); setIntegrityPage(1); }}
                    style={{
                      padding: '6px 12px',
                      borderRadius: 7,
                      border: `1px solid ${integrityType === k ? '#4f46e5' : '#cbd5e1'}`,
                      background: integrityType === k ? '#eef2ff' : '#fff',
                      color: integrityType === k ? '#4338ca' : '#475569',
                      fontSize: 12,
                      fontWeight: 600,
                      textTransform: 'capitalize',
                      cursor: 'pointer',
                    }}
                  >
                    {k}
                  </button>
                ))}
              </div>
              {integrityQuery.data?.counts && (
                <div style={{ display: 'flex', gap: 12, fontSize: 12, color: '#475569' }}>
                  <span>Proctor High: <strong style={{ color: '#b91c1c' }}>{integrityQuery.data.counts.proctor_high}</strong></span>
                  <span>Plagiarism Open: <strong style={{ color: '#b45309' }}>{integrityQuery.data.counts.plagiarism_unresolved}</strong></span>
                </div>
              )}
            </div>

            {integrityQuery.isLoading ? (
              <div style={{ padding: 18 }}><RouteSkeleton label="Loading escalations…" variant="table" /></div>
            ) : (integrityQuery.data?.escalations ?? []).length === 0 ? (
              <div style={{ padding: 44, textAlign: 'center' }}>
                <CheckCircle2 size={28} color="#059669" style={{ margin: '0 auto 8px' }} />
                <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>No active integrity escalations</div>
                <p style={{ fontSize: 12.5, color: '#475569', margin: '4px 0 0' }}>High-severity proctor events and unresolved plagiarism flags appear here.</p>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                      <th style={{ padding: '10px 14px' }}>Type</th>
                      <th style={{ padding: '10px 12px' }}>Institution</th>
                      <th style={{ padding: '10px 12px' }}>Details</th>
                      <th style={{ padding: '10px 12px' }}>Severity</th>
                      <th style={{ padding: '10px 14px' }}>Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(integrityQuery.data?.escalations ?? []).map((e) => {
                      const sev = severityPill(e.severity);
                      return (
                        <tr key={e.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                          <td style={{ padding: '10px 14px', fontWeight: 600, textTransform: 'capitalize', color: '#0f172a' }}>{e.type}</td>
                          <td style={{ padding: '10px 12px', color: '#475569' }}>{e.institution_name || 'Unknown'}</td>
                          <td style={{ padding: '10px 12px', color: '#0f172a' }}>
                            {e.type === 'proctor'
                              ? `${e.student_name || 'Student'} · ${e.event_type || 'event'}`
                              : `${e.student_a_name || 'A'} ↔ ${e.student_b_name || 'B'} (${e.similarity_pct ?? 0}% match)`}
                          </td>
                          <td style={{ padding: '10px 12px' }}>
                            <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'uppercase', background: sev.bg, color: sev.color, border: `1px solid ${sev.border}` }}>
                              {e.severity || 'high'}
                            </span>
                          </td>
                          <td style={{ padding: '10px 14px', fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                            {e.timestamp ? new Date(e.timestamp).toLocaleString() : '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            <TablePagination
              page={integrityPage}
              totalItems={integrityQuery.data?.total ?? 0}
              pageSize={20}
              onPageChange={setIntegrityPage}
              itemLabel="escalations"
            />
          </section>
        )}

        {/* Tab 3: GDPR & Data Rights */}
        {tab === 'gdpr' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 20, display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>User Data Export & Right to Erasure</h2>
                <p style={{ margin: '3px 0 0', fontSize: 12.5, color: '#475569' }}>
                  Generate GDPR JSON exports or permanently anonymize a user account. Erasure requires explicit typed confirmation.
                </p>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12 }}>
                <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12, fontWeight: 600, color: '#475569' }}>
                  Target User ID
                  <input
                    type="text"
                    value={gdprUserId}
                    onChange={(e) => setGdprUserId(e.target.value)}
                    placeholder="Enter user UUID..."
                    style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
                  />
                </label>
                <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12, fontWeight: 600, color: '#475569' }}>
                  Reason (for audit log)
                  <input
                    type="text"
                    value={gdprReason}
                    onChange={(e) => setGdprReason(e.target.value)}
                    style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
                  />
                </label>
              </div>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  disabled={!gdprUserId.trim() || createExportMutation.isPending}
                  onClick={() => createExportMutation.mutate(gdprUserId.trim())}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 8, border: 'none', background: '#4f46e5', color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                >
                  <Download size={14} /> Queue GDPR JSON Export
                </button>
                <button
                  type="button"
                  disabled={!gdprUserId.trim()}
                  onClick={() => { setTypedConfirm(''); setEraseConfirmModal(true); }}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 8, border: '1px solid #fecaca', background: '#fef2f2', color: '#b91c1c', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                >
                  <Trash2 size={14} /> GDPR Erase User
                </button>
              </div>
            </section>

            <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
              <div style={{ padding: '14px 18px', borderBottom: '1px solid #e2e8f0' }}>
                <h2 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: '#0f172a' }}>Export Jobs</h2>
              </div>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                      <th style={{ padding: '10px 16px' }}>Job ID</th>
                      <th style={{ padding: '10px 12px' }}>User ID</th>
                      <th style={{ padding: '10px 12px' }}>Status</th>
                      <th style={{ padding: '10px 12px' }}>Expires</th>
                      <th style={{ padding: '10px 14px', textAlign: 'right' }}>Download</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(exportsQuery.data?.jobs ?? []).length === 0 ? (
                      <tr><td colSpan={5} style={{ padding: 28, textAlign: 'center', color: '#64748b' }}>No GDPR export jobs recorded yet.</td></tr>
                    ) : (
                      (exportsQuery.data?.jobs ?? []).map((j) => (
                        <tr key={j.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                          <td style={{ padding: '10px 16px', fontFamily: 'JetBrains Mono, monospace', fontSize: 12 }}>{j.id.slice(0, 12)}</td>
                          <td style={{ padding: '10px 12px', fontFamily: 'JetBrains Mono, monospace', fontSize: 12, color: '#475569' }}>{j.user_id.slice(0, 12)}</td>
                          <td style={{ padding: '10px 12px', fontWeight: 600, color: j.status === 'ready' ? '#047857' : '#b45309', textTransform: 'capitalize' }}>{j.status}</td>
                          <td style={{ padding: '10px 12px', fontSize: 12, color: '#64748b' }}>{new Date(j.expires_at).toLocaleString()}</td>
                          <td style={{ padding: '10px 14px', textAlign: 'right' }}>
                            {j.status === 'ready' && (
                              <button
                                type="button"
                                onClick={() => void downloadAdminBlob(`/admin/exports/${j.id}`, `gdpr-export-${j.id}.json`).catch(() => toast.error('Download failed.'))}
                                style={{ padding: '5px 10px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#fff', color: '#4f46e5', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                              >
                                Download JSON
                              </button>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}

        {/* Tab 4: Feature Flags & Governance */}
        {tab === 'flags' && (
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Governance Feature Flags</h2>
              <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#475569' }}>Live toggles synced with <code style={{ fontSize: 12 }}>/api/admin/governance/features</code>.</p>
            </div>
            {flagsQuery.isLoading ? (
              <RouteSkeleton label="Loading feature flags…" variant="form" />
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
                {Object.entries(flagsQuery.data?.features ?? {}).map(([flag, enabled]) => {
                  const meta = FLAG_LABELS[flag] || { label: flag.replace(/_/g, ' '), desc: 'Platform governance flag.' };
                  return (
                    <div key={flag} style={{ padding: '14px 16px', borderRadius: 10, border: '1px solid #e2e8f0', background: '#f8fafc', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
                      <div>
                        <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>{meta.label}</div>
                        <div style={{ fontSize: 12, color: '#475569', marginTop: 2 }}>{meta.desc}</div>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={enabled}
                        disabled={toggleFlagMutation.isPending}
                        onClick={() => toggleFlagMutation.mutate({ flag, value: !enabled })}
                        style={{
                          padding: '5px 12px',
                          borderRadius: 999,
                          border: `1px solid ${enabled ? '#a7f3d0' : '#cbd5e1'}`,
                          background: enabled ? '#ecfdf5' : '#ffffff',
                          color: enabled ? '#047857' : '#475569',
                          fontSize: 11.5,
                          fontWeight: 700,
                          cursor: 'pointer',
                          flexShrink: 0,
                        }}
                      >
                        {enabled ? 'Enabled' : 'Disabled'}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        )}
      </div>

      {/* Audit Event Detail Modal */}
      {selectedEvent && (
        <div
          onClick={() => setSelectedEvent(null)}
          style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 }}
        >
          <div onClick={(e) => e.stopPropagation()} style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, width: '100%', maxWidth: 560, padding: 20, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h2 style={{ margin: 0, fontSize: 16.5, fontWeight: 700, color: '#0f172a' }}>Audit Event Detail</h2>
              <button type="button" onClick={() => setSelectedEvent(null)} style={{ border: '1px solid #e2e8f0', background: '#f8fafc', borderRadius: 8, padding: 5, cursor: 'pointer' }}>
                <X size={15} />
              </button>
            </div>
            <div style={{ fontSize: 12.5, color: '#475569', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div><strong>Action:</strong> <code>{selectedEvent.action}</code></div>
              <div><strong>Actor:</strong> {selectedEvent.actor_name} ({selectedEvent.actor_email || '—'})</div>
              <div><strong>Time:</strong> {selectedEvent.created_at ? new Date(selectedEvent.created_at).toLocaleString() : '—'}</div>
              <div><strong>IP:</strong> {selectedEvent.ip_address || '—'}</div>
              <div style={{ padding: 10, borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0', whiteSpace: 'pre-wrap', fontFamily: 'JetBrains Mono, monospace', fontSize: 12, color: '#0f172a' }}>
                {selectedEvent.detail || 'No additional detail recorded.'}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* GDPR Erase Explicit Typed Confirmation Modal */}
      {eraseConfirmModal && (
        <div
          onClick={() => setEraseConfirmModal(false)}
          style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 }}
        >
          <div onClick={(e) => e.stopPropagation()} style={{ background: '#fff', border: '1px solid #fecaca', borderRadius: 12, width: '100%', maxWidth: 460, padding: 22, display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#b91c1c' }}>
              <AlertTriangle size={20} />
              <h2 style={{ margin: 0, fontSize: 17, fontWeight: 800 }}>Confirm GDPR Erasure</h2>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: '#475569', lineHeight: 1.5 }}>
              This will permanently anonymize PII and deactivate user <strong>{gdprUserId}</strong>. Type <code>ERASE</code> below to confirm.
            </p>
            <input
              type="text"
              value={typedConfirm}
              onChange={(e) => setTypedConfirm(e.target.value)}
              placeholder="Type ERASE"
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button
                type="button"
                onClick={() => setEraseConfirmModal(false)}
                style={{ padding: '8px 13px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', color: '#475569', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={typedConfirm !== 'ERASE' || eraseMutation.isPending}
                onClick={() => eraseMutation.mutate({ uid: gdprUserId.trim(), reason: gdprReason.trim() || 'GDPR right-to-erasure request' })}
                style={{ padding: '8px 14px', borderRadius: 8, border: 'none', background: typedConfirm === 'ERASE' ? '#dc2626' : '#f1f5f9', color: typedConfirm === 'ERASE' ? '#fff' : '#94a3b8', fontSize: 12.5, fontWeight: 600, cursor: typedConfirm === 'ERASE' ? 'pointer' : 'not-allowed' }}
              >
                {eraseMutation.isPending ? 'Erasing…' : 'Confirm Erase'}
              </button>
            </div>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
