'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { CheckCircle2, ShieldAlert, SearchX, Copy, Check, Printer, Loader2 } from 'lucide-react';
import CertificateCanvas from '@/components/certificates/CertificateCanvas';
import { NexLabLogo } from '@/components/shared/NexLabLogo';
import styles from './page.module.css';

interface VerifyPayload {
  valid: boolean;
  status: 'active' | 'revoked' | 'not_found' | string;
  certificate_code?: string;
  recipient_name?: string;
  course_title?: string;
  course_slug?: string | null;
  track_type?: string | null;
  issued_at?: string | null;
  revoked_at?: string | null;
  revocation_reason?: string | null;
  issuer_name?: string;
  signatory_name?: string;
  signatory_title?: string;
  accent_color?: string;
  layout_style?: string;
  error?: string;
}

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const normalized = iso.replace(/\+00:00Z$/i, 'Z');
  const d = new Date(normalized);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
};

const safeDecode = (value?: string | null): string => {
  if (!value) return '';
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
};

export default function VerifyCertificatePage() {
  const { code } = useParams<{ code: string }>();
  const [data, setData] = useState<VerifyPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    document.title = 'Verify Certificate | NexLab';
    let cancelled = false;
    const rawCode = safeDecode(code).trim();
    if (!rawCode) {
      setData({ valid: false, status: 'not_found', error: 'No verification code provided.' });
      setLoading(false);
      return;
    }

    const apiBase = (process.env.NEXT_PUBLIC_API_URL || '/api').replace(/\/$/, '');
    const url = `${apiBase}/certificates/verify/${encodeURIComponent(rawCode)}`;

    fetch(url, { cache: 'no-store' })
      .then(async (res) => {
        const body = (await res.json().catch(() => ({}))) as VerifyPayload;
        if (!cancelled) {
          if (res.ok) {
          setData(body);
          if (body?.course_title) {
            document.title = `${body.course_title} Certificate | Verify | NexLab`;
          }
        }
          else setData({ valid: false, status: 'not_found', error: body.error || 'Certificate not found.' });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setData({ valid: false, status: 'not_found', error: 'Unable to verify certificate right now.' });
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [code]);

  const handleCopyLink = async () => {
    if (typeof window === 'undefined') return;
    try {
      await navigator.clipboard?.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard denial
    }
  };

  const accent = data?.accent_color || '#7c3aed';

  return (
    <main className={styles.page} style={{ padding: '20px 16px 32px' }}>
      <header
        className={styles.brandBar}
        style={{
          marginBottom: 16,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          padding: '10px 14px',
          borderRadius: 12,
          background: '#ffffff',
          border: '1px solid #e2e8f0',
        }}
      >
        <Link
          href="/"
          className={styles.brand}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 10, textDecoration: 'none' }}
        >
          <NexLabLogo size="md" />
        </Link>
        <span
          className={styles.brandTag}
          style={{
            padding: '4px 10px',
            borderRadius: 999,
            background: '#f5f3ff',
            color: '#6d28d9',
            border: '1px solid #ddd6fe',
            fontSize: 11.5,
            fontWeight: 700,
          }}
        >
          Credential Verification
        </span>
      </header>

      <section className={styles.card} aria-live="polite">
        <div className={styles.accentStrip} style={{ background: accent }} />

        {loading ? (
          <div className={styles.emptyState}>
            <Loader2 size={28} color="#7c3aed" className="spin" style={{ marginBottom: 12 }} />
            <p style={{ margin: 0, color: '#475569', fontWeight: 600 }}>Verifying credential authenticity…</p>
          </div>
        ) : !data || data.status === 'not_found' ? (
          <div className={styles.emptyState}>
            <SearchX size={36} color="#64748b" style={{ marginBottom: 12 }} />
            <div style={{ marginBottom: 10 }}>
              <span className={`${styles.statusBadge} ${styles.statusNotFound}`}>Not Found</span>
            </div>
            <h1 style={{ margin: '0 0 8px', fontSize: 22, fontWeight: 800, color: '#0f172a' }}>
              Certificate not found
            </h1>
            <p style={{ margin: '0 auto', maxWidth: 460, fontSize: 14, color: '#475569', lineHeight: 1.55 }}>
              {data?.error && data.error.toLowerCase() !== 'certificate not found.'
                ? data.error
                : `We couldn't find a credential matching "${safeDecode(code).trim()}". Double-check the ID on the certificate or contact the issuing organization.`}
            </p>
            <div className={styles.noPrint} style={{ marginTop: 22 }}>
              <Link href="/" className={styles.btnSecondary} style={{ textDecoration: 'none' }}>
                Return to NexLab
              </Link>
            </div>
          </div>
        ) : (
          <>
            <div className={styles.cardBody}>
              <div className={styles.statusRow}>
                {data.valid ? (
                  <span className={`${styles.statusBadge} ${styles.statusValid}`}>
                    <CheckCircle2 size={15} /> Verified Authentic
                  </span>
                ) : (
                  <span className={`${styles.statusBadge} ${styles.statusRevoked}`}>
                    <ShieldAlert size={15} /> Certificate Revoked
                  </span>
                )}
                <span className={styles.codeChip}>{data.certificate_code}</span>
              </div>

              <h1 style={{ margin: '10px 0 4px', fontSize: 20, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
                {data.course_title || 'Verified Credential'}
              </h1>
              <div style={{ margin: '12px 0 18px' }}>
                <CertificateCanvas
                  hideMonogram
                  variant={data.layout_style || 'executive_parchment'}
                  recipientName={data.recipient_name || 'Learner'}
                  courseTitle={data.course_title || 'Credential Track'}
                  certificateCode={data.certificate_code || 'NEXLAB-VERIFIED'}
                  issuedAt={data.issued_at || undefined}
                  issuerName={data.issuer_name || 'NexLab Academy'}
                  signatoryName={data.signatory_name || 'NexLab Academic Team'}
                  signatoryTitle={data.signatory_title || 'Director of Curriculum'}
                  revoked={!data.valid}
                />
              </div>

              {!data.valid && (
                <div className={styles.revokedBanner}>
                  {data.revoked_at
                    ? `This credential was revoked on ${fmtDate(data.revoked_at)}`
                    : 'This credential has been revoked'}
                  {data.revocation_reason ? ` — Reason: ${data.revocation_reason}` : '.'}
                </div>
              )}

              <div className={styles.detailsGrid}>
                <div>
                  <p className={styles.detailLabel}>Issued Date</p>
                  <p className={styles.detailValue}>{fmtDate(data.issued_at)}</p>
                </div>
                <div>
                  <p className={styles.detailLabel}>Issuing Organization</p>
                  <p className={styles.detailValue}>{data.issuer_name || 'NexLab'}</p>
                </div>
                <div>
                  <p className={styles.detailLabel}>Track Type</p>
                  <p className={styles.detailValue} style={{ textTransform: 'capitalize' }}>
                    {(data.track_type || 'course').replace(/_/g, ' ')}
                  </p>
                </div>
                <div>
                  <p className={styles.detailLabel}>Signatory</p>
                  <p className={styles.detailValue}>
                    {data.signatory_name || 'NexLab Academic Team'}
                    {data.signatory_title ? `, ${data.signatory_title}` : ''}
                  </p>
                </div>
              </div>
            </div>

            <footer className={`${styles.cardFooter} ${styles.noPrint}`}>
              <span style={{ fontSize: 12.5, color: '#64748b', fontWeight: 500 }}>
                Verified directly against the NexLab credential registry.
              </span>
              <div className={styles.btnGroup}>
                <button type="button" className={styles.btnSecondary} onClick={handleCopyLink}>
                  {copied ? <Check size={14} /> : <Copy size={14} />}
                  {copied ? 'Copied' : 'Copy link'}
                </button>
                <button type="button" className={styles.btnPrimary} onClick={() => window.print()}>
                  <Printer size={14} /> Print
                </button>
              </div>
            </footer>
          </>
        )}
      </section>

      <p className={`${styles.footerNote} ${styles.noPrint}`}>
        © {new Date().getFullYear()} NexLab. Public verification record.
      </p>
    </main>
  );
}
