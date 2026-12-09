'use client';

import { Fragment, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import StudentShell from '@/components/layout/StudentShell';
import {
  studentService,
  type StudentHistoryRow,
  type StudentExperimentFeedback,
  type InlineCommentItem,
} from '@/services/student.service';
import {
  AlertCircle,
  Award,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Code2,
  Copy,
  ExternalLink,
  FileCode2,
  FlaskConical,
  Loader2,
  MessageSquare,
  Search,
  Sparkles,
  Tag,
  X,
} from 'lucide-react';
import styles from './page.module.css';

type StatusFilter = 'all' | 'graded' | 'pending' | 'feedback';
type SortOption = 'recent' | 'highest' | 'lowest';

const fmtDate = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : '—';

function getScoreTone(score: number): {
  stroke: string;
  track: string;
  text: string;
  bg: string;
  border: string;
  bar: string;
  label: string;
} {
  if (score >= 90) {
    return {
      stroke: '#16a34a',
      track: 'rgba(22, 163, 74, 0.14)',
      text: '#15803d',
      bg: '#f0fdf4',
      border: '#bbf7d0',
      bar: 'linear-gradient(90deg, #22c55e, #16a34a)',
      label: 'Excellent',
    };
  }
  if (score >= 75) {
    return {
      stroke: '#7c3aed',
      track: 'rgba(124, 58, 237, 0.14)',
      text: '#6d28d9',
      bg: '#f5f3ff',
      border: '#ddd6fe',
      bar: 'linear-gradient(90deg, #9333ea, #7c3aed)',
      label: 'Strong',
    };
  }
  if (score >= 50) {
    return {
      stroke: '#d97706',
      track: 'rgba(217, 119, 6, 0.16)',
      text: '#b45309',
      bg: '#fffbeb',
      border: '#fde68a',
      bar: 'linear-gradient(90deg, #f59e0b, #d97706)',
      label: 'Developing',
    };
  }
  return {
    stroke: '#dc2626',
    track: 'rgba(220, 38, 38, 0.14)',
    text: '#b91c1c',
    bg: '#fef2f2',
    border: '#fecaca',
    bar: 'linear-gradient(90deg, #ef4444, #dc2626)',
    label: 'Needs Work',
  };
}

function ScoreRingPill({ score }: { score: number }) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const tone = getScoreTone(clamped);
  const radius = 17;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);

  return (
    <div
      className={styles.scorePill}
      style={{
        background: tone.bg,
        borderColor: tone.border,
      }}
      aria-label={`Score ${clamped} percent, ${tone.label}`}
    >
      <div className={styles.scoreRingWrap}>
        <svg width="42" height="42" viewBox="0 0 42 42" className={styles.scoreRingSvg}>
          <circle
            cx="21"
            cy="21"
            r={radius}
            fill="none"
            stroke={tone.track}
            strokeWidth="3.5"
          />
          <circle
            cx="21"
            cy="21"
            r={radius}
            fill="none"
            stroke={tone.stroke}
            strokeWidth="3.5"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            transform="rotate(-90 21 21)"
          />
        </svg>
        <span className={styles.scoreRingNum} style={{ color: tone.text }}>
          {clamped}
        </span>
      </div>
      <div className={styles.scoreMeta}>
        <span className={styles.scoreMetaValue} style={{ color: tone.text }}>
          {clamped}%
        </span>
        <span className={styles.scoreMetaLabel}>{tone.label}</span>
      </div>
    </div>
  );
}

