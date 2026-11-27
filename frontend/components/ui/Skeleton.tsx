'use client';

import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

const SHIMMER_CSS = `
@keyframes nexlabShimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
`;

export function SkeletonBlock({
  width = '100%',
  height = '16px',
  borderRadius = '8px',
  style,
}: {
  width?: string | number;
  height?: string | number;
  borderRadius?: string | number;
  style?: React.CSSProperties;
}) {
  return (
    <>
      <style>{SHIMMER_CSS}</style>
      <div
        aria-hidden="true"
        style={{
          width,
          height,
          borderRadius,
          background: 'linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%)',
          backgroundSize: '200% 100%',
          animation: 'nexlabShimmer 1.4s ease-in-out infinite',
          ...style,
        }}
      />
    </>
  );
}

export function SkeletonKpiRow({ count = 4 }: { count?: number }) {
  return (
    <div
      aria-busy="true"
      aria-label="Loading metrics"
      style={{
        display: 'grid',
        gridTemplateColumns: `repeat(${count}, minmax(0, 1fr))`,
        gap: '1rem',
      }}
    >
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: '12px',
            padding: '1.125rem',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.625rem',
          }}
        >
          <SkeletonBlock width="48%" height="12px" />
          <SkeletonBlock width="38%" height="26px" />
          <SkeletonBlock width="65%" height="11px" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonTable({
  rows = 6,
  cols = 5,
}: {
  rows?: number;
  cols?: number;
}) {
  return (
    <div
      aria-busy="true"
      aria-label="Loading table"
      style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
          gap: '0.75rem',
          padding: '0.875rem 1rem',
          background: '#f8fafc',
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        {Array.from({ length: cols }).map((_, c) => (
          <SkeletonBlock key={c} width="65%" height="12px" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div
          key={r}
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
            gap: '0.75rem',
            padding: '0.875rem 1rem',
            borderBottom: r < rows - 1 ? '1px solid #f1f5f9' : 'none',
          }}
        >
          {Array.from({ length: cols }).map((_, c) => (
            <SkeletonBlock key={c} width={c === 0 ? '82%' : '60%'} height="14px" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ErrorRetryBanner({
  message = 'Failed to load data. Please try again.',
  onRetry,
}: {
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '1rem',
        padding: '0.875rem 1rem',
        borderRadius: '10px',
        border: '1px solid #fecaca',
        background: '#fef2f2',
        color: '#991b1b',
        fontSize: '0.875rem',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <AlertCircle size={18} style={{ flexShrink: 0 }} />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '0.375rem',
            padding: '0.375rem 0.75rem',
            borderRadius: '6px',
            border: '1px solid #fca5a5',
            background: '#ffffff',
            color: '#991b1b',
            fontSize: '0.8125rem',
            fontWeight: 600,
            cursor: 'pointer',
            flexShrink: 0,
          }}
        >
          <RefreshCw size={14} />
          Retry
        </button>
      )}
    </div>
  );
}
