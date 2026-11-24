'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Cpu, Gauge, Loader2, Save, Shield, Wrench, Zap } from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { toast } from '@/components/ui/toast';
import { adminService } from '@/services/admin.service';
import AIProvidersPanel from '@/components/admin/AIProvidersPanel';

type SettingsTab = 'flags' | 'quotas' | 'llm';

const FLAG_META = [
  { key: 'ai_hints_enabled', label: 'AI Hint System', desc: 'Allow AI-powered hints and feedback during lab sessions.' },
  { key: 'code_execution_enabled', label: 'Code Execution (Docker)', desc: 'Allow students to run code against test cases in the sandbox.' },
  { key: 'allow_self_registration', label: 'Self Registration', desc: 'Allow new institutions and direct learners to self-register.' },
  { key: 'live_video_enabled', label: 'Live Video Classrooms', desc: 'Enable WebRTC audio/video sessions via LiveKit.' },
  { key: 'plagiarism_checks_enabled', label: 'Plagiarism & Integrity Scans', desc: 'Run automated similarity and behavioral integrity checks.' },
  { key: 'public_playgrounds_enabled', label: 'Public Playgrounds', desc: 'Allow learners to share read-only playground links.' },
  { key: 'certificates_enabled', label: 'Credential Certificates', desc: 'Enable course and study-plan certificate issuance & public verify.' },
  { key: 'ai_copilot_enabled', label: 'AI Harness Copilot', desc: 'Enable role-scoped AI Copilot panel across portals.' },
];

const QUOTA_FIELDS = [
  { key: 'groq_daily_limit', label: 'Platform Daily AI Call Limit', desc: 'Platform-wide daily cap across LLM providers.' },
  { key: 'platform_user_daily_ai_calls', label: 'Direct User Daily AI Calls', desc: 'Daily AI calls per platform-direct learner.' },
  { key: 'max_students_free', label: 'Max Students — Free Plan', desc: 'Student seat cap for free-tier institutions.' },
  { key: 'max_students_pro', label: 'Max Students — Pro Plan', desc: 'Student seat cap for pro-tier institutions.' },
  { key: 'max_students_enterprise', label: 'Max Students — Enterprise', desc: 'Student seat cap for enterprise institutions.' },
];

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

  const tabs: { id: SettingsTab; label: string; Icon: typeof Zap }[] = [
    { id: 'flags', label: 'Feature Flags & Maintenance', Icon: Zap },
    { id: 'quotas', label: 'Quotas & AI Limits', Icon: Gauge },
    { id: 'llm', label: 'LLM Providers & API Keys', Icon: Cpu },
  ];

  return (
    <AdminShell activePage="Platform Settings">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16, paddingBottom: 48 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
            Platform Settings
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
            Live platform configuration — feature flags, plan quotas, encrypted LLM provider keys, and maintenance mode.
          </p>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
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
                  border: `1px solid ${active ? '#4f46e5' : '#e2e8f0'}`,
                  background: active ? '#4f46e5' : '#ffffff',
                  color: active ? '#ffffff' : '#334155',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Icon size={14} />
                {label}
              </button>
            );
          })}
        </div>

        {isLoading ? (
          <RouteSkeleton label="Loading platform settings…" variant="form" />
        ) : (
          <>
            {tab === 'flags' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Zap size={17} color="#4f46e5" />
                      <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Platform Feature Flags</h2>
                    </div>
                    <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>{FLAG_META.length} governance controls</span>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
                    {FLAG_META.map((f) => {
                      const enabled = !!flags[f.key];
                      return (
                        <div
                          key={f.key}
                          style={{
                            padding: '12px 14px',
                            borderRadius: 10,
                            border: '1px solid #e2e8f0',
                            background: '#f8fafc',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: 10,
                          }}
                        >
                          <div>
                            <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{f.label}</div>
                            <div style={{ fontSize: 11.5, color: '#475569', marginTop: 2 }}>{f.desc}</div>
                          </div>
                          <button
                            type="button"
                            role="switch"
                            aria-checked={enabled}
                            disabled={toggleFlagMutation.isPending}
                            onClick={() => toggleFlagMutation.mutate({ key: f.key, enabled: !enabled })}
                            style={{
                              padding: '4px 11px',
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
                </section>

                <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Wrench size={17} color="#4f46e5" />
                      <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Maintenance Mode</h2>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={maintenanceOn}
                      onClick={() => setMaintenanceOn((v) => !v)}
                      style={{
                        padding: '5px 12px',
                        borderRadius: 999,
                        border: `1px solid ${maintenanceOn ? '#fcd34d' : '#cbd5e1'}`,
                        background: maintenanceOn ? '#fef3c7' : '#ffffff',
                        color: maintenanceOn ? '#92400e' : '#475569',
                        fontSize: 11.5,
                        fontWeight: 700,
                        cursor: 'pointer',
                      }}
                    >
                      {maintenanceOn ? 'Maintenance Active' : 'Disabled'}
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
                    <label style={{ flex: 1, minWidth: 260, display: 'flex', flexDirection: 'column', gap: 4 }}>
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#0f172a' }}>Maintenance Banner Message</span>
                      <input
                        type="text"
                        value={maintenanceMessage}
                        onChange={(e) => setMaintenanceMessage(e.target.value)}
                        placeholder="e.g. Scheduled maintenance in progress. We will be back shortly."
                        style={{ padding: '8px 11px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, color: '#0f172a' }}
                      />
                    </label>
                    <button
                      type="button"
                      disabled={saveMaintenanceMutation.isPending}
                      onClick={() => saveMaintenanceMutation.mutate()}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 15px', borderRadius: 8, border: 'none', background: '#4f46e5', color: '#ffffff', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                    >
                      {saveMaintenanceMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Shield size={14} />}
                      Save Maintenance
                    </button>
                  </div>
                </section>
              </div>
            )}

            {tab === 'quotas' && (
              <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 20, display: 'flex', flexDirection: 'column', gap: 14, maxWidth: 760 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Gauge size={18} color="#4f46e5" />
                  <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Quotas & AI Limits</h2>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
                  {QUOTA_FIELDS.map((q) => (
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
                <button
                  type="button"
                  disabled={saveQuotasMutation.isPending}
                  onClick={() => saveQuotasMutation.mutate()}
                  style={{ alignSelf: 'flex-start', display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 15px', borderRadius: 8, border: 'none', background: '#4f46e5', color: '#ffffff', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                >
                  {saveQuotasMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                  Save Quotas
                </button>
              </section>
            )}

            {tab === 'llm' && <AIProvidersPanel />}
          </>
        )}
      </div>
    </AdminShell>
  );
}