export default function SubmissionsPage() {
  const [rows, setRows] = useState<StudentHistoryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detailMap, setDetailMap] = useState<Record<string, StudentExperimentFeedback>>({});
  const [detailLoading, setDetailLoading] = useState<string | null>(null);
  const [selectedFileMap, setSelectedFileMap] = useState<Record<string, string>>({});
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Filter / search / sort state
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [sortBy, setSortBy] = useState<SortOption>('recent');

  useEffect(() => {
    studentService
      .getHistory()
      .then((h) =>
        setRows(
          [...h].sort((a, b) =>
            (b.last_attempt || '').localeCompare(a.last_attempt || '')
          )
        )
      )
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load submissions'))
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
        setDetailMap((prev) => ({ ...prev, [expId]: fb }));
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not load grade breakdown');
      } finally {
        setDetailLoading(null);
      }
    }
  };

  const handleCopyCode = async (key: string, code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedKey(key);
      window.setTimeout(() => {
        setCopiedKey((curr) => (curr === key ? null : curr));
      }, 2000);
    } catch {
      /* clipboard permission unavailable */
    }
  };

  const gradedCount = useMemo(() => rows.filter((r) => r.grade != null).length, [rows]);
  const pendingCount = useMemo(() => rows.filter((r) => r.grade == null).length, [rows]);
  const feedbackCount = useMemo(() => rows.filter((r) => r.has_feedback).length, [rows]);
  const averageGrade = useMemo(() => {
    const graded = rows.filter((r) => r.grade != null);
    if (graded.length === 0) return null;
    return Math.round(graded.reduce((a, b) => a + (b.grade || 0), 0) / graded.length);
  }, [rows]);

  const filteredRows = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return rows
      .filter((r) => {
        if (statusFilter === 'graded' && r.grade == null) return false;
        if (statusFilter === 'pending' && r.grade != null) return false;
        if (statusFilter === 'feedback' && !r.has_feedback) return false;

        if (q) {
          const titleMatch = r.experiment_title.toLowerCase().includes(q);
          const tagMatch = (r.concept_tags || []).some((t) => t.toLowerCase().includes(q));
          if (!titleMatch && !tagMatch) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'highest') {
          const ga = a.grade ?? -1;
          const gb = b.grade ?? -1;
          return gb - ga;
        }
        if (sortBy === 'lowest') {
          const ga = a.grade ?? Number.POSITIVE_INFINITY;
          const gb = b.grade ?? Number.POSITIVE_INFINITY;
          return ga - gb;
        }
        return (b.last_attempt || '').localeCompare(a.last_attempt || '');
      });
  }, [rows, searchQuery, statusFilter, sortBy]);

  const hasActiveFilters = searchQuery.trim() !== '' || statusFilter !== 'all' || sortBy !== 'recent';

  const clearFilters = () => {
    setSearchQuery('');
    setStatusFilter('all');
    setSortBy('recent');
  };

  if (loading) {
    return (
      <StudentShell
        activePage="Submission"
        title="My Submissions"
        subtitle="Track your experiment submissions, rubric grades, and instructor feedback"
      >
        <div className={styles.loadingBox}>
          <Loader2 size={20} className={styles.spinner} />
          <span>Loading submissions…</span>
        </div>
      </StudentShell>
    );
  }

  return (
    <StudentShell
      activePage="Submission"
      title="My Submissions"
      subtitle="Track your experiment submissions, rubric grades, and instructor feedback"
    >
      {error && (
        <div className={styles.errorBox} role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* ═══ 1. KPI Summary Row ═══ */}
      <div className={styles.summaryRow}>
        <div className={styles.summaryCard}>
          <div className={styles.summaryTop}>
            <span className={styles.summaryLabel}>Experiments Attempted</span>
            <span className={`${styles.summaryIcon} ${styles.iconPurple}`}>
              <FlaskConical size={16} />
            </span>
          </div>
          <p className={styles.summaryValue}>{rows.length}</p>
          <p className={styles.summarySub}>
            {rows.reduce((sum, r) => sum + (r.total_attempts || 0), 0)} total attempts logged
          </p>
        </div>

        <div className={styles.summaryCard}>
          <div className={styles.summaryTop}>
            <span className={styles.summaryLabel}>Graded</span>
            <span className={`${styles.summaryIcon} ${styles.iconEmerald}`}>
              <CheckCircle2 size={16} />
            </span>
          </div>
          <p className={styles.summaryValue}>{gradedCount}</p>
          <p className={styles.summarySub}>
            {rows.length === 0
              ? 'No attempts yet'
              : pendingCount > 0
                ? `${pendingCount} awaiting review`
                : 'All attempts graded'}
          </p>
        </div>

        <div className={styles.summaryCard}>
          <div className={styles.summaryTop}>
            <span className={styles.summaryLabel}>With Feedback</span>
            <span className={`${styles.summaryIcon} ${styles.iconViolet}`}>
              <MessageSquare size={16} />
            </span>
          </div>
          <p className={styles.summaryValue}>{feedbackCount}</p>
          <p className={styles.summarySub}>
            {rows.reduce((sum, r) => sum + (r.inline_comment_count || 0), 0)} inline code notes
          </p>
        </div>

        <div className={styles.summaryCard}>
          <div className={styles.summaryTop}>
            <span className={styles.summaryLabel}>Average Grade</span>
            <span className={`${styles.summaryIcon} ${styles.iconAmber}`}>
              <Award size={16} />
            </span>
          </div>
          <p className={styles.summaryValue}>
            {averageGrade != null ? `${averageGrade}%` : '—'}
          </p>
          <p className={styles.summarySub}>
            {gradedCount > 0 ? `Across ${gradedCount} graded lab${gradedCount === 1 ? '' : 's'}` : 'No grades posted yet'}
          </p>
        </div>
      </div>

      {/* ═══ 2. Command Filter & Search Bar ═══ */}
      {rows.length > 0 && (
        <div className={styles.commandBar}>
          <div className={styles.searchWrap}>
            <Search size={15} className={styles.searchIcon} />
            <input
              type="text"
              className={styles.searchInput}
              placeholder="Search by experiment title or concept tag…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search submissions"
            />
            {searchQuery && (
              <button
                type="button"
                className={styles.searchClearBtn}
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <div className={styles.filterPills} role="tablist" aria-label="Filter submissions by status">
            {(
              [
                { id: 'all', label: 'All', count: rows.length },
                { id: 'graded', label: 'Graded', count: gradedCount },
                { id: 'pending', label: 'Pending', count: pendingCount },
                { id: 'feedback', label: 'With Feedback', count: feedbackCount },
              ] as { id: StatusFilter; label: string; count: number }[]
            ).map((pill) => {
              const active = statusFilter === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  className={`${styles.filterPill} ${active ? styles.filterPillActive : ''}`}
                  onClick={() => setStatusFilter(pill.id)}
                >
                  <span>{pill.label}</span>
                  <span className={styles.filterPillCount}>{pill.count}</span>
                </button>
              );
            })}
          </div>

          <select
            className={styles.sortSelect}
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            aria-label="Sort submissions"
          >
            <option value="recent">Sort: Most Recent</option>
            <option value="highest">Sort: Highest Score</option>
            <option value="lowest">Sort: Lowest Score</option>
          </select>
        </div>
      )}

      {/* ═══ 3. Submissions List ═══ */}
      {rows.length === 0 && !error ? (
        <div className={styles.emptyState}>
          <div className={styles.emptyIconWrap}>
            <FileCode2 size={28} />
          </div>
          <h3 className={styles.emptyTitle}>No submissions yet</h3>
          <p className={styles.emptyDesc}>
            Complete a pre-lab assignment or live lab session to see your rubric grades and instructor feedback here.
          </p>
        </div>
      ) : filteredRows.length === 0 ? (
        <div className={styles.emptyState}>
          <div className={styles.emptyIconWrap}>
            <Search size={24} />
          </div>
          <h3 className={styles.emptyTitle}>No matching submissions</h3>
          <p className={styles.emptyDesc}>
            Try adjusting your search query or status filter.
          </p>
          {hasActiveFilters && (
            <button type="button" className={styles.resetFilterBtn} onClick={clearFilters}>
              Reset filters
            </button>
          )}
        </div>
      ) : (
        <div className={styles.subList}>
          {filteredRows.map((s) => {
            const isOpen = expandedId === s.experiment_id;
            const detail = detailMap[s.experiment_id];
            const isLoadingDetail = detailLoading === s.experiment_id;
            const hasTests = s.best_tests_passed != null && s.tests_total != null && s.tests_total > 0;
            const allTestsPassed = hasTests && s.best_tests_passed === s.tests_total;

            return (
              <article key={s.experiment_id} className={`${styles.subCard} ${isOpen ? styles.subCardOpen : ''}`}>
                <div className={styles.subTop}>
                  <div className={styles.subMain}>
                    <h3 className={styles.subTitle}>{s.experiment_title}</h3>
                    <div className={styles.metaRow}>
                      <span className={styles.metaText}>
                        {s.total_attempts} attempt{s.total_attempts === 1 ? '' : 's'}
                      </span>
                      <span className={styles.metaDot} aria-hidden="true">·</span>
                      <span className={styles.metaText}>Last: {fmtDate(s.last_attempt)}</span>
                      <span className={styles.metaDot} aria-hidden="true">·</span>
                      {hasTests ? (
                        <span
                          className={`${styles.testPill} ${
                            allTestsPassed ? styles.testPillPass : styles.testPillPartial
                          }`}
                        >
                          <CheckCircle2 size={12} />
                          <span>
                            {s.best_tests_passed}/{s.tests_total} Passed
                          </span>
                        </span>
                      ) : (
                        <span className={styles.testPillEmpty}>No test run yet</span>
                      )}
                    </div>

                    {(s.manual_feedback || (s.inline_comment_count ?? 0) > 0 || s.manual_grade != null) && (
                      <div className={styles.badgeRow}>
                        {s.manual_grade != null && (
                          <span className={styles.fbBadge}>
                            <Sparkles size={11} />
                            Manual Grade: {Math.round(s.manual_grade)}%
                          </span>
                        )}
                        {s.manual_feedback && (
                          <span className={styles.fbBadge}>
                            <MessageSquare size={11} />
                            Instructor Feedback
                          </span>
                        )}
                        {(s.inline_comment_count ?? 0) > 0 && (
                          <span className={styles.commentBadge}>
                            <Code2 size={11} />
                            {s.inline_comment_count} Inline Comment{s.inline_comment_count === 1 ? '' : 's'}
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  <div className={styles.subRight}>
                    {s.grade != null ? (
                      <ScoreRingPill score={s.grade} />
                    ) : (s as { is_exam?: boolean; results_released?: boolean }).is_exam && !(s as { results_released?: boolean }).results_released ? (
                      <div className={styles.pendingBadge} style={{ background: '#f5f3ff', color: '#6d28d9', borderColor: '#ddd6fe' }}>
                        <Clock size={14} />
                        <span>Pending Release</span>
                      </div>
                    ) : (
                      <div className={styles.pendingBadge}>
                        <Clock size={14} />
                        <span>Pending Review</span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Inline preview of instructor manual feedback */}
                {s.manual_feedback && !isOpen && (
                  <blockquote className={styles.feedback}>
                    <div className={styles.feedbackLabel}>
                      <MessageSquare size={12} />
                      <span>Instructor Feedback</span>
                    </div>
                    <p className={styles.feedbackText}>{s.manual_feedback}</p>
                  </blockquote>
                )}

                <div className={styles.subFooter}>
                  <div className={styles.tagsGroup}>
                    {(s.concept_tags || []).map((t) => (
                      <span key={t} className={styles.conceptChip}>
                        <Tag size={11} className={styles.conceptChipIcon} />
                        {t}
                      </span>
                    ))}
                  </div>
                  <div className={styles.subActions}>
                    {(s as { is_exam?: boolean; exam_id?: string }).is_exam ? (
                      <Link
                        href={`/student/exams/${(s as { exam_id?: string }).exam_id || s.experiment_id}/result`}
                        className={styles.viewBtn}
                      >
                        <ExternalLink size={13} />
                        <span>View Exam Result</span>
                      </Link>
                    ) : (
                      <>
                        <Link
                          href={`/student/pre-lab/${s.experiment_id}`}
                          className={styles.viewBtn}
                        >
                          <ExternalLink size={13} />
                          <span>Open Pre-Lab</span>
                        </Link>
                        <button
                          type="button"
                          className={`${styles.reportBtn} ${isOpen ? styles.reportBtnActive : ''}`}
                          onClick={() => toggleDetail(s.experiment_id)}
                        >
                          {isOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                          <span>{isOpen ? 'Hide Grade & Feedback' : 'View Grade & Feedback'}</span>
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* ═══ Expanded Rubric Breakdown & Polished Code Review Panel ═══ */}
                {isOpen && (
                  <div className={styles.detailPanel}>
                    {isLoadingDetail ? (
                      <div className={styles.detailLoading}>
                        <Loader2 size={16} className={styles.spinner} />
                        <span>Loading grade breakdown and inline comments…</span>
                      </div>
                    ) : detail ? (
                      <>
                        {detail.grade ? (
                          <section className={styles.rubricSection}>
                            <div className={styles.rubricHeader}>
                              <h4 className={styles.rubricTitle}>Rubric Breakdown</h4>
                              <div className={styles.rubricHeaderBadges}>
                                {detail.grade.provisional && (
                                  <span className={styles.commentBadge}>
                                    Provisional — some components awaiting grade
                                  </span>
                                )}
                                {(detail.grade.hint_deduction ?? 0) > 0 && (
                                  <span className={styles.deductionBadge}>
                                    Hint deduction: −{detail.grade.hint_deduction}%
                                  </span>
                                )}
                              </div>
                            </div>
                            <div className={styles.rubricGrid}>
                              {[
                                { label: 'Auto Tests', score: detail.grade.auto_grade, w: detail.experiment.rubric.test_cases },
                                { label: 'Manual / Report', score: detail.grade.manual_grade, w: detail.experiment.rubric.lab_report },
                                { label: 'Code Quality', score: detail.grade.code_quality_grade, w: detail.experiment.rubric.code_quality },
                                { label: 'Viva', score: detail.grade.viva_grade, w: detail.experiment.rubric.viva },
                                { label: 'Quiz', score: detail.grade.quiz_grade, w: detail.experiment.rubric.quiz },
                              ]
                                .filter((c) => c.w > 0 || c.score != null)
                                .map((c) => {
                                  const hasScore = c.score != null;
                                  const pct = hasScore ? Math.max(0, Math.min(100, Math.round(c.score!))) : 0;
                                  const tone = hasScore ? getScoreTone(pct) : null;
                                  return (
                                    <div key={c.label} className={styles.rubricCell}>
                                      <div className={styles.rubricCellTop}>
                                        <span className={styles.rubricCellLabel}>{c.label}</span>
                                        <span className={styles.rubricWeightBadge}>{c.w}%</span>
                                      </div>
                                      <div className={styles.rubricCellVal} style={tone ? { color: tone.text } : undefined}>
                                        {hasScore ? `${pct}%` : '—'}
                                      </div>
                                      <div className={styles.rubricBarTrack}>
                                        <div
                                          className={styles.rubricBarFill}
                                          style={{
                                            width: hasScore ? `${pct}%` : '0%',
                                            background: tone ? tone.bar : '#e2e8f0',
                                          }}
                                        />
                                      </div>
                                    </div>
                                  );
                                })}
                            </div>
                            {detail.grade.manual_feedback && (
                              <blockquote className={`${styles.feedback} ${styles.feedbackInDetail}`}>
                                <div className={styles.feedbackLabel}>
                                  <MessageSquare size={12} />
                                  <span>Instructor Written Feedback</span>
                                </div>
                                <p className={styles.feedbackText} style={{ whiteSpace: 'pre-wrap' }}>
                                  {detail.grade.manual_feedback}
                                </p>
                              </blockquote>
                            )}
                          </section>
                        ) : (
                          <div className={styles.noGradeNotice}>
                            <Clock size={14} />
                            <span>No grade record posted for this experiment yet.</span>
                          </div>
                        )}

                        {/* Submitted Code with Inline Comments anchored by line number */}
                        {detail.latest_submission &&
                          Object.keys(detail.latest_submission.files || {}).length > 0 &&
                          (() => {
                            const entries = Object.entries(detail.latest_submission.files);
                            const selectedName = selectedFileMap[s.experiment_id];
                            const activeEntry =
                              entries.find(([name]) => name === selectedName) || entries[0];
                            const [fileName, fileCode] = activeEntry;
                            const codeStr = String(fileCode || '');
                            const lines = codeStr.split('\n');
                            const copyId = `${s.experiment_id}:${fileName}`;
                            const isCopied = copiedKey === copyId;

                            const commentsByLine = new Map<number, InlineCommentItem[]>();
                            detail.inline_comments
                              .filter(
                                (ic) =>
                                  !ic.file_name || ic.file_name === fileName || entries.length === 1
                              )
                              .forEach((ic) => {
                                const arr = commentsByLine.get(ic.line_number) || [];
                                arr.push(ic);
                                commentsByLine.set(ic.line_number, arr);
                              });

                            return (
                              <section className={styles.codeReviewBox}>
                                <div className={styles.codeReviewHeader}>
                                  <div className={styles.codeTabsRow}>
                                    {entries.length > 1 ? (
                                      entries.map(([name]) => (
                                        <button
                                          key={name}
                                          type="button"
                                          onClick={() =>
                                            setSelectedFileMap((prev) => ({
                                              ...prev,
                                              [s.experiment_id]: name,
                                            }))
                                          }
                                          className={`${styles.codeFileTab} ${
                                            name === fileName ? styles.codeFileTabActive : ''
                                          }`}
                                        >
                                          <FileCode2 size={12} />
                                          <span>{name}</span>
                                        </button>
                                      ))
                                    ) : (
                                      <span className={styles.codeSingleFile}>
                                        <FileCode2 size={13} />
                                        <span>{fileName}</span>
                                      </span>
                                    )}
                                    <span className={styles.codeLangBadge}>
                                      {detail.latest_submission.language}
                                    </span>
                                  </div>

                                  <div className={styles.codeHeaderRight}>
                                    <span className={styles.codeCommentCount}>
                                      <MessageSquare size={12} />
                                      {detail.inline_comments.length} comment
                                      {detail.inline_comments.length === 1 ? '' : 's'}
                                    </span>
                                    <button
                                      type="button"
                                      className={`${styles.copyCodeBtn} ${
                                        isCopied ? styles.copyCodeBtnDone : ''
                                      }`}
                                      onClick={() => handleCopyCode(copyId, codeStr)}
                                    >
                                      {isCopied ? <Check size={12} /> : <Copy size={12} />}
                                      <span>{isCopied ? 'Copied' : 'Copy Code'}</span>
                                    </button>
                                  </div>
                                </div>

                                <div className={styles.codeLines}>
                                  {lines.map((line, idx) => {
                                    const ln = idx + 1;
                                    const lineComments = commentsByLine.get(ln) || [];
                                    return (
                                      <Fragment key={ln}>
                                        <div
                                          className={`${styles.codeLine} ${
                                            lineComments.length > 0 ? styles.codeLineAnnotated : ''
                                          }`}
                                        >
                                          <span className={styles.lineNo}>{ln}</span>
                                          <span className={styles.lineText}>{line || ' '}</span>
                                        </div>
                                        {lineComments.map((ic) => (
                                          <div key={ic.id} className={styles.inlineCommentCallout}>
                                            <div className={styles.inlineCommentMeta}>
                                              <MessageSquare size={11} />
                                              <span>Instructor Comment · Line {ic.line_number}</span>
                                            </div>
                                            <div className={styles.inlineCommentBody}>{ic.comment}</div>
                                          </div>
                                        ))}
                                      </Fragment>
                                    );
                                  })}
                                </div>
                              </section>
                            );
                          })()}

                        {/* Fallback if inline comments exist without a code snapshot */}
                        {(!detail.latest_submission ||
                          Object.keys(detail.latest_submission.files || {}).length === 0) &&
                          detail.inline_comments.length > 0 && (
                            <blockquote className={`${styles.feedback} ${styles.feedbackInDetail}`}>
                              <div className={styles.feedbackLabel}>
                                <Code2 size={12} />
                                <span>Inline Code Comments</span>
                              </div>
                              {detail.inline_comments.map((ic) => (
                                <p key={ic.id} className={styles.feedbackText}>
                                  <strong>
                                    {ic.file_name}:{ic.line_number}
                                  </strong>{' '}
                                  — {ic.comment}
                                </p>
                              ))}
                            </blockquote>
                          )}
                      </>
                    ) : null}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </StudentShell>
  );
}
