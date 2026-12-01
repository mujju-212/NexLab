'use client';
const safeUrl = (value: string): string => {
  const url = (value || '').trim();
  if (!url) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

import { useEffect, useState } from 'react';
import StudentShell from '@/components/layout/StudentShell';
import { studentService } from '@/services/student.service';
import { platformUserService, type PlatformCoursesAnalytics, type PlatformCourseItem } from '@/services/platform-user.service';
import { practiceExtraService } from '@/services/practice-extra.service';
import type { SectionSubject } from '@/types';
import {
  Loader2,
  Download,
  ExternalLink,
  ShieldCheck,
  Award,
  BookOpen,
  CheckCircle2,
  Copy,
  FlaskConical,
  ScrollText,
  Zap,
  Target,
  Trophy,
  Calendar,
  Check,
} from 'lucide-react';
import styles from './page.module.css';

interface HistoryRow {
  experiment_id: string;
  experiment_title: string;
  subject_name?: string;
  subject_code?: string;
  concept_tags: string[];
  last_attempt: string | null;
  total_attempts: number;
  best_tests_passed: number | null;
  tests_total: number | null;
  grade: number | null;
}

const gradeLetter = (pct: number) => (pct >= 90 ? 'A+' : pct >= 80 ? 'A' : pct >= 70 ? 'B' : pct >= 50 ? 'C' : 'F');

const fmtDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—';

export default function CertificatesPage() {
  const [activeTab, setActiveTab] = useState<'academic' | 'platform'>('academic');
  const [historyRows, setHistoryRows] = useState<HistoryRow[]>([]);
  const [subjects, setSubjects] = useState<SectionSubject[]>([]);
  const [coursesAnalytics, setCoursesAnalytics] = useState<PlatformCoursesAnalytics | null>(null);
  const [studyPlans, setStudyPlans] = useState<Array<{
    id: string;
    slug: string;
    title: string;
    difficulty_mix: string;
    total_problems: number;
    completed: boolean;
  }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Lab record download state
  const [recordSubject, setRecordSubject] = useState('');
  const [recordBusy, setRecordBusy] = useState(false);
  const [recordMsg, setRecordMsg] = useState('');
  const [recordUrl, setRecordUrl] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [downloadingSlug, setDownloadingSlug] = useState<string | null>(null);

  useEffect(() => {
    Promise.allSettled([
      studentService.getHistory(),
      studentService.getSubjects(),
      platformUserService.getCoursesAnalytics(),
      practiceExtraService.getPlans(),
    ])
      .then(([hRes, sRes, cRes, pRes]) => {
        const failed: string[] = [];
        if (hRes.status === 'fulfilled') {
          setHistoryRows((hRes.value as HistoryRow[]).filter(r => r.grade != null));
        } else {
          failed.push('lab history');
        }
        if (sRes.status === 'fulfilled') {
          setSubjects(sRes.value);
        } else {
          failed.push('subjects');
        }
        if (cRes.status === 'fulfilled') {
          setCoursesAnalytics(cRes.value);
        } else {
          failed.push('course certificates');
        }
        if (pRes.status === 'fulfilled') {
          setStudyPlans(((pRes.value as any)?.plans || []) as any[]);
        } else {
          failed.push('study plans');
        }
        if (failed.length > 0) {
          setError(`Some records could not be loaded (${failed.join(', ')}). Refresh to retry.`);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const downloadRecord = async () => {
    if (!recordSubject) return;
    setRecordBusy(true);
    setRecordMsg('');
    setRecordUrl(null);
    try {
      const url = safeUrl(await studentService.getLabRecordUrl(recordSubject));
      if (!url) {
        setRecordMsg('Could not generate a valid lab record URL. Please try again.');
        return;
      }
      setRecordUrl(url);
      const popup = window.open(url, '_blank', 'noopener,noreferrer');
      if (!popup || popup.closed || typeof popup.closed === 'undefined') {
        setRecordMsg('Popup blocked by browser — use the direct link below to open or download your lab record PDF.');
      } else {
        setRecordMsg('Lab record PDF generated — opened in a new tab.');
      }
    } catch (e) {
      setRecordMsg(e instanceof Error ? e.message : 'Failed to generate lab record');
    } finally {
      setRecordBusy(false);
    }
  };

  const copyCredential = async (id: string) => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(id);
      } else {
        throw new Error('Clipboard API unavailable');
      }
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      try {
        const ta = document.createElement('textarea');
        ta.value = id;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        setCopiedId(id);
        setTimeout(() => setCopiedId(null), 2000);
      } catch {
        setRecordMsg('Could not copy credential ID to clipboard.');
      }
    }
  };

  const earnedCerts = coursesAnalytics?.certificates || [];
  const completedPlans = studyPlans.filter(p => p.completed);
  const totalPlatformCerts = earnedCerts.length + completedPlans.length;
  const inProgressCourses = (coursesAnalytics?.courses || []).filter(c => c.completion_pct > 0 && !c.cert_eligible);

  if (loading) {
    return (
      <StudentShell activePage="Certificates & Records" title="Certificates & Records" subtitle="Accredited academic records and verified platform credentials">
        <div className={styles.loadingBox}><Loader2 size={22} className={styles.spinner} /> Loading verified records…</div>
      </StudentShell>
    );
  }

  return (
    <StudentShell activePage="Certificates & Records" title="Certificates & Records" subtitle="Accredited academic records and verified platform credentials">
      {error && <div role="alert" className={styles.errorBox}>{error}</div>}

      {/* Dual Tab Switcher */}
      <div className={styles.tabs}>
        <button
          className={`${styles.tab} ${activeTab === 'academic' ? styles.tabActive : ''}`}
          onClick={() => setActiveTab('academic')}
        >
          <BookOpen size={16} />
          <span>Academic Lab Records ({historyRows.length})</span>
        </button>
        <button
          className={`${styles.tab} ${activeTab === 'platform' ? styles.tabActive : ''}`}
          onClick={() => setActiveTab('platform')}
        >
          <Award size={16} />
          <span>Platform Skill Certifications ({totalPlatformCerts})</span>
        </button>
      </div>

      {/* ═══════════════════════════════════════════════════════════════════════ */}
      {/* TAB 1: ACADEMIC LAB RECORDS (ACCREDITED)                                 */}
      {/* ═══════════════════════════════════════════════════════════════════════ */}
      {activeTab === 'academic' && (
        <>
          <div className={styles.accreditationBanner}>
            <div className={styles.accreditationLeft}>
              <div className={styles.accreditationIcon}>
                <ShieldCheck size={24} />
              </div>
              <div>
                <h4 className={styles.accreditationTitle}>Accredited Institutional Lab Records</h4>
                <p className={styles.accreditationSub}>
                  Official coursework records verified by institutional faculty and automated code execution test suites.
                  Complies with laboratory record-sheet archiving guidelines.
                </p>
              </div>
            </div>
          </div>

          {/* Consolidated Lab Record PDF Generation */}
          <div className={styles.recordCard}>
            <h3 className={styles.recordTitle}>Consolidated Subject Lab Record</h3>
            <p className={styles.recordSub}>
              Generate and download the official, faculty-attested PDF record book containing all completed experiments, test outputs, and final grades for your enrolled laboratory courses.
            </p>
            <div className={styles.recordRow}>
              <select
                className={styles.recordSelect}
                value={recordSubject}
                onChange={e => setRecordSubject(e.target.value)}
              >
                <option value="">Select an enrolled laboratory subject…</option>
                {subjects.map(s => (
                  <option key={s.section_subject_id} value={s.subject_id}>
                    {s.subject_name} ({s.subject_code})
                  </option>
                ))}
              </select>
              <button
                className={styles.downloadBtn}
                onClick={downloadRecord}
                disabled={!recordSubject || recordBusy}
                style={{ flex: 'none', padding: '11px 22px' }}
              >
                {recordBusy ? <Loader2 size={16} className={styles.spinner} /> : <Download size={16} style={{ display: 'inline', marginRight: 6 }} />}
                Generate Official Record PDF
              </button>
            </div>
            {recordMsg && <p className={styles.recordMsg}>{recordMsg}</p>}
            {recordUrl && (
              <p style={{ marginTop: 8, fontSize: 13 }}>
                <a
                  href={recordUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  download
                  style={{ color: 'var(--primary)', fontWeight: 600, textDecoration: 'underline' }}
                >
                  Open / Download Lab Record PDF
                </a>
              </p>
            )}
          </div>

          {/* Verified Receipts Ledger */}
          <div className={styles.ledgerCard}>
            <div className={styles.ledgerHeader}>
              <h4 className={styles.ledgerTitle}>Verified Experiment Receipts ({historyRows.length})</h4>
              <span style={{ fontSize: 12, color: 'var(--ink-500)', fontWeight: 600 }}>Tamper-evident grading log</span>
            </div>
            {historyRows.length === 0 ? (
              <div className={styles.emptyState}>
                <div style={{ display: 'flex', justifyContent: 'center', color: '#7c3aed' }}>
                  <FlaskConical size={42} />
                </div>
                <h3>No graded experiments yet</h3>
                <p>Complete lab sessions and obtain teacher grades to generate verified experiment receipts.</p>
              </div>
            ) : (
              <div className={styles.ledgerScroll}>
              <table className={styles.ledgerTable}>
                <thead>
                  <tr>
                    <th>Experiment Title</th>
                    <th>Test Suites</th>
                    <th>Evaluated Grade</th>
                    <th>Completion Date</th>
                    <th>Verification Seal</th>
                  </tr>
                </thead>
                <tbody>
                  {historyRows.map(row => {
                    const pct = Math.round(row.grade ?? 0);
                    return (
                      <tr key={row.experiment_id}>
                        <td>
                          <strong>{row.experiment_title}</strong>
                          {row.concept_tags && row.concept_tags.length > 0 && (
                            <div style={{ fontSize: 11, color: 'var(--ink-400)', marginTop: 2 }}>
                              {row.concept_tags.slice(0, 3).join(' • ')}
                            </div>
                          )}
                        </td>
                        <td>
                          {row.best_tests_passed != null && row.tests_total ? (
                            <span style={{ color: row.best_tests_passed === row.tests_total ? '#16a34a' : '#d97706', fontWeight: 600 }}>
                              {row.best_tests_passed} / {row.tests_total} passed
                            </span>
                          ) : (
                            <span style={{ color: '#64748b' }}>Assessed</span>
                          )}
                        </td>
                        <td>
                          <span style={{ fontWeight: 700, marginRight: 8 }}>{pct}/100</span>
                          <span className={styles.gradeBadge}>{gradeLetter(pct)}</span>
                        </td>
                        <td style={{ color: '#64748b', fontSize: 12.5 }}>
                          {fmtDate(row.last_attempt)}
                        </td>
                        <td>
                          <span className={styles.statusBadge} style={{ background: 'rgba(34,197,94,.1)', color: '#16a34a' }}>
                            <CheckCircle2 size={12} /> OFFICIAL ATTESTED
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </>
      )}

      {/* ═══════════════════════════════════════════════════════════════════════ */}
      {/* TAB 2: PLATFORM SKILL CERTIFICATIONS                                   */}
      {/* ═══════════════════════════════════════════════════════════════════════ */}
      {activeTab === 'platform' && (
        <>
          <div className={styles.accreditationBanner}>
            <div className={styles.accreditationLeft}>
              <div className={styles.accreditationIcon} style={{ color: '#d97706' }}>
                <Award size={24} />
              </div>
              <div>
                <h4 className={styles.accreditationTitle}>Competitive Platform Certifications</h4>
                <p className={styles.accreditationSub}>
                  Credentials issued upon 100% completion of curated learning paths and problem sets.
                  Verified credentials can be linked to portfolios, GitHub, or LinkedIn profiles.
                </p>
              </div>
            </div>
          </div>

          {/* Quick Summary Numbers */}
          <div className={styles.summaryBanner}>
            <div className={styles.summaryCard}>
              <div className={styles.summaryIcon} style={{ color: '#7c3aed' }}><ScrollText size={24} /></div>
              <div>
                <p className={styles.summaryNum}>{totalPlatformCerts}</p>
                <p className={styles.summaryLabel}>Certificates Earned</p>
              </div>
            </div>
            <div className={styles.summaryCard}>
              <div className={styles.summaryIcon} style={{ color: '#f59e0b' }}><Zap size={24} /></div>
              <div>
                <p className={styles.summaryNum}>{coursesAnalytics?.total_course_xp?.toLocaleString() || 0}</p>
                <p className={styles.summaryLabel}>Course XP Mastered</p>
              </div>
            </div>
            <div className={styles.summaryCard}>
              <div className={styles.summaryIcon} style={{ color: '#10b981' }}><Target size={24} /></div>
              <div>
                <p className={styles.summaryNum}>{coursesAnalytics?.total_exercises_solved || 0}</p>
                <p className={styles.summaryLabel}>Exercises Cracked</p>
              </div>
            </div>
            <div className={styles.summaryCard}>
              <div className={styles.summaryIcon} style={{ color: '#7c3aed' }}><BookOpen size={24} /></div>
              <div>
                <p className={styles.summaryNum}>{coursesAnalytics?.completed_courses || 0} / {coursesAnalytics?.total_courses || 0}</p>
                <p className={styles.summaryLabel}>Catalog Tracks Finished</p>
              </div>
            </div>
          </div>

          {/* Earned Certificates Grid */}
          <h4 style={{ fontSize: 16, fontWeight: 700, color: 'var(--ink-800)', marginBottom: 14 }}>
            Earned Competency Certificates ({totalPlatformCerts})
          </h4>

          {totalPlatformCerts === 0 ? (
            <div className={styles.emptyState}>
              <div style={{ display: 'flex', justifyContent: 'center', color: '#f59e0b' }}>
                <Trophy size={44} />
              </div>
              <h3>No platform certificates earned yet</h3>
              <p>Complete all exercises in any track or practice study plan to unlock verified certificates.</p>
            </div>
          ) : (
            <div className={styles.certGrid}>
              {/* Platform Course Certificates */}
              {earnedCerts.map(cert => (
                <div key={cert.certificate_id} className={styles.certCard}>
                  <div className={styles.certBanner} style={{ background: 'linear-gradient(135deg, #5b21b6, #7c3aed)' }}>
                    <div className={styles.certSeal}><Award size={36} /></div>
                    <p className={styles.certTitle}>NexLab Verified Credential</p>
                    <p className={styles.certSub}>Open Competency Certification</p>
                  </div>
                  <div className={styles.certBody}>
                    <p className={styles.certExp}>{cert.course_title}</p>
                    <div className={styles.credId}>ID: {cert.certificate_id}</div>
                    <div className={styles.certMeta}>
                      <span><Calendar size={13} /> Issued: {fmtDate(cert.completed_at)}</span>
                      <span><Check size={13} /> 100% Solved</span>
                    </div>
                    <div className={styles.certActions}>
                      <button
                        className={styles.downloadBtn}
                        onClick={() => {
                          const target = `/student/courses/${encodeURIComponent(cert.course_slug)}`;
                          const w = window.open(target, '_blank', 'noopener,noreferrer');
                          if (!w || w.closed) window.location.assign(target);
                        }}
                      >
                        <ExternalLink size={13} style={{ display: 'inline', marginRight: 4 }} /> View Track
                      </button>
                      <button
                        className={styles.shareBtn}
                        onClick={() => copyCredential(cert.certificate_id)}
                        title="Copy Credential ID"
                      >
                        <Copy size={13} style={{ display: 'inline', marginRight: 4 }} />
                        {copiedId === cert.certificate_id ? 'Copied!' : 'Copy ID'}
                      </button>
                    </div>
                  </div>
                </div>
              ))}

              {/* Study Plan Completion Certificates */}
              {completedPlans.map(plan => (
                <div key={plan.id} className={styles.certCard}>
                  <div className={styles.certBanner} style={{ background: 'linear-gradient(135deg, #5b21b6, #7c3aed)' }}>
                    <div className={styles.certSeal}><Award size={36} /></div>
                    <p className={styles.certTitle}>NexLab Study Plan Credential</p>
                    <p className={styles.certSub}>Practice Curriculum Certification</p>
                  </div>
                  <div className={styles.certBody}>
                    <p className={styles.certExp}>{plan.title}</p>
                    <div className={styles.credId}>PLAN: {plan.slug.toUpperCase()}</div>
                    <div className={styles.certMeta}>
                      <span><Target size={13} /> {plan.total_problems} Problems Solved</span>
                      <span><Check size={13} /> 100% Completed</span>
                    </div>
                    <div className={styles.certActions}>
                      <button
                        className={styles.downloadBtn}
                        disabled={downloadingSlug === plan.slug}
                        onClick={async () => {
                          setDownloadingSlug(plan.slug);
                          setError('');
                          try {
                            await practiceExtraService.downloadCertificate(plan.slug);
                          } catch (e) {
                            setError(e instanceof Error ? e.message : 'Failed to download certificate PDF.');
                          } finally {
                            setDownloadingSlug(null);
                          }
                        }}
                        title="Download official Certificate PDF"
                      >
                        {downloadingSlug === plan.slug
                          ? <Loader2 size={13} className={styles.spinner} style={{ display: 'inline', marginRight: 4 }} />
                          : <Download size={13} style={{ display: 'inline', marginRight: 4 }} />}
                        {downloadingSlug === plan.slug ? 'Downloading…' : 'Download PDF'}
                      </button>
                      <button
                        className={styles.shareBtn}
                        onClick={() => copyCredential(plan.slug)}
                        title="Copy Plan Identifier"
                      >
                        <Copy size={13} style={{ display: 'inline', marginRight: 4 }} />
                        {copiedId === plan.slug ? 'Copied!' : 'Copy ID'}
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* In-Progress Course Tracks */}
          {inProgressCourses.length > 0 && (
            <div className={styles.ledgerCard} style={{ marginTop: 32 }}>
              <div className={styles.ledgerHeader}>
                <h4 className={styles.ledgerTitle}>In-Progress Course Tracks</h4>
                <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Towards Certificate Eligibility</span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16 }}>
                {inProgressCourses.map((c: PlatformCourseItem) => (
                  <div
                    key={c.id}
                    style={{
                      background: 'rgba(255,255,255,.9)',
                      border: '1px solid var(--border-default)',
                      borderRadius: 14,
                      padding: '16px 18px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 6 }}>
                      <strong style={{ fontSize: 14, color: '#1e293b' }}>{c.title}</strong>
                      <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 999, background: 'var(--surface-muted)', color: 'var(--ink-600)' }}>
                        {c.difficulty}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#64748b', marginTop: 10 }}>
                      <span>{c.solved_count} of {c.exercise_count} solved</span>
                      <strong style={{ color: 'var(--primary)' }}>{c.completion_pct}%</strong>
                    </div>
                    <div className={styles.progressBar}>
                      <div className={styles.progressFill} style={{ width: `${c.completion_pct}%` }} />
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10 }}>
                      <span style={{ fontSize: 12, color: '#94a3b8' }}>+{c.xp_earned} XP</span>
                      <button
                        className={styles.shareBtn}
                        style={{ padding: '6px 12px', fontSize: 12 }}
                        onClick={() => {
                          const target = `/student/courses/${encodeURIComponent(c.slug)}`;
                          const w = window.open(target, '_blank', 'noopener,noreferrer');
                          if (!w || w.closed) window.location.assign(target);
                        }}
                      >
                        Continue →
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </StudentShell>
  );
}
