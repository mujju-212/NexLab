'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
  XCircle,
} from 'lucide-react';
import { apiClient as api } from '@/services/api-client';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';

export interface AIProviderRecord {
  id: string;
  name: string;
  provider_type: string;
  api_key_masked: string;
  base_url: string | null;
  fast_model: string | null;
  quality_model: string | null;
  embedding_model: string | null;
  priority: number;
  is_enabled: boolean;
  is_default: boolean;
  last_test_status: string | null;
  last_test_latency_ms: number | null;
  last_test_error: string | null;
  circuit_open: boolean;
}

const PROVIDER_TYPES = [
  { value: 'openai', label: 'OpenAI', fast: 'gpt-4o-mini', quality: 'gpt-4o', baseUrl: '' },
  { value: 'anthropic', label: 'Anthropic (Claude)', fast: 'claude-3-5-haiku-latest', quality: 'claude-3-5-sonnet-latest', baseUrl: '' },
  { value: 'gemini', label: 'Google Gemini', fast: 'gemini-2.0-flash', quality: 'gemini-2.5-pro', baseUrl: '' },
  { value: 'groq', label: 'Groq', fast: 'llama-3.1-8b-instant', quality: 'llama-3.3-70b-versatile', baseUrl: '' },
  { value: 'deepseek', label: 'DeepSeek', fast: 'deepseek-chat', quality: 'deepseek-reasoner', baseUrl: '' },
  { value: 'openrouter', label: 'OpenRouter', fast: 'openai/gpt-4o-mini', quality: 'anthropic/claude-3.5-sonnet', baseUrl: '' },
  { value: 'openai_compatible', label: 'Custom OpenAI-Compatible / Ollama', fast: 'llama3.1', quality: 'llama3.1', baseUrl: 'http://localhost:11434/v1' },
];

