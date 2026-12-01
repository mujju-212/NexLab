'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Cpu, Gauge, Loader2, RefreshCw, Save, Shield, Wrench, Zap } from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import { adminService } from '@/services/admin.service';
import AIProvidersPanel from '@/components/admin/AIProvidersPanel';

type SettingsTab = 'flags' | 'quotas' | 'llm';

const HIGH_BLAST_RADIUS_FLAGS = new Set([
  'code_execution_enabled',
  'allow_self_registration',
  'live_video_enabled',
  'plagiarism_checks_enabled',
  'public_playgrounds_enabled',
  'certificates_enabled',
  'ai_copilot_enabled',
]);

const FLAG_META = [
  { key: 'ai_hints_enabled', label: 'AI Hint System', desc: 'Allow AI-powered hints and feedback during lab sessions.' },
  { key: 'code_execution_enabled', label: 'Code Execution', desc: 'Toggle whether sandboxed code execution is enabled for learners (requires live runner).' },
  { key: 'allow_self_registration', label: 'Self Registration', desc: 'Allow new institutions and direct learners to self-register.' },
  { key: 'live_video_enabled', label: 'Live Video Classrooms', desc: 'Enable WebRTC audio/video sessions via LiveKit.' },
  { key: 'plagiarism_checks_enabled', label: 'Plagiarism & Integrity Scans', desc: 'Run automated similarity and behavioral integrity checks.' },
  { key: 'public_playgrounds_enabled', label: 'Public Playgrounds', desc: 'Allow learners to share read-only playground links.' },
  { key: 'certificates_enabled', label: 'Credential Certificates', desc: 'Enable course and study-plan certificate issuance & public verify.' },
  { key: 'ai_copilot_enabled', label: 'AI Harness Copilot', desc: 'Enable role-scoped AI Copilot panel across portals.' },
];

const AI_QUOTA_FIELDS = [
  { key: 'groq_daily_limit', label: 'Platform Daily AI Call Limit', desc: 'Platform-wide daily cap across LLM providers.' },
  { key: 'platform_user_daily_ai_calls', label: 'Direct User Daily AI Calls', desc: 'Daily AI calls per platform-direct learner.' },
];

const SEAT_QUOTA_FIELDS = [
  { key: 'max_students_free', label: 'Max Students — Free Plan', desc: 'Student seat cap for free-tier institutions.' },
  { key: 'max_students_pro', label: 'Max Students — Pro Plan', desc: 'Student seat cap for pro-tier institutions.' },
  { key: 'max_students_enterprise', label: 'Max Students — Enterprise', desc: 'Student seat cap for enterprise institutions. Use 99999 for effectively unlimited seats.' },
];

const ENV_FALLBACK_PROVIDERS = ['OpenAI', 'Anthropic', 'Gemini', 'Groq'];

