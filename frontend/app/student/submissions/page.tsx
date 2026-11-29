'use client';

import { Fragment, useEffect, useState } from 'react';
import Link from 'next/link';
import StudentShell from '@/components/layout/StudentShell';
import {
  studentService,
  type StudentHistoryRow,
  type StudentExperimentFeedback,
  type InlineCommentItem,
} from '@/services/student.service';
import { Loader2, MessageSquare, ChevronDown, ChevronUp, Code2, ExternalLink } from 'lucide-react';
import styles from './page.module.css';

const fmtDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—';

export default function SubmissionsPage() {
  const [rows, setRows] = useState<StudentHistoryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detailMap, setDetailMap] = useState<Record<string, StudentExperimentFeedback>>({});
  const [detailLoading, setDetailLoading] = useState<string | null>(null);

  useEffect(() => {
    studentService.getHistory()
      .then(h => setRows([...h].sort((a, b) =>
        (b.last_attempt || '').localeCompare(a.last_attempt || ''))))
      .catch(e => setError(e instanceof Error ? e.message : 'Failed to load submissions'))
      .finally(() => setLoading(false));
  }, []);

  const toggleDetail = async (expId: string) => {
    if (expandedId === expId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(expId);
    if (!detailMap[expId]) {
      setDetailLoading(expId);
      try {
        const fb = await studentService.getExperimentFeedback(expId);
        setDetailMap(prev => ({ ...prev, [expId]: fb }));
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not load grade breakdown');
      } finally {
        setDetailLoading(null);
      }
    }
  };

  if (loading) {
    return (
      <StudentShell activePage="Submission" title="My Submissions" subtitle="Track your experiment submissions, rubric grades, and instructor feedback">
        <div className={styles.loadingBox}><Loader2 size={20} className={styles.spinner} /> Loading submissions…</div>
      </StudentShell>
    );
  }

  const graded = rows.filter(r => r.grade != null);
  const withFeedback = rows.filter(r => r.has_feedback);
  const avg = graded.length > 0
    ? Math.round(graded.reduce((a, b) => a + (b.grade || 0), 0) / graded.length)
    : 0;

  return (
    <StudentShell activePage="Submission" title="My Submissions" subtitle="Track your experiment submissions, rubric grades, and instructor feedback">
      {error && <div className={styles.errorBox}>⚠️ {error}</div>}

      {/* Summary Row */}
      <div className={styles.summaryRow}>
        {[
          { label: 'Experiments Attempted', value: rows.length, color: '#9333ea' },
          { label: 'Graded',                value: graded.length, color: '#22c55e' },
          { label: 'With Feedback',         value: withFeedback.length, color: '#7c3aed' },
          { label: 'Average Grade',         value: graded.length > 0 ? `${avg}%` : '—', color: '#ec4899' },
        ].map(s => (
          <div key={s.label} className={styles.summaryCard}>
            <p className={styles.summaryLabel}>{s.label}</p>
            <p className={styles.summaryValue} style={{ color: s.color }}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Submissions List */}
      {rows.length === 0 && !error ? (
        <div className={styles.loadingBox}>No submissions yet — complete a pre-lab assignment or live lab session to see it here.</div>
      ) : (
        <div className={styles.subList}>
          {rows.map(s => {
            const isOpen = expandedId === s.experiment_id;
            const detail = detailMap[s.experiment_id];
            const isLoadingDetail = detailLoading === s.experiment_id;
            return (
              <div key={s.experiment_id} className={styles.subCard}>
                <div className={styles.subTop}>
                  <div>
                    <p className={styles.subId}>
                      {s.total_attempts} attempt{s.total_attempts === 1 ? '' : 's'} · Last: {fmtDate(s.last_attempt)}
                    </p>
                    <h3 className={styles.subTitle}>{s.experiment_title}</h3>
                    <p className={styles.subDate}>
                      Best test run: {s.best_tests_passed != null && s.tests_total
                        ? `${s.best_tests_passed}/${s.tests_total} test cases passed`
                        : '—'}
                    </p>
                    {(s.manual_feedback || (s.inline_comment_count ?? 0) > 0 || s.manual_grade != null) && (
                      <div className={styles.badgeRow}>
                        {s.manual_grade != null && (
                          <span className={styles.fbBadge}>Manual Grade: {Math.round(s.manual_grade)}%</span>
                        )}
                        {s.manual_feedback && (
                          <span className={styles.fbBadge}>
                            <MessageSquare size={12} /> Instructor Feedback
                          </span>
                        )}
                        {(s.inline_comment_count ?? 0) > 0 && (
                          <span className={styles.commentBadge}>
                            <Code2 size={12} /> {s.inline_comment_count} Inline Comment{s.inline_comment_count === 1 ? '' : 's'}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                  <div className={styles.subRight}>
                    {s.grade != null ? (
                      <div
                        className={styles.scoreCircle}
                        style={{
                          background: s.grade >= 90
                            ? 'linear-gradient(135deg,#22c55e,#16a34a)'
                            : s.grade >= 75
                            ? 'linear-gradient(135deg,#9333ea,#7c3aed)'
                            : 'linear-gradient(135deg,#f59e0b,#f2994a)',
                        }}
                      >
                        {Math.round(s.grade)}
                      </div>
                    ) : (
                      <div className={styles.pendingBadge}>⏳ Pending</div>
                    )}
                  </div>
                </div>

                {/* Inline preview of instructor manual feedback */}
                {s.manual_feedback && !isOpen && (
                  <div className={styles.feedback}>
                    <p className={styles.feedbackLabel}>Instructor Feedback</p>
                    <p className={styles.feedbackText}>{s.manual_feedback}</p>
                  </div>
                )}

                <div className={styles.subFooter}>
                  <div className={styles.tagsGroup}>
                    {(s.concept_tags || []).map(t => (
                      <span key={t} className={styles.fileTag}>🏷 {t}</span>
                    ))}
                  </div>
                  <div className={styles.subActions}>
                    <Link href={`/student/pre-lab/${s.experiment_id}`} className={styles.viewBtn} style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <ExternalLink size={13} /> Open Pre-Lab
                    </Link>
                    <button
                      type="button"
                      className={styles.reportBtn}
                      onClick={() => toggleDetail(s.experiment_id)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                    >
                      {isOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                      <span>{isOpen ? 'Hide Feedback' : 'View Grade & Feedback'}</span>
                    </button>
                  </div>
                </div>

                {/* Expanded Rubric Breakdown, Manual Feedback & Line-Anchored Inline Comments */}
                {isOpen && (
                  <div className={styles.detailPanel}>
                    {isLoadingDetail ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#64748b', fontSize: 13 }}>
                        <Loader2 size={16} className={styles.spinner} /> Loading grade breakdown and inline comments…
                      </div>
                    ) : detail ? (
                      <>
                        {detail.grade ? (
                          <>
                            <div className={styles.rubricMeta}>
                              <strong>Rubric Breakdown</strong>
                              {detail.grade.provisional && (
                                <span className={styles.commentBadge}>Provisional — some rubric components not yet graded</span>
                              )}
                              {(detail.grade.hint_deduction ?? 0) > 0 && (
                                <span style={{ color: '#b91c1c', fontWeight: 600 }}>
                                  Hint deduction: −{detail.grade.hint_deduction}%
                                </span>
                              )}
                            </div>
                            <div className={styles.rubricGrid}>
                              {[
                                { label: 'Auto Tests', score: detail.grade.auto_grade, w: detail.experiment.rubric.test_cases },
                                { label: 'Manual / Report', score: detail.grade.manual_grade, w: detail.experiment.rubric.lab_report },
                                { label: 'Code Quality', score: detail.grade.code_quality_grade, w: detail.experiment.rubric.code_quality },
                                { label: 'Viva', score: detail.grade.viva_grade, w: detail.experiment.rubric.viva },
                                { label: 'Quiz', score: detail.grade.quiz_grade, w: detail.experiment.rubric.quiz },
                              ].filter(c => c.w > 0 || c.score != null).map(c => (
                                <div key={c.label} className={styles.rubricCell}>
                                  <div className={styles.rubricCellLabel}>{c.label} ({c.w}%)</div>
                                  <div className={styles.rubricCellVal}>
                                    {c.score != null ? `${Math.round(c.score)}%` : '—'}
                                  </div>
                                </div>
                              ))}
                            </div>
                            {detail.grade.manual_feedback && (
                              <div className={styles.feedback} style={{ marginBottom: 0 }}>
                                <p className={styles.feedbackLabel}>Instructor Written Feedback</p>
                                <p className={styles.feedbackText} style={{ whiteSpace: 'pre-wrap' }}>
                                  {detail.grade.manual_feedback}
                                </p>
                              </div>
                            )}
                          </>
                        ) : (
                          <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>
                            No grade record posted for this experiment yet.
                          </p>
                        )}

                        {/* Submitted Code with Inline Comments anchored by line number */}
                        {detail.latest_submission && Object.keys(detail.latest_submission.files || {}).length > 0 && (() => {
                          const entries = Object.entries(detail.latest_submission.files);
                          const [fileName, fileCode] = entries[0];
                          const lines = String(fileCode || '').split('\n');
                          const commentsByLine = new Map<number, InlineCommentItem[]>();
                          detail.inline_comments.forEach(ic => {
                            const arr = commentsByLine.get(ic.line_number) || [];
                            arr.push(ic);
                            commentsByLine.set(ic.line_number, arr);
                          });
                          return (
                            <div className={styles.codeReviewBox}>
                              <div className={styles.codeReviewHeader}>
                                <span>{fileName} ({detail.latest_submission.language})</span>
                                <span>
                                  {detail.inline_comments.length} inline comment{detail.inline_comments.length === 1 ? '' : 's'}
                                </span>
                              </div>
                              <div className={styles.codeLines}>
                                {lines.map((line, idx) => {
                                  const ln = idx + 1;
                                  const lineComments = commentsByLine.get(ln) || [];
                                  return (
                                    <Fragment key={ln}>
                                      <div className={`${styles.codeLine} ${lineComments.length > 0 ? styles.codeLineAnnotated : ''}`}>
                                        <span className={styles.lineNo}>{ln}</span>
                                        <span className={styles.lineText}>{line || ' '}</span>
                                      </div>
                                      {lineComments.map(ic => (
                                        <div key={ic.id} className={styles.inlineCommentCallout}>
                                          <div className={styles.inlineCommentMeta}>
                                            Instructor Comment · Line {ic.line_number}
                                          </div>
                                          <div>{ic.comment}</div>
                                        </div>
                                      ))}
                                    </Fragment>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })()}

                        {/* Fallback if inline comments exist without a code snapshot */}
                        {(!detail.latest_submission || Object.keys(detail.latest_submission.files || {}).length === 0) &&
                          detail.inline_comments.length > 0 && (
                          <div className={styles.feedback} style={{ marginBottom: 0 }}>
                            <p className={styles.feedbackLabel}>Inline Code Comments</p>
                            {detail.inline_comments.map(ic => (
                              <p key={ic.id} className={styles.feedbackText}>
                                <strong>{ic.file_name}:{ic.line_number}</strong> — {ic.comment}
                              </p>
                            ))}
                          </div>
                        )}
                      </>
                    ) : null}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </StudentShell>
  );
}
