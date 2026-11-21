'use client';

import React, { useState, useMemo } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Cell,
} from 'recharts';
import { Calendar, Archive, CheckCircle2, TrendingUp, Users, Layers } from 'lucide-react';
import type { AcademicYearsCompareReport, AcademicYearCompareRow } from '@/services/institution.service';

type MetricKey = 'avg_score' | 'attendance_rate' | 'pass_rate' | 'completion_rate' | 'at_risk_pct';

const METRICS: { key: MetricKey; label: string; color: string; unit: string; inverse?: boolean }[] = [
  { key: 'avg_score',       label: 'Avg Grade',       color: '#7c3aed', unit: '%' },
  { key: 'attendance_rate', label: 'Attendance',      color: '#0284c7', unit: '%' },
  { key: 'pass_rate',       label: 'Pass Rate',       color: '#10b981', unit: '%' },
  { key: 'completion_rate', label: 'Lab Completion',  color: '#f59e0b', unit: '%' },
  { key: 'at_risk_pct',     label: 'At-Risk %',       color: '#ef4444', unit: '%', inverse: true },
];

interface AcademicYearCompareCardProps {
  data?: AcademicYearsCompareReport;
  isLoading?: boolean;
  selectedYearId?: string;
  onSelectYear?: (yearId: string) => void;
}

