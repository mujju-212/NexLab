'use client';

import React from 'react';
import { AlertCircle, FileQuestion, RefreshCw } from 'lucide-react';
import styles from './analytics.module.css';

export function LoadingSkeleton({
  cards = 4,
  height = 300,
  message = 'Loading analytics...',
}: {
  cards?: number;
  height?: number;
  message?: string;
}) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }} aria-busy="true" aria-label={message}>
      <div className={styles.kpiGrid}>
        {Array.from({ length: cards }).map((_, i) => (
          <div
            key={`skel-kpi-${i}`}
            className={styles.kpiCard}
            style={{
              minHeight: 104,
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              display: 'flex',
              flexDirection: 'column',
              gap: 10,
              justifyContent: 'center',
            }}
          >
            <div className="analytics-skel" style={{ height: 12, width: '44%', borderRadius: 6 }} />
            <div className="analytics-skel" style={{ height: 26, width: '58%', borderRadius: 8 }} />
            <div className="analytics-skel" style={{ height: 11, width: '68%', borderRadius: 6 }} />
          </div>
        ))}
      </div>
      <div
        className={styles.card}
        style={{
          height,
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
          padding: 20,
          background: '#ffffff',
          border: '1px solid #e2e8f0',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
          <div className="analytics-skel" style={{ height: 16, width: 180, borderRadius: 6 }} />
          <span style={{ fontSize: '0.8125rem', color: '#64748b', fontWeight: 500 }}>
            {message}
          </span>
        </div>
        <div className="analytics-skel" style={{ flex: 1, width: '100%', borderRadius: 12 }} />
      </div>
      <style jsx global>{`
        .analytics-skel {
          background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
          background-size: 200% 100%;
          animation: analytics-shimmer 1.4s ease-in-out infinite;
        }
        @keyframes analytics-shimmer {
          0% { background-position: 200% 0; }
          100% { background-position: -200% 0; }
        }
      `}</style>
    </div>
  );
}

export function ErrorState({
  title = 'Failed to load analytics',
  message = 'An unexpected error occurred while communicating with the analytics service.',
  onRetry,
}: {
  title?: string;
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div
      className={styles.card}
      style={{
        padding: 40,
        textAlign: 'center',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 12,
      }}
    >
      <div
        style={{
          width: 48,
          height: 48,
          borderRadius: '50%',
          background: '#fef2f2',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#ef4444',
        }}
      >
        <AlertCircle size={26} />
      </div>
      <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 700, color: '#111827' }}>
        {title}
      </h3>
      <p style={{ margin: 0, maxWidth: 440, fontSize: '0.85rem', color: '#6b7280' }}>
        {message}
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className={`${styles.actionBtn} ${styles.primaryBtn}`}
          style={{ marginTop: 8 }}
        >
          <RefreshCw size={14} />
          <span>Retry</span>
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title = 'No analytics available',
  message = 'There are no records matching your current filter criteria.',
  icon,
}: {
  title?: string;
  message?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div
      className={styles.card}
      style={{
        padding: 40,
        textAlign: 'center',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 10,
      }}
    >
      <div
        style={{
          width: 44,
          height: 44,
          borderRadius: '50%',
          background: '#f3f4f6',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#9ca3af',
        }}
      >
        {icon || <FileQuestion size={22} />}
      </div>
      <h3 style={{ margin: 0, fontSize: '1rem', fontWeight: 700, color: '#111827' }}>
        {title}
      </h3>
      <p style={{ margin: 0, maxWidth: 400, fontSize: '0.825rem', color: '#6b7280' }}>
        {message}
      </p>
    </div>
  );
}

export function LoadingState({ message = 'Loading analytics data...' }: { message?: string }) {
  return (
    <div
      className={styles.card}
      style={{
        padding: 40,
        textAlign: 'center',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 12,
      }}
    >
      <RefreshCw size={24} className="animate-spin" style={{ color: '#7c3aed' }} />
      <span style={{ fontSize: '0.875rem', color: '#6b7280', fontWeight: 600 }}>
        {message}
      </span>
    </div>
  );
}