function ToggleSwitch({
  checked,
  label,
  disabled,
  activeColor = '#10b981',
  onClick,
}: {
  checked: boolean;
  label: string;
  disabled?: boolean;
  activeColor?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={onClick}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 8,
        padding: '4px 10px 4px 5px',
        borderRadius: 999,
        border: `1px solid ${checked ? activeColor : '#cbd5e1'}`,
        background: checked ? (activeColor === '#f59e0b' ? '#fef3c7' : '#ecfdf5') : '#ffffff',
        color: checked ? (activeColor === '#f59e0b' ? '#92400e' : '#047857') : '#475569',
        fontSize: 11.5,
        fontWeight: 700,
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.65 : 1,
        flexShrink: 0,
        transition: 'background 150ms ease, border-color 150ms ease',
      }}
    >
      <span
        aria-hidden="true"
        style={{
          width: 30,
          height: 18,
          borderRadius: 999,
          background: checked ? activeColor : '#cbd5e1',
          position: 'relative',
          display: 'inline-block',
          transition: 'background 150ms ease',
        }}
      >
        <span
          style={{
            position: 'absolute',
            top: 2,
            left: checked ? 14 : 2,
            width: 14,
            height: 14,
            borderRadius: '50%',
            background: '#ffffff',
            boxShadow: '0 1px 2px rgba(15, 23, 42, .18)',
            transition: 'left 150ms ease',
          }}
        />
      </span>
      {label}
    </button>
  );
}

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<SettingsTab>('flags');

  const [quotas, setQuotas] = useState<Record<string, string>>({});
  const [maintenanceOn, setMaintenanceOn] = useState(false);
  const [maintenanceMessage, setMaintenanceMessage] = useState('');

  const configQuery = useQuery({
    queryKey: ['admin-platform-config'],
    queryFn: () => adminService.getPlatformConfig(),
  });

  const flagsQuery = useQuery({
    queryKey: ['admin-platform-feature-flags'],
    queryFn: () => adminService.getFeatureFlags(),
  });

  useEffect(() => {
    const cfg = configQuery.data?.config;
    if (!cfg) return;
    setQuotas({
      groq_daily_limit: cfg.groq_daily_limit ?? '200',
      platform_user_daily_ai_calls: cfg.platform_user_daily_ai_calls ?? '10',
      max_students_free: cfg.max_students_free ?? '100',
      max_students_pro: cfg.max_students_pro ?? '500',
      max_students_enterprise: cfg.max_students_enterprise ?? '99999',
    });
    setMaintenanceOn((cfg.maintenance_mode ?? 'false') === 'true');
    setMaintenanceMessage(cfg.maintenance_message ?? '');
  }, [configQuery.data]);

  const toggleFlagMutation = useMutation({
    mutationFn: async ({ key, enabled }: { key: string; enabled: boolean }) =>
      adminService.toggleFeatureFlag(key, enabled),
    onSuccess: (_res, vars) => {
      queryClient.invalidateQueries({ queryKey: ['admin-platform-feature-flags'] });
      toast.success(`${vars.key.replace(/_/g, ' ')} ${vars.enabled ? 'enabled' : 'disabled'}.`);
    },
    onError: () => toast.error('Failed to update feature flag.'),
  });

  const saveQuotasMutation = useMutation({
    mutationFn: async () => adminService.updatePlatformConfig(quotas),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-platform-config'] });
      toast.success('Quota configuration saved.');
    },
    onError: () => toast.error('Failed to save quota configuration.'),
  });

  const saveMaintenanceMutation = useMutation({
    mutationFn: async () => adminService.setMaintenance(maintenanceOn, maintenanceMessage),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-platform-config'] });
      toast.success(`Maintenance mode ${maintenanceOn ? 'enabled' : 'disabled'}.`);
    },
    onError: () => toast.error('Failed to update maintenance mode.'),
  });

  const flags = flagsQuery.data?.features ?? {};
  const isLoading = configQuery.isLoading || flagsQuery.isLoading;
  const hasError = configQuery.isError || flagsQuery.isError;

  const handleToggleFlag = async (f: (typeof FLAG_META)[number], enabled: boolean) => {
    if (hasError) return;
    const nextEnabled = !enabled;
    if (HIGH_BLAST_RADIUS_FLAGS.has(f.key)) {
      const ok = await confirmDialog({
        title: `${nextEnabled ? 'Enable' : 'Disable'} ${f.label}?`,
        message: `${f.desc} This change applies platform-wide immediately.`,
        confirmLabel: nextEnabled ? 'Enable' : 'Disable',
        danger: !nextEnabled,
      });
      if (!ok) return;
    }
    toggleFlagMutation.mutate({ key: f.key, enabled: nextEnabled });
  };

  const handleSaveMaintenance = async () => {
    if (hasError) return;
    const ok = await confirmDialog({
      title: maintenanceOn ? 'Enable Maintenance Mode?' : 'Disable Maintenance Mode?',
      message: maintenanceOn
        ? 'Users across all institutions will see the maintenance banner and may be restricted from accessing labs.'
        : 'The platform will return to normal operation and hide the maintenance banner.',
      confirmLabel: maintenanceOn ? 'Enable Maintenance' : 'Disable Maintenance',
      danger: maintenanceOn,
    });
    if (!ok) return;
    saveMaintenanceMutation.mutate();
  };

  const tabs: { id: SettingsTab; label: string; Icon: typeof Zap }[] = [
    { id: 'flags', label: 'Feature Flags & Maintenance', Icon: Zap },
    { id: 'quotas', label: 'Quotas & AI Limits', Icon: Gauge },
    { id: 'llm', label: 'LLM Providers & API Keys', Icon: Cpu },
  ];

  return (
    <AdminShell activePage="Platform Settings">
      <div className="admin-settings-root" style={{ display: 'flex', flexDirection: 'column', gap: 16, paddingBottom: 48 }}>
        <style>{`
          /* world-class settings mobile fade */
        @media (max-width: 640px) { .admin-settings-tabs { padding-right: 24px !important; -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 24px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 24px), transparent); } }
        .admin-settings-tabs {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
          }
          .admin-settings-llm section svg.lucide-cpu {
            flex-shrink: 0;
            min-width: 18px;
            min-height: 18px;
            align-self: flex-start;
            margin-top: 2px;
          }
          @media (max-width: 640px) {
            .admin-settings-tabs {
              flex-wrap: nowrap;
              overflow-x: auto;
              -webkit-overflow-scrolling: touch;
              scrollbar-width: none;
              padding-bottom: 2px;
            }
            .admin-settings-tabs::-webkit-scrollbar {
              display: none;
            }
            .admin-settings-tabs > button {
              flex-shrink: 0;
              white-space: nowrap;
              min-height: 40px;
            }
          }
        `}</style>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
            Platform Settings
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
            Live platform configuration — feature flags, plan quotas, encrypted LLM provider keys, and maintenance mode.
          </p>
        </div>

        <div className="admin-settings-tabs">
          {tabs.map(({ id, label, Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 7,
                  padding: '8px 14px',
                  borderRadius: 9,
                  border: `1px solid ${active ? '#7c3aed' : '#e2e8f0'}`,
                  background: active ? '#7c3aed' : '#ffffff',
                  color: active ? '#ffffff' : '#334155',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Icon size={14} style={{ flexShrink: 0 }} />
                {label}
              </button>
            );
          })}
        </div>

        {hasError && (
          <div
            role="alert"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 12,
              padding: '12px 16px',
              borderRadius: 10,
              border: '1px solid #fecaca',
              background: '#fef2f2',
              color: '#991b1b',
              fontSize: 13,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <AlertTriangle size={16} style={{ flexShrink: 0 }} />
              <span>
                Failed to load platform configuration or feature flags. Changes are disabled until data reloads so live flags are not accidentally overwritten.
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                void configQuery.refetch();
                void flagsQuery.refetch();
              }}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '6px 12px',
                borderRadius: 7,
                border: '1px solid #fca5a5',
                background: '#ffffff',
                color: '#991b1b',
                fontSize: 12.5,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              <RefreshCw size={13} />
              Retry
            </button>
          </div>
        )}

        {isLoading ? (
          <RouteSkeleton label="Loading platform settings…" variant="form" />
        ) : (
          <>
            {tab === 'flags' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Zap size={17} color="#7c3aed" style={{ flexShrink: 0 }} />
                      <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Platform Feature Flags</h2>
                    </div>
                    <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>{FLAG_META.length} governance controls</span>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 420px), 1fr))', gap: 10 }}>
                    {FLAG_META.map((f) => {
                      const enabled = !!flags[f.key];
                      return (
                        <div
                          key={f.key}
                          style={{
                            padding: '12px 14px',
                            borderRadius: 10,
                            border: `1px solid ${enabled ? '#bbf7d0' : '#e2e8f0'}`,
                            background: enabled ? '#f0fdf4' : '#f8fafc',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: 12,
                          }}
                        >
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{f.label}</div>
                            <div style={{ fontSize: 11.5, color: '#475569', marginTop: 2 }}>{f.desc}</div>
                          </div>
                          <ToggleSwitch
                            checked={enabled}
                            label={hasError ? 'Unknown' : enabled ? 'Enabled' : 'Disabled'}
                            disabled={hasError || toggleFlagMutation.isPending}
                            onClick={() => void handleToggleFlag(f, enabled)}
                          />
                        </div>
                      );
                    })}
                  </div>
                </section>

                <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Wrench size={17} color="#7c3aed" style={{ flexShrink: 0 }} />
                      <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Maintenance Mode</h2>
                    </div>
                    <ToggleSwitch
                      checked={maintenanceOn}
                      activeColor="#f59e0b"
                      disabled={hasError || saveMaintenanceMutation.isPending}
                      label={maintenanceOn ? 'Maintenance Active' : 'Disabled'}
                      onClick={() => setMaintenanceOn((v) => !v)}
                    />
                  </div>
                  <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
                    <label style={{ flex: 1, minWidth: 240, display: 'flex', flexDirection: 'column', gap: 4 }}>
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#0f172a' }}>Maintenance Banner Message</span>
                      <textarea
                        rows={2}
                        disabled={hasError}
                        value={maintenanceMessage}
                        onChange={(e) => setMaintenanceMessage(e.target.value)}
                        placeholder="e.g. Scheduled maintenance in progress. We will be back shortly."
                        style={{ padding: '8px 11px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, color: '#0f172a', resize: 'vertical', fontFamily: 'inherit', lineHeight: 1.45 }}
                      />
                    </label>
                    <button
                      type="button"
                      disabled={hasError || saveMaintenanceMutation.isPending}
                      onClick={() => void handleSaveMaintenance()}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '10px 15px', minHeight: 40, borderRadius: 8, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 13, fontWeight: 600, cursor: hasError || saveMaintenanceMutation.isPending ? 'not-allowed' : 'pointer', opacity: hasError || saveMaintenanceMutation.isPending ? 0.65 : 1 }}
                    >
                      {saveMaintenanceMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Shield size={14} />}
                      Save Maintenance
                    </button>
                  </div>
                </section>
              </div>
            )}

            {tab === 'quotas' && (
              <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 20, display: 'flex', flexDirection: 'column', gap: 18, width: '100%' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Gauge size={18} color="#7c3aed" />
                    <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Quotas &amp; AI Limits</h2>
                  </div>
                  <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Applies platform-wide across tenants</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    AI Call Limits
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 280px), 1fr))', gap: 14 }}>
                    {AI_QUOTA_FIELDS.map((q) => (
                      <label key={q.key} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                        <span style={{ fontSize: 12.5, fontWeight: 600, color: '#0f172a' }}>{q.label}</span>
                        <input
                          type="number"
                          min="0"
                          value={quotas[q.key] ?? ''}
                          onChange={(e) => setQuotas((prev) => ({ ...prev, [q.key]: e.target.value }))}
                          style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}
                        />
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>{q.desc}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    Institution Student Seat Caps
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: 14 }}>
                    {SEAT_QUOTA_FIELDS.map((q) => (
                      <label key={q.key} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                        <span style={{ fontSize: 12.5, fontWeight: 600, color: '#0f172a' }}>{q.label}</span>
                        <input
                          type="number"
                          min="0"
                          value={quotas[q.key] ?? ''}
                          onChange={(e) => setQuotas((prev) => ({ ...prev, [q.key]: e.target.value }))}
                          style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}
                        />
                        <span style={{ fontSize: 11.5, color: '#64748b' }}>{q.desc}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <button
                  type="button"
                  disabled={hasError || saveQuotasMutation.isPending}
                  onClick={() => saveQuotasMutation.mutate()}
                  style={{ alignSelf: 'flex-start', display: 'inline-flex', alignItems: 'center', gap: 6, padding: '10px 15px', minHeight: 40, borderRadius: 8, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 13, fontWeight: 600, cursor: hasError || saveQuotasMutation.isPending ? 'not-allowed' : 'pointer', opacity: hasError || saveQuotasMutation.isPending ? 0.65 : 1 }}
                >
                  {saveQuotasMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                  Save Quotas
                </button>
              </section>
            )}

            {tab === 'llm' && (
              <div className="admin-settings-llm" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: '10px 14px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: '#334155' }}>
                    Server environment fallback order when no DB key is configured:
                  </span>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {ENV_FALLBACK_PROVIDERS.map((name) => (
                      <span
                        key={name}
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          padding: '2px 9px',
                          borderRadius: 999,
                          background: '#ffffff',
                          border: '1px solid #cbd5e1',
                          color: '#475569',
                        }}
                      >
                        {name} (env)
                      </span>
                    ))}
                  </div>
                </div>
                <AIProvidersPanel />
              </div>
            )}
          </>
        )}
      </div>
    </AdminShell>
  );
}