export default function AIProvidersPanel() {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [providerType, setProviderType] = useState('openai');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [fastModel, setFastModel] = useState('gpt-4o-mini');
  const [qualityModel, setQualityModel] = useState('gpt-4o');
  const [priority, setPriority] = useState('10');
  const [testingId, setTestingId] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ['admin-ai-providers'],
    queryFn: async () => {
      const res = await api.get<{ providers: AIProviderRecord[] }>('/admin/ai-providers');
      return res.data.providers || [];
    },
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post('/admin/ai-providers', {
        name: name.trim() || `${providerType.toUpperCase()} Primary`,
        provider_type: providerType,
        api_key: apiKey.trim(),
        base_url: baseUrl.trim() || null,
        fast_model: fastModel.trim() || null,
        quality_model: qualityModel.trim() || null,
        priority: Number(priority) || 10,
        is_enabled: true,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-ai-providers'] });
      toast.success('LLM provider saved and encrypted.');
      setShowForm(false);
      setName('');
      setApiKey('');
    },
    onError: (err: any) => {
      toast.error(err?.response?.data?.error || 'Failed to save provider.');
    },
  });

  const toggleMutation = useMutation({
    mutationFn: async ({ id, is_enabled }: { id: string; is_enabled: boolean }) => {
      await api.patch(`/admin/ai-providers/${id}`, { is_enabled });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-ai-providers'] });
      toast.success('Provider updated.');
    },
    onError: (err: any) => {
      toast.error(err?.response?.data?.error || 'Failed to update provider.');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/admin/ai-providers/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-ai-providers'] });
      toast.success('Provider removed.');
    },
    onError: (err: any) => {
      toast.error(err?.response?.data?.error || 'Failed to delete provider.');
    },
  });

  const handleDelete = async (p: AIProviderRecord) => {
    const ok = await confirmDialog({
      title: `Delete "${p.name}"?`,
      message: `This will permanently remove the ${p.provider_type.toUpperCase()} provider and its encrypted API key.`,
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!ok) return;
    deleteMutation.mutate(p.id);
  };

  const handleTest = async (id: string) => {
    setTestingId(id);
    try {
      const res = await api.post(`/admin/ai-providers/${id}/test`);
      queryClient.invalidateQueries({ queryKey: ['admin-ai-providers'] });
      if (res.data?.ok) {
        toast.success(`Connection OK (${res.data.latency_ms}ms · ${res.data.model})`);
      } else {
        toast.error(`Connection failed: ${res.data?.error || 'Unknown error'}`);
      }
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Connection test failed.');
    } finally {
      setTestingId(null);
    }
  };

  const handleResetCircuit = async (id: string) => {
    try {
      await api.post(`/admin/ai-providers/${id}/reset-circuit`);
      queryClient.invalidateQueries({ queryKey: ['admin-ai-providers'] });
      toast.success('Circuit breaker reset.');
    } catch {
      toast.error('Failed to reset circuit breaker.');
    }
  };

  const onTypeChange = (val: string) => {
    setProviderType(val);
    const meta = PROVIDER_TYPES.find((p) => p.value === val);
    if (meta) {
      setFastModel(meta.fast);
      setQualityModel(meta.quality);
      setBaseUrl(meta.baseUrl);
    }
  };

  const providers = providersQuery.data || [];

  return (
    <section
      style={{
        gridColumn: '1 / -1',
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 12,
        padding: 20,
        display: 'flex',
        flexDirection: 'column',
        gap: 14,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Cpu size={18} color="#7c3aed" />
          <div>
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
              AI Harness LLM Providers &amp; Encrypted API Keys
            </h2>
            <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#64748b' }}>
              Platform-managed keys powering all institutions via subscription quotas. Lower priority numbers run first with automatic circuit-breaker failover.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((v) => !v)}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            padding: '8px 14px',
            borderRadius: 8,
            border: 'none',
            background: '#7c3aed',
            color: '#ffffff',
            fontSize: 13,
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          {!showForm && <Plus size={15} />}
          {showForm ? 'Cancel' : 'Add LLM Provider'}
        </button>
      </div>

      {showForm && (
        <div
          style={{
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: 10,
            padding: 16,
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
            gap: 12,
          }}
        >
          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            Provider Type
            <select
              value={providerType}
              onChange={(e) => onTypeChange(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 13 }}
            >
              {PROVIDER_TYPES.map((pt) => (
                <option key={pt.value} value={pt.value}>
                  {pt.label}
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            Display Name
            <input
              type="text"
              placeholder="e.g. OpenAI Production"
              value={name}
              onChange={(e) => setName(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            API Key (Encrypted at Rest)
            <input
              type="password"
              placeholder="sk-... / gsk_... / AIza..."
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            Fast Model
            <input
              type="text"
              value={fastModel}
              onChange={(e) => setFastModel(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            Quality / Reasoning Model
            <input
              type="text"
              value={qualityModel}
              onChange={(e) => setQualityModel(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155' }}>
            Failover Priority (lower = first)
            <input
              type="number"
              min={1}
              max={999}
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
            />
          </label>

          {providerType === 'openai_compatible' && (
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, fontWeight: 600, color: '#334155', gridColumn: '1 / -1' }}>
              Custom Base URL
              <input
                type="url"
                placeholder="https://your-endpoint/v1"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13 }}
              />
            </label>
          )}

          <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button
              type="button"
              disabled={createMutation.isPending || !apiKey.trim()}
              onClick={() => createMutation.mutate()}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 16px',
                borderRadius: 8,
                border: 'none',
                background: '#7c3aed',
                color: '#fff',
                fontSize: 13,
                fontWeight: 600,
                cursor: 'pointer',
                opacity: createMutation.isPending || !apiKey.trim() ? 0.6 : 1,
              }}
            >
              {createMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <KeyRound size={14} />}
              Save Encrypted Key
            </button>
          </div>
        </div>
      )}

      {providersQuery.isLoading ? (
        <div style={{ fontSize: 13, color: '#64748b' }}>Loading configured LLM providers…</div>
      ) : providersQuery.isError ? (
        <div
          role="alert"
          style={{
            padding: 16,
            borderRadius: 10,
            background: '#fef2f2',
            border: '1px solid #fecaca',
            fontSize: 13,
            color: '#991b1b',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertTriangle size={16} style={{ flexShrink: 0 }} />
            <span>Failed to load configured LLM providers. Please retry before making changes.</span>
          </div>
          <button
            type="button"
            onClick={() => void providersQuery.refetch()}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 5,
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
      ) : providers.length === 0 ? (
        <div style={{ padding: 16, borderRadius: 10, background: '#f8fafc', border: '1px dashed #cbd5e1', fontSize: 13, color: '#475569' }}>
          No custom LLM provider keys saved in DB yet. The harness automatically falls back to configured server environment variables (OpenAI, Anthropic, Gemini, or Groq) until you add a provider here.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {providers.map((p) => (
            <div
              key={p.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: 12,
                padding: '12px 14px',
                borderRadius: 10,
                border: '1px solid #e2e8f0',
                background: p.is_enabled ? '#ffffff' : '#f8fafc',
              }}
            >
              <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span style={{ fontWeight: 700, fontSize: 14, color: '#0f172a' }}>{p.name}</span>
                  <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 7px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9', textTransform: 'uppercase' }}>
                    {p.provider_type}
                  </span>
                  <span style={{ fontSize: 11, fontWeight: 600, color: '#64748b' }}>Priority #{p.priority}</span>
                  {p.circuit_open && (
                    <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 7px', borderRadius: 999, background: '#fef2f2', color: '#dc2626' }}>
                      Circuit Open
                    </span>
                  )}
                </div>
                <div style={{ fontSize: 12, color: '#64748b', display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                  <span>Key: <code>{p.api_key_masked}</code></span>
                  <span>Fast: <code>{p.fast_model || 'default'}</code></span>
                  <span>Quality: <code>{p.quality_model || 'default'}</code></span>
                  {p.last_test_status === 'ok' && (
                    <span style={{ color: '#16a34a', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                      <CheckCircle2 size={12} /> Verified ({p.last_test_latency_ms}ms)
                    </span>
                  )}
                  {p.last_test_status === 'error' && (
                    <span style={{ color: '#dc2626', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                      <XCircle size={12} /> {p.last_test_error?.slice(0, 60)}
                    </span>
                  )}
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <button
                  type="button"
                  onClick={() => handleTest(p.id)}
                  disabled={testingId === p.id}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 5,
                    padding: '6px 10px',
                    borderRadius: 7,
                    border: '1px solid #cbd5e1',
                    background: '#fff',
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  {testingId === p.id ? <Loader2 size={13} className="animate-spin" /> : <Activity size={13} />}
                  Test
                </button>
                {p.circuit_open && (
                  <button
                    type="button"
                    onClick={() => handleResetCircuit(p.id)}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 5,
                      padding: '6px 10px',
                      borderRadius: 7,
                      border: '1px solid #fecaca',
                      background: '#fef2f2',
                      color: '#dc2626',
                      fontSize: 12,
                      fontWeight: 600,
                      cursor: 'pointer',
                    }}
                  >
                    <RefreshCw size={13} /> Reset
                  </button>
                )}
                <button
                  type="button"
                  disabled={toggleMutation.isPending || deleteMutation.isPending}
                  onClick={() => toggleMutation.mutate({ id: p.id, is_enabled: !p.is_enabled })}
                  style={{
                    padding: '6px 10px',
                    borderRadius: 7,
                    border: '1px solid #cbd5e1',
                    background: p.is_enabled ? '#ecfdf5' : '#f1f5f9',
                    color: p.is_enabled ? '#047857' : '#475569',
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: toggleMutation.isPending || deleteMutation.isPending ? 'not-allowed' : 'pointer',
                    opacity: toggleMutation.isPending || deleteMutation.isPending ? 0.6 : 1,
                  }}
                >
                  {p.is_enabled ? 'Enabled' : 'Disabled'}
                </button>
                <button
                  type="button"
                  disabled={deleteMutation.isPending || toggleMutation.isPending}
                  onClick={() => void handleDelete(p)}
                  title="Delete provider"
                  style={{
                    padding: 6,
                    borderRadius: 7,
                    border: '1px solid #fecaca',
                    background: '#fff',
                    color: '#dc2626',
                    cursor: deleteMutation.isPending || toggleMutation.isPending ? 'not-allowed' : 'pointer',
                    opacity: deleteMutation.isPending || toggleMutation.isPending ? 0.6 : 1,
                  }}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
