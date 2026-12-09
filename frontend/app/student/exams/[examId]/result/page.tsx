'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Loader2, ArrowLeft, CheckCircle2, XCircle, Trophy, Code2, HelpCircle, CalendarClock, AlertTriangle,
} from 'lucide-react';
import StudentShell from '@/components/layout/StudentShell';
import styles from '../../exams.module.css';
import { examService, type ExamResult, type ExamResultReviewItem } from '@/services/exam.service';

/** JS mirror of the backend `_norm_mcq` so revealed answers line up with the student's. */
const normMcq = (val: unknown): string | null => {
  if (val == null) return null;
  const s = String(val).trim();
  if (!s) return null;
  if (s.length === 1 && /[a-zA-Z]/.test(s)) return String(s.toUpperCase().charCodeAt(0) - 65);
  const n = parseInt(s, 10);
  return Number.isNaN(n) ? s.toLowerCase() : String(n);
};

const fmtDateTime = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true,
  });
};

function McqReview({ item }: { item: ExamResultReviewItem }) {
  const selected = normMcq(item.your_answer);
  const correct = normMcq(item.correct_answer);
  return (
    <div>
      {(item.options || []).map((opt, i) => {
        const isSel = selected === String(i);
        const isCorr = correct === String(i);
        const cls = isCorr ? styles.optCorrect : isSel ? styles.optWrong : '';
        return (
          <div key={i} className={`${styles.optRow} ${cls}`}>
            <span className={styles.mcqLetter}>{String.fromCharCode(65 + i)}</span>
            <span className={styles.optText}>{opt || `Option ${String.fromCharCode(65 + i)}`}</span>
            {isCorr && <span className={styles.optTag} style={{ color: '#059669' }}><CheckCircle2 size={14} style={{ verticalAlign: -2 }} /> Correct</span>}
            {isSel && !isCorr && <span className={styles.optTag} style={{ color: '#b91c1c' }}><XCircle size={14} style={{ verticalAlign: -2 }} /> Your answer</span>}
          </div>
        );
      })}
      {selected == null && <p className={styles.reviewRow} style={{ color: 'var(--text-3)' }}>You did not answer this question.</p>}
    </div>
  );
}

