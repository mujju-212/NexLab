'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Boxes, Check, Clock3, Cpu, HardDrive, Loader2, MemoryStick, Pencil, RefreshCw, Server, Shield, Timer, X } from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { promptDialog } from '@/components/ui/confirm';
import { toast } from '@/components/ui/toast';
import { adminService, type EnvironmentProfile, type EnvironmentResourcesPayload } from '@/services/admin.service';
import styles from './page.module.css';

type EnvironmentRequest = {
  id: string;
  name: string;
  display_name: string;
  docker_image: string;
  institution_id: string | null;
  institution_name?: string;
  requester_name?: string;
  reviewer_name?: string | null;
  review_note?: string;
  decided_at?: string | null;
  is_platform_default: boolean;
  pip_packages: string[];
  apt_packages: string[];
  build_status: string;
  created_at: string | null;
};

function EditResourcesModal({
  env,
  onClose,
  onSaved,
}: {
  env: EnvironmentProfile;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const [cpuLimit, setCpuLimit] = useState(env.cpu_limit != null ? String(env.cpu_limit) : '');
  const [memoryMb, setMemoryMb] = useState(env.memory_mb != null ? String(env.memory_mb) : '');
  const [diskMb, setDiskMb] = useState(env.disk_mb != null ? String(env.disk_mb) : '');
  const [timeoutSec, setTimeoutSec] = useState(
    env.timeout_sec != null
      ? String(env.timeout_sec)
      : env.run_timeout_sec != null
        ? String(env.run_timeout_sec)
        : '',
  );
  const [compileTimeoutSec, setCompileTimeoutSec] = useState(
    env.compile_timeout_sec != null ? String(env.compile_timeout_sec) : '',
  );
  const [pidsLimit, setPidsLimit] = useState(env.pids_limit != null ? String(env.pids_limit) : '');
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (payload: EnvironmentResourcesPayload) =>
      adminService.updateEnvironmentResources(env.id, payload),
    onSuccess: (res) => {
      onSaved(res.message || `Updated resource limits for ${env.display_name}.`);
      onClose();
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not update resource limits.';
      setError(msg);
    },
  });

  const parseOpt = (val: string) => {
    const t = val.trim();
    if (t === '') return null;
    const n = Number(t);
    return Number.isFinite(n) ? n : null;
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const payload: EnvironmentResourcesPayload = {};
    const cpuVal = parseOpt(cpuLimit);
    const memVal = parseOpt(memoryMb);
    const diskVal = parseOpt(diskMb);
    const timeoutVal = parseOpt(timeoutSec);
    const compileVal = parseOpt(compileTimeoutSec);
    const pidsVal = parseOpt(pidsLimit);
    if (cpuVal != null) payload.cpu_limit = cpuVal;
    if (memVal != null) payload.memory_mb = memVal;
    if (diskVal != null) payload.disk_mb = diskVal;
    if (timeoutVal != null) payload.timeout_sec = timeoutVal;
    if (compileVal != null) payload.compile_timeout_sec = compileVal;
    if (pidsVal != null) payload.pids_limit = pidsVal;
    if (payload.cpu_limit != null && payload.cpu_limit <= 0) {
      setError('CPU limit must be greater than 0.');
      return;
    }
    if (payload.memory_mb != null && payload.memory_mb <= 0) {
      setError('Memory limit (MB) must be greater than 0.');
      return;
    }
    setError(null);
    mutation.mutate(payload);
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    boxSizing: 'border-box',
    padding: '8px 10px',
    borderRadius: 8,
    border: '1px solid #cbd5e1',
    background: '#ffffff',
    color: '#0f172a',
    fontSize: 13.5,
    fontVariantNumeric: 'tabular-nums',
  };

  const labelStyle: React.CSSProperties = {
    display: 'flex',
    flexDirection: 'column',
    gap: 5,
    fontSize: 12,
    fontWeight: 700,
    color: '#334155',
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 250,
        background: 'rgba(15, 23, 42, 0.45)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Edit resource limits for ${env.display_name}`}
        style={{
          width: '100%',
          maxWidth: 520,
          maxHeight: '90vh',
          overflowY: 'auto',
          background: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: 14,
          boxShadow: '0 24px 60px rgba(15, 23, 42, 0.2)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', padding: '18px 22px 14px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: '#0f172a' }}>Edit Resource Limits</h2>
            <p style={{ margin: '3px 0 0', fontSize: 12.5, color: '#64748b' }}>
              {env.display_name}{(env.name || env.docker_image) ? <> · <span style={{ fontFamily: 'JetBrains Mono, monospace' }}>{env.name || env.docker_image}</span></> : null}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            style={{ border: 0, background: 'transparent', color: '#64748b', cursor: 'pointer', padding: 4 }}
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div style={{ padding: '18px 22px', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 12 }}>
            <label style={labelStyle}>
              CPU Cores Limit
              <input type="number" step="0.1" min="0.1" placeholder="e.g. 1.0" value={cpuLimit} onChange={(e) => setCpuLimit(e.target.value)} style={inputStyle} />
            </label>
            <label style={labelStyle}>
              Memory Limit (MB)
              <input type="number" step="64" min="64" placeholder="e.g. 512" value={memoryMb} onChange={(e) => setMemoryMb(e.target.value)} style={inputStyle} />
            </label>
            <label style={labelStyle}>
              Disk Limit (MB)
              <input type="number" step="64" min="64" placeholder="e.g. 1024" value={diskMb} onChange={(e) => setDiskMb(e.target.value)} style={inputStyle} />
            </label>
            <label style={labelStyle}>
              Run Timeout (sec)
              <input type="number" step="1" min="1" placeholder="e.g. 30" value={timeoutSec} onChange={(e) => setTimeoutSec(e.target.value)} style={inputStyle} />
            </label>
            <label style={labelStyle}>
              Compile Timeout (sec)
              <input type="number" step="1" min="1" placeholder="e.g. 30" value={compileTimeoutSec} onChange={(e) => setCompileTimeoutSec(e.target.value)} style={inputStyle} />
            </label>
            <label style={labelStyle}>
              PIDs Limit
              <input type="number" step="1" min="8" placeholder="e.g. 64" value={pidsLimit} onChange={(e) => setPidsLimit(e.target.value)} style={inputStyle} />
            </label>
            {error && (
              <div style={{ gridColumn: '1 / -1', padding: '10px 12px', borderRadius: 8, background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: 12.5, fontWeight: 600 }}>
                {error}
              </div>
            )}
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, padding: '14px 22px 18px', borderTop: '1px solid #f1f5f9' }}>
            <button
              type="button"
              onClick={onClose}
              style={{ padding: '8px 14px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', color: '#334155', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 13, fontWeight: 600, cursor: 'pointer', opacity: mutation.isPending ? 0.6 : 1 }}
            >
              {mutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}
              Save Limits
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function AdminEnvironmentsPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<'pending' | 'approved' | 'rejected' | 'all'>('pending');
  const [activeSection, setActiveSection] = useState<'runtimes' | 'requests'>('runtimes');
  const [editingEnv, setEditingEnv] = useState<EnvironmentProfile | null>(null);

  const allEnvsQuery = useQuery({
    queryKey: ['admin-environments-all'],
    queryFn: () => adminService.listAllEnvironments(),
  });

  const envsQuery = useQuery({
    queryKey: ['admin-environments', status],
    queryFn: () => adminService.getPendingEnvironments(status),
  });

  const decideMutation = useMutation({
    mutationFn: async ({ id, action, note }: { id: string; action: 'approve' | 'reject'; note: string }) =>
      action === 'approve'
        ? adminService.approveEnvironment(id, note)
        : adminService.rejectEnvironment(id, note),
    onSuccess: (res, vars) => {
      queryClient.invalidateQueries({ queryKey: ['admin-environments'] });
      queryClient.invalidateQueries({ queryKey: ['admin-environments-all'] });
      toast.success(res.message || `Environment request ${vars.action}d.`);
    },
    onError: (err: unknown, vars) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || `Could not ${vars.action} request.`;
      toast.error(msg);
    },
  });

  const allEnvs = allEnvsQuery.data?.environments || [];
  const specDefaults = ((allEnvsQuery.data as unknown as { default_runtimes?: EnvironmentProfile[] })?.default_runtimes || []);
  const dbDefaults = allEnvs.filter((e) => e.is_platform_default);
  const mergedDefaultsMap = new Map<string, EnvironmentProfile>();
  for (const s of specDefaults) mergedDefaultsMap.set(s.id, s);
  for (const d of dbDefaults) mergedDefaultsMap.set(d.id, d);
  const defaultRuntimes = Array.from(mergedDefaultsMap.values());
  const requests = (envsQuery.data?.environments || envsQuery.data?.pending || []) as EnvironmentRequest[];
  const counts = envsQuery.data?.counts || { pending: 0, approved: 0, rejected: 0 };

  const handleRefresh = () => {
    void allEnvsQuery.refetch();
    void envsQuery.refetch();
  };

  const handleDecide = async (request: EnvironmentRequest, action: 'approve' | 'reject') => {
    const note = await promptDialog({
      title: action === 'approve' ? 'Approve environment request?' : 'Reject environment request?',
      message: `${action === 'approve' ? 'Approve' : 'Reject'} "${request.display_name}" for ${request.institution_name || 'this institution'}?`,
      label: 'Review note (optional — shown to institution admin)',
      placeholder: action === 'approve' ? 'e.g. Approved for Fall ML track…' : 'e.g. Unsupported base image…',
      confirmLabel: action === 'approve' ? 'Approve' : 'Reject',
      danger: action === 'reject',
      required: false,
    });
    if (note === null) return;
    decideMutation.mutate({ id: request.id, action, note });
  };

  const badgeStyle = (s: string) => {
    if (s === 'approved' || s === 'active' || s === 'ready') return { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' };
    if (s === 'rejected' || s === 'failed') return { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' };
    return { bg: '#fffbeb', color: '#b45309', border: '#fde68a' };
  };

  const resourceBadgeStyle: React.CSSProperties = {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    padding: '4px 8px',
    borderRadius: 7,
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    fontSize: 11.5,
    fontWeight: 600,
    color: '#334155',
    fontVariantNumeric: 'tabular-nums',
    whiteSpace: 'nowrap',
  };

  return (
    <AdminShell activePage="Environment Profiles">
      <div className={styles.pageContainer}>
        <div className={styles.pageHeader}>
          <div className={styles.headerText}>
            <h1 className={styles.headerTitle} style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
              Environment Profiles
            </h1>
            <p className={styles.headerSubtitle}>
              Configure platform default runtime limits and review custom Docker environment requests from institutions.
            </p>
          </div>
          <button
            type="button"
            className={styles.refreshBtn}
            onClick={handleRefresh}
            disabled={envsQuery.isFetching || allEnvsQuery.isFetching}
          >
            <RefreshCw size={14} className={envsQuery.isFetching || allEnvsQuery.isFetching ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>

        {/* ── Primary Section Switcher ── */}
        <div role="tablist" aria-label="Environment Profile sections" className={styles.primaryTabs}>
          <button
            type="button"
            role="tab"
            className={styles.primaryTabBtn}
            aria-selected={activeSection === 'runtimes'}
            onClick={() => setActiveSection('runtimes')}
            style={{
              border: `1px solid ${activeSection === 'runtimes' ? '#7c3aed' : '#e2e8f0'}`,
              background: activeSection === 'runtimes' ? '#7c3aed' : '#ffffff',
              color: activeSection === 'runtimes' ? '#ffffff' : '#334155',
            }}
          >
            <Server size={15} style={{ flexShrink: 0 }} />
            <span>Default Runtimes</span>
            <span style={{
              padding: '1px 7px',
              borderRadius: 999,
              fontSize: 11.5,
              fontWeight: 700,
              fontVariantNumeric: 'tabular-nums',
              background: activeSection === 'runtimes' ? 'rgba(255,255,255,0.22)' : '#f5f3ff',
              color: activeSection === 'runtimes' ? '#ffffff' : '#7c3aed',
              flexShrink: 0,
            }}>
              {allEnvsQuery.isLoading ? '…' : defaultRuntimes.length}
            </span>
          </button>

          <button
            type="button"
            role="tab"
            className={styles.primaryTabBtn}
            aria-selected={activeSection === 'requests'}
            onClick={() => setActiveSection('requests')}
            style={{
              border: `1px solid ${activeSection === 'requests' ? '#7c3aed' : '#e2e8f0'}`,
              background: activeSection === 'requests' ? '#7c3aed' : '#ffffff',
              color: activeSection === 'requests' ? '#ffffff' : '#334155',
            }}
          >
            <Boxes size={15} style={{ flexShrink: 0 }} />
            <span>Custom Requests</span>
            <span style={{
              padding: '1px 7px',
              borderRadius: 999,
              fontSize: 11.5,
              fontWeight: 700,
              fontVariantNumeric: 'tabular-nums',
              background: activeSection === 'requests'
                ? 'rgba(255,255,255,0.22)'
                : counts.pending > 0 ? '#fef3c7' : '#f1f5f9',
              color: activeSection === 'requests'
                ? '#ffffff'
                : counts.pending > 0 ? '#b45309' : '#64748b',
              flexShrink: 0,
            }}>
              {envsQuery.isLoading ? '…' : counts.pending}
            </span>
          </button>
        </div>

        {/* ── Section 1: Platform Default Runtimes ── */}
        {activeSection === 'runtimes' && (
        <section style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Server size={18} color="#7c3aed" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: '#0f172a' }}>
                Platform Default Runtimes
              </h2>
              <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 11.5, fontWeight: 700, background: '#f5f3ff', color: '#7c3aed', fontVariantNumeric: 'tabular-nums' }}>
                {allEnvsQuery.isLoading ? '…' : defaultRuntimes.length}
              </span>
            </div>
            <span style={{ fontSize: 12, color: '#64748b' }}>
              Live container CPU, memory, disk, timeout, and PID limits
            </span>
          </div>

          {allEnvsQuery.isLoading ? (
            <div
              role="status"
              aria-label="Loading platform runtimes"
              style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 310px), 1fr))', gap: 12 }}
            >
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  style={{
                    background: '#ffffff',
                    border: '1px solid #e2e8f0',
                    borderRadius: 12,
                    padding: 16,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 12,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
                    <div style={{ height: 16, width: '62%', borderRadius: 6, background: '#e2e8f0' }} />
                    <div style={{ height: 18, width: 54, borderRadius: 999, background: '#e2e8f0' }} />
                  </div>
                  <div style={{ height: 12, width: '40%', borderRadius: 6, background: '#f1f5f9' }} />
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {[62, 86, 82, 78, 60].map((w, bIdx) => (
                      <div key={bIdx} style={{ height: 24, width: w, borderRadius: 7, background: '#f1f5f9' }} />
                    ))}
                  </div>
                  <div style={{ paddingTop: 10, borderTop: '1px solid #f1f5f9' }}>
                    <div style={{ height: 32, width: '100%', borderRadius: 7, background: '#f1f5f9' }} />
                  </div>
                </div>
              ))}
            </div>
          ) : allEnvsQuery.isError ? (
            <div style={{ background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 12, padding: 16, color: '#b91c1c', fontSize: 13, fontWeight: 600 }}>
              Could not load platform default runtimes.
            </div>
          ) : defaultRuntimes.length === 0 ? (
            <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 32, textAlign: 'center', color: '#64748b', fontSize: 13 }}>
              No platform default runtimes registered.
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 310px), 1fr))', gap: 12 }}>
              {defaultRuntimes.map((env) => {
                const badge = badgeStyle(env.build_status || 'active');
                const timeoutVal = ('timeout_sec' in env ? env.timeout_sec : undefined) ?? ('run_timeout_sec' in env ? env.run_timeout_sec : undefined);
                return (
                  <article
                    key={env.id}
                    style={{
                      background: '#ffffff',
                      border: '1px solid #e2e8f0',
                      borderRadius: 12,
                      padding: 16,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 12,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                          <span style={{ fontSize: 14.5, fontWeight: 700, color: '#0f172a' }}>{env.display_name || env.name}</span>
                          {env.name && env.display_name && env.name !== env.display_name && (
                            <span style={{ fontSize: 10.5, fontWeight: 600, fontFamily: 'JetBrains Mono, monospace', color: '#475569', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 5, padding: '1px 6px' }}>
                              {env.name}
                            </span>
                          )}
                        </div>
                        <div style={{ fontSize: 11.5, color: '#64748b', fontFamily: 'JetBrains Mono, monospace', marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {env.docker_image}
                        </div>
                      </div>
                      <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', background: badge.bg, color: badge.color, border: `1px solid ${badge.border}`, whiteSpace: 'nowrap', flexShrink: 0 }}>
                        {env.build_status || 'active'}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      <span style={resourceBadgeStyle}>
                        <Cpu size={12} color="#7c3aed" />
                        {env.cpu_limit != null ? `${env.cpu_limit} CPU` : 'CPU: default'}
                      </span>
                      <span style={resourceBadgeStyle}>
                        <MemoryStick size={12} color="#0284c7" />
                        {env.memory_mb != null ? `${env.memory_mb} MB RAM` : 'RAM: default'}
                      </span>
                      <span style={resourceBadgeStyle}>
                        <HardDrive size={12} color="#059669" />
                        {env.disk_mb != null ? `${env.disk_mb} MB Disk` : 'Disk: default'}
                      </span>
                      <span style={resourceBadgeStyle}>
                        <Timer size={12} color="#d97706" />
                        {timeoutVal != null ? `${timeoutVal}s timeout` : 'Timeout: default'}
                      </span>
                      <span style={resourceBadgeStyle}>
                        <Shield size={12} color="#64748b" />
                        {env.pids_limit != null ? `${env.pids_limit} PIDs` : 'PIDs: default'}
                      </span>
                    </div>

                    <div style={{ marginTop: 'auto', paddingTop: 10, borderTop: '1px solid #f1f5f9' }}>
                      <button
                        type="button"
                        onClick={() => setEditingEnv(env)}
                        style={{
                          width: '100%',
                          display: 'inline-flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          gap: 6,
                          padding: '7px 12px',
                          borderRadius: 7,
                          border: '1px solid #cbd5e1',
                          background: '#ffffff',
                          color: '#0f172a',
                          fontSize: 12.5,
                          fontWeight: 600,
                          cursor: 'pointer',
                        }}
                      >
                        <Pencil size={12} /> Edit Resource Limits
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
        )}

        {/* ── Section 2: Custom Institution Environment Requests ── */}
        {activeSection === 'requests' && (
        <section className={styles.sectionWrap}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Boxes size={18} color="#7c3aed" />
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: '#0f172a' }}>
              Custom Institution Environment Requests
            </h2>
          </div>

          <div className={styles.statusFilters}>
            {([
              { key: 'pending', label: `Pending (${counts.pending})` },
              { key: 'approved', label: `Approved (${counts.approved})` },
              { key: 'rejected', label: `Rejected (${counts.rejected})` },
              { key: 'all', label: 'All' },
            ] as const).map((t) => {
              const active = status === t.key;
              return (
                <button
                  key={t.key}
                  type="button"
                  className={styles.statusFilterBtn}
                  onClick={() => setStatus(t.key)}
                  style={{
                    border: `1px solid ${active ? '#7c3aed' : '#e2e8f0'}`,
                    background: active ? '#7c3aed' : '#ffffff',
                    color: active ? '#ffffff' : '#475569',
                  }}
                >
                  {t.label}
                </button>
              );
            })}
          </div>

          <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: '12px 14px', borderRadius: 10, background: '#fffbeb', border: '1px solid #fde68a', color: '#92400e', fontSize: 12.5, lineHeight: 1.5 }}>
            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
            <span><strong>Approval is governance-only.</strong> This workspace does not include an automated image builder, and approved custom Docker images are not launched by the execution service automatically.</span>
          </div>

          {envsQuery.isLoading ? (
            <RouteSkeleton label="Loading environment requests…" variant="table" />
          ) : requests.length === 0 ? (
            <div className={styles.emptyRequestsCard}>
              <Clock3 size={28} color="#94a3b8" style={{ margin: '0 auto 10px' }} />
              <div style={{ fontSize: 14.5, fontWeight: 700, color: '#0f172a' }}>No {status === 'all' ? '' : status} requests</div>
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#475569' }}>Environment profile requests matching this filter will appear here.</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {requests.map((request) => {
                const badge = badgeStyle(request.build_status);
                const busy = decideMutation.isPending && decideMutation.variables?.id === request.id;
                return (
                  <article key={request.id} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <div style={{ width: 34, height: 34, borderRadius: 9, background: '#f5f3ff', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                          <Boxes size={17} />
                        </div>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 15, fontWeight: 700, color: '#0f172a' }}>{request.display_name}</div>
                          <div style={{ fontSize: 12, color: '#475569' }}>
                            {request.name} · {request.institution_name || 'Platform request'}
                            {request.requester_name ? ` · by ${request.requester_name}` : ''}
                          </div>
                        </div>
                      </div>
                      <span style={{ padding: '3px 9px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'uppercase', background: badge.bg, color: badge.color, border: `1px solid ${badge.border}`, whiteSpace: 'nowrap', flexShrink: 0 }}>
                        {request.build_status}
                      </span>
                    </div>

                    <dl className={styles.requestMetaGrid}>
                      <dt style={{ color: '#64748b', fontWeight: 600 }}>Image Reference</dt>
                      <dd className={styles.requestMetaDd} style={{ color: '#0f172a', fontFamily: 'JetBrains Mono, monospace', fontSize: 12 }}>{request.docker_image}</dd>
                      <dt style={{ color: '#64748b', fontWeight: 600 }}>Python Packages</dt>
                      <dd className={styles.requestMetaDd} style={{ color: '#334155' }}>{request.pip_packages?.length ? request.pip_packages.join(', ') : 'None listed'}</dd>
                      <dt style={{ color: '#64748b', fontWeight: 600 }}>System Packages</dt>
                      <dd className={styles.requestMetaDd} style={{ color: '#334155' }}>{request.apt_packages?.length ? request.apt_packages.join(', ') : 'None listed'}</dd>
                      {request.created_at && (
                        <>
                          <dt style={{ color: '#64748b', fontWeight: 600 }}>Submitted</dt>
                          <dd className={styles.requestMetaDd} style={{ color: '#334155', fontVariantNumeric: 'tabular-nums' }}>{new Date(request.created_at).toLocaleString()}</dd>
                        </>
                      )}
                      {request.review_note && (
                        <>
                          <dt style={{ color: '#64748b', fontWeight: 600 }}>Review Note</dt>
                          <dd className={styles.requestMetaDd} style={{ color: '#334155' }}>{request.review_note}</dd>
                        </>
                      )}
                    </dl>

                    {request.build_status === 'pending' && (
                      <div className={styles.requestActionRow}>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleDecide(request, 'reject')}
                          style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 13px', borderRadius: 8, border: '1px solid #fecaca', background: '#fef2f2', color: '#b91c1c', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                        >
                          {busy ? <Loader2 size={14} className="animate-spin" /> : <X size={14} />} Reject
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleDecide(request, 'approve')}
                          style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 13px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                        >
                          {busy ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />} Approve Request
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
        )}
      </div>

      {editingEnv && (
        <EditResourcesModal
          env={editingEnv}
          onClose={() => setEditingEnv(null)}
          onSaved={(msg) => {
            toast.success(msg);
            void queryClient.invalidateQueries({ queryKey: ['admin-environments-all'] });
            void queryClient.invalidateQueries({ queryKey: ['admin-environments'] });
          }}
        />
      )}
    </AdminShell>
  );
}
