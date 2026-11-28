'use client';

import React from 'react';
import { resolveCertificateVariant, type CertificateVariantKey } from '@/lib/certificate-variants';

export interface CertificateCanvasProps {
  variant?: CertificateVariantKey | string | null;
  recipientName: string;
  courseTitle: string;
  certificateCode: string;
  issuedAt?: string | null;
  issuerName?: string | null;
  signatoryName?: string | null;
  signatoryTitle?: string | null;
  compact?: boolean;
}

export function formatCertificateDate(raw?: string | null): string {
  if (!raw) return 'Verified';
  try {
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return raw;
    return d.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
      timeZone: 'UTC',
    });
  } catch {
    return raw;
  }
}

export default function CertificateCanvas({
  variant = 'executive_parchment',
  recipientName,
  courseTitle,
  certificateCode,
  issuedAt,
  issuerName = 'NexLab',
  signatoryName = 'NexLab Academic Team',
  signatoryTitle = 'Director of Curriculum',
  compact = false,
}: CertificateCanvasProps) {
  const theme = resolveCertificateVariant(variant);
  const formattedDate = formatCertificateDate(issuedAt);
  const safeIssuer = (issuerName || 'NexLab').toUpperCase();
  const isSwiss = variant === 'minimalist_swiss';

  return (
    <div
      style={{
        background: theme.sheetBg,
        border: `2px solid ${theme.outerBorder}`,
        borderRadius: 10,
        padding: compact ? 8 : 11,
        boxShadow: theme.isDark
          ? '0 18px 44px rgba(2, 6, 23, 0.45)'
          : '0 12px 32px rgba(15, 23, 42, 0.10)',
      }}
    >
      <div
        style={{
          border: `1.5px solid ${theme.innerBorder}`,
          borderRadius: 6,
          padding: compact ? '20px 24px' : '30px 38px 26px',
          background: theme.innerBg,
          textAlign: 'center',
          position: 'relative',
          color: theme.textPrimary,
        }}
      >
        {/* Top brand & verified credential pill */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: compact ? 14 : 22,
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
            <div
              style={{
                width: compact ? 24 : 30,
                height: compact ? 24 : 30,
                borderRadius: 7,
                background: theme.isDark ? theme.gold : theme.accent,
                color: theme.isDark ? '#0f172a' : '#ffffff',
                fontWeight: 800,
                fontSize: compact ? 12 : 14,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              N
            </div>
            <span
              style={{
                fontWeight: 800,
                letterSpacing: '0.14em',
                fontSize: compact ? 10 : 12,
                color: theme.textPrimary,
              }}
            >
              {safeIssuer}
            </span>
          </div>
          <span
            style={{
              fontSize: compact ? 9 : 10,
              fontWeight: 700,
              letterSpacing: '0.1em',
              padding: '4px 10px',
              borderRadius: 999,
              border: `1px solid ${theme.badgeBorder}`,
              background: theme.badgeBg,
              color: theme.badgeText,
            }}
          >
            VERIFIED CREDENTIAL
          </span>
        </div>

        {/* Eyebrow & Main Title */}
        <div
          style={{
            fontSize: compact ? 9 : 11,
            fontWeight: 700,
            letterSpacing: '0.2em',
            color: theme.gold,
            marginBottom: 6,
          }}
        >
          OFFICIAL RECOGNITION
        </div>
        <h3
          style={{
            fontFamily: isSwiss ? "'Space Grotesk', 'Inter', -apple-system, sans-serif" : 'Georgia, "Times New Roman", serif',
            fontSize: compact ? 20 : 29,
            fontWeight: 700,
            color: theme.textPrimary,
            margin: '0 0 10px',
            lineHeight: 1.15,
          }}
        >
          Certificate of Completion
        </h3>

        <p style={{ fontSize: compact ? 11 : 12.5, color: theme.textMuted, margin: '0 0 8px' }}>
          This credential is proudly awarded to
        </p>

        {/* Recipient Name */}
        <div
          style={{
            fontFamily: isSwiss ? "'Space Grotesk', 'Inter', -apple-system, sans-serif" : 'Georgia, "Times New Roman", serif',
            fontStyle: isSwiss ? 'normal' : 'italic',
            fontSize: compact ? 20 : 27,
            fontWeight: 700,
            color: theme.accent,
            borderBottom: `1.5px solid ${theme.gold}`,
            display: 'inline-block',
            padding: '2px 26px 6px',
            marginBottom: compact ? 10 : 14,
          }}
        >
          {recipientName || 'Learner'}
        </div>

        <p style={{ fontSize: compact ? 11 : 12.5, color: theme.textMuted, margin: '0 0 6px' }}>
          for successfully completing all required modules and assessments in
        </p>
        <div
          style={{
            fontFamily: isSwiss ? "'Space Grotesk', 'Inter', -apple-system, sans-serif" : 'Georgia, "Times New Roman", serif',
            fontSize: compact ? 15 : 19,
            fontWeight: 700,
            color: theme.textPrimary,
            marginBottom: compact ? 14 : 22,
          }}
        >
          {courseTitle}
        </div>

        {/* Footer: Signatory, Official Seal, Credential ID */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            borderTop: `1px solid ${theme.divider}`,
            paddingTop: compact ? 12 : 18,
            gap: 12,
          }}
        >
          <div style={{ textAlign: 'left', flex: 1 }}>
            <div
              style={{
                fontFamily: isSwiss ? "'Space Grotesk', 'Inter', -apple-system, sans-serif" : 'Georgia, "Times New Roman", serif',
                fontStyle: isSwiss ? 'normal' : 'italic',
                fontSize: compact ? 12 : 14.5,
                color: theme.textPrimary,
                borderBottom: `1px solid ${theme.divider}`,
                paddingBottom: 3,
                marginBottom: 4,
              }}
            >
              {signatoryName || 'NexLab Academic Team'}
            </div>
            <div style={{ fontSize: compact ? 9.5 : 10.5, color: theme.textMuted }}>
              {signatoryTitle || 'Director of Curriculum'}
            </div>
          </div>

          <div
            style={{
              width: compact ? 48 : 62,
              height: compact ? 48 : 62,
              borderRadius: '50%',
              border: `2px solid ${theme.sealBorder}`,
              background: theme.sealBg,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: compact ? 7.5 : 8.5,
              fontWeight: 800,
              letterSpacing: '0.07em',
              color: theme.sealText,
              flexShrink: 0,
            }}
          >
            <span>OFFICIAL</span>
            <span style={{ fontSize: compact ? 11 : 13, lineHeight: 1.1 }}>✓</span>
            <span>VERIFIED</span>
          </div>

          <div style={{ textAlign: 'right', flex: 1 }}>
            <div
              style={{
                fontSize: compact ? 8.5 : 9.5,
                letterSpacing: '0.08em',
                color: theme.textMuted,
                marginBottom: 2,
              }}
            >
              CREDENTIAL ID
            </div>
            <div
              style={{
                fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                fontSize: compact ? 10 : 11.5,
                fontWeight: 700,
                color: theme.textPrimary,
              }}
            >
              {certificateCode}
            </div>
            <div style={{ fontSize: compact ? 9.5 : 10.5, color: theme.textMuted, marginTop: 2 }}>
              Issued {formattedDate}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
