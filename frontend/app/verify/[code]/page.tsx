'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { CheckCircle2, ShieldAlert, SearchX, Copy, Check, Printer, Loader2 } from 'lucide-react';
import CertificateCanvas from '@/components/certificates/CertificateCanvas';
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
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
};

export default function VerifyCertificatePage() {
  const { code } = useParams<{ code: string }>();
  const [data, setData] = useState<VerifyPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    document.title = 'Verify Certificate | NexLab';
    let cancelled = false;
    const rawCode = decodeURIComponent(code || '').trim();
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

  const handleCopyLink = () => {
    if (typeof window === 'undefined') return;
    void navigator.clipboard.writeText(window.location.href);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const accent = data?.accent_color || '#4f46e5';

  return (
    <main className={styles.page}>
      <header className={styles.brandBar}>
        <Link href="/" className={styles.brand}>
          <span className={styles.brandMark}>N</span>
          <span>NexLab</span>
        </Link>
        <span className={styles.brandTag}>Credential Verification</span>
      </header>

      <section className={styles.card} aria-live="polite">
        <div className={styles.accentStrip} style={{ background: accent }} />

        {loading ? (
          <div className={styles.emptyState}>
            <Loader2 size={28} color="#4f46e5" className="spin" style={{ marginBottom: 12 }} />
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
            <p style={{ margin: 0, fontSize: 14, color: '#475569' }}>
              {data?.error || 'We could not find a certificate matching this verification code.'}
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
                  variant={data.layout_style || 'executive_parchment'}
                  recipientName={data.recipient_name || 'Learner'}
                  courseTitle={data.course_title || 'Credential Track'}
                  certificateCode={data.certificate_code || 'NEXLAB-VERIFIED'}
                  issuedAt={data.issued_at || undefined}
                  issuerName={data.issuer_name || 'NexLab Academy'}
                  signatoryName={data.signatory_name || 'NexLab Academic Team'}
                  signatoryTitle={data.signatory_title || 'Director of Curriculum'}
                />
              </div>

              {!data.valid && (
                <div className={styles.revokedBanner}>
                  This credential was revoked on {fmtDate(data.revoked_at)}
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
