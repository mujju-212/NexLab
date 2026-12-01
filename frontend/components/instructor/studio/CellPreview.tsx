'use client';
const safeUrl = (value: string): string => {
  const url = (value || '').trim();
  if (!url) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

/**
 * CellPreview.tsx — read-only render of one block, mirroring how the student
 * pre-lab page (frontend/app/student/pre-lab/[experimentId]/page.tsx) shows it.
 * Used by the studio's Preview mode. Kept in lockstep with those render branches.
 */
import DOMPurify from 'dompurify';
import { renderMarkdown } from '@/lib/markdown';
import { parseVideoUrl } from '@/lib/video-embed';
import {
  Download, ExternalLink, Play, Loader2, Terminal, Lock, Eye, RotateCcw,
  Bot, AlertTriangle, BarChart3, Globe, FileText, Code2, CheckCircle2, XCircle, Check, X,
} from 'lucide-react';
import { metaFor, asString, type ContentBlock } from './blocks';
import s from './studio.module.css';

import { useState, useEffect } from 'react';
import { executionService, type PlaygroundResult } from '@/services/execution.service';
import type { AssignmentSubmitResult } from '@/services/student.service';

export default function CellPreview({ block }: { block: ContentBlock }) {
  const meta = metaFor(block.module_type);
  const Icon = meta.icon;
  const d = block.content_data ?? {};

  return (
    <div className={s.pvCell}>
      <h4 className={s.pvTitle}><Icon size={15} color="#7c3aed" /> {block.title || meta.label}</h4>
      {renderBody(block.module_type, d, block)}
    </div>
  );
}

function InteractiveQuizBlock({ d, block }: { d: Record<string, unknown>; block?: ContentBlock }) {
  const pass = typeof d.pass_threshold === 'number' ? d.pass_threshold : 70;
  const attempts = typeof d.max_attempts === 'number' ? d.max_attempts : 3;
  const rawQs = (block as any)?.questions || d.inline_questions || d.questions;
  const qs: any[] = Array.isArray(rawQs) ? rawQs : [];

  const [selected, setSelected] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);

  if (qs.length === 0) {
    return (
      <p className={s.qOpts} style={{ fontSize: 12.5, color: '#6b7280', fontStyle: 'italic', marginTop: 4 }}>
        No questions found in this quiz block.
      </p>
    );
  }

  let correctCount = 0;
  if (submitted) {
    qs.forEach((q, i) => {
      const corr = q.correct_answer || ('ABCDEF'[q.correct_index] ?? '');
      if (selected[i] === corr) {
        correctCount++;
      }
    });
  }

  const scorePct = Math.round((correctCount / qs.length) * 100);
  const passed = scorePct >= pass;

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
        <p className={s.qOpts} style={{ margin: 0 }}>
          <b>Auto-graded Quiz</b> · pass ≥ {pass}% · {attempts} attempts max
        </p>
        {submitted && (
          <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 5,
            fontSize: 12, fontWeight: 700, padding: '4px 10px', borderRadius: 20,
            background: passed ? '#dcfce7' : '#fee2e2',
            color: passed ? '#15803d' : '#b91c1c'
          }}>
            {passed ? <Check size={13} /> : <X size={13} />}
            {passed ? `Passed ${scorePct}%` : `Failed ${scorePct}%`} ({correctCount}/{qs.length})
          </span>
        )}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {qs.map((q: any, i: number) => {
          const qText = q.question_text || q.question || `Question ${i + 1}`;
          const rawOpts = q.options;
          const optsList: string[] = Array.isArray(rawOpts)
            ? rawOpts
            : typeof rawOpts === 'object' && rawOpts !== null
            ? Object.values(rawOpts)
            : [];
          const corr = q.correct_answer || ('ABCDEF'[q.correct_index] ?? '');
          const userSel = selected[i];

          return (
            <div key={i} style={{ padding: '12px 14px', background: '#ffffff', borderRadius: 10, border: '1px solid #e5e7eb', boxShadow: '0 1px 2px rgba(0,0,0,0.03)' }}>
              <p style={{ margin: '0 0 8px 0', fontSize: 13.5, fontWeight: 600, color: '#111827' }}>
                {i + 1}. {qText}
              </p>
              {optsList.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12.5 }}>
                  {optsList.map((opt: string, oi: number) => {
                    const letter = 'ABCDEF'[oi] || '';
                    const isSelected = userSel === letter;
                    const isCorrect = corr === letter;

                    let bg = '#f9fafb';
                    let border = '#e5e7eb';
                    let color = '#374151';

                    if (submitted) {
                      if (isCorrect) {
                        bg = '#f0fdf4';
                        border = '#86efac';
                        color = '#15803d';
                      } else if (isSelected && !isCorrect) {
                        bg = '#fef2f2';
                        border = '#fca5a5';
                        color = '#b91c1c';
                      }
                    } else if (isSelected) {
                      bg = 'var(--primary-soft, #ede9fe)';
                      border = 'var(--primary, #7c3aed)';
                      color = 'var(--primary-hover, #6d28d9)';
                    }

                    return (
                      <button
                        key={oi}
                        disabled={submitted}
                        onClick={() => setSelected(prev => ({ ...prev, [i]: letter }))}
                        style={{
                          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                          textAlign: 'left', width: '100%', padding: '8px 12px', borderRadius: 8,
                          background: bg, border: `1px solid ${border}`, color: color,
                          fontWeight: isSelected || (submitted && isCorrect) ? 600 : 400,
                          cursor: submitted ? 'default' : 'pointer',
                          transition: 'all 0.15s ease'
                        }}
                      >
                        <div>
                          <span style={{ fontWeight: 700, marginRight: 8, display: 'inline-block', width: 20 }}>{letter}.</span>
                          {opt}
                        </div>
                        {submitted && isCorrect && (
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 700, color: '#16a34a' }}>
                            <Check size={13} /> Correct
                          </span>
                        )}
                        {submitted && isSelected && !isCorrect && (
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 700, color: '#dc2626' }}>
                            <X size={13} /> Incorrect
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}

              {submitted && q.explanation && (
                <div style={{ marginTop: 8, padding: '6px 10px', background: '#f3f4f6', borderRadius: 6, fontSize: 12, color: '#4b5563' }}>
                  <b>Explanation:</b> {q.explanation}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div style={{ marginTop: 12, display: 'flex', gap: 10, alignItems: 'center' }}>
        {!submitted ? (
          <button
            onClick={() => setSubmitted(true)}
            disabled={Object.keys(selected).length === 0}
            style={{
              padding: '7px 16px', borderRadius: 8, background: 'var(--primary, #7c3aed)', color: '#ffffff',
              fontWeight: 600, fontSize: 13, border: 'none', cursor: 'pointer',
              opacity: Object.keys(selected).length === 0 ? 0.5 : 1
            }}
          >
            Submit Quiz
          </button>
        ) : (
          <button
            onClick={() => { setSubmitted(false); setSelected({}); }}
            style={{
              padding: '6px 14px', borderRadius: 8, background: '#f3f4f6', color: '#374151',
              fontWeight: 600, fontSize: 13, border: '1px solid #d1d5db', cursor: 'pointer'
            }}
          >
            Retake Quiz
          </button>
        )}
      </div>
    </div>
  );
}

function InteractiveVivaBlock({ d, block }: { d: Record<string, unknown>; block?: ContentBlock }) {
  const questions: any[] = Array.isArray(d.questions) ? d.questions : [];
  const pass = typeof d.pass_threshold === 'number' ? d.pass_threshold : 70;

  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const [evaluations, setEvaluations] = useState<Record<number, { score: number; feedback: string }>>({});
  const [evaluating, setEvaluating] = useState(false);

  if (questions.length === 0) {
    return (
      <p className={s.qOpts} style={{ fontSize: 12.5, color: '#6b7280', fontStyle: 'italic' }}>
        No viva questions generated yet.
      </p>
    );
  }

  const handleEvaluate = async () => {
    setEvaluating(true);
    const evals: Record<number, { score: number; feedback: string }> = {};

    questions.forEach((q: any, i: number) => {
      const studentAns = (answers[i] || '').trim().toLowerCase();
      const expectedAns = (q.expected_answer || '').trim().toLowerCase();

      if (!studentAns) {
        evals[i] = { score: 0, feedback: 'No answer provided.' };
        return;
      }

      const keywords = expectedAns.split(/\s+/).filter((w: string) => w.length > 3);
      let matchCount = 0;
      keywords.forEach((kw: string) => {
        if (studentAns.includes(kw)) matchCount++;
      });

      let score = 5;
      if (expectedAns && studentAns.includes(expectedAns)) {
        score = 10;
      } else if (keywords.length > 0) {
        const ratio = matchCount / keywords.length;
        score = Math.min(10, Math.round(5 + ratio * 5));
      }

      let fb = 'Good attempt.';
      if (score >= 9) fb = 'Excellent! Clear and accurate response.';
      else if (score >= 7) fb = 'Good response covering key concepts.';
      else if (score >= 5) fb = 'Partial answer. Make sure to cover expected concepts in detail.';
      else fb = 'Answer differs significantly from expected response.';

      evals[i] = { score, feedback: fb };
    });

    setEvaluations(evals);
    setSubmitted(true);
    setEvaluating(false);
  };

  let totalScoreSum = 0;
  Object.values(evaluations).forEach(e => { totalScoreSum += e.score; });
  const scorePct = questions.length > 0 ? Math.round((totalScoreSum / (questions.length * 10)) * 100) : 0;
  const passed = scorePct >= pass;

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
        <p className={s.qOpts} style={{ margin: 0 }}>
          <b>AI Interactive Viva</b> · {questions.length} question{questions.length === 1 ? '' : 's'} · pass ≥ {pass}%
        </p>
        {submitted && (
          <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 5,
            fontSize: 12, fontWeight: 700, padding: '4px 10px', borderRadius: 20,
            background: passed ? '#dcfce7' : '#fee2e2',
            color: passed ? '#15803d' : '#b91c1c'
          }}>
            {passed ? <Check size={13} /> : <X size={13} />}
            {passed ? `Passed Viva ${scorePct}%` : `Failed Viva ${scorePct}%`}
          </span>
        )}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        {questions.map((q: any, i: number) => {
          const evalRes = evaluations[i];
          return (
            <div key={i} style={{ padding: '12px 14px', background: '#ffffff', borderRadius: 10, border: '1px solid #e5e7eb', boxShadow: '0 1px 2px rgba(0,0,0,0.03)' }}>
              <p style={{ margin: '0 0 6px 0', fontSize: 13.5, fontWeight: 600, color: '#111827', display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <span style={{ color: 'var(--primary, #7c3aed)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <Bot size={14} /> AI Q{i + 1}:
                </span>
                <span>{q.question || `Question ${i + 1}`}</span>
              </p>

              <textarea
                value={answers[i] || ''}
                disabled={submitted || evaluating}
                onChange={e => setAnswers(prev => ({ ...prev, [i]: e.target.value }))}
                placeholder="Type your viva response here..."
                rows={2}
                style={{
                  width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid #d1d5db',
                  fontSize: 13, fontFamily: 'inherit', resize: 'vertical', marginTop: 4
                }}
              />

              {evalRes && (
                <div style={{ marginTop: 8, padding: '8px 10px', borderRadius: 8, background: evalRes.score >= 7 ? '#f0fdf4' : '#fffbeb', border: `1px solid ${evalRes.score >= 7 ? '#bbf7d0' : '#fef3c7'}` }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 }}>
                    <span style={{ fontSize: 12, fontWeight: 700, color: evalRes.score >= 7 ? '#15803d' : '#b45309' }}>
                      AI Score: {evalRes.score}/10
                    </span>
                  </div>
                  <p style={{ margin: 0, fontSize: 12, color: '#374151' }}><b>Feedback:</b> {evalRes.feedback}</p>
                  {q.expected_answer && (
                    <p style={{ margin: '4px 0 0 0', fontSize: 11.5, color: '#6b7280' }}>
                      <b>Model Answer:</b> {q.expected_answer}
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div style={{ marginTop: 14, display: 'flex', gap: 10 }}>
        {!submitted ? (
          <button
            onClick={handleEvaluate}
            disabled={evaluating || Object.values(answers).every(a => !a.trim())}
            style={{
              padding: '8px 18px', borderRadius: 8, background: '#7c3aed', color: '#ffffff',
              fontWeight: 600, fontSize: 13, border: 'none', cursor: 'pointer',
              opacity: Object.values(answers).every(a => !a.trim()) ? 0.5 : 1
            }}
          >
            {evaluating ? 'AI Evaluating...' : 'Submit Viva Responses'}
          </button>
        ) : (
          <button
            onClick={() => { setSubmitted(false); setEvaluations({}); }}
            style={{
              padding: '6px 14px', borderRadius: 8, background: '#f3f4f6', color: '#374151',
              fontWeight: 600, fontSize: 13, border: '1px solid #d1d5db', cursor: 'pointer'
            }}
          >
            Retry Viva
          </button>
        )}
      </div>
    </div>
  );
}

function InteractiveCodeBlock({ d }: { d: Record<string, unknown> }) {
  const initialCode = asString(d.code) || '';
  const lang = asString(d.language) || 'python';
  const isRunnable = d.runnable !== false;

  const [code, setCode] = useState(initialCode);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<PlaygroundResult | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setCode(asString(d.code) || '');
  }, [d.code]);

  const handleRun = async () => {
    if (!code.trim()) return;
    setRunning(true);
    setResult(null);
    setError('');
    try {
      const res = await executionService.runPlayground({
        code,
        language: lang,
        stdin: asString(d.stdin) || '',
        packages: asString(d.packages) || undefined,
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Execution failed');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div style={{ borderRadius: 10, border: '1px solid #e5e7eb', overflow: 'hidden', background: '#f9fafb', marginTop: 8 }}>
      {/* IDE Header Bar */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', background: '#f3f4f6', borderBottom: '1px solid #e5e7eb' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.5px', color: 'var(--primary, #7c3aed)', background: 'var(--primary-soft, #ede9fe)', padding: '2px 8px', borderRadius: 6, border: '1px solid #ddd6fe' }}>
            {lang}
          </span>
          <span style={{ fontSize: 12, color: '#6b7280', fontWeight: 500 }}>
            {isRunnable ? 'Interactive Code Runner' : 'Read-only Snippet'}
          </span>
        </div>

        {isRunnable && (
          <button
            onClick={handleRun}
            disabled={running}
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 6, padding: '5px 14px', borderRadius: 6,
              background: 'var(--primary, #7c3aed)', color: '#fff', fontSize: 12, fontWeight: 600, border: 'none', cursor: running ? 'not-allowed' : 'pointer',
              boxShadow: '0 1px 3px rgba(124, 58, 237, 0.3)', opacity: running ? 0.7 : 1, transition: 'all 0.15s ease'
            }}
          >
            {running ? <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} /> : <Play size={13} fill="currentColor" />}
            {running ? 'Executing…' : 'Run Code'}
          </button>
        )}
      </div>

      {/* Code Editor / Viewer */}
      <textarea
        value={code}
        onChange={e => setCode(e.target.value)}
        spellCheck={false}
        placeholder={`# Enter ${lang} code here`}
        style={{
          width: '100%', minHeight: 130, padding: '14px 16px', margin: 0,
          background: 'var(--editor-bg, #18181b)', color: 'var(--editor-text, #f4f4f5)', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
          fontSize: 13, lineHeight: 1.5, border: 'none', resize: 'vertical', outline: 'none', boxSizing: 'border-box'
        }}
      />

      {error && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '8px 14px', background: '#fef2f2', borderTop: '1px solid #fee2e2', color: '#b91c1c', fontSize: 12.5, fontWeight: 500 }}>
          <AlertTriangle size={14} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {/* Execution Output Console */}
      {result && (
        <div style={{ borderTop: '1px solid var(--editor-border, #27272a)', background: 'var(--editor-bg, #18181b)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '6px 14px', background: '#1f1f23', borderBottom: '1px solid var(--editor-border, #27272a)', fontSize: 12, fontWeight: 600, color: result.status_id === 3 ? '#4ade80' : '#f87171' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Terminal size={13} />
              <span>{result.status_id === 3 ? 'Execution Succeeded' : (result.status || 'Execution Failed')}</span>
            </div>
            {result.time_ms != null && (
              <span style={{ fontSize: 11, color: '#9ca3af', fontWeight: 400 }}>
                Elapsed: {result.time_ms}ms
              </span>
            )}
          </div>
          <pre style={{ margin: 0, padding: '12px 14px', fontSize: 12.5, fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', color: 'var(--editor-text, #f4f4f5)', whiteSpace: 'pre-wrap', wordBreak: 'break-word', maxHeight: 220, overflow: 'auto' }}>
            {result.compile_output || result.stderr || result.stdout || '(No output produced)'}
          </pre>
          {result.images && result.images.length > 0 && (
            <div style={{ padding: '12px 14px', background: '#121215', borderTop: '1px solid var(--editor-border, #27272a)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, fontWeight: 600, color: '#c4b5fd', marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                <BarChart3 size={13} />
                <span>Generated Visual Output ({result.images.length} plot{result.images.length > 1 ? 's' : ''})</span>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
                {result.images.map((img, idx) => (
                  <div key={idx} style={{ background: '#ffffff', borderRadius: 8, padding: 8, border: '1px solid #374151', maxWidth: '100%', overflow: 'hidden' }}>
                    <img src={img} alt={`Plot output ${idx + 1}`} style={{ maxWidth: '100%', maxHeight: 400, borderRadius: 4, display: 'block' }} />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function InteractiveAssignBlock({ d, block }: { d: Record<string, unknown>; block?: ContentBlock }) {
  const lang = asString(d.language) || 'python';
  const pass = typeof d.pass_threshold === 'number' ? d.pass_threshold : 60;
  const instructions = asString(d.instructions);
  const starterCode = asString(d.starter_code);
  const tests = Array.isArray(d.test_cases) ? (d.test_cases as Array<{ input?: string; expected?: string; hidden?: boolean; weight?: number }>) : [];
  const publicTests = tests.filter(t => !t.hidden);
  const hiddenTests = tests.filter(t => t.hidden);

  const [code, setCode] = useState(starterCode);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<AssignmentSubmitResult | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setCode(asString(d.starter_code));
  }, [d.starter_code]);

  const handleSubmit = async () => {
    if (!code.trim()) {
      setError('Please write your solution code before submitting.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      if (tests.length === 0) {
        const run = await executionService.runPlayground({ code, language: lang, stdin: '' });
        const ok = (run.exit_code ?? 0) === 0 && !run.stderr;
        setResult({
          score: ok ? 100 : 0,
          best_score: ok ? 100 : 0,
          passed: ok,
          threshold: pass,
          passed_tests: ok ? 1 : 0,
          total_tests: 1,
          attempts_used: 1,
          results: [{
            index: 0,
            passed: ok,
            hidden: false,
            input: '',
            expected: '(program exits cleanly)',
            actual: (run.stdout || '').trim(),
            stderr: run.stderr || undefined,
            status: ok ? 'Accepted' : (run.status || 'Error'),
          }],
        });
      } else {
        // Preview mode runs as instructor: evaluate each test via /execution/playground
        // rather than calling student-only /student/prelab/<id>/assignment/submit (403).
        const evalResults = [];
        let totalWeight = 0;
        let earnedWeight = 0;
        let passedTests = 0;
        for (let idx = 0; idx < tests.length; idx++) {
          const t = tests[idx];
          const w = Number(t.weight ?? 1) || 1;
          totalWeight += w;
          const run = await executionService.runPlayground({ code, language: lang, stdin: t.input || '' });
          const actual = (run.stdout || '').trim();
          const expected = (t.expected || '').trim();
          const ok = (run.exit_code ?? 0) === 0 && actual === expected;
          if (ok) {
            earnedWeight += w;
            passedTests += 1;
          }
          evalResults.push({
            index: idx,
            passed: ok,
            hidden: !!t.hidden,
            input: t.hidden ? undefined : (t.input || ''),
            expected: t.hidden ? undefined : expected,
            actual: t.hidden ? undefined : actual,
            stderr: t.hidden ? undefined : (run.stderr || undefined),
            status: ok ? 'Accepted' : (run.status || 'Wrong Answer'),
          });
        }
        const score = totalWeight > 0 ? Math.round((earnedWeight / totalWeight) * 100) : 0;
        setResult({
          score,
          best_score: score,
          passed: score >= pass,
          threshold: pass,
          passed_tests: passedTests,
          total_tests: tests.length,
          attempts_used: 1,
          results: evalResults,
        });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Submission failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginTop: 6 }}>
      {/* 1. Meta Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, padding: '10px 14px', background: '#f8fafc', borderRadius: 10, border: '1px solid #e2e8f0' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: '#7c3aed', background: '#f3e8ff', padding: '3px 10px', borderRadius: 6, border: '1px solid #d8b4fe' }}>
            {lang.toUpperCase()}
          </span>
          <span style={{ fontSize: 13, fontWeight: 700, color: '#1e293b' }}>
            Graded Coding Assignment · Pass ≥ {pass}%
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12, fontWeight: 600 }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: 'var(--primary, #7c3aed)', background: 'var(--primary-soft, #ede9fe)', padding: '2px 8px', borderRadius: 6, border: '1px solid #ddd6fe' }}>
            <Globe size={12} /> {publicTests.length} Public Test{publicTests.length === 1 ? '' : 's'}
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: '#d97706', background: '#fffbeb', padding: '2px 8px', borderRadius: 6, border: '1px solid #fde68a' }}>
            <Lock size={12} /> {hiddenTests.length} Private Hidden
          </span>
        </div>
      </div>

      {/* 2. Instructions / Problem Statement in Formatted Markdown */}
      {instructions ? (
        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 10, padding: '16px 18px', boxShadow: '0 1px 2px rgba(0,0,0,0.03)' }}>
          <div style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', color: '#64748b', letterSpacing: '0.05em', marginBottom: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
            <FileText size={14} /> Task Instructions &amp; Requirements
          </div>
          <div
            className={s.preview}
            style={{ minHeight: 0, border: 'none', padding: 0, fontSize: 13.5, lineHeight: 1.6 }}
            dangerouslySetInnerHTML={{ __html: renderMarkdown(instructions) }}
          />
        </div>
      ) : (
        <p className={s.qOpts} style={{ fontStyle: 'italic', color: '#94a3b8' }}>No instructions set for this task.</p>
      )}

      {/* 3. Public Sample Test Cases Display */}
      {publicTests.length > 0 && (
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: '14px 16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#2563eb', marginBottom: 10 }}>
            <Eye size={15} /> Public Sample Test Cases ({publicTests.length})
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 10 }}>
            {publicTests.map((t, idx) => (
              <div key={idx} style={{ background: '#ffffff', border: '1px solid #cbd5e1', borderRadius: 8, padding: '10px 12px', fontSize: 12 }}>
                <div style={{ fontWeight: 700, color: '#334155', marginBottom: 6, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span>Sample Test #{idx + 1}</span>
                  <span style={{ fontSize: 10.5, color: '#64748b', fontWeight: 600 }}>Weight: {t.weight ?? 1}</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div>
                    <span style={{ color: '#64748b', fontSize: 11, fontWeight: 600 }}>Input (stdin):</span>
                    <pre style={{ margin: '2px 0 0', padding: '6px 8px', background: '#0f172a', color: '#38bdf8', borderRadius: 6, fontFamily: 'monospace', fontSize: 11.5, overflowX: 'auto' }}>
                      {t.input || '(empty input)'}
                    </pre>
                  </div>
                  <div>
                    <span style={{ color: '#64748b', fontSize: 11, fontWeight: 600 }}>Expected Output:</span>
                    <pre style={{ margin: '2px 0 0', padding: '6px 8px', background: '#0f172a', color: '#4ade80', borderRadius: 6, fontFamily: 'monospace', fontSize: 11.5, overflowX: 'auto' }}>
                      {t.expected || '(empty expected)'}
                    </pre>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 4. Hidden Private Test Cases Notice */}
      {hiddenTests.length > 0 && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 10, fontSize: 12.5, color: '#92400e' }}>
          <Lock size={16} color="#b45309" />
          <span>
            <b>{hiddenTests.length} Private Hidden Test Case{hiddenTests.length === 1 ? '' : 's'}</b> — evaluated silently during grading to prevent hardcoded solutions.
          </span>
        </div>
      )}

      {/* 5. Code IDE Terminal */}
      <div style={{ borderRadius: 10, border: '1px solid var(--editor-border, #27272a)', overflow: 'hidden', background: 'var(--editor-bg, #18181b)', boxShadow: '0 4px 12px rgba(0,0,0,0.15)' }}>
        {/* Terminal Header Bar */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', background: '#1f1f23', borderBottom: '1px solid var(--editor-border, #27272a)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#ef4444' }} />
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#eab308' }} />
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#22c55e' }} />
            </div>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700, color: 'var(--editor-text, #f4f4f5)', marginLeft: 6, letterSpacing: '0.02em' }}>
              <Code2 size={14} /> {lang.toUpperCase()} IDE Code Terminal
            </span>
          </div>
          <span style={{ fontSize: 11, color: '#9ca3af', fontWeight: 600 }}>
            {code.split('\n').length} Lines
          </span>
        </div>

        {/* Code Editor Area */}
        <textarea
          value={code}
          onChange={e => setCode(e.target.value)}
          spellCheck={false}
          placeholder={`# Write your ${lang} solution code here`}
          style={{
            width: '100%', minHeight: 180, padding: '14px 16px', margin: 0,
            background: 'var(--editor-bg, #18181b)', color: 'var(--editor-text, #f4f4f5)', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
            fontSize: 13, lineHeight: 1.5, border: 'none', resize: 'vertical', outline: 'none', boxSizing: 'border-box'
          }}
        />
      </div>

      {error && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '10px 14px', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 8, color: '#991b1b', fontSize: 12.5, fontWeight: 600 }}>
          <AlertTriangle size={14} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}

      {/* 6. Submit Action & Terminal Results Display */}
      {!result ? (
        <button
          onClick={handleSubmit}
          disabled={submitting}
          style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8, padding: '11px 22px', borderRadius: 8,
            background: 'linear-gradient(135deg, var(--primary-light, #9333ea), var(--primary, #7c3aed))', color: '#ffffff', fontSize: 14, fontWeight: 700, border: 'none', cursor: submitting ? 'not-allowed' : 'pointer',
            boxShadow: '0 4px 12px rgba(124, 58, 237, 0.3)', opacity: submitting ? 0.7 : 1
          }}
        >
          {submitting ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Play size={16} fill="currentColor" />}
          {submitting ? 'Executing & Grading Test Suite…' : 'Run & Grade Solution'}
        </button>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {/* Status Result Banner */}
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderRadius: 10,
            background: result.passed ? '#f0fdf4' : '#fef2f2', border: `1.5px solid ${result.passed ? '#86efac' : '#fca5a5'}`
          }}>
            <div>
              <h4 style={{ margin: 0, display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 15, fontWeight: 800, color: result.passed ? '#15803d' : '#b91c1c' }}>
                {result.passed ? <CheckCircle2 size={17} /> : <XCircle size={17} />}
                {result.passed ? 'Assignment Passed!' : 'Task Not Passed Yet'}
              </h4>
              <p style={{ margin: '4px 0 0', fontSize: 13, color: result.passed ? '#166534' : '#991b1b' }}>
                Score: <b>{result.score}%</b> (Pass threshold: {result.threshold}%) · Passed {result.passed_tests} of {result.total_tests} tests
              </p>
            </div>
            <button
              onClick={() => setResult(null)}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 14px', borderRadius: 6,
                background: '#ffffff', border: '1px solid #cbd5e1', color: '#334155', fontSize: 12.5, fontWeight: 700, cursor: 'pointer'
              }}
            >
              <RotateCcw size={14} /> Retry Task
            </button>
          </div>

          {/* Detailed Test Results Console */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {result.results.map((r, idx) => (
              <div key={idx} style={{ border: '1px solid #cbd5e1', borderRadius: 8, overflow: 'hidden', background: '#ffffff' }}>
                <div style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '9px 14px', fontSize: 13, fontWeight: 700,
                  background: r.passed ? '#f0fdf4' : '#fef2f2', color: r.passed ? '#15803d' : '#b91c1c'
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    {r.passed ? <Check size={14} /> : <X size={14} />}
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      Test Case #{r.index + 1}
                      {r.hidden
                        ? <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>(<Lock size={12} /> Hidden Private)</span>
                        : <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>(<Globe size={12} /> Public Sample)</span>}
                    </span>
                  </div>
                  <span style={{ fontSize: 12, fontWeight: 800 }}>{r.passed ? 'PASSED' : r.status || 'FAILED'}</span>
                </div>

                {!r.hidden && (
                  <div style={{ padding: '12px 14px', background: 'var(--editor-bg, #18181b)', color: 'var(--editor-text, #f4f4f5)', fontSize: 12, display: 'grid', gap: 8, fontFamily: 'monospace' }}>
                    {r.input ? <div><span style={{ color: '#94a3b8' }}>stdin:</span><pre style={{ margin: '2px 0 0', color: '#38bdf8', whiteSpace: 'pre-wrap' }}>{r.input}</pre></div> : null}
                    <div><span style={{ color: '#94a3b8' }}>expected output:</span><pre style={{ margin: '2px 0 0', color: '#4ade80', whiteSpace: 'pre-wrap' }}>{r.expected}</pre></div>
                    <div><span style={{ color: '#94a3b8' }}>actual output:</span><pre style={{ margin: '2px 0 0', color: r.passed ? '#4ade80' : '#f87171', whiteSpace: 'pre-wrap' }}>{r.actual || '(no output)'}</pre></div>
                    {r.stderr ? <div><span style={{ color: '#ef4444', fontWeight: 700 }}>stderr:</span><pre style={{ margin: '2px 0 0', color: '#f87171', whiteSpace: 'pre-wrap' }}>{r.stderr}</pre></div> : null}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function renderBody(type: string, d: Record<string, unknown>, block?: ContentBlock) {
  switch (type) {
    case 'markdown':
    case 'reading':
      return <div className={s.preview} style={{ minHeight: 0, border: 'none', padding: 0 }}
        dangerouslySetInnerHTML={{ __html: renderMarkdown(asString(d.markdown || d.md || d.text || d.content || d.body)) }} />;

    case 'text': {
      const html = asString(d.html);
      const clean = typeof window === 'undefined' ? '' : DOMPurify.sanitize(html);
      return <div className={s.preview} style={{ minHeight: 0, border: 'none', padding: 0 }}
        dangerouslySetInnerHTML={{ __html: clean }} />;
    }

    case 'code':
    case 'code_example':
      return <InteractiveCodeBlock d={d} />;

    case 'image': {
      const url = asString(d.url);
      if (!url) return <p className={s.qOpts}>No image URL set.</p>;
      return (
        <figure style={{ margin: 0 }}>
          <div className={s.mediaPreview} style={{ marginTop: 0 }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img className={s.mediaImg} src={safeUrl(url)} alt={asString(d.alt)} />
          </div>
          {asString(d.caption) && <figcaption className={s.qOpts} style={{ textAlign: 'center', marginTop: 6 }}>{asString(d.caption)}</figcaption>}
        </figure>
      );
    }

    case 'video': {
      const parsed = parseVideoUrl(asString(d.url));
      if (parsed.kind === 'invalid') return <p className={s.qOpts}>{parsed.error || 'No valid video URL set.'}</p>;
      if (parsed.kind === 'video') {
        return (
          <div className={s.mediaPreview} style={{ marginTop: 0 }}>
            <video className={s.embedFrame} src={parsed.src} controls style={{ background: '#000' }} />
          </div>
        );
      }
      return (
        <div className={s.mediaPreview} style={{ marginTop: 0 }}>
          <iframe className={s.embedFrame} src={parsed.src} title="video"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"
            allowFullScreen
            sandbox="allow-scripts allow-same-origin allow-popups allow-presentation" />
        </div>
      );
    }

    case 'pdf': {
      const url = safeUrl(asString(d.url));
      if (!url) return <p className={s.qOpts}>No valid PDF URL set.</p>;
      return (
        <div className={s.mediaPreview} style={{ marginTop: 0 }}>
          <iframe className={s.embedFrame} src={url} title="pdf" allow="fullscreen" />
        </div>
      );
    }

    case 'html': {
      const htmlDoc = asString(d.html);
      return (
        <div style={{ borderRadius: 10, border: '1px solid #cbd5e1', overflow: 'hidden', background: '#ffffff', boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: '#0f172a', display: 'flex', alignItems: 'center', gap: 6 }}>
              <Globe size={14} color="var(--primary, #7c3aed)" /> Live HTML/CSS Interactive Simulation
            </span>
            <span style={{ fontSize: 10.5, fontWeight: 600, color: '#2563eb', background: '#eff6ff', padding: '2px 8px', borderRadius: 4, border: '1px solid #bfdbfe' }}>
              Sandboxed Iframe
            </span>
          </div>
          {htmlDoc ? (
            <div style={{ width: '100%', minHeight: 280, height: 360, position: 'relative' }}>
              <iframe
                className={s.embedFrame}
                title="html-embed"
                srcDoc={htmlDoc}
                style={{ width: '100%', height: '100%', border: 'none', background: '#ffffff' }}
                sandbox="allow-scripts allow-popups allow-forms"
              />
            </div>
          ) : (
            <p className={s.qOpts} style={{ padding: 14, margin: 0, color: '#94a3b8' }}>No HTML content provided for this simulation.</p>
          )}
        </div>
      );
    }

    case 'link': {
      const url = safeUrl(asString(d.url));
      return (
        <div>
          {url ? (
            <a className={s.pvLink} href={url} target="_blank" rel="noopener noreferrer">
              <ExternalLink size={14} /> {asString(d.label) || url || 'Open link'}
            </a>
          ) : (
            <span className={s.qOpts}>No valid URL set.</span>
          )}
          {asString(d.description) && <p className={s.qOpts} style={{ marginTop: 8 }}>{asString(d.description)}</p>}
        </div>
      );
    }

    case 'file': {
      const url = safeUrl(asString(d.url));
      const name = asString(d.filename) || 'Download file';
      return url ? (
        <a className={s.pvLink} href={url} target="_blank" rel="noopener noreferrer">
          <Download size={14} /> {name} <span style={{ opacity: .6 }}>({asString(d.kind) || 'file'})</span>
        </a>
      ) : (
        <span className={s.qOpts}>No valid file URL set.</span>
      );
    }

    case 'quiz':
      return <InteractiveQuizBlock d={d} block={block} />;

    case 'assign':
      return <InteractiveAssignBlock d={d} block={block} />;

    case 'viva':
      return <InteractiveVivaBlock d={d} block={block} />;

    default:
      return <p className={s.qOpts}>Unsupported block type: {type}</p>;
  }
}