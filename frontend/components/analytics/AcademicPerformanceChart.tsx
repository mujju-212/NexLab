import styles from './analytics.module.css';
'use client';

import React, { useState } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  ReferenceLine,
  Tooltip,
  LabelList,
} from 'recharts';
import { Users } from 'lucide-react';
import type { SectionComparison } from '@/services/institution.service';

interface AcademicPerformanceChartProps {
  sections?: SectionComparison[];
  baselineMean?: number | null;
}

export function AcademicPerformanceChart({
  sections = [],
  baselineMean,
}: AcademicPerformanceChartProps) {
  const [metric, setMetric] = useState<'grade' | 'attendance' | 'focus' | 'risk'>('grade');

  const pick = (sec: SectionComparison): number | null => {
    if (metric === 'grade') return sec.avg_grade ?? null;
    if (metric === 'attendance') return sec.attendance_rate ?? null;
    if (metric === 'focus') return sec.focus_avg ?? null;
    return sec.risk_score ?? null;
  };

  // Sections with no students (or no measured value for this metric) are not
  // plotted at all — they used to appear as a 0 bar beside real data.
  const rows = (sections || [])
    .filter(sec => (sec.enrolled ?? 0) > 0 && pick(sec) !== null)
    .slice(0, 8)
    .map(sec => ({
    name: `${(sec.section_name || '').replace(/Section\s*/i, '').slice(0, 10) || '—'} (n=${sec.enrolled ?? 0})`,
    fullName: sec.section_name,
    value: pick(sec),
    enrolled: sec.enrolled ?? 0,
  }));

  // The campus comparison is the mean of the sections actually plotted, for the
  // *selected* metric. It used to be the grade baseline for every metric, and
  // it collapsed to 0 whenever the campus average was unavailable — drawing a
  // zero-height bar next to real ones.
  const realValues = rows.map(r => r.value).filter((v): v is number => typeof v === 'number');
  const campusMean =
    typeof baselineMean === 'number' && metric === 'grade'
      ? baselineMean
      : realValues.length
        ? realValues.reduce((a, b) => a + b, 0) / realValues.length
        : null;

  const chartData = rows.map(r => ({
    name: r.name,
    fullName: r.fullName,
    sectionAverage: r.value === null ? null : Math.round(r.value * 10) / 10,
    campusMean: campusMean === null ? null : Math.round(campusMean * 10) / 10,
    enrolled: r.enrolled,
  }));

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
          marginBottom: 8,
          flexWrap: 'nowrap',
          gap: 10,
        }}
      >
        <div style={{ minWidth: 0 }}>
          <h2
            style={{
              margin: 0,
              fontSize: '0.94rem',
              fontWeight: 700,
              color: '#0f172a',
              letterSpacing: '-0.01em',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            Academic Performance
          </h2>
          <p style={{ margin: '2px 0 0', fontSize: '0.72rem', color: '#64748b', whiteSpace: 'normal', lineHeight: 1.35, display: 'flex', alignItems: 'center', gap: 6 }}>
            {campusMean != null ? (
              <>
                <span>Sections vs</span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: '#334155', fontWeight: 600 }}>
                  <span style={{ display: 'inline-block', width: 12, borderTop: '1.5px dashed #475569' }} />
                  <span>Campus Mean ({Number.isFinite(Number(campusMean)) ? (metric === 'risk' ? Number(campusMean).toFixed(1) : `${Number(campusMean).toFixed(1)}%`) : '—'})</span>
                </span>
              </>
            ) : (
              'Average scores across sections'
            )}
          </p>
        </div>

        {/* Metric Selector right-aligned in card header */}
        <select
          value={metric}
          onChange={e => setMetric(e.target.value as any)}
          aria-label="Chart metric"
          style={{
            height: 40,
            padding: '0 24px 0 10px',
            borderRadius: 8,
            border: '1px solid #e2e8f0',
            background: `#f8fafc url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E") no-repeat right 7px center`,
            appearance: 'none',
            WebkitAppearance: 'none',
            fontSize: '0.73rem',
            fontWeight: 600,
            color: '#334155',
            cursor: 'pointer',
            outline: 'none',
            flexShrink: 0,
          }}
        >
          <option value="grade">Avg. Score</option>
          <option value="attendance">Attendance Rate</option>
          <option value="focus">Focus Score</option>
          <option value="risk">Risk Score</option>
        </select>
      </div>

      {/* Chart */}
      <div style={{ width: '100%', height: 245, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        {chartData.length === 0 ? (
          <div style={{ color: '#475569', fontSize: '0.85rem' }}>
            No section academic performance data available for this selection.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 20, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis
                dataKey="name"
                tickLine={false}
                axisLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 500 }}
              />
              <YAxis
                domain={[0, 100]}
                tickFormatter={(v: number) => metric === 'risk' ? `${v}` : `${v}%`}
                ticks={[0, 20, 40, 60, 80, 100]}
                tickLine={false}
                axisLine={false}
                tick={{ fill: '#475569', fontSize: 11 }}
              />
              <Tooltip
                cursor={{ fill: 'rgba(241, 245, 249, 0.6)' }}
                contentStyle={{
                  background: '#ffffff',
                  borderRadius: 10,
                  border: '1px solid #e2e8f0',
                  boxShadow: '0 6px 20px rgba(0,0,0,0.06)',
                  fontSize: 12,
                }}
                formatter={(val: any) => [
                  metric === 'risk' ? `${val}` : `${val}%`,
                  'Section Avg',
                ]}
                labelFormatter={(label, items) => {
                  const item = items?.[0]?.payload;
                  return `${item?.fullName || label} (${item?.enrolled ?? 0} students)`;
                }}
              />
              {campusMean != null && (
                <ReferenceLine
                  y={Math.round(campusMean * 10) / 10}
                  stroke="#475569"
                  strokeDasharray="4 4"
                  strokeWidth={1.5}
                />
              )}
              <Bar dataKey="sectionAverage" fill="#7c3aed" radius={[6, 6, 0, 0]} maxBarSize={42}>
                <LabelList
                  dataKey="sectionAverage"
                  position="insideTop"
                  offset={10}
                  formatter={(v: any) => {
                    const num = Number(v);
                    if (v == null || !Number.isFinite(num) || num < 15) return '';
                    return metric === 'risk' ? num.toFixed(1) : `${num.toFixed(1)}%`;
                  }}
                  style={{ fontSize: 10.5, fill: '#ffffff', fontWeight: 700 }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