function CodingReview({ item }: { item: ExamResultReviewItem }) {
  const code = typeof item.your_answer === 'string' ? item.your_answer : '';
  const results = (item.results || []) as Array<Record<string, unknown>>;
  return (
    <div>
      <p className={styles.tcLabel}>Your code</p>
      <pre className={styles.codePre}>{code || '(no code submitted)'}</pre>
      {results.length > 0 && (
        <div style={{ marginTop: 14 }}>
          <p className={styles.tcLabel}>Test cases</p>
          {results.map((r, i) => {
            const passed = !!r.passed;
            const hidden = !!r.hidden;
            return (
              <div key={i} className={`${styles.tcResultRow} ${passed ? styles.tcPass : styles.tcFail}`}>
                {passed ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
                <span style={{ fontWeight: 700 }}>Case {Number(r.index ?? i) + 1}</span>
                <span>{passed ? 'Passed' : 'Failed'}</span>
                {hidden ? (
                  <span style={{ marginLeft: 'auto', opacity: .75 }}>hidden</span>
                ) : (
                  <div className={styles.tcMeta}>
                    in: {String(r.input ?? '') || '—'} · exp: {String(r.expected ?? '') || '—'} · got: {String(r.actual ?? '') || '—'}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function StudentExamResultPage({ params }: { params: Promise<{ examId: string }> }) {
  const router = useRouter();
  const [examId, setExamId] = useState<string | null>(null);
  const [result, setResult] = useState<ExamResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => { const { examId: id } = await params; setExamId(id); })();
  }, [params]);

  useEffect(() => {
    if (!examId) return;
    examService.getResult(examId)
      .then(setResult)
      .catch(e => {
        const msg = (e as { response?: { data?: { error?: string } } })?.response?.data?.error;
        setError(msg || 'Could not load your result.');
      })
      .finally(() => setLoading(false));
  }, [examId]);

  if (loading) {
    return (
      <StudentShell activePage="Exams" title="Result" subtitle="Loading…">
        <div className={styles.loadingBox}><Loader2 size={20} className={styles.spinner} /> Loading result…</div>
      </StudentShell>
    );
  }

  if (error || !result) {
    return (
      <StudentShell activePage="Exams" title="Result" subtitle="Unavailable">
        <div role="alert" className={styles.errorBox}>
          <AlertTriangle size={15} style={{ flexShrink: 0 }} />
          <span>{error || 'No submitted attempt found for this exam.'}</span>
        </div>
        <button type="button" className={styles.secondaryBtn}
          onClick={() => router.push(examId ? `/student/exams/${examId}` : '/student/exams')}>
          <ArrowLeft size={16} /> Back
        </button>
      </StudentShell>
    );
  }

  const {
    attempt, exam, score, passed, total_points, max_points, review,
    grading_pending, answers_released,
  } = result;
  const isGradingPending = Boolean(grading_pending || attempt.status === 'grading_pending');
  const answersPendingRelease = !isGradingPending && answers_released === false;
  const scorePendingRelease = !isGradingPending && (answersPendingRelease && (score == null || passed == null));
  const correctCount = review.filter(r => r.correct === true).length;
  const circleBg = isGradingPending || scorePendingRelease
    ? 'linear-gradient(135deg, #7c3aed, #6d28d9)'
    : passed
      ? 'linear-gradient(135deg, #10b981, #059669)'
      : 'linear-gradient(135deg, #f87171, #ef4444)';

  const renderInlinePrompt = (text: string) => {
    const parts = String(text || '').split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, idx) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={idx}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return (
          <code
            key={idx}
            style={{
              background: '#f1f5f9',
              padding: '1px 5px',
              borderRadius: 4,
              fontSize: '0.9em',
              fontFamily: 'var(--font-mono, monospace)',
            }}
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <span key={idx}>{part}</span>;
    });
  };

  return (
    <StudentShell
      activePage="Exams"
      title={exam.title}
      subtitle={isGradingPending ? 'Your submission is being graded' : 'Your submission has been graded'}
    >
      <div style={{ display: 'flex', gap: 10, marginBottom: 18, flexWrap: 'wrap' }}>
        <button type="button" className={styles.secondaryBtn} onClick={() => router.push('/student/exams')}>
          <ArrowLeft size={16} /> My Exams
        </button>
        <button type="button" className={styles.ghostBtn} onClick={() => router.push(`/student/exams/${examId}`)}>
          <CalendarClock size={16} /> Exam Details
        </button>
      </div>

      {/* Score hero */}
      <div className={styles.resultHero}>
        <div className={styles.scoreCircle} style={{ background: circleBg }}>
          {isGradingPending ? (
            <>
              <Loader2 size={24} className={styles.spinner} style={{ color: '#fff' }} />
              <span className={styles.scoreDen}>pending</span>
            </>
          ) : scorePendingRelease ? (
            <>
              <CalendarClock size={24} style={{ color: '#fff' }} />
              <span className={styles.scoreDen}>unreleased</span>
            </>
          ) : (
            <>
              <span className={styles.scoreNum}>{Math.round(score ?? 0)}%</span>
              <span className={styles.scoreDen}>score</span>
            </>
          )}
        </div>
        <div style={{ minWidth: 0 }}>
          {isGradingPending ? (
            <>
              <h2 className={styles.resultHeading}>
                <Loader2 size={20} className={styles.spinner} style={{ color: '#7c3aed' }} />
                Grading in progress
              </h2>
              <p className={styles.resultSub}>
                Your answers have been safely saved and are awaiting final grading. Please check back shortly.
              </p>
            </>
          ) : scorePendingRelease ? (
            <>
              <h2 className={styles.resultHeading}>
                <CalendarClock size={22} style={{ color: '#7c3aed' }} />
                Submitted — Results Pending Release
              </h2>
              <p className={styles.resultSub}>
                Your submission has been recorded and graded. Scores and answer key will appear here once your instructor releases results.
              </p>
            </>
          ) : (
            <>
              <h2 className={styles.resultHeading}>
                {passed ? <Trophy size={22} style={{ color: '#059669' }} /> : <XCircle size={22} style={{ color: '#ef4444' }} />}
                {passed ? 'Passed' : 'Not passed'}
              </h2>
              <p className={styles.resultSub}>
                Pass mark {exam.pass_threshold}% · You scored {Math.round(score ?? 0)}%
              </p>
            </>
          )}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {!isGradingPending && total_points != null && max_points != null && (
              <span className={`${styles.badge} ${styles.blueBadge}`}>
                {total_points} / {max_points} points
              </span>
            )}
            {!isGradingPending && !answersPendingRelease && review.length > 0 && (
              <span className={`${styles.badge} ${styles.slateBadge}`}>
                {correctCount} / {review.length} correct
              </span>
            )}
            {answersPendingRelease && (
              <span className={`${styles.badge} ${styles.amberBadge}`}>
                Answers pending release
              </span>
            )}
            <span className={`${styles.badge} ${isGradingPending ? styles.amberBadge : attempt.status === 'expired' ? styles.amberBadge : styles.greenBadge}`}>
              {isGradingPending
                ? 'Grading pending'
                : attempt.status === 'expired'
                  ? 'Auto-submitted (time up)'
                  : 'Submitted'}
            </span>
          </div>
          {attempt.submitted_at && (
            <p className={styles.resultMetaDate}>Submitted {fmtDateTime(attempt.submitted_at)}</p>
          )}
        </div>
      </div>

      {/* Per-question review */}
      <h3 className={styles.sectionHeading}>Answer review</h3>
      {isGradingPending ? (
        <div role="status" className={styles.pendingBanner}>
          Grading is still in progress. Detailed question feedback will appear here once grading completes.
        </div>
      ) : review.length === 0 ? (
        <p className={styles.emptyText}>This exam had no questions.</p>
      ) : (
        review.map((item, i) => {
          const itemPending = answersPendingRelease || item.correct == null;
          const cardClass = itemPending
            ? styles.reviewItem
            : `${styles.reviewItem} ${item.correct ? styles.reviewCorrect : styles.reviewWrong}`;
          return (
            <div key={item.id} className={cardClass}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 10, flexWrap: 'wrap' }}>
                {itemPending ? (
                  <span className={`${styles.badge} ${styles.slateBadge}`}>
                    <CalendarClock size={11} />
                    Answers pending release
                  </span>
                ) : (
                  <span className={`${styles.badge} ${item.correct ? styles.greenBadge : styles.redBadge}`}>
                    {item.correct ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                    {item.correct ? 'Correct' : 'Incorrect'}
                  </span>
                )}
                <span className={`${styles.badge} ${item.question_type === 'mcq' ? styles.blueBadge : styles.slateBadge}`}>
                  {item.question_type === 'mcq' ? <HelpCircle size={11} /> : <Code2 size={11} />}
                  {item.question_type === 'mcq' ? 'MCQ' : 'Coding'}
                </span>
                <span style={{ fontSize: 12, color: '#9ca3af', fontWeight: 600, marginLeft: 'auto' }}>
                  {itemPending || item.earned == null
                    ? `Q${i + 1} · ${item.points} pts`
                    : `Q${i + 1} · ${item.earned} / ${item.points} pts`}
                </span>
              </div>

              <p className={styles.reviewPrompt}>{renderInlinePrompt(item.prompt)}</p>

              {!itemPending && (
                item.question_type === 'mcq' ? <McqReview item={item} /> : <CodingReview item={item} />
              )}

              {!itemPending && item.explanation && (
                <div className={styles.explanation}>
                  <strong>Explanation:</strong> {item.explanation}
                </div>
              )}
            </div>
          );
        })
      )}
    </StudentShell>
  );
}
