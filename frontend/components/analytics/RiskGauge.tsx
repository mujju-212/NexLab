'use client';

import React from 'react';
import { ShieldAlert, ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';
import { riskColor, riskBandLabel } from '@/lib/analytics-utils';
import styles from './analytics.module.css';

interface RiskGaugeProps {
  score: number; // 0..100
  band?: 'critical' | 'high' | 'watch' | 'ok';
  primaryReason?: string;
  trendArrow?: string;
  title?: string;
  subtitle?: string;
  size?: number; // default 200
}

export function RiskGauge({
  score,
  band,
  primaryReason,
  trendArrow,
  title = 'Unified Risk Score',
  subtitle = 'Composite weighted health index (0–100)',
  size = 200,
}: RiskGaugeProps) {
  // A risk score of `null` means "not enough measured factors" — rendering it as
  // 0 would read as "completely healthy", which is a different claim.
  if (score == null || Number.isNaN(Number(score))) {
    return (
      <div className={styles.card} style={{ textAlign: 'center', padding: '14px 16px' }}>
        <div className={styles.cardHeader} style={{ justifyContent: 'center', marginBottom: 8 }}>
          <div>
            <h3 className={styles.cardTitle}>{title}</h3>
            {subtitle && <p className={styles.cardSubtitle}>{subtitle}</p>}
          </div>
        </div>
        <div style={{ padding: '34px 12px', color: '#94a3b8' }}>
          <div style={{ fontSize: '2rem', fontWeight: 800, color: '#cbd5e1' }}>—</div>
          <div style={{ fontSize: '0.78rem', marginTop: 6 }}>Not enough measured factors to score risk.</div>
        </div>
      </div>
    );
  }

  const boundedScore = Math.max(0, Math.min(100, Math.round(score * 10) / 10));
  const color = riskColor(boundedScore);
  const bandInfo = riskBandLabel(band || (boundedScore >= 70 ? 'critical' : boundedScore >= 50 ? 'high' : boundedScore >= 35 ? 'watch' : 'ok'));

  // SVG Gauge calculations (scales cleanly across size=170..220 with generous arc clearance)
  const strokeWidth = Math.max(10, Math.round(size * 0.07));
  const radius = (size - strokeWidth * 2) / 2;
  const circumference = Math.PI * radius; // Half circle (180 deg)
  const strokeDashoffset = circumference - (boundedScore / 100) * circumference;
  const arcCenterY = size / 2;
  const svgHeight = Math.round(arcCenterY + strokeWidth * 0.6);
  const scoreFontPx = Math.max(24, Math.round(size * 0.165));

  return (
    <div className={styles.card} style={{ textAlign: 'center', padding: '14px 16px' }}>
      <div className={styles.cardHeader} style={{ justifyContent: 'center', marginBottom: 8 }}>
        <div>
          <h3 className={styles.cardTitle}>{title}</h3>
          {subtitle && <p className={styles.cardSubtitle}>{subtitle}</p>}
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
        <div style={{ position: 'relative', width: size, height: svgHeight, margin: '0 auto' }}>
          <svg
            width={size}
            height={svgHeight}
            viewBox={`0 0 ${size} ${svgHeight}`}
            style={{ display: 'block', overflow: 'visible' }}
          >
            {/* Background track arc */}
            <path
              d={`M ${strokeWidth} ${arcCenterY} A ${radius} ${radius} 0 0 1 ${size - strokeWidth} ${arcCenterY}`}
              fill="none"
              stroke="#f3f4f6"
              strokeWidth={strokeWidth}
              strokeLinecap="round"
            />
            {/* Active score arc */}
            <path
              d={`M ${strokeWidth} ${arcCenterY} A ${radius} ${radius} 0 0 1 ${size - strokeWidth} ${arcCenterY}`}
              fill="none"
              stroke={color}
              strokeWidth={strokeWidth}
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              style={{ transition: 'stroke-dashoffset 0.8s ease' }}
            />
          </svg>

          {/* Central score numeral positioned cleanly inside the lower half of the arc */}
          <div
            style={{
              position: 'absolute',
              bottom: 2,
              left: '50%',
              transform: 'translateX(-50%)',
              display: 'flex',
              alignItems: 'baseline',
              gap: 3,
              whiteSpace: 'nowrap',
            }}
          >
            <span style={{ fontSize: `${scoreFontPx}px`, fontWeight: 800, color, lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>
              {boundedScore.toFixed(1)}
            </span>
            <span style={{ fontSize: '0.8rem', fontWeight: 600, color: '#9ca3af' }}>/100</span>
          </div>
        </div>

        {/* Band badge sits below the arc baseline so it never pushes the numeral into the arc */}
        <div
          style={{
            marginTop: 8,
            background: bandInfo.bg,
            color: bandInfo.color,
            padding: '2px 10px',
            borderRadius: 9999,
            fontSize: '0.75rem',
            fontWeight: 700,
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
          }}
        >
          {trendArrow && <span>{trendArrow}</span>}
          <span>{bandInfo.label}</span>
        </div>
      </div>

      {primaryReason && (
        <div
          style={{
            marginTop: 10,
            padding: '6px 10px',
            background: '#faf5ff',
            border: '1px solid #ede9fe',
            borderRadius: 8,
            fontSize: '0.74rem',
            color: '#4b5563',
            lineHeight: 1.35,
          }}
        >
          <strong style={{ color: '#7c3aed' }}>Primary Driver:</strong> {primaryReason}
        </div>
      )}
    </div>
  );
}
