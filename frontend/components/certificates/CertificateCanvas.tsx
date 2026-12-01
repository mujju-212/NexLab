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
  revoked?: boolean;
  hideMonogram?: boolean;
}

export function formatCertificateDate(raw?: string | null): string {
  if (!raw) return 'Verified';
  try {
    const normalized = raw.replace(/\+00:00Z$/i, 'Z');
    const d = new Date(normalized);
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
  revoked = false,
  hideMonogram = false,
}: CertificateCanvasProps) {
  const theme = resolveCertificateVariant(variant);
  const formattedDate = formatCertificateDate(issuedAt);
  const safeIssuer = (issuerName || 'NexLab').toUpperCase();
  const isSwiss = variant === 'minimalist_swiss';

  return (
    <div
      style={{
        background: theme.sheetBg,
        border: `1px solid ${theme.isDark ? theme.outerBorder : 'rgba(15, 23, 42, 0.14)'}`,
        borderRadius: 12,
        padding: compact ? 6 : 8,
        boxShadow: theme.isDark
          ? '0 14px 36px rgba(2, 6, 23, 0.36)'
          : '0 8px 24px rgba(15, 23, 42, 0.06)',
      }}
    >
      <style>{`
        .nex-cert-pill,
        .nex-cert-code {
          white-space: nowrap;
        }
        @media (max-width: 600px) {
          .nex-cert-inner {
            padding: 16px 14px 14px !important;
          }
          /* world-class cert mobile divider */
        .nex-cert-footer { border-top: none !important; padding-top: 8px !important; }
        .nex-cert-footer {
            flex-direction: column !important;
            align-items: center !important;
            text-align: center !important;
            gap: 10px !important;
            padding-top: 12px !important;
          }
          .nex-cert-footer-col {
            text-align: center !important;
            width: 100%;
          }
        }
        @media (max-width: 420px) {
          .nex-cert-pill {
            padding: 3px 8px !important;
            letter-spacing: 0.06em !important;
            font-size: 8.5px !important;
          }
        }
      `}</style>
      <div
        className="nex-cert-inner"
        style={{
          border: `1.5px solid ${theme.innerBorder}`,
          borderRadius: 6,
          padding: compact ? '16px 20px' : '20px 28px 18px',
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
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: compact ? 14 : 22,
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
            {!hideMonogram && (
              <img
                src="/logo-mark.png"
                alt="NexLab"
                style={{
                  width: compact ? 24 : 30,
                  height: compact ? 24 : 30,
                  objectFit: 'contain',
                  flexShrink: 0,
                  display: 'block',
                }}
              />
            )}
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
            className="nex-cert-pill"
            style={{
              fontSize: compact ? 9 : 10,
              fontWeight: 700,
              letterSpacing: '0.1em',
              padding: '4px 10px',
              borderRadius: 999,
              border: revoked ? '1px solid #fca5a5' : `1px solid ${theme.badgeBorder}`,
              background: revoked ? '#fef2f2' : theme.badgeBg,
              color: revoked ? '#b91c1c' : theme.badgeText,
              whiteSpace: 'nowrap',
            }}
          >
            {revoked ? 'REVOKED' : 'VERIFIED CREDENTIAL'}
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
            marginBottom: compact ? 14 : 16,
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
          className="nex-cert-footer"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            borderTop: `1px solid ${theme.divider}`,
            paddingTop: compact ? 12 : 18,
            gap: 12,
          }}
        >
          <div className="nex-cert-footer-col" style={{ textAlign: 'left', flex: 1 }}>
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
              width: compact ? 48 : 58,
              height: compact ? 48 : 58,
              borderRadius: '50%',
              border: revoked ? '2px solid #dc2626' : `2px solid ${theme.sealBorder}`,
              background: revoked ? '#fef2f2' : theme.sealBg,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: compact ? 6.5 : 7.5,
              lineHeight: 1.08,
              fontWeight: 800,
              letterSpacing: '0.05em',
              color: revoked ? '#b91c1c' : theme.sealText,
              flexShrink: 0,
            }}
          >
            {revoked ? (
              <>
                <span>OFFICIAL</span>
                <span style={{ fontSize: compact ? 11 : 13, lineHeight: 1.1 }}>✕</span>
                <span>REVOKED</span>
              </>
            ) : (
              <>
                <span>OFFICIAL</span>
                <span style={{ fontSize: compact ? 11 : 13, lineHeight: 1.1 }}>✓</span>
                <span>VERIFIED</span>
              </>
            )}
          </div>

          <div className="nex-cert-footer-col" style={{ textAlign: 'right', flex: 1 }}>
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
              className="nex-cert-code"
              style={{
                fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                fontSize: compact ? 10 : 11.5,
                fontWeight: 700,
                color: theme.textPrimary,
                whiteSpace: 'nowrap',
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
