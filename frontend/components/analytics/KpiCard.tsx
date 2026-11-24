'use client';

import React from 'react';
import { ArrowUp, ArrowDown, Info } from 'lucide-react';
import styles from './analytics.module.css';

interface KpiCardProps {
  label: string;
  value: string | number | null;
  delta?: {
    value: number | null;
    unit?: string;
    label?: string;
    isPositiveGood?: boolean;
  };
  note?: React.ReactNode;
  tooltip?: string;
  icon?: React.ReactNode;
  accentColor?: string;
  /** Kept for backwards-compatibility with callers; decorative sparklines are intentionally omitted in favor of a restrained enterprise accent bar. */
  sparklineVariant?: 'purple' | 'blue' | 'red' | 'green' | 'amber';
  sparklinePoints?: number[];
}

export function KpiCard({
  label,
  value,
  delta,
  note,
  tooltip,
  icon,
  accentColor = '#7c3aed',
}: KpiCardProps) {
  const hasMeaningfulDelta =
    !!delta &&
    typeof delta.value === 'number' &&
    Number.isFinite(delta.value) &&
    delta.value !== 0;

  const dv = hasMeaningfulDelta ? (delta!.value as number) : 0;
  const isPositiveGood = delta?.isPositiveGood ?? true;
  const isUp = hasMeaningfulDelta && dv > 0;
  const isDown = hasMeaningfulDelta && dv < 0;

  const isGood = hasMeaningfulDelta ? (isPositiveGood ? isUp : isDown) : false;
  const isBad = hasMeaningfulDelta ? (isPositiveGood ? isDown : isUp) : false;

  return (
    <div
      className={styles.kpiCard}
      style={{
        position: 'relative',
        overflow: 'hidden',
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 12,
        padding: '13px 14px 12px 14px',
        boxShadow: '0 1px 2px rgba(15, 23, 42, 0.03)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        minHeight: 112,
      }}
    >
      {/* Restrained enterprise surface — no rainbow top border */}

      {/* Top row: Icon + Single-line Label + Optional Info Tooltip */}
      <div className={styles.kpiCardTop} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          {icon && (
            <div
              style={{
                width: 28,
                height: 28,
                borderRadius: 8,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: accentColor === '#ef4444' || accentColor === '#dc2626' ? '#dc2626' : '#475569',
                background: accentColor === '#ef4444' || accentColor === '#dc2626' ? '#fef2f2' : '#f1f5f9',
                border: `1px solid ${accentColor === '#ef4444' || accentColor === '#dc2626' ? '#fecaca' : '#e2e8f0'}`,
                flexShrink: 0,
              }}
            >
              {icon}
            </div>
          )}
          <span
            title={label}
            style={{
              fontSize: '0.77rem',
              fontWeight: 600,
              color: '#475569',
              letterSpacing: '-0.01em',
              lineHeight: 1.25,
            }}
          >
            {label}
          </span>
        </div>

        {tooltip && (
          <span
            title={tooltip}
            aria-label={tooltip}
            style={{ color: '#94a3b8', display: 'inline-flex', alignItems: 'center', flexShrink: 0, cursor: 'help' }}
          >
            <Info size={13} />
          </span>
        )}
      </div>

      {/* Middle row: Tabular Value + Real Non-Zero Delta Pill */}
      <div className={styles.kpiCardMid} style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 8 }}>
        <div
          style={{
            fontSize: '1.625rem',
            fontWeight: 800,
            color: '#0f172a',
            lineHeight: 1.1,
            letterSpacing: '-0.03em',
            fontVariantNumeric: 'tabular-nums',
            whiteSpace: 'nowrap',
          }}
        >
          {value ?? '—'}
        </div>

        {hasMeaningfulDelta && (
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 2,
              fontSize: '0.7rem',
              fontWeight: 700,
              padding: '2px 7px',
              borderRadius: 9999,
              background: isGood ? '#ecfdf5' : isBad ? '#fef2f2' : '#f8fafc',
              color: isGood ? '#059669' : isBad ? '#dc2626' : '#64748b',
              border: `1px solid ${isGood ? '#a7f3d0' : isBad ? '#fecaca' : '#e2e8f0'}`,
              fontVariantNumeric: 'tabular-nums',
              whiteSpace: 'nowrap',
            }}
          >
            {isUp && <ArrowUp size={10} strokeWidth={2.75} />}
            {isDown && <ArrowDown size={10} strokeWidth={2.75} />}
            <span>
              {Math.abs(dv)}
              {delta!.unit ?? '%'}
            </span>
          </span>
        )}
      </div>

      {/* Bottom row: Contextual Subtitle */}
      {(delta?.label || note) && (
        <div
          style={{
            fontSize: '0.71rem',
            color: '#64748b',
            marginTop: 6,
            fontWeight: 500,
            lineHeight: 1.3,
          }}
          className={styles.kpiCardNote}
          title={typeof (delta?.label || note) === 'string' ? String(delta?.label || note) : undefined}
        >
          {delta?.label || note}
        </div>
      )}
    </div>
  );
}

export function KpiCardGrid({ children }: { children: React.ReactNode }) {
  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))',
        gap: 14,
        marginBottom: 16,
      }}
    >
      {children}
    </div>
  );
}
