'use client';

/**
 * ProblemSolverPage — shared split-screen solver used by BOTH portals:
 *   /student/practice/[slug]         (StudentShell)
 *   /practice/library/[slug]         (IndividualShell)
 *
 * Features:
 *   - Left: problem description / examples / constraints / hints / submissions
 *   - Right: Monaco code editor + language selector + Run / Submit buttons
 *   - Live "Run" against sample test cases (uses the NexLab Docker runner)
 *   - "Submit" runs all hidden cases, awards XP, updates streak
 */

import { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import DOMPurify from 'dompurify';
import {
  ArrowLeft, ChevronLeft, ChevronRight, ChevronDown, ChevronUp, RotateCcw,
  Play, Send, Lightbulb, CheckCircle2, XCircle, Star, X,
  AlertCircle, Zap, Bookmark, Eye, Terminal
} from 'lucide-react';
import CodeEditor from '@/components/editor/code-editor';
import CodeVisualizer from '@/components/student/CodeVisualizer';
import { setCopilotScreenContext, clearCopilotScreenContext } from '@/lib/copilot-context';
import styles from './ProblemSolver.module.css';
import { apiClient } from '@/services/api-client';

// ── Types ─────────────────────────────────────────────────────────────────────

// The backend sends examples as { example_num, example_text, images } where
// example_text is freeform problem text ("Input: …\nOutput: …\nExplanation: …").
// Older / hand-authored data may already be structured. Support both shapes.
interface Example {
  example_num?: number;
  example_text?: string;
  images?: string[];
  input?: string;
  output?: string;
  explanation?: string;
}

interface ProblemDetail {
  id: string; slug: string; lc_id: string; title: string;
  difficulty: 'Easy' | 'Medium' | 'Hard';
  nexlab_topic: string; topics: string[];
  description: string; examples: Example[];
  constraints: string[]; hints: string[];
  acceptance: number | null; xp_reward: number | null;
  starter_code: Record<string, string>;
}

interface SampleCase { id: string; input_data: string; expected: string; }

interface Submission {
  id: string; language: string; status: string;
  runtime_ms: number | null; memory_kb: number | null;
  submitted_at: string; score: number; code?: string;
}

interface CaseResult {
  input: string | null; expected: string | null; output: string;
  passed: boolean | null; time_ms: number | null; status: string;
}

// ── Language starters ─────────────────────────────────────────────────────────

// Starter code that READS FROM STDIN and PRINTS TO STDOUT — this is a
// competitive-programming style judge (it runs `python main.py`, pipes the test
// input to stdin, and compares stdout). A bare `def solution(): pass` prints
// nothing, so these skeletons nudge students toward the correct I/O model.
const DEFAULT_CODE: Record<string, string> = {
  python:
`import sys

def main():
    data = sys.stdin.read().split()
    # TODO: use the parsed input, then print your answer
    print()

main()
`,
  javascript:
`const input = require('fs').readFileSync(0, 'utf8').trim();
// TODO: parse the input, then print your answer with console.log()
console.log();
`,
  java:
`import java.util.*;
import java.io.*;

// The public class MUST be named Main for the runner to execute it.
public class Main {
    public static void main(String[] args) throws IOException {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        // TODO: read input with br.readLine(), then System.out.println(...)
    }
}
`,
  cpp:
`#include <bits/stdc++.h>
using namespace std;

int main() {
    // TODO: read input with cin, then print your answer with cout
    return 0;
}
`,
  c:
`#include <stdio.h>

int main() {
    // TODO: read input with scanf, then print your answer with printf
    return 0;
}
`,
};

const LANGUAGES = [
  { value: 'python',     label: 'Python' },
  { value: 'javascript', label: 'JavaScript' },
  { value: 'java',       label: 'Java' },
  { value: 'cpp',        label: 'C++' },
  { value: 'c',          label: 'C' },
];

// ── Helpers ───────────────────────────────────────────────────────────────────

function diffClass(d: string) {
  if (d === 'Easy') return styles.easy;
  if (d === 'Medium') return styles.medium;
  return styles.hard;
}

function timeSince(iso: string): string {
  const normalized = iso && !/(Z|[+-]\d{2}:?\d{2})$/i.test(iso) ? `${iso}Z` : iso;
  const d = new Date(normalized);
  const diff = Date.now() - d.getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

// Turn a backend example into displayable {input, output, explanation}. When the
// freeform text can't be split into Input/Output, fall back to showing it raw.
function parseExample(ex: Example | string | unknown): { input: string; output: string; explanation: string; raw: string } {
  if (typeof ex === 'string') {
    const text = ex.replace(/\r\n/g, '\n');
    if (!text.trim()) return { input: '', output: '', explanation: '', raw: '' };
    const inM  = text.match(/Input:\s*([\s\S]*?)(?=\n\s*Output:|\n\s*Explanation:|$)/i);
    const outM = text.match(/Output:\s*([\s\S]*?)(?=\n\s*Explanation:|$)/i);
    const expM = text.match(/Explanation:\s*([\s\S]*)$/i);
    const input       = inM  ? inM[1].trim()  : '';
    const output      = outM ? outM[1].trim() : '';
    const explanation = expM ? expM[1].trim() : '';
    if (!input && !output) return { input: '', output: '', explanation: '', raw: text.trim() };
    return { input, output, explanation, raw: '' };
  }
  if (!ex || typeof ex !== 'object') {
    return { input: '', output: '', explanation: '', raw: '' };
  }
  const obj = ex as Example;
  if ((typeof obj.input === 'string' && obj.input.trim()) || (typeof obj.output === 'string' && obj.output.trim())) {
    return {
      input: (typeof obj.input === 'string' ? obj.input : String(obj.input ?? '')).trim(),
      output: (typeof obj.output === 'string' ? obj.output : String(obj.output ?? '')).trim(),
      explanation: (typeof obj.explanation === 'string' ? obj.explanation : '').trim(),
      raw: '',
    };
  }
  const text = (typeof obj.example_text === 'string' ? obj.example_text : '').replace(/\r\n/g, '\n');
  if (!text.trim()) return { input: '', output: '', explanation: '', raw: '' };

  const inM  = text.match(/Input:\s*([\s\S]*?)(?=\n\s*Output:|\n\s*Explanation:|$)/i);
  const outM = text.match(/Output:\s*([\s\S]*?)(?=\n\s*Explanation:|$)/i);
  const expM = text.match(/Explanation:\s*([\s\S]*)$/i);

  const input       = inM  ? inM[1].trim()  : '';
  const output      = outM ? outM[1].trim() : '';
  const explanation = expM ? expM[1].trim() : '';

  // Couldn't parse a structured example → show the whole thing verbatim.
  if (!input && !output) return { input: '', output: '', explanation: '', raw: text.trim() };
  return { input, output, explanation, raw: '' };
}

function normalizeStringArray(val: unknown, splitOnComma = false): string[] {
  if (Array.isArray(val)) {
    return val
      .map(item => (typeof item === 'string' ? item : item == null ? '' : String(item)))
      .map(s => s.trim())
      .filter(Boolean);
  }
  if (typeof val === 'string') {
    const raw = val.replace(/\r\n/g, '\n').trim();
    if (!raw) return [];
    const sep = splitOnComma && !raw.includes('\n') ? ',' : '\n';
    return raw.split(sep).map(s => s.trim()).filter(Boolean);
  }
  return [];
}

function normalizeExamples(val: unknown): Example[] {
  if (!Array.isArray(val)) {
    if (typeof val === 'string' && val.trim()) {
      return [{ example_text: val.trim() }];
    }
    return [];
  }
  return val
    .map((item): Example | null => {
      if (typeof item === 'string') {
        return item.trim() ? { example_text: item.trim() } : null;
      }
      if (item && typeof item === 'object') {
        return item as Example;
      }
      return null;
    })
    .filter((item): item is Example => item !== null);
}

function normalizeProblem(raw: unknown): ProblemDetail | null {
  if (!raw || typeof raw !== 'object') return null;
  const p = raw as Partial<ProblemDetail> & Record<string, unknown>;
  const starterRaw = p.starter_code;
  const starter_code: Record<string, string> =
    starterRaw && typeof starterRaw === 'object' && !Array.isArray(starterRaw)
      ? (starterRaw as Record<string, string>)
      : {};
  return {
    ...(p as ProblemDetail),
    topics: normalizeStringArray(p.topics, true),
    examples: normalizeExamples(p.examples),
    constraints: normalizeStringArray(p.constraints, false),
    hints: normalizeStringArray(p.hints, false),
    starter_code,
  };
}

function formatAcceptancePct(val?: number | null): string {
  if (val == null || Number.isNaN(val)) return '—';
  const pct = val > 1 ? val : val * 100;
  return `${Math.min(100, Math.max(0, Math.round(pct * 10) / 10))}%`;
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function parseDescriptionMarkdown(raw: string): string {
  if (!raw) return '';
  // Normalize CRLF
  let text = raw.replace(/\r\n/g, '\n');

  // Protect fenced code blocks first
  const codeBlocks: string[] = [];
  text = text.replace(/```[a-zA-Z0-9_-]*\n([\s\S]*?)```/g, (_, code: string) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre><code>${escapeHtml(code.replace(/\n$/, ''))}</code></pre>`);
    return `\u0000CODEBLOCK_${idx}\u0000`;
  });

  // Protect inline code
  const inlineCodes: string[] = [];
  text = text.replace(/`([^`\n]+)`/g, (_, code: string) => {
    const idx = inlineCodes.length;
    inlineCodes.push(`<code>${escapeHtml(code)}</code>`);
    return `\u0000INLINECODE_${idx}\u0000`;
  });

  // Bold **...**
  text = text.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');

  // Split into blocks by blank lines and handle bullet lists + paragraphs
  const blocks = text.split(/\n{2,}/);
  const htmlBlocks = blocks.map((block) => {
    const trimmed = block.trim();
    if (!trimmed) return '';
    if (/^\u0000CODEBLOCK_\d+\u0000$/.test(trimmed)) return trimmed;
    if (/^<(p|pre|ul|ol|div|h[1-6]|blockquote)\b/i.test(trimmed)) return trimmed;

    const lines = trimmed.split('\n');
    const isList = lines.every((l) => /^\s*[-*]\s+/.test(l));
    if (isList) {
      const items = lines.map((l) => `<li>${l.replace(/^\s*[-*]\s+/, '').trim()}</li>`).join('');
      return `<ul>${items}</ul>`;
    }
    return `<p>${trimmed.replace(/\n/g, '<br/>')}</p>`;
  });

  let result = htmlBlocks.filter(Boolean).join('\n');
  result = result.replace(/\u0000CODEBLOCK_(\d+)\u0000/g, (_, idx) => codeBlocks[Number(idx)] || '');
  result = result.replace(/\u0000INLINECODE_(\d+)\u0000/g, (_, idx) => inlineCodes[Number(idx)] || '');
  return result;
}

// ── Main Component ────────────────────────────────────────────────────────────

interface ProblemSolverPageProps {
  slug: string;
  baseRoute: string;
}

export default function ProblemSolverPage({ slug, baseRoute }: ProblemSolverPageProps) {
  const router = useRouter();

  // Problem data
  const [problem, setProblem] = useState<ProblemDetail | null>(null);
  const [samples, setSamples] = useState<SampleCase[]>([]);
  const [mySubmissions, setMySubmissions] = useState<Submission[]>([]);
  const [prevSlug, setPrevSlug] = useState<string | null>(null);
  const [nextSlug, setNextSlug] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Editor state
  const [language, setLanguage] = useState('python');
  const [code, setCode] = useState('');
  const [codeByLang, setCodeByLang] = useState<Record<string, string>>({});

  // UI state
  const [leftTab, setLeftTab] = useState<'description' | 'hints' | 'submissions'>(() => {
    if (typeof window !== 'undefined') {
      const t = new URLSearchParams(window.location.search).get('tab');
      if (t === 'hints' || t === 'editorial') return 'hints';
      if (t === 'submissions') return 'submissions';
    }
    return 'description';
  });
  const [mobilePane, setMobilePane] = useState<'problem' | 'code' | 'results'>('problem');
  const [isBookmarked, setIsBookmarked] = useState(false);
  const [bookmarkNotice, setBookmarkNotice] = useState<string | null>(null);
  // T3 — submission timeline diff: which submission is open for side-by-side
  const [diffSub, setDiffSub] = useState<Submission | null>(null);
  const [diffLayout, setDiffLayout] = useState<'auto' | 'stacked' | 'side'>('auto');
  const [rightTab, setRightTab] = useState<'testcases' | 'custom' | 'result' | 'visualize'>('testcases');
  const [customInput, setCustomInput] = useState<string>('');
  const [hintShown, setHintShown] = useState(0);
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [runResults, setRunResults] = useState<CaseResult[]>([]);
  const [runError, setRunError] = useState<string | null>(null);
  const [submitResult, setSubmitResult] = useState<{
    status: string; passed: number; total: number;
    score: number; xp_earned: number; runtime_ms: number | null;
    memory_kb: number | null;
    fail_case?: { input: string; expected: string; output: string };
  } | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Layout: draggable panel split + resizable/collapsible results dock
  const [leftWidth, setLeftWidth] = useState(44);        // percent of the split
  const [resultsHeight, setResultsHeight] = useState(240); // px of the results dock
  const [resultsCollapsed, setResultsCollapsed] = useState(false);
  const solverRef = useRef<HTMLDivElement>(null);
  const rightPanelRef = useRef<HTMLDivElement>(null);
  const dragKind = useRef<null | 'col' | 'row'>(null);

  const openedAt = useRef<number>(Date.now());   // for speed_demon (elapsed since open)
  const draftKey = (lang: string) => `nexlab:draft:${slug}:${lang}`;

  // Keep AI Coach / Copilot synced with the active problem, code, and test output
  useEffect(() => {
    if (!problem) return;
    const lastErr =
      submitError ||
      runError ||
      (submitResult && submitResult.status !== 'Accepted'
        ? `${submitResult.status}${submitResult.fail_case ? ` (expected ${submitResult.fail_case.expected}, got ${submitResult.fail_case.output})` : ''}`
        : undefined);
    const lastOut = submitResult
      ? `${submitResult.status}: ${submitResult.passed}/${submitResult.total} cases (${submitResult.score}%)`
      : runResults.length > 0
      ? runResults.map((r, i) => `Case ${i + 1}: ${r.status}`).join(' | ')
      : undefined;
    setCopilotScreenContext({
      route: `${baseRoute}/${problem.slug}`,
      page_title: problem.title,
      problem_slug: problem.slug,
      problem_title: problem.title,
      difficulty: problem.difficulty,
      language,
      editor_code: code.slice(0, 6000),
      last_error: lastErr,
      last_output: lastOut,
    });
  }, [problem, baseRoute, language, code, submitResult, submitError, runError, runResults]);

  useEffect(() => () => clearCopilotScreenContext(), []);

  // Fetch problem on mount
  useEffect(() => {
    const fetch = async () => {
      setLoading(true);
      openedAt.current = Date.now();   // reset timer for this problem
      try {
        const res = await apiClient.get(`/practice/problems/${slug}`);
        const p = normalizeProblem(res.data?.problem);
        if (!p) {
          setProblem(null);
          return;
        }
        const sc: SampleCase[] = Array.isArray(res.data?.sample_cases) ? res.data.sample_cases : [];
        const subs: Submission[] = Array.isArray(res.data?.my_submissions) ? res.data.my_submissions : [];
        setProblem(p);
        setSamples(sc);
        setMySubmissions(subs);
        setPrevSlug(res.data?.prev_slug || null);
        setNextSlug(res.data?.next_slug || null);

        // Initialise code from saved draft, starter, or default
        const starters: Record<string, string> = {};
        LANGUAGES.forEach(l => {
          const fallback = (p.starter_code?.[l.value]) || DEFAULT_CODE[l.value] || '';
          try {
            const saved = typeof window !== 'undefined' ? window.localStorage.getItem(draftKey(l.value)) : null;
            starters[l.value] = saved !== null ? saved : fallback;
          } catch {
            starters[l.value] = fallback;
          }
        });
        setCodeByLang(starters);
        setCode(starters['python']);

        // Fetch bookmark state for this problem
        apiClient
          .get('/practice/bookmarks/ids')
          .then((bRes) => {
            const starred: string[] = Array.isArray(bRes.data?.starred) ? bRes.data.starred : [];
            setIsBookmarked(starred.includes(p.id));
          })
          .catch(() => {});
      } catch (e) {
        console.error('Problem fetch error:', e);
      } finally {
        setLoading(false);
      }
    };
    fetch();
  }, [slug]);

  // Hand-rolled drag handlers for the vertical panel splitter (col) and the
  // horizontal results-dock resizer (row). No external dependency.
  const startColDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    dragKind.current = 'col';
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  };
  const startRowDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    dragKind.current = 'row';
    document.body.style.cursor = 'row-resize';
    document.body.style.userSelect = 'none';
  };
  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (dragKind.current === 'col' && solverRef.current) {
        const rect = solverRef.current.getBoundingClientRect();
        const pct = ((e.clientX - rect.left) / rect.width) * 100;
        setLeftWidth(Math.min(70, Math.max(26, pct)));
      } else if (dragKind.current === 'row' && rightPanelRef.current) {
        const rect = rightPanelRef.current.getBoundingClientRect();
        const h = rect.bottom - e.clientY;
        setResultsHeight(Math.min(rect.height - 140, Math.max(90, h)));
      }
    };
    const onUp = () => {
      if (dragKind.current) {
        dragKind.current = null;
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
      }
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, []);

  // Persist code edits to localStorage
  const handleCodeChange = (next: string) => {
    setCode(next);
    setCodeByLang(prev => ({ ...prev, [language]: next }));
    try {
      window.localStorage.setItem(draftKey(language), next);
    } catch {
      // ignore storage quota errors
    }
  };

  // Toggle bookmark
  const toggleBookmark = async () => {
    if (!problem) return;
    try {
      const res = await apiClient.post('/practice/bookmarks', { problem_id: problem.id });
      const starred = Boolean(res.data?.starred);
      setIsBookmarked(starred);
      setBookmarkNotice(starred ? 'Added to bookmarks.' : 'Removed from bookmarks.');
      window.setTimeout(() => setBookmarkNotice(null), 3000);
    } catch {
      setBookmarkNotice('Could not update bookmark. Please try again.');
      window.setTimeout(() => setBookmarkNotice(null), 3500);
    }
  };

  // Switch language
  const switchLang = (lang: string) => {
    setCodeByLang(prev => ({ ...prev, [language]: code }));
    setLanguage(lang);
    setCode(codeByLang[lang] || problem?.starter_code?.[lang] || DEFAULT_CODE[lang] || '');
  };

  // Reset code with confirmation when user has unsaved edits
  const resetCode = () => {
    const starter = problem?.starter_code?.[language] || DEFAULT_CODE[language] || '';
    if (code !== starter && typeof window !== 'undefined') {
      const ok = window.confirm('Reset your code to the starter template? Your current edits will be discarded.');
      if (!ok) return;
    }
    setCode(starter);
    setCodeByLang(prev => ({ ...prev, [language]: starter }));
    try {
      window.localStorage.removeItem(draftKey(language));
    } catch {
      // ignore
    }
  };

  // Run against sample cases
  const handleRun = async () => {
    if (!problem) return;
    const useCustom = rightTab === 'custom' && Boolean(customInput.trim());
    setRunning(true);
    setRightTab('result');
    setResultsCollapsed(false);
    setMobilePane('results');
    setRunResults([]);
    setRunError(null);
    setSubmitResult(null);
    setSubmitError(null);
    try {
      const payload: Record<string, string> = { code, language };
      if (useCustom) {
        payload.custom_input = customInput;
      }
      const res = await apiClient.post(`/practice/problems/${slug}/run`, payload);
      setRunResults(Array.isArray(res.data?.results) ? res.data.results : []);
    } catch (e: any) {
      const msg = e?.response?.data?.error || e?.message || 'Run failed. Check the backend logs.';
      setRunError(msg);
      console.error('Run error:', e);
    } finally {
      setRunning(false);
    }
  };

  // Submit (all hidden cases)
  const handleSubmit = async () => {
    if (!problem) return;
    setSubmitting(true);
    setRightTab('result');
    setResultsCollapsed(false);
    setMobilePane('results');
    setRunResults([]);
    setRunError(null);
    setSubmitResult(null);
    setSubmitError(null);
    try {
      const res = await apiClient.post(`/practice/problems/${slug}/submit`, {
        code, language,
        elapsed_sec: Math.round((Date.now() - openedAt.current) / 1000),
      });
      setSubmitResult(res.data);
      // Refresh submissions list
      const detailRes = await apiClient.get(`/practice/problems/${slug}`);
      setMySubmissions(Array.isArray(detailRes.data?.my_submissions) ? detailRes.data.my_submissions : []);
    } catch (e: any) {
      const msg = e?.response?.data?.error || e?.message || 'Submission failed.';
      setSubmitError(msg);
      console.error('Submit error:', e);
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <div className={styles.loadingWrap}>Loading problem…</div>;
  if (!problem) return (
    <div className={styles.loadingWrap} style={{ flexDirection: 'column', gap: 12, textAlign: 'center', padding: '48px 24px' }}>
      <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#0f172a' }}>Problem not found</h2>
      <p style={{ margin: 0, fontSize: 13.5, color: '#64748b', maxWidth: 380 }}>This problem could not be loaded or may no longer be available.</p>
      <div style={{ display: 'flex', gap: 10, marginTop: 6 }}>
        <button type="button" onClick={() => router.push(baseRoute)} style={{ padding: '8px 16px', borderRadius: 10, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 600, fontSize: 13, cursor: 'pointer' }}>Back to Practice Library</button>
        <button type="button" onClick={() => window.location.reload()} style={{ padding: '8px 16px', borderRadius: 10, border: '1px solid #cbd5e1', background: '#fff', color: '#334155', fontWeight: 600, fontSize: 13, cursor: 'pointer' }}>Retry</button>
      </div>
    </div>
  );

  const accepted = mySubmissions.some(s => s.status === 'Accepted');
  const activeStarter = problem.starter_code?.[language] || DEFAULT_CODE[language] || '';
  const hasTemplateFn = /\bclass\s+Solution\b|\bdef\s+solve\b/.test(activeStarter);

  return (
    <>
      {/* ── Top bar ── */}
      <div className={styles.topBar}>
        <button type="button" className={styles.backBtn} onClick={() => router.push(baseRoute)}>
          <ArrowLeft size={15} /> Practice Library
        </button>
        <div className={styles.probNav}>
          <button
            type="button"
            className={`${styles.navBtn} ${styles.bookmarkNavBtn} ${isBookmarked ? styles.bookmarkNavBtnActive : ''}`}
            onClick={toggleBookmark}
            title={isBookmarked ? 'Remove bookmark' : 'Bookmark problem'}
            aria-label={isBookmarked ? 'Remove bookmark' : 'Bookmark problem'}
            aria-pressed={isBookmarked}
          >
            <Bookmark size={14} fill={isBookmarked ? '#7c3aed' : 'none'} />
          </button>
          <button
            type="button"
            className={styles.navBtn}
            disabled={!prevSlug}
            onClick={() => prevSlug && router.push(`${baseRoute}/${prevSlug}`)}
            style={{ opacity: prevSlug ? 1 : 0.4, cursor: prevSlug ? 'pointer' : 'not-allowed' }}
            title={prevSlug ? `Go to previous problem` : 'No previous problem'}
            aria-label="Previous problem"
          >
            <ChevronLeft size={14} /> Prev
          </button>
          <button
            type="button"
            className={styles.navBtn}
            disabled={!nextSlug}
            onClick={() => nextSlug && router.push(`${baseRoute}/${nextSlug}`)}
            style={{ opacity: nextSlug ? 1 : 0.4, cursor: nextSlug ? 'pointer' : 'not-allowed' }}
            title={nextSlug ? `Go to next problem` : 'No next problem'}
            aria-label="Next problem"
          >
            Next <ChevronRight size={14} />
          </button>
        </div>
      </div>

      {/* ── Mobile segmented tab switcher (<=900px) ── */}
      <div className={styles.mobileTabs} role="tablist" aria-label="Workspace view">
        {([
          { id: 'problem', label: 'Problem' },
          { id: 'code', label: 'Code' },
          { id: 'results', label: running ? 'Running…' : submitting ? 'Submitting…' : 'Results' },
        ] as const).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={mobilePane === tab.id}
            className={`${styles.mobileTab} ${mobilePane === tab.id ? styles.mobileTabActive : ''}`}
            onClick={() => {
              setMobilePane(tab.id);
              if (tab.id === 'results') setResultsCollapsed(false);
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* ── Split-screen ── */}
      <div
        className={styles.solver}
        ref={solverRef}
        style={{ '--left-width': `${leftWidth}%` } as React.CSSProperties}
      >

        {/* ════ LEFT PANEL ════ */}
        <div className={`${styles.leftPanel} ${mobilePane !== 'problem' ? styles.mobileHidden : ''}`}>

          {/* Left tabs */}
          <div className={styles.probTabs}>
            {(['description', 'hints', 'submissions'] as const).map(t => (
              <button
                key={t}
                type="button"
                className={`${styles.probTab} ${leftTab === t ? styles.probTabActive : ''}`}
                onClick={() => setLeftTab(t)}
              >
                {t.charAt(0).toUpperCase() + t.slice(1)}
                {t === 'submissions' && mySubmissions.length > 0 && ` (${mySubmissions.length})`}
              </button>
            ))}
          </div>

          <div className={styles.probContent}>

            {/* ── Description tab ── */}
            {leftTab === 'description' && (
              <>
                <div className={styles.probHeader}>
                  <div className={styles.probMeta}>
                    {problem.lc_id != null && !['', 'none', 'null', 'undefined'].includes(String(problem.lc_id).trim().toLowerCase()) && (
                      <span className={styles.probNum}>#{problem.lc_id}</span>
                    )}
                    <span className={`${styles.diffBadge} ${diffClass(problem.difficulty)}`}>
                      {problem.difficulty}
                    </span>
                    <span className={styles.topicTag}>{problem.nexlab_topic}</span>
                    {accepted ? (
                      <span className={styles.xpReward} style={{ background: 'rgba(22,163,74,.1)', color: '#15803d' }}>
                        <CheckCircle2 size={12} style={{ verticalAlign: 'middle', marginRight: 3 }} />
                        Completed
                      </span>
                    ) : (
                      <span className={styles.xpReward}>
                        +{problem.xp_reward ?? 10} XP
                      </span>
                    )}
                  </div>
                  <h1 className={styles.probTitle}>{problem.title}</h1>
                  <div className={styles.acceptance}>
                    Acceptance: {formatAcceptancePct(problem.acceptance)}
                  </div>
                </div>

                {/* Description */}
                <div
                  className={styles.description}
                  dangerouslySetInnerHTML={{
                    __html:
                      typeof window === 'undefined'
                        ? ''
                        : DOMPurify.sanitize(
                            parseDescriptionMarkdown(
                              (problem.description || '')
                                .split(/\r?\n/)
                                .filter((line) => {
                                  const plain = line.replace(/<[^>]+>/g, '').replace(/\*\*/g, '').trim();
                                  if (problem.examples?.length > 0 && /^Example\s+\d+\s*:?$/i.test(plain)) return false;
                                  if (problem.constraints?.length > 0 && /^Constraints?\s*:?$/i.test(plain)) return false;
                                  return true;
                                })
                                .join('\n')
                            )
                          ),
                  }}
                />

                {/* How this judge works — smart stdin/stdout vs starter template note */}
                <div className={styles.ioNote}>
                  {hasTemplateFn ? (
                    <>
                      <strong>How this judge works:</strong> keep the starter template signature (
                      <code>class Solution</code> / <code>def solve</code>) intact and return or print the expected output as shown in the starter code. If your runner uses standard I/O, ensure your entrypoint prints the final result to <code>stdout</code>.
                    </>
                  ) : (
                    <>
                      <strong>How this judge works:</strong> your program reads the test input from{' '}
                      <code>stdin</code> and must <strong>print</strong> the answer to <code>stdout</code>.
                      Returning a value from a function is not enough — use{' '}
                      <code>print()</code> / <code>console.log()</code> / <code>cout</code>.
                    </>
                  )}
                </div>

                {/* Examples */}
                {problem.examples?.length > 0 ? (
                  <>
                    <div style={{ marginTop: '1rem', marginBottom: '.25rem', fontWeight: 800, color: '#201b2e', fontSize: '.85rem', fontFamily: 'var(--font-display)' }}>
                      Examples
                    </div>
                    {problem.examples.map((raw, i) => {
                      const ex = parseExample(raw);
                      return (
                        <div key={i} className={styles.exampleBlock}>
                          <div className={styles.exampleLabel}>Example {i + 1}</div>
                          {ex.raw ? (
                            <pre className={styles.exampleRaw}>{ex.raw}</pre>
                          ) : (
                            <>
                              {ex.input && (
                                <div className={styles.exampleRow}>
                                  <span className={styles.exampleKey}>Input:</span>
                                  <span className={styles.exampleVal}>{ex.input}</span>
                                </div>
                              )}
                              {ex.output && (
                                <div className={styles.exampleRow}>
                                  <span className={styles.exampleKey}>Output:</span>
                                  <span className={styles.exampleVal}>{ex.output}</span>
                                </div>
                              )}
                              {ex.explanation && (
                                <div style={{ marginTop: '.35rem', fontSize: '.78rem', color: '#6b7280', fontWeight: 600, lineHeight: 1.5 }}>
                                  {ex.explanation}
                                </div>
                              )}
                            </>
                          )}
                        </div>
                      );
                    })}
                  </>
                ) : (
                  <div style={{ marginTop: '1rem', fontSize: '.82rem', color: '#64748b' }}>No examples supplied.</div>
                )}

                {/* Constraints */}
                {problem.constraints?.length > 0 ? (
                  <>
                    <div style={{ marginTop: '.85rem', marginBottom: '.35rem', fontWeight: 800, color: '#201b2e', fontSize: '.85rem', fontFamily: 'var(--font-display)' }}>
                      Constraints
                    </div>
                    <ul className={styles.constraintList}>
                      {problem.constraints.map((c, i) => <li key={i}>{c}</li>)}
                    </ul>
                  </>
                ) : (
                  <div style={{ marginTop: '.85rem', fontSize: '.82rem', color: '#64748b' }}>No constraints supplied.</div>
                )}
              </>
            )}

            {/* ── Hints tab ── */}
            {leftTab === 'hints' && (
              <>
                {!problem.hints?.length ? (
                  <div style={{ color: '#64748b', fontWeight: 600, fontSize: '.85rem' }}>
                    No hints available for this problem.
                  </div>
                ) : (
                  <>
                    <div style={{ marginBottom: '.75rem', fontSize: '.85rem', color: '#64748b', fontWeight: 600 }}>
                      Hints help you think — try solving without them first!
                    </div>
                    {hintShown === 0 ? (
                      <button type="button" className={styles.hintBtn} onClick={() => setHintShown(1)}>
                        <Lightbulb size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                        Show Hint 1
                      </button>
                    ) : (
                      problem.hints.slice(0, hintShown).map((h, i) => (
                        <div key={i} className={styles.hintBox}>
                          <strong>Hint {i + 1}:</strong> {h}
                        </div>
                      ))
                    )}
                    {hintShown > 0 && hintShown < problem.hints.length && (
                      <button type="button" className={styles.hintBtn} style={{ marginTop: '.5rem' }}
                        onClick={() => setHintShown(h => h + 1)}>
                        Show Hint {hintShown + 1}
                      </button>
                    )}
                  </>
                )}
              </>
            )}

            {/* ── Submissions tab ── */}
            {leftTab === 'submissions' && (
              <div className={styles.submissionList}>
                {mySubmissions.length === 0 ? (
                  <div style={{ color: '#64748b', fontWeight: 600, fontSize: '.85rem' }}>
                    No submissions yet. Write your solution and hit Submit!
                  </div>
                ) : (
                  <>
                    {mySubmissions.map(s => (
                      <div key={s.id} className={styles.subCard} style={{ cursor: 'pointer' }}
                        onClick={() => setDiffSub(diffSub?.id === s.id ? null : s)}>
                        <span className={`${styles.subStatus} ${s.status === 'Accepted' ? styles.subAccepted : styles.subWrong}`}>
                          {s.status === 'Accepted' ? <CheckCircle2 size={13} style={{ verticalAlign: 'middle' }} /> : <XCircle size={13} style={{ verticalAlign: 'middle' }} />}
                          {' '}{s.status}
                        </span>
                        <span className={styles.subLang}>{s.language}</span>
                        {s.runtime_ms != null && (
                          <span className={styles.subTime}>{s.runtime_ms}ms</span>
                        )}
                        <span className={styles.subTime}>{timeSince(s.submitted_at)}</span>
                      </div>
                    ))}

                    {/* T3 — side-by-side code compare: selected vs previous attempt */}
                    {diffSub && (() => {
                      const idx = mySubmissions.findIndex(s => s.id === diffSub.id);
                      const prev = mySubmissions[idx + 1];
                      const useSideBySide = Boolean(prev) && (diffLayout === 'side' || (diffLayout === 'auto' && leftWidth >= 52));
                      return (
                        <div style={{ marginTop: 10, border: '1px solid #e9e4f7', borderRadius: 10, overflow: 'hidden' }}>
                          <div style={{ padding: '8px 12px', background: '#faf9ff', fontSize: 12, fontWeight: 700, color: '#7c3aed', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                            <span>Compare attempt {mySubmissions.length - idx}</span>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                              {prev && (
                                <button
                                  type="button"
                                  onClick={e => { e.stopPropagation(); setDiffLayout(useSideBySide ? 'stacked' : 'side'); }}
                                  style={{ background: '#ede9fe', border: '1px solid #ddd6fe', borderRadius: 6, padding: '2px 7px', fontSize: 10.5, fontWeight: 700, color: '#6d28d9', cursor: 'pointer' }}
                                >
                                  {useSideBySide ? 'Stacked' : 'Side-by-side'}
                                </button>
                              )}
                              <button
                                type="button"
                                aria-label="Close submission comparison"
                                onClick={e => { e.stopPropagation(); setDiffSub(null); }}
                                style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#64748b' }}
                              >
                                <X size={13} />
                              </button>
                            </div>
                          </div>
                          <div style={{ display: prev ? 'grid' : 'block', gridTemplateColumns: prev ? (useSideBySide ? '1fr 1fr' : '1fr') : undefined }}>
                            <div style={{ padding: 10, minWidth: 0, borderRight: prev && useSideBySide ? '1px solid #f1ecfb' : undefined, borderBottom: prev && !useSideBySide ? '1px solid #f1ecfb' : undefined }}>
                              <p style={{ margin: '0 0 6px', fontSize: 11, fontWeight: 700, color: '#64748b' }}>SELECTED ({diffSub.language})</p>
                              <pre style={{ margin: 0, fontSize: 11, lineHeight: 1.5, whiteSpace: 'pre', overflowX: 'auto', maxHeight: 220, overflowY: 'auto', color: '#374151', fontFamily: 'var(--font-mono)' }}>{diffSub.code ?? '(code not available)'}</pre>
                            </div>
                            {prev && (
                              <div style={{ padding: 10, minWidth: 0, background: '#fcfbff' }}>
                                <p style={{ margin: '0 0 6px', fontSize: 11, fontWeight: 700, color: '#64748b' }}>PREVIOUS ({prev.language})</p>
                                <pre style={{ margin: 0, fontSize: 11, lineHeight: 1.5, whiteSpace: 'pre', overflowX: 'auto', maxHeight: 220, overflowY: 'auto', color: '#374151', fontFamily: 'var(--font-mono)' }}>{prev.code ?? '(code not available)'}</pre>
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })()}
                  </>
                )}
              </div>
            )}

          </div>
        </div>

        {/* ════ Draggable splitter ════ */}
        <div
          className={styles.splitter}
          onMouseDown={startColDrag}
          onKeyDown={(e) => {
            if (e.key === 'ArrowLeft') { e.preventDefault(); setLeftWidth(w => Math.max(26, w - 2)); }
            if (e.key === 'ArrowRight') { e.preventDefault(); setLeftWidth(w => Math.min(70, w + 2)); }
          }}
          role="separator"
          tabIndex={0}
          aria-orientation="vertical"
          aria-valuemin={26}
          aria-valuemax={70}
          aria-valuenow={Math.round(leftWidth)}
          aria-label="Resize problem and editor panels"
          title="Drag or use Left/Right arrows to resize panels"
        />

        {/* ════ RIGHT PANEL ════ */}
        <div
          className={`${styles.rightPanel} ${mobilePane === 'problem' ? styles.mobileHidden : ''}`}
          ref={rightPanelRef}
        >

          {/* Editor toolbar */}
          <div className={`${styles.editorToolbar} ${mobilePane === 'results' ? styles.mobileHidden : ''}`}>
            <select
              className={styles.langSelect}
              style={{ WebkitAppearance: 'none', MozAppearance: 'none', appearance: 'none' }}
              value={language}
              onChange={e => switchLang(e.target.value)}
              aria-label="Programming language"
            >
              {LANGUAGES.map(l => (
                <option key={l.value} value={l.value}>{l.label}</option>
              ))}
            </select>

            <div className={styles.toolbarRight}>
              <button
                type="button"
                className={`${styles.editorBtn} ${styles.resetBtn}`}
                onClick={resetCode}
                title="Reset to starter"
                aria-label="Reset code to starter template"
              >
                <RotateCcw size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                Reset
              </button>
              <button
                type="button"
                className={`${styles.editorBtn} ${styles.runBtn}`}
                onClick={handleRun}
                disabled={running || submitting}
                title="Run sample cases (Ctrl/Cmd + ')"
              >
                <Play size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                {running ? 'Running…' : 'Run'}
              </button>
              <button
                type="button"
                className={`${styles.editorBtn} ${styles.submitBtn}`}
                onClick={handleSubmit}
                disabled={running || submitting}
                title="Submit solution (Ctrl/Cmd + Enter)"
              >
                <Send size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                {submitting ? 'Submitting…' : 'Submit'}
              </button>
            </div>
          </div>

          {/* Code editor */}
          <div
            className={`${styles.editorWrap} ${mobilePane === 'results' ? styles.mobileHidden : ''}`}
            onKeyDownCapture={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === "'") {
                e.preventDefault();
                if (!running && !submitting) handleRun();
              }
            }}
          >
            <CodeEditor
              value={code}
              onChange={handleCodeChange}
              mode={language}
              lineComment={language === 'python' ? '#' : '//'}
              onRun={() => {
                if (!running && !submitting) handleSubmit();
              }}
              tabSize={4}
              theme="dark"
              ariaLabel={`${language} code editor`}
            />
          </div>

          {/* Results panel */}
          <div
            className={`${styles.resultsPanel} ${mobilePane === 'code' ? styles.mobileHidden : ''} ${mobilePane === 'results' ? styles.mobileFullResults : ''}`}
            style={{ height: resultsCollapsed && mobilePane !== 'results' ? 'auto' : mobilePane === 'results' ? '100%' : resultsHeight }}
          >
            {!resultsCollapsed && (
              <div
                className={styles.resultsResizer}
                onMouseDown={startRowDrag}
                onKeyDown={(e) => {
                  const maxH = rightPanelRef.current ? Math.max(90, rightPanelRef.current.getBoundingClientRect().height - 140) : 520;
                  if (e.key === 'ArrowUp') { e.preventDefault(); setResultsHeight(h => Math.min(maxH, h + 16)); }
                  if (e.key === 'ArrowDown') { e.preventDefault(); setResultsHeight(h => Math.max(90, h - 16)); }
                }}
                role="separator"
                tabIndex={0}
                aria-orientation="horizontal"
                aria-valuemin={90}
                aria-valuemax={520}
                aria-valuenow={Math.round(resultsHeight)}
                aria-label="Resize editor and results dock"
                title="Drag or use Up/Down arrows to resize"
              />
            )}
            <div className={styles.resultsTabs}>
              <button
                type="button"
                className={`${styles.resultTab} ${rightTab === 'testcases' ? styles.resultTabActive : ''}`}
                onClick={() => { setRightTab('testcases'); setResultsCollapsed(false); }}
              >
                Test Cases ({samples.length})
              </button>
              <button
                type="button"
                className={`${styles.resultTab} ${rightTab === 'custom' ? styles.resultTabActive : ''}`}
                onClick={() => { setRightTab('custom'); setResultsCollapsed(false); }}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}
              >
                <Terminal size={12} /> Custom Input
              </button>
              <button
                type="button"
                className={`${styles.resultTab} ${rightTab === 'result' ? styles.resultTabActive : ''}`}
                onClick={() => { setRightTab('result'); setResultsCollapsed(false); }}
              >
                {running ? 'Running…' : submitting ? 'Submitting…' : 'Result'}
              </button>
              <button
                type="button"
                className={`${styles.resultTab} ${rightTab === 'visualize' ? styles.resultTabActive : ''}`}
                onClick={() => { setRightTab('visualize'); setResultsCollapsed(false); }}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}
              >
                <Eye size={12} /> Visualize
              </button>
              <button
                type="button"
                className={styles.collapseBtn}
                onClick={() => setResultsCollapsed(c => !c)}
                title={resultsCollapsed ? 'Expand results' : 'Collapse results'}
                aria-label={resultsCollapsed ? 'Expand results panel' : 'Collapse results panel'}
              >
                {resultsCollapsed ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
              </button>
            </div>

            <div className={styles.resultsBody} style={{ display: resultsCollapsed && mobilePane !== 'results' ? 'none' : undefined }}>

              {/* Sample test cases */}
              {rightTab === 'testcases' && (
                <div className={styles.caseList}>
                  {samples.length === 0 ? (
                    <div style={{ color: '#64748b', fontSize: '.8rem', fontWeight: 600 }}>
                      No sample test cases available.
                    </div>
                  ) : (
                    samples.map((tc, i) => (
                      <div key={tc.id} className={styles.caseCard}>
                        <div className={styles.caseHeader}>
                          <span className={styles.caseNum}>Case {i + 1}</span>
                        </div>
                        <div className={styles.caseRow}>
                          <span className={styles.caseKey}>Input:</span>
                          <span className={styles.caseVal}>{tc.input_data}</span>
                        </div>
                        <div className={styles.caseRow}>
                          <span className={styles.caseKey}>Expected:</span>
                          <span className={styles.caseVal}>{tc.expected}</span>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {/* Custom Input (stdin) */}
              {rightTab === 'custom' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: 12, fontWeight: 700, color: '#334155' }}>Custom Stdin Input</span>
                    {samples[0]?.input_data && (
                      <button
                        type="button"
                        onClick={() => setCustomInput(samples[0].input_data)}
                        style={{ fontSize: 11, fontWeight: 600, color: '#7c3aed', background: 'none', border: 'none', cursor: 'pointer' }}
                      >
                        Load Sample 1
                      </button>
                    )}
                  </div>
                  <textarea
                    value={customInput}
                    onChange={(e) => setCustomInput(e.target.value)}
                    placeholder="Enter custom stdin input, then click Run…"
                    rows={5}
                    style={{
                      width: '100%',
                      fontFamily: 'var(--font-mono)',
                      fontSize: 12.5,
                      padding: '10px 12px',
                      borderRadius: 10,
                      border: '1px solid #cbd5e1',
                      background: '#f8fafc',
                      color: '#0f172a',
                      resize: 'vertical',
                    }}
                  />
                </div>
              )}

              {/* Execution Visualizer */}
              {rightTab === 'visualize' && (
                <div style={{ width: '100%', minHeight: 280 }}>
                  <CodeVisualizer
                    code={code}
                    language={language}
                    stdin={customInput || samples[0]?.input_data || ''}
                    embedded
                  />
                </div>
              )}

              {/* Results (run or submit) */}
              {rightTab === 'result' && (
                <>
                  {/* Submit result banner */}
                  {submitResult && (
                    <div className={`${styles.resultBanner} ${submitResult.status === 'Accepted' ? styles.resultBannerAccepted : styles.resultBannerWrong}`}>
                      <div style={{ fontSize: '1.05rem', fontWeight: 800, fontFamily: 'var(--font-display)', display: 'flex', alignItems: 'center', gap: 6 }}>
                        {submitResult.status === 'Accepted' ? (
                          <>
                            <CheckCircle2 size={18} color="#16a34a" /> Accepted!
                          </>
                        ) : (
                          <>
                            <XCircle size={18} color="#dc2626" /> {submitResult.status}
                          </>
                        )}
                      </div>
                      <div className={styles.resultStats}>
                        <span className={styles.resultStat}>
                          Cases: <span>{submitResult.passed}/{submitResult.total}</span>
                        </span>
                        <span className={styles.resultStat}>
                          Score: <span>{submitResult.score}%</span>
                        </span>
                        {submitResult.runtime_ms != null && (
                          <span className={styles.resultStat}>
                            Runtime: <span>{submitResult.runtime_ms} ms</span>
                          </span>
                        )}
                        {submitResult.memory_kb != null && (
                          <span className={styles.resultStat}>
                            Memory: <span>{submitResult.memory_kb >= 1024
                              ? `${(submitResult.memory_kb / 1024).toFixed(1)} MB`
                              : `${submitResult.memory_kb} KB`}
                            </span>
                          </span>
                        )}
                        {submitResult.xp_earned > 0 && (
                          <span className={styles.xpGained}>+{submitResult.xp_earned} XP</span>
                        )}
                      </div>

                      {/* Per-case verdict pills */}
                      {Array.isArray((submitResult as any).case_results) && (submitResult as any).case_results.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 10 }}>
                          {((submitResult as any).case_results as Array<{ case_num: number; passed: boolean; hidden?: boolean; time_ms?: number | null }>).map((cr) => (
                            <span
                              key={cr.case_num}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: 4,
                                padding: '3px 8px',
                                borderRadius: 999,
                                fontSize: 11,
                                fontWeight: 700,
                                background: cr.passed ? '#dcfce7' : '#fee2e2',
                                color: cr.passed ? '#15803d' : '#b91c1c',
                                border: `1px solid ${cr.passed ? '#bbf7d0' : '#fecaca'}`,
                              }}
                            >
                              {cr.passed ? '✓' : '✕'} Case {cr.case_num}{cr.hidden ? ' (Hidden)' : ''}
                            </span>
                          ))}
                        </div>
                      )}

                      {/* First failing test case */}
                      {submitResult.fail_case && (
                        <div style={{ marginTop: '.25rem', background: 'rgba(255,255,255,0.82)', border: '1px solid rgba(220,38,38,0.18)', borderRadius: '10px', padding: '.65rem .85rem', fontSize: '.78rem', fontFamily: 'var(--font-mono)' }}>
                          <div style={{ fontWeight: 700, color: '#201b2e', marginBottom: '.35rem', fontFamily: 'var(--font-display)' }}>First Failing Case</div>
                          <div style={{ color: '#334155', marginBottom: '.15rem' }}><span style={{ fontWeight: 700 }}>Input:</span>    {submitResult.fail_case.input || '(empty)'}</div>
                          <div style={{ color: '#15803d', marginBottom: '.15rem' }}><span style={{ fontWeight: 700 }}>Expected:</span> {submitResult.fail_case.expected}</div>
                          <div style={{ color: '#b91c1c' }}><span style={{ fontWeight: 700 }}>Got:</span>      {submitResult.fail_case.output || '(empty)'}</div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Run case-by-case results */}
                  {runResults.length > 0 && (
                    <div className={styles.caseList} style={{ marginTop: submitResult ? '.65rem' : 0 }}>
                      {runResults.map((r, i) => (
                        <div key={i} className={styles.caseCard}>
                          <div className={styles.caseHeader}>
                            <span className={styles.caseNum}>Case {i + 1}</span>
                            {((r as any).is_custom || r.passed === null) ? (
                              <span style={{
                                fontSize: '.75rem',
                                fontWeight: 700,
                                color: (r.status || '').toLowerCase().includes('error') ? '#dc2626' : '#6d28d9',
                                background: (r.status || '').toLowerCase().includes('error') ? 'rgba(220,38,38,.1)' : 'rgba(124,58,237,.1)',
                                borderRadius: '6px',
                                padding: '2px 8px',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: 4,
                              }}>
                                <Zap size={11} color={(r.status || '').toLowerCase().includes('error') ? '#dc2626' : '#6d28d9'} />
                                {r.status || 'Executed (Custom Input)'}
                              </span>
                            ) : (
                              <span className={r.passed ? styles.casePassed : styles.caseFailed} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                {r.passed ? <CheckCircle2 size={12} color="#16a34a" /> : <XCircle size={12} color="#dc2626" />}
                                {r.passed ? 'Passed' : 'Failed'}
                              </span>
                            )}
                          </div>
                          {r.input != null && (
                            <div className={styles.caseRow}>
                              <span className={styles.caseKey}>Input:</span>
                              <span className={styles.caseVal}>{r.input}</span>
                            </div>
                          )}
                          {r.expected != null && (
                            <div className={styles.caseRow}>
                              <span className={styles.caseKey}>Expected:</span>
                              <span className={styles.caseVal}>{r.expected}</span>
                            </div>
                          )}
                          <div className={styles.caseRow}>
                            <span className={styles.caseKey}>Output:</span>
                            <span className={styles.caseVal}>{r.output || '(empty)'}</span>
                          </div>
                          {r.passed === false && r.status && r.status !== 'Accepted' && (
                            <div className={styles.caseRow}>
                              <span className={styles.caseKey}>Status:</span>
                              <span className={styles.caseVal} style={{ color: '#b91c1c' }}>{r.status}</span>
                            </div>
                          )}
                          {r.time_ms != null && (
                            <div className={styles.caseRow}>
                              <span className={styles.caseKey}>Time:</span>
                              <span className={styles.caseVal}>{r.time_ms}ms</span>
                            </div>
                          )}
                          {r.passed === null && !(r as any).is_custom && (
                            <div style={{ marginTop: '.4rem', fontSize: '.72rem', color: '#64748b', fontWeight: 600 }}>
                              ℹ No test cases seeded for this problem yet. Submit to record your attempt.
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Error states */}
                  {runError && (
                    <div style={{ background: 'rgba(220,38,38,.07)', border: '1px solid rgba(220,38,38,.2)', borderRadius: '10px', padding: '.7rem 1rem', color: '#dc2626', fontSize: '.8rem', fontWeight: 700, marginTop: '.5rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <AlertCircle size={14} /> Run error: {runError}
                    </div>
                  )}
                  {submitError && (
                    <div style={{ background: 'rgba(220,38,38,.07)', border: '1px solid rgba(220,38,38,.2)', borderRadius: '10px', padding: '.7rem 1rem', color: '#dc2626', fontSize: '.8rem', fontWeight: 700, marginTop: '.5rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <AlertCircle size={14} /> Submit error: {submitError}
                    </div>
                  )}

                  {!submitResult && !runError && !submitError && runResults.length === 0 && !running && !submitting && (
                    <div style={{ color: '#64748b', fontSize: '.8rem', fontWeight: 600, padding: '.25rem 0' }}>
                      Click Run to test against sample cases, or Submit to evaluate all cases.
                    </div>
                  )}

                  {(running || submitting) && (
                    <div style={{ color: '#7c3aed', fontSize: '.82rem', fontWeight: 700, padding: '.25rem 0' }}>
                      {running ? (customInput.trim() ? 'Running custom input…' : 'Running against sample cases…') : 'Evaluating all test cases…'}
                    </div>
                  )}
                </>
              )}

            </div>
          </div>
        </div>
      </div>
      {bookmarkNotice && (
        <div
          role="status"
          aria-live="polite"
          style={{
            position: 'fixed',
            bottom: 20,
            left: '50%',
            transform: 'translateX(-50%)',
            zIndex: 60,
            background: '#1e1b2e',
            color: '#fff',
            padding: '8px 16px',
            borderRadius: 999,
            fontSize: 12.5,
            fontWeight: 700,
            boxShadow: '0 8px 24px rgba(15, 23, 42, 0.2)',
          }}
        >
          {bookmarkNotice}
        </div>
      )}
    </>
  );
}