export function AcademicYearCompareCard({
  data,
  isLoading,
  selectedYearId,
  onSelectYear,
}: AcademicYearCompareCardProps) {
  const [activeMetrics, setActiveMetrics] = useState<MetricKey[]>(['avg_score', 'attendance_rate', 'pass_rate']);

  const years = useMemo<AcademicYearCompareRow[]>(() => {
    const list = data?.years ?? [];
    return [...list].reverse(); // chronological oldest -> newest
  }, [data]);

  const toggleMetric = (key: MetricKey) => {
    setActiveMetrics(prev => {
      if (prev.includes(key)) {
        return prev.length > 1 ? prev.filter(k => k !== key) : prev;
      }
      return [...prev, key];
    });
  };

  const chartData = useMemo(() => {
    return years.map(yr => ({
      id: yr.id,
      label: yr.year_label || yr.name,
      is_active: yr.is_active,
      students: yr.students,
      sections: yr.sections,
      sessions: yr.sessions,
      avg_score: yr.avg_score ?? 0,
      avg_score_raw: yr.avg_score,
      attendance_rate: yr.attendance_rate ?? 0,
      attendance_rate_raw: yr.attendance_rate,
      pass_rate: yr.pass_rate ?? 0,
      pass_rate_raw: yr.pass_rate,
      completion_rate: yr.completion_rate ?? 0,
      completion_rate_raw: yr.completion_rate,
      at_risk_pct: yr.at_risk_pct ?? 0,
      at_risk_pct_raw: yr.at_risk_pct,
    }));
  }, [years]);

  if (isLoading) {
    return (
      <div
        style={{
          background: '#ffffff',
          borderRadius: 16,
          border: '1px solid #ede9fe',
          padding: 20,
          minHeight: 280,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#94a3b8',
          fontSize: '0.85rem',
        }}
      >
        Loading academic year comparison...
      </div>
    );
  }

  if (!years.length) {
    return null;
  }

  return (
    <div
      style={{
        background: '#ffffff',
        borderRadius: 16,
        border: '1px solid #ede9fe',
        boxShadow: '0 4px 16px rgba(124, 58, 237, 0.04)',
        padding: '20px 22px',
        display: 'flex',
        flexDirection: 'column',
        gap: 16,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: 12,
          flexWrap: 'wrap',
        }}
      >
        <div>
          <h3 style={{ margin: 0, fontSize: '0.96rem', fontWeight: 700, color: '#0f172a' }}>
            Academic Year Comparison
          </h3>
          <p style={{ margin: '2px 0 0', fontSize: '0.75rem', color: '#64748b' }}>
            Multi-year progression using canonical pass threshold ({data?.pass_threshold ?? 50}%). Click a year to filter the dashboard.
          </p>
        </div>

        {/* Interactive Metric Toggles */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {METRICS.map(m => {
            const on = activeMetrics.includes(m.key);
            return (
              <button
                key={m.key}
                type="button"
                onClick={() => toggleMetric(m.key)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '5px 10px',
                  borderRadius: 9999,
                  border: `1px solid ${on ? m.color : '#e2e8f0'}`,
                  background: on ? `${m.color}14` : '#f8fafc',
                  color: on ? m.color : '#64748b',
                  fontSize: '0.73rem',
                  fontWeight: 600,
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                <span
                  style={{
                    width: 7,
                    height: 7,
                    borderRadius: 9999,
                    background: on ? m.color : '#cbd5e1',
                  }}
                />
                <span>{m.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Year Summary Pills (clickable to filter) */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
        {years.filter(yr => yr.is_active || (yr.students ?? 0) > 0 || (yr.sections ?? 0) > 0).map(yr => {
          const isSelected = selectedYearId === yr.id;
          return (
            <button
              key={yr.id}
              type="button"
              onClick={() => onSelectYear && onSelectYear(isSelected ? '' : yr.id)}
              style={{
                textAlign: 'left',
                padding: '11px 14px',
                borderRadius: 12,
                border: isSelected ? '1.5px solid #7c3aed' : '1px solid #e2e8f0',
                background: isSelected ? '#f5f3ff' : '#fafafb',
                cursor: onSelectYear ? 'pointer' : 'default',
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
                transition: 'all 0.15s ease',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.84rem', color: '#0f172a' }}>
                  <Calendar size={13} style={{ color: '#7c3aed' }} />
                  {yr.year_label || yr.name}
                </span>
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 4,
                    padding: '2px 8px',
                    borderRadius: 9999,
                    fontSize: '0.68rem',
                    fontWeight: 700,
                    background: yr.is_active ? '#dcfce7' : '#f1f5f9',
                    color: yr.is_active ? '#15803d' : '#475569',
                  }}
                >
                  {yr.is_active ? <CheckCircle2 size={10} /> : <Archive size={10} />}
                  {yr.is_active ? 'Active' : 'Archived'}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, fontSize: '0.73rem', color: '#475569', flexWrap: 'wrap' }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <Users size={12} style={{ color: '#64748b' }} />
                  <strong>{yr.students}</strong> students
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <Layers size={12} style={{ color: '#64748b' }} />
                  <strong>{yr.sections}</strong> sections
                </span>
                <span>
                  Avg: <strong style={{ color: '#7c3aed' }}>{yr.avg_score != null ? `${yr.avg_score}%` : '—'}</strong>
                </span>
                <span>
                  Pass: <strong style={{ color: '#10b981' }}>{yr.pass_rate != null ? `${yr.pass_rate}%` : '—'}</strong>
                </span>
              </div>
            </button>
          );
        })}
      </div>
      {years.some(yr => !yr.is_active && (yr.students ?? 0) === 0 && (yr.sections ?? 0) === 0) && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontSize: '0.72rem', color: '#64748b' }}>
          <Archive size={12} style={{ color: '#94a3b8' }} />
          <span>Empty archived terms:</span>
          {years.filter(yr => !yr.is_active && (yr.students ?? 0) === 0 && (yr.sections ?? 0) === 0).map(yr => (
            <span
              key={yr.id}
              style={{
                padding: '2px 8px',
                borderRadius: 9999,
                background: '#f1f5f9',
                border: '1px solid #e2e8f0',
                color: '#475569',
                fontWeight: 600,
              }}
            >
              {yr.year_label || yr.name} (0 records)
            </span>
          ))}
        </div>
      )}

      {/* Interactive Recharts Grouped Bar Chart */}
      <div style={{ width: '100%', height: 265 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 10, right: 16, left: -12, bottom: 4 }} barGap={6}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fill: '#475569', fontSize: 12, fontWeight: 600 }}
              axisLine={{ stroke: '#e2e8f0' }}
              tickLine={false}
            />
            <YAxis
              domain={[0, 100]}
              tick={{ fill: '#64748b', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              tickFormatter={v => `${v}%`}
            />
            <Tooltip
              cursor={{ fill: 'rgba(124, 58, 237, 0.05)' }}
              contentStyle={{
                background: '#ffffff',
                border: '1px solid #ede9fe',
                borderRadius: 12,
                boxShadow: '0 10px 25px rgba(15, 23, 42, 0.08)',
                fontSize: '0.78rem',
              }}
              formatter={(value: any, name: any, item: any) => {
                const rawKey = `${item?.dataKey}_raw`;
                const rawVal = item?.payload?.[rawKey];
                return [rawVal == null ? 'Not measured' : `${Number(rawVal).toFixed(1)}%`, name];
              }}
            />
            <Legend
              wrapperStyle={{ fontSize: '0.75rem', paddingTop: 8 }}
              iconType="circle"
            />
            {METRICS.filter(m => activeMetrics.includes(m.key)).map(m => (
              <Bar
                key={m.key}
                dataKey={m.key}
                name={m.label}
                fill={m.color}
                radius={[6, 6, 0, 0]}
                maxBarSize={42}
              >
                {chartData.map(entry => (
                  <Cell
                    key={entry.id}
                    fill={m.color}
                    fillOpacity={!selectedYearId || selectedYearId === entry.id ? 0.92 : 0.35}
                  />
                ))}
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
