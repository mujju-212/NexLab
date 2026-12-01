'use client';

import React, { useState } from 'react';
import { Sparkles } from 'lucide-react';
import type { SubjectOutcomes } from '@/services/institution.service';

interface OutcomesMasteryListProps {
  subjects?: SubjectOutcomes[];
}

export function OutcomesMasteryList({ subjects }: OutcomesMasteryListProps) {
  const [filter, setFilter] = useState('6');

  const items = (subjects && subjects.length > 0)
    ? subjects
        .map(s => ({
          name: s.subject_name,
          n: (s as any).enrolled_count ?? (s as any).students_count ?? (s as any).graded_count ?? null,
          pct: Number(((s as any).mastery_rate ?? s.pass_rate_pct ?? s.avg_grade ?? 0).toFixed(1)),
        }))
        .sort((a, b) => b.pct - a.pct)
        .slice(0, Number(filter) || 6)
    : [];

  return (
    <div
      style={{
        backgroundColor: '#ffffff',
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
          gap: 12,
          marginBottom: 16,
        }}
      >
        <h3
          style={{
            margin: 0,
            fontSize: '0.95rem',
            fontWeight: 700,
            color: '#0f172a',
            letterSpacing: '-0.01em',
          }}
        >
          Outcome Mastery
        </h3>

        {(subjects?.length ?? 0) > 6 ? (
          <select
            aria-label="Number of outcomes to display"
            value={filter}
            onChange={e => setFilter(e.target.value)}
            style={{
              minHeight: 40,
              padding: '0 26px 0 10px', appearance: 'none', WebkitAppearance: 'none', backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E")`, backgroundRepeat: 'no-repeat', backgroundPosition: 'right 8px center',
              borderRadius: 8,
              border: '1px solid #e2e8f0',
              backgroundColor: '#ffffff',
              fontSize: '0.72rem',
              fontWeight: 600,
              color: '#334155',
              cursor: 'pointer',
              outline: 'none',
              flexShrink: 0,
            }}
          >
            <option value="6">Top 6</option>
            <option value="8">Top 8</option>
            <option value="12">All</option>
          </select>
        ) : (
          <span style={{ fontSize: '0.7rem', fontWeight: 600, color: '#64748b', whiteSpace: 'nowrap' }}>
            Pass score ≥ 50%
          </span>
        )}
      </div>

      {/* Progress Bars List */}
      <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: 13, flex: 1, justifyContent: 'center' }}>
        {items.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '32px 16px', color: '#475569', fontSize: '0.85rem' }}>
            No learning outcomes mastery data available for current selection.
          </div>
        ) : (
          <>
          {items.map(item => (
            <div key={item.name} style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, fontSize: '0.78rem' }}>
                <span style={{ fontWeight: 600, color: '#1e293b' }}>
                  {item.name}
                  {(item.n != null || item.name) && (
                    <span style={{ fontWeight: 500, color: '#475569', marginLeft: 5, fontSize: '0.72rem' }}>
                      (n={item.n ?? 0})
                    </span>
                  )}
                </span>
                <span style={{ fontWeight: 700, color: '#6d28d9' }}>
                  {item.pct.toFixed(1)}%
                </span>
              </div>

              {/* Pill Progress Bar with 50% pass benchmark */}
              <div
                style={{
                  position: 'relative',
                  width: '100%',
                  height: 9,
                  borderRadius: 9999,
                  background: '#f1f5f9',
                  overflow: 'visible',
                }}
              >
                <div
                  title="50% Pass Threshold"
                  style={{
                    position: 'absolute',
                    left: '50%',
                    top: -4,
                    bottom: -4,
                    width: 0,
                    borderLeft: '2px dashed #475569',
                    zIndex: 3,
                    pointerEvents: 'none',
                  }}
                />
                <div
                  style={{
                    width: `${item.pct > 0 ? Math.min(100, Math.max(2, item.pct)) : 0}%`,
                    height: '100%',
                    borderRadius: 9999,
                    background: 'linear-gradient(90deg, #7c3aed, #a855f7)',
                    transition: 'width 0.5s ease-out',
                  }}
                />
              </div>
            </div>
          ))}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.65rem', fontWeight: 600, color: '#475569', paddingTop: 4, borderTop: '1px solid #f1f5f9', fontVariantNumeric: 'tabular-nums' }}>
            <span>0%</span>
            <span style={{ color: '#475569', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <svg width="14" height="4" viewBox="0 0 14 4" aria-hidden="true" style={{ display: 'inline-block', flexShrink: 0 }}>
                <line x1="0" y1="2" x2="14" y2="2" stroke="#475569" strokeWidth="1.75" strokeDasharray="3 2" />
              </svg>
              <span>50% benchmark</span>
            </span>
            <span>100%</span>
          </div>
          </>
        )}
      </div>
    </div>
  );
}
