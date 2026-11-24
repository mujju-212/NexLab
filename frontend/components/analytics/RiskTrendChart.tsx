'use client';

import React, { useState } from 'react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import { TrendingUp } from 'lucide-react';

interface RiskTrendChartProps {
  series?: Array<any>;
}

export function RiskTrendChart({ series }: RiskTrendChartProps) {
  const [range, setRange] = useState('30');

  const chartData = (series && series.length > 0)
    ? series.map(s => {
        const dStr = s.week || s.period || 'W';
        const formatIsoWeek = (iso: string) => {
          const m = iso.match(/^(\d{4})-W(\d{2})$/);
          if (!m) return iso.replace(/^\d{4}-/, '');
          const yr = Number(m[1]);
          const wk = Number(m[2]);
          const jan4 = new Date(Date.UTC(yr, 0, 4));
          const dow = jan4.getUTCDay() || 7;
          const mon = new Date(jan4.getTime() + ((wk - 1) * 7 - (dow - 1)) * 86400000);
          const monLabel = mon.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
          return `${monLabel} (W${m[2]})`;
        };
        return {
          date: formatIsoWeek(dStr),
          critical: s.risk_bands?.critical ?? 0,
          high: s.risk_bands?.high ?? 0,
          watch: s.risk_bands?.watch ?? 0,
          ok: s.risk_bands?.ok ?? 0,
        };
      }).filter(pt => (pt.critical + pt.high + pt.watch + pt.ok) > 0)
    : [];

  return (
    <div
      style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 16,
        padding: '20px 22px',
        boxShadow: '0 2px 10px rgba(0, 0, 0, 0.02)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        height: '100%',
        minHeight: 290,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 12,
          flexWrap: 'wrap',
          gap: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <h3
            style={{
              margin: 0,
              fontSize: '0.95rem',
              fontWeight: 700,
              color: '#0f172a',
              letterSpacing: '-0.01em',
            }}
          >
            Risk Trend Over Time
          </h3>

          {/* Inline Legend */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: '0.75rem', marginLeft: 6 }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 4, color: '#475569', fontWeight: 600 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#dc2626' }} />
              Critical
            </span>
            <span style={{ display: 'flex', alignItems: 'center', gap: 4, color: '#475569', fontWeight: 600 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#f97316' }} />
              High
            </span>
            <span style={{ display: 'flex', alignItems: 'center', gap: 4, color: '#475569', fontWeight: 600 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#eab308' }} />
              Watch
            </span>
            <span style={{ display: 'flex', alignItems: 'center', gap: 4, color: '#475569', fontWeight: 600 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#10b981' }} />
              Healthy
            </span>
          </div>
        </div>


      </div>

      {/* Area Chart */}
      <div style={{ width: '100%', height: 210, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        {chartData.length === 0 ? (
          <div style={{ color: '#94a3b8', fontSize: '0.85rem' }}>
            No longitudinal risk trend data available for current selection.
          </div>
        ) : chartData.length === 1 ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={[
                { band: 'Critical', count: chartData[0].critical, fill: '#dc2626' },
                { band: 'High', count: chartData[0].high, fill: '#f97316' },
                { band: 'Watch', count: chartData[0].watch, fill: '#eab308' },
                { band: 'Healthy', count: chartData[0].ok, fill: '#10b981' },
              ]}
              margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis dataKey="band" tickLine={false} axisLine={false} tick={{ fill: '#64748b', fontSize: 11 }} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <Tooltip cursor={{ fill: 'rgba(124,58,237,0.05)' }} />
              <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={42} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }} barCategoryGap="32%">
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis
                dataKey="date"
                tickLine={false}
                axisLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 600 }}
              />
              <YAxis
                allowDecimals={false}
                tickLine={false}
                axisLine={false}
                tick={{ fill: '#94a3b8', fontSize: 11 }}
              />
              <Tooltip
                cursor={{ fill: 'rgba(124, 58, 237, 0.05)' }}
                contentStyle={{
                  background: '#ffffff',
                  borderRadius: 10,
                  border: '1px solid #ede9fe',
                  boxShadow: '0 6px 20px rgba(0,0,0,0.06)',
                  fontSize: 12,
                }}
              />
              <Bar dataKey="ok" name="Healthy" stackId="risk" fill="#10b981" stroke="#ffffff" strokeWidth={1.5} maxBarSize={38} />
              <Bar dataKey="watch" name="Watch" stackId="risk" fill="#eab308" stroke="#ffffff" strokeWidth={1.5} maxBarSize={38} />
              <Bar dataKey="high" name="High" stackId="risk" fill="#f97316" stroke="#ffffff" strokeWidth={1.5} maxBarSize={38} />
              <Bar dataKey="critical" name="Critical" stackId="risk" fill="#dc2626" stroke="#ffffff" strokeWidth={1.5} radius={[5, 5, 0, 0]} maxBarSize={38} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
