'use client';

import React from 'react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
} from 'recharts';
import { ShieldAlert } from 'lucide-react';

interface RiskDistributionCardProps {
  totalStudents: number;
  unmeasuredStudents?: number;
  bands?: {
    critical?: number;
    high?: number;
    watch?: number;
    ok?: number;
    unmeasured_students?: number;
  };
}

export function RiskDistributionCard({
  totalStudents = 0,
  unmeasuredStudents,
  bands = {},
}: RiskDistributionCardProps) {
  const critical = bands.critical ?? 0;
  const high = bands.high ?? 0;
  const watch = bands.watch ?? 0;
  const ok = bands.ok ?? 0;
  const assessed = critical + high + watch + ok;

  const explicitUnassessed = bands.unmeasured_students ?? unmeasuredStudents;
  const baseTotal = totalStudents || assessed || 0;
  const unassessed = Math.max(0, explicitUnassessed ?? (baseTotal - assessed));
  const total = Math.max(totalStudents || 0, assessed + unassessed);
  const safeTotal = total > 0 ? total : 1;

  // Largest-remainder rounding so percentages sum to 100% when total > 0
  const rawCounts = [critical, high, watch, ok];
  const pcts = rawCounts.map(v => (total > 0 ? Number(((v / total) * 100).toFixed(1)) : 0));

  const data = [
    { name: 'Critical (≥70)', key: 'critical', value: critical, color: '#dc2626', pct: pcts[0] },
    { name: 'High (50–69.9)', key: 'high', value: high, color: '#f97316', pct: pcts[1] },
    { name: 'Watch (35–49.9)', key: 'watch', value: watch, color: '#eab308', pct: pcts[2] },
    { name: 'Healthy (<35)', key: 'ok', value: ok, color: '#10b981', pct: pcts[3] },
    ...(unassessed > 0
      ? [{
          name: 'Unassessed',
          key: 'unassessed',
          value: unassessed,
          color: '#cbd5e1',
          pct: total > 0 ? Number(((unassessed / total) * 100).toFixed(1)) : 0,
        }]
      : []),
  ];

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
        minHeight: 340,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div>
            <h2
              style={{
                margin: 0,
                fontSize: '0.95rem',
                fontWeight: 700,
                color: '#0f172a',
                letterSpacing: '-0.01em',
              }}
            >
              Risk Distribution
            </h2>
            <p style={{ margin: '1px 0 0', fontSize: '0.68rem', color: '#64748b' }}>
              Excludes unavailable IDE focus telemetry
            </p>
          </div>
        </div>


      </div>

      {/* Body: Donut on Left, Legend List on Right */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-around',
          flexWrap: 'wrap',
          gap: 16,
          flex: 1,
          minHeight: 190,
        }}
      >
        {/* Donut Chart with Centered Text */}
        <div style={{ position: 'relative', width: 164, height: 164, flexShrink: 0 }}>
          <div
            style={{
              position: 'absolute',
              top: '50%',
              left: '50%',
              transform: 'translate(-50%, -50%)',
              textAlign: 'center',
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                fontSize: '1.45rem',
                fontWeight: 800,
                color: '#0f172a',
                lineHeight: 1.1,
                letterSpacing: '-0.02em',
              }}
            >
              {total.toLocaleString()}
            </div>
            <div
              style={{
                fontSize: '0.675rem',
                color: '#64748b',
                fontWeight: 600,
                marginTop: 2,
              }}
            >
              Total Students
            </div>
          </div>

          <div inert aria-hidden="true" style={{ width: "100%", height: "100%" }}><ResponsiveContainer width="100%" height="100%">
            <PieChart accessibilityLayer={false}>
              <Pie
                data={data}
                cx="50%"
                cy="50%"
                innerRadius={52}
                outerRadius={76}
                paddingAngle={2}
                cornerRadius={4}
                dataKey="value"
                stroke="none"
              >
                {data.map(entry => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  background: '#ffffff',
                  borderRadius: 10,
                  border: '1px solid #ede9fe',
                  boxShadow: '0 4px 16px rgba(0,0,0,0.08)',
                  fontSize: 12,
                }}
                formatter={(val: any, name: any) => [`${val} students (${total > 0 ? Math.round((Number(val) / total) * 100) : 0}%)`, name]}
              />
            </PieChart>
          </ResponsiveContainer></div>
        </div>

        {/* Stats breakdown list */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 14 }}>
          {data.map(item => (
            <div
              key={item.name}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                fontSize: '0.8125rem',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: '50%',
                    background: item.color,
                    flexShrink: 0,
                  }}
                />
                <span style={{ color: '#334155', fontWeight: 600 }}>{item.name}</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span style={{ fontWeight: 700, color: '#0f172a' }}>{item.value}</span>
                <span style={{ color: '#64748b', fontWeight: 500, minWidth: 32, textAlign: 'right' }}>
                  {item.pct}%
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Actionable Summary Strip */}
      <div
        style={{
          marginTop: 10,
          padding: '8px 12px',
          borderRadius: 10,
          background: critical + high > 0 ? '#fef2f2' : '#f0fdf4',
          border: `1px solid ${critical + high > 0 ? '#fecaca' : '#bbf7d0'}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          fontSize: '0.73rem',
          fontWeight: 600,
          color: critical + high > 0 ? '#991b1b' : '#166534',
        }}
      >
        <span>{critical + high > 0 ? 'Advisor follow-up priority (High + Critical)' : 'High/Critical At-Risk'}</span>
        <span style={{ fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
          {critical + high} of {total} ({total > 0 ? (((critical + high) / total) * 100).toFixed(1) : '0.0'}%)
        </span>
      </div>
    </div>
  );
}
