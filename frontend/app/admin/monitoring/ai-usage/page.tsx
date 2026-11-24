'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import AdminShell from '@/components/layout/AdminShell';
import { adminService } from '@/services/admin.service';
import {
  RefreshCw, Cpu, Building2, Search, TrendingUp, AlertTriangle, ExternalLink, Clock,
} from 'lucide-react';
import AdminMonitoringTabs from '@/components/layout/AdminMonitoringTabs';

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

function fmtCompact(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

export default function AdminAiUsagePage() {
  const [rows, setRows] = useState<InstUsage[]>([]);
  const [unscoped, setUnscoped] = useState<UnscopedUsage | null>(null);
  const [trend, setTrend] = useState<Array<{ date: string; calls: number }>>([]);
  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  const load = useCallback(async (d: number) => {
    setLoading(true);
    setError(null);
    try {
      const [res, trendRes] = await Promise.all([
        adminService.getAiUsageCrossInstitution(d),
        adminService.getGroqTrend(Math.min(d, 30)).catch(() => null),
      ]);
      setRows(res.institutions ?? []);
      setUnscoped(res.platform_unscoped ?? null);
      setTrend((trendRes ?? []).map(t => ({ date: t.date, calls: t.total ?? 0 })));
    } catch {
      setError('Could not load cross-institution AI usage metrics. Please retry.');
      setRows([]);
      setUnscoped(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(days); }, [days, load]);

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
      title="AI Usage & Subscription Monitoring"
      subtitle="Live cross-institution token consumption, quota utilization, failure rate, and estimated spend."
    >
      <AdminMonitoringTabs active="ai" />

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 240px', maxWidth: 360 }}>
          <Search size={14} style={{ color: '#9891a6', flexShrink: 0 }} />
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Filter by institution or plan…"
            style={{ width: '100%', padding: '9px 12px', borderRadius: 10, border: '1px solid #ddd6ee', fontSize: 13, outline: 'none', background: '#fff' }}
          />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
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
            onClick={() => load(days)}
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

      {/* KPI Strip */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 14, marginBottom: 20 }}>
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
      {!loading && trend.length > 0 && (
        <div style={{ background: 'rgba(255,255,255,0.85)', borderRadius: 16, border: '1px solid rgba(255,255,255,0.95)', padding: '16px 18px', marginBottom: 18 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: '#201b2e' }}>Daily Platform AI Calls (last {trend.length} days)</span>
            {unscoped && unscoped.calls > 0 && (
              <span style={{ fontSize: 12, fontWeight: 600, color: '#6d28d9', background: '#f5f3ff', padding: '3px 10px', borderRadius: 999 }}>
                Platform / Unscoped: {unscoped.calls.toLocaleString()} calls · {fmtCompact(unscoped.tokens)} tokens
              </span>
            )}
          </div>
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
        </div>
      )}

      {/* Table */}
      <div style={{ background: 'rgba(255,255,255,0.88)', borderRadius: 16, border: '1px solid rgba(255,255,255,0.95)', overflowX: 'auto', boxShadow: '0 6px 20px rgba(20,20,30,0.05)' }}>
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
                  <td style={{ padding: '12px 14px', minWidth: 130 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{ flex: 1, height: 7, borderRadius: 6, background: 'rgba(14,165,233,0.12)', overflow: 'hidden' }}>
                        <div style={{
                          height: '100%', borderRadius: 6,
                          width: `${Math.min(Math.max(sharePct, r.tokens > 0 ? 3 : 0), 100)}%`,
                          background: 'linear-gradient(90deg,#0ea5e9,#38bdf8)',
                        }} />
                      </div>
                      <span style={{ fontSize: 11.5, fontWeight: 700, color: '#475569', minWidth: 36, textAlign: 'right' }}>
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
                    {Object.entries(r.by_feature)
                      .sort((a, b) => b[1] - a[1]).slice(0, 3)
                      .map(([f, c]) => `${FEATURE_LABELS[f] ?? f}: ${c}`).join(' · ') || '—'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </AdminShell>
  );
}
