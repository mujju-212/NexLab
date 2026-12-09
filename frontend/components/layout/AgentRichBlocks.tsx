'use client';

import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Check,
  Copy,
  Sparkles,
  Wrench,
  AlertTriangle,
  CheckCircle2,
  Table2,
  BarChart3,
  Code2,
  Pencil,
  RotateCcw,
  FileText,
  Globe,
  ExternalLink,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import type { HarnessSource } from '@/services/ai.service';
import styles from './copilot.module.css';

interface KpiItem {
  label: string;
  value: string | number;
  delta?: string;
  tone?: 'violet' | 'emerald' | 'amber' | 'rose' | 'slate';
}

interface BarItem {
  label: string;
  value: number;
  max?: number;
  unit?: string;
  tone?: 'violet' | 'emerald' | 'amber' | 'rose';
}

interface TableViz {
  type: 'data_table';
  title?: string;
  columns: string[];
  rows: Array<Array<string | number | null | undefined>>;
}

interface KpiViz {
  type: 'kpi_grid';
  title?: string;
  items: KpiItem[];
}

interface BarViz {
  type: 'bar_chart';
  title?: string;
  items: BarItem[];
}

interface FollowupsViz {
  type: 'followups';
  items: string[];
}

export interface EditorAnnotationItem {
  line: number;
  end_line?: number;
  severity?: 'error' | 'warning' | 'info';
  message: string;
  hint?: string;
}

interface AnnotationsViz {
  type: 'editor_annotations';
  title?: string;
  language?: string;
  annotations: EditorAnnotationItem[];
}

type NexlabVizBlock = KpiViz | BarViz | TableViz | FollowupsViz | AnnotationsViz;

type ContentSegment =
  | { kind: 'markdown'; text: string }
  | { kind: 'viz'; data: NexlabVizBlock };

function parseContentSegments(content: string): ContentSegment[] {
  const segments: ContentSegment[] = [];
  const regex = /```(nexlab-viz|nexlab-annotations)\s*\n([\s\S]*?)```/g;
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIdx) {
      const md = content.slice(lastIdx, match.index).trim();
      if (md) segments.push({ kind: 'markdown', text: md });
    }
    try {
      const blockKind = match[1];
      const parsed = JSON.parse(match[2].trim());
      if (blockKind === 'nexlab-annotations' && parsed && Array.isArray(parsed.annotations)) {
        segments.push({
          kind: 'viz',
          data: {
            type: 'editor_annotations',
            title: parsed.title || 'Inline Socratic Diagnostics',
            language: parsed.language || 'python',
            annotations: parsed.annotations,
          },
        });
      } else if (parsed && typeof parsed === 'object' && typeof parsed.type === 'string') {
        segments.push({ kind: 'viz', data: parsed as NexlabVizBlock });
      } else {
        segments.push({ kind: 'markdown', text: match[0] });
      }
    } catch {
      segments.push({ kind: 'markdown', text: match[0] });
    }
    lastIdx = match.index + match[0].length;
  }

  if (lastIdx < content.length) {
    const tail = content.slice(lastIdx).trim();
    if (tail) segments.push({ kind: 'markdown', text: tail });
  }

  if (!segments.length) {
    segments.push({ kind: 'markdown', text: content });
  }
  return segments;
}

function CodeBlockWithCopy({ children, className }: { children: React.ReactNode; className?: string }) {
  const [copied, setCopied] = useState(false);
  const raw = String(children ?? '').replace(/\n$/, '');
  const lang = className?.replace(/^language-/, '') || '';

  const handleCopy = () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      navigator.clipboard.writeText(raw).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      }).catch(() => {});
    }
  };

  return (
    <div className={styles.codeBlockWrap}>
      <div className={styles.codeBlockHeader}>
        <span className={styles.codeBlockLang}>{lang || 'code'}</span>
        <button type="button" onClick={handleCopy} className={styles.codeCopyBtn} aria-label="Copy code">
          {copied ? <Check size={12} /> : <Copy size={12} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className={styles.codeBlockPre}>
        <code className={className}>{raw}</code>
      </pre>
    </div>
  );
}

const TONE_COLOR: Record<string, { bg: string; border: string; value: string; pill: string }> = {
  violet: { bg: '#f5f3ff', border: '#ddd6fe', value: '#5b21b6', pill: '#7c3aed' },
  emerald: { bg: '#ecfdf5', border: '#a7f3d0', value: '#065f46', pill: '#059669' },
  amber: { bg: '#fffbeb', border: '#fde68a', value: '#92400e', pill: '#d97706' },
  rose: { bg: '#fff1f2', border: '#fecdd3', value: '#9f1239', pill: '#e11d48' },
  slate: { bg: '#f8fafc', border: '#e2e8f0', value: '#1e293b', pill: '#475569' },
};

export function safeUrl(raw?: string | null): string {
  if (!raw || typeof raw !== 'string') return '';
  const trimmed = raw.trim();
  if (!trimmed) return '';
  const lower = trimmed.toLowerCase();
  if (lower.includes('%2e%2e') || lower.includes('%5c')) return '';
  // Allow safe relative paths starting with single '/' (no protocol-relative '//', '/\', or '..')
  if (trimmed.startsWith('/') && !trimmed.startsWith('//') && !trimmed.startsWith('/\\') && !trimmed.includes('..')) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:' || parsed.protocol === 'mailto:') {
      return parsed.href;
    }
  } catch {
    return '';
  }
  return '';
}

function toDisplayText(value: unknown, fallback = ''): string {
  if (value == null) return fallback;
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  try {
    return JSON.stringify(value);
  } catch {
    return fallback;
  }
}

function renderVizBlock(block: NexlabVizBlock, idx: number, onSelectFollowup?: (q: string) => void) {
  if (block.type === 'kpi_grid' && Array.isArray(block.items) && block.items.length > 0) {
    const visibleItems = block.items.slice(0, 6);
    const hiddenCount = block.items.length - visibleItems.length;
    return (
      <div key={`viz-${idx}`} className={styles.vizCard} data-testid="copilot-kpi-grid">
        {block.title && (
          <div className={styles.vizTitle}>
            <Sparkles size={12} color="#7c3aed" />
            <span>{block.title}</span>
          </div>
        )}
        <div className={styles.kpiGrid}>
          {visibleItems.map((item, i) => {
            const tone = TONE_COLOR[item.tone || 'violet'] || TONE_COLOR.violet;
            return (
              <div
                key={i}
                className={styles.kpiCard}
                style={{ background: tone.bg, borderColor: tone.border }}
              >
                <div className={styles.kpiLabel}>{toDisplayText(item.label)}</div>
                <div className={styles.kpiValue} style={{ color: tone.value }}>
                  {toDisplayText(item.value)}
                </div>
                {item.delta && (
                  <div className={styles.kpiDelta} style={{ color: tone.pill }}>
                    {toDisplayText(item.delta)}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {hiddenCount > 0 && (
          <div style={{ marginTop: 6, fontSize: 11, color: '#64748b', textAlign: 'right' }}>
            +{hiddenCount} more
          </div>
        )}
      </div>
    );
  }

  if (block.type === 'bar_chart' && Array.isArray(block.items) && block.items.length > 0) {
    const visibleItems = block.items.slice(0, 8);
    const hiddenCount = block.items.length - visibleItems.length;
    const computedMax = Math.max(
      1,
      ...block.items.map((it) =>
        typeof it.max === 'number' && it.max > 0 ? it.max : Math.abs(Number(it.value) || 0)
      )
    );
    return (
      <div key={`viz-${idx}`} className={styles.vizCard} data-testid="copilot-bar-chart">
        {block.title && (
          <div className={styles.vizTitle}>
            <BarChart3 size={12} color="#7c3aed" />
            <span>{block.title}</span>
          </div>
        )}
        <div className={styles.barList}>
          {visibleItems.map((item, i) => {
            const val = Number(item.value) || 0;
            const isNegative = val < 0;
            const denom = typeof item.max === 'number' && item.max > 0 ? item.max : computedMax;
            const rawPct = denom > 0 ? (Math.abs(val) / denom) * 100 : 0;
            const pct = val === 0 ? 0 : Math.max(2, Math.min(100, Math.round(rawPct)));
            const barColor = isNegative
              ? 'linear-gradient(90deg, #f43f5e, #e11d48)'
              : item.tone === 'emerald'
              ? 'linear-gradient(90deg, #10b981, #059669)'
              : item.tone === 'amber'
              ? 'linear-gradient(90deg, #f59e0b, #d97706)'
              : item.tone === 'rose'
              ? 'linear-gradient(90deg, #f43f5e, #e11d48)'
              : 'linear-gradient(90deg, #8b5cf6, #7c3aed)';
            return (
              <div key={i} className={styles.barRow}>
                <div className={styles.barMeta}>
                  <span className={styles.barLabel}>{toDisplayText(item.label)}</span>
                  <span className={styles.barVal} style={isNegative ? { color: '#e11d48' } : undefined}>
                    {toDisplayText(item.value)}
                    {toDisplayText(item.unit)}
                  </span>
                </div>
                <div
                  className={styles.barTrack}
                  role="img"
                  aria-label={`${toDisplayText(item.label)}: ${toDisplayText(item.value)}${toDisplayText(item.unit)}${isNegative ? ' (negative)' : ''}`}
                >
                  <div
                    className={styles.barFill}
                    style={{
                      width: `${pct}%`,
                      background: barColor,
                      ...(isNegative ? { opacity: 0.9, borderRight: '2px solid #9f1239' } : {}),
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
        {hiddenCount > 0 && (
          <div style={{ marginTop: 6, fontSize: 11, color: '#64748b', textAlign: 'right' }}>
            +{hiddenCount} more
          </div>
        )}
      </div>
    );
  }

  if (block.type === 'data_table' && Array.isArray(block.columns) && Array.isArray(block.rows)) {
    const visibleRows = block.rows.slice(0, 15);
    const hiddenCount = block.rows.length - visibleRows.length;
    return (
      <div key={`viz-${idx}`} className={styles.vizCard} data-testid="copilot-data-table">
        {block.title && (
          <div className={styles.vizTitle}>
            <Table2 size={12} color="#7c3aed" />
            <span>{block.title}</span>
          </div>
        )}
        <div className={styles.vizTableWrap}>
          <table className={styles.vizTable}>
            <thead>
              <tr>
                {block.columns.map((col, ci) => (
                  <th key={ci}>{toDisplayText(col)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row, ri) => (
                <tr key={ri}>
                  {(Array.isArray(row) ? row : []).map((cell, ci) => (
                    <td key={ci}>{toDisplayText(cell, '—')}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {hiddenCount > 0 && (
          <div style={{ marginTop: 6, fontSize: 11, color: '#64748b', textAlign: 'right' }}>
            +{hiddenCount} more rows
          </div>
        )}
      </div>
    );
  }

  if (block.type === 'followups' && Array.isArray(block.items) && block.items.length > 0 && onSelectFollowup) {
    return (
      <div key={`viz-${idx}`} className={styles.followupStrip} data-testid="copilot-followups">
        {block.items.slice(0, 4).map((q, i) => {
          const text = toDisplayText(q);
          return (
            <button
              key={i}
              type="button"
              onClick={() => onSelectFollowup(text)}
              className={styles.followupChip}
              aria-label={`Ask follow-up: ${text}`}
            >
              <Sparkles size={11} />
              <span>{text}</span>
            </button>
          );
        })}
      </div>
    );
  }

  if (block.type === 'editor_annotations' && Array.isArray(block.annotations) && block.annotations.length > 0) {
    const visibleAnnotations = block.annotations.slice(0, 6);
    const hiddenCount = block.annotations.length - visibleAnnotations.length;
    const dispatchToEditor = () => {
      if (typeof window !== 'undefined') {
        window.dispatchEvent(
          new CustomEvent('nexlab:editor-annotations', {
            detail: {
              title: block.title || 'AI Inline Diagnostics',
              language: block.language || 'python',
              annotations: block.annotations,
            },
          })
        );
      }
    };
    return (
      <div key={`viz-${idx}`} className={styles.vizCard} data-testid="copilot-ide-annotations">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 8 }}>
          <div className={styles.vizTitle} style={{ marginBottom: 0 }}>
            <Code2 size={13} color="#7c3aed" />
            <span>{block.title || 'Inline Socratic Diagnostics'}</span>
          </div>
          <button
            type="button"
            onClick={dispatchToEditor}
            data-testid="highlight-in-editor-btn"
            aria-label={`Highlight ${block.annotations.length} diagnostics in editor`}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              padding: '4px 9px',
              borderRadius: 7,
              border: '1px solid #c4b5fd',
              background: '#f5f3ff',
              color: '#6d28d9',
              fontSize: 11,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            <Sparkles size={11} /> Highlight in Editor
          </button>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {visibleAnnotations.map((ann, aIdx) => {
            const sev = ann.severity || 'info';
            const sevStyle =
              sev === 'error'
                ? { bg: '#fef2f2', border: '#fecaca', pill: '#dc2626', text: '#991b1b' }
                : sev === 'warning'
                ? { bg: '#fffbeb', border: '#fde68a', pill: '#d97706', text: '#92400e' }
                : { bg: '#f5f3ff', border: '#ddd6fe', pill: '#7c3aed', text: '#5b21b6' };
            return (
              <div
                key={aIdx}
                style={{
                  background: sevStyle.bg,
                  border: `1px solid ${sevStyle.border}`,
                  borderRadius: 8,
                  padding: '7px 10px',
                  fontSize: 12,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
                  <span
                    style={{
                      background: sevStyle.pill,
                      color: '#fff',
                      fontSize: 10,
                      fontWeight: 700,
                      padding: '1px 6px',
                      borderRadius: 999,
                    }}
                  >
                    Line {ann.line}{ann.end_line && ann.end_line > ann.line ? `–${ann.end_line}` : ''}
                  </span>
                  <span style={{ fontWeight: 700, color: sevStyle.text }}>{toDisplayText(ann.message)}</span>
                </div>
                {ann.hint && (
                  <div style={{ color: '#475569', fontSize: 11.5, lineHeight: 1.4 }}>{toDisplayText(ann.hint)}</div>
                )}
              </div>
            );
          })}
        </div>
        {hiddenCount > 0 && (
          <div style={{ marginTop: 6, fontSize: 11, color: '#64748b', textAlign: 'right' }}>
            +{hiddenCount} more
          </div>
        )}
      </div>
    );
  }

  return null;
}

function linkifyRelativePaths(text: string, keyPrefix: string): React.ReactNode[] {
  const pathRe = /(\/practice\/[A-Za-z0-9\-/_]+)/g;
  const parts = text.split(pathRe);
  return parts.map((part, i) => {
    if (/^\/practice\/[A-Za-z0-9\-/_]+$/.test(part)) {
      const safeHref = safeUrl(part);
      if (safeHref) {
        return (
          <a key={`${keyPrefix}-lnk-${i}`} href={safeHref}>
            {part}
          </a>
        );
      }
    }
    return part;
  });
}

function renderWithLineBreaks(node: React.ReactNode, linkify = false, keyPrefix = 'nd'): React.ReactNode {
  if (typeof node === 'string') {
    if (!/<br\s*\/?>/i.test(node)) {
      return linkify ? linkifyRelativePaths(node, keyPrefix) : node;
    }
    const parts = node.split(/<br\s*\/?>/i);
    return parts.flatMap((part, i) => {
      const rendered = linkify ? linkifyRelativePaths(part, `${keyPrefix}-${i}`) : part;
      return i === 0 ? [rendered] : [<br key={`${keyPrefix}-br-${i}`} />, rendered];
    });
  }
  if (Array.isArray(node)) {
    return node.map((child, i) => (
      <React.Fragment key={i}>{renderWithLineBreaks(child, linkify, `${keyPrefix}-${i}`)}</React.Fragment>
    ));
  }
  return node;
}

export function AgentRichMessage({
  content,
  onSelectFollowup,
}: {
  content: string;
  onSelectFollowup?: (q: string) => void;
}) {
  const segments = parseContentSegments(content || '');

  return (
    <div className={styles.markdownBody}>
      {segments.map((seg, idx) => {
        if (seg.kind === 'viz') {
          return renderVizBlock(seg.data, idx, onSelectFollowup);
        }
        return (
          <ReactMarkdown
            key={`md-${idx}`}
            remarkPlugins={[remarkGfm]}
            urlTransform={(url) => safeUrl(url)}
            components={{
              a({ href, children, ...props }) {
                const safeHref = safeUrl(href);
                if (!safeHref) {
                  return <span>{children}</span>;
                }
                const isExternal = safeHref.startsWith('http://') || safeHref.startsWith('https://');
                return (
                  <a
                    href={safeHref}
                    target={isExternal ? '_blank' : undefined}
                    rel={isExternal ? 'noopener noreferrer' : undefined}
                    {...props}
                  >
                    {children}
                  </a>
                );
              },
              table({ children, ...props }) {
                return (
                  <div className={styles.markdownTableWrap}>
                    <table {...props}>{children}</table>
                  </div>
                );
              },
              td({ children, ...props }) {
                return <td {...props}>{renderWithLineBreaks(children, true, 'td')}</td>;
              },
              th({ children, ...props }) {
                return <th {...props}>{renderWithLineBreaks(children)}</th>;
              },
              code({ className, children, ...props }) {
                const rawText = String(children);
                const isBlock = Boolean(className) || rawText.includes('\n');
                if (isBlock) {
                  return <CodeBlockWithCopy className={className}>{children}</CodeBlockWithCopy>;
                }
                const trimmed = rawText.trim();
                if (/^\/(practice|api\/ai\/generated-docs)\/[A-Za-z0-9\-/_]+$/.test(trimmed)) {
                  const safeHref = safeUrl(trimmed);
                  if (safeHref) {
                    return (
                      <a href={safeHref} style={{ textDecoration: 'underline', color: '#6d28d9' }}>
                        <code className={className} {...props}>
                          {children}
                        </code>
                      </a>
                    );
                  }
                }
                return (
                  <code className={className} {...props}>
                    {children}
                  </code>
                );
              },
              pre({ children }) {
                return <>{children}</>;
              },
            }}
          >
            {seg.text}
          </ReactMarkdown>
        );
      })}
    </div>
  );
}

function formatReadableValue(v: any): string {
  if (v == null || v === '') return 'None';
  if (typeof v === 'boolean') return v ? 'Enabled' : 'Disabled';
  if (typeof v === 'string' || typeof v === 'number') return String(v);
  if (Array.isArray(v)) {
    if (!v.length) return 'None';
    if (v.every((x) => typeof x === 'string' || typeof x === 'number')) {
      return v.slice(0, 8).join(', ') + (v.length > 8 ? ` (+${v.length - 8} more)` : '');
    }
    return `${v.length} item(s)`;
  }
  if (typeof v === 'object') {
    const parts = Object.entries(v)
      .filter(([, val]) => val != null && val !== '' && typeof val !== 'object')
      .slice(0, 4)
      .map(([k, val]) => `${k.replace(/_/g, ' ')}: ${val}`);
    return parts.length ? parts.join(' · ') : `${Object.keys(v).length} field(s)`;
  }
  return String(v);
}

export function PendingActionBody({
  payload,
  editable = true,
  onChangePayload,
}: {
  payload: Record<string, any>;
  editable?: boolean;
  onChangePayload?: (updated: Record<string, any>) => void;
}) {
  const [draft, setDraft] = useState<Record<string, any>>(() => JSON.parse(JSON.stringify(payload || {})));
  const [isEditing, setIsEditing] = useState(false);
  const [isDirty, setIsDirty] = useState(false);

  const commitDraft = (next: Record<string, any>) => {
    setDraft(next);
    setIsDirty(true);
    onChangePayload?.(next);
  };

  const resetDraft = () => {
    const clean = JSON.parse(JSON.stringify(payload || {}));
    setDraft(clean);
    setIsDirty(false);
    setIsEditing(false);
    onChangePayload?.(clean);
  };

  const activePayload = isDirty ? draft : payload;
  const args = (activePayload.args && typeof activePayload.args === 'object' ? activePayload.args : activePayload) as Record<string, any>;
  const previewRows = Array.isArray(activePayload.preview_rows)
    ? activePayload.preview_rows
    : Array.isArray(args.preview_rows)
    ? args.preview_rows
    : Array.isArray(args.cleaned_rows)
    ? args.cleaned_rows.slice(0, 10)
    : null;
  const repairsApplied = Array.isArray(activePayload.repairs_applied)
    ? activePayload.repairs_applied
    : Array.isArray(args.repairs_applied)
    ? args.repairs_applied
    : null;
  const issues = Array.isArray(activePayload.issues)
    ? activePayload.issues
    : Array.isArray(args.issues)
    ? args.issues
    : null;
  const quotaCheck = activePayload.quota_check || args.quota_check || null;

  const isSpreadsheetImport = Boolean(previewRows && previewRows.length > 0);

  const flatEntries = Object.entries(activePayload).filter(([k, v]) => {
    if (
      [
        'action',
        'requires_confirmation',
        'draft',
        'run_id',
        'preview_rows',
        'cleaned_rows',
        'repairs_applied',
        'issues',
        'quota_check',
        'args',
      ].includes(k)
    ) {
      return false;
    }
    if (k.endsWith('_id') && activePayload[k.replace('_id', '_name')]) return false;
    if (k === 'user_id' && activePayload.full_name) return false;
    if (v == null || (!isEditing && v === '')) return false;
    return true;
  });

  const argEntries =
    activePayload.args && typeof activePayload.args === 'object'
      ? Object.entries(activePayload.args).filter(([k, v]) => {
          if (
            [
              'preview_rows',
              'cleaned_rows',
              'repairs_applied',
              'issues',
              'quota_check',
              'institution_id',
              'user_id',
            ].includes(k)
          ) {
            return false;
          }
          return v != null && (isEditing || v !== '');
        })
      : [];

  const updateField = (key: string, val: any, inArgs: boolean) => {
    const next = JSON.parse(JSON.stringify(activePayload || {}));
    if (inArgs && next.args && typeof next.args === 'object') {
      next.args[key] = val;
    } else {
      next[key] = val;
    }
    commitDraft(next);
  };

  const updateCsvCell = (rowIdx: number, field: string, val: string) => {
    const next = JSON.parse(JSON.stringify(activePayload || {}));
    if (Array.isArray(next.preview_rows) && next.preview_rows[rowIdx]) {
      next.preview_rows[rowIdx][field] = val;
    }
    if (Array.isArray(next.cleaned_rows) && next.cleaned_rows[rowIdx]) {
      next.cleaned_rows[rowIdx][field] = val;
    }
    if (next.args && Array.isArray(next.args.cleaned_rows) && next.args.cleaned_rows[rowIdx]) {
      next.args.cleaned_rows[rowIdx][field] = val;
    }
    commitDraft(next);
  };

  return (
    <div className={styles.actionCardBody} data-testid="editable-confirmation-card">
      {editable && (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {isDirty && (
              <span
                data-testid="confirmation-edited-badge"
                style={{
                  fontSize: 10,
                  fontWeight: 700,
                  color: '#7c3aed',
                  background: '#f5f3ff',
                  border: '1px solid #ddd6fe',
                  padding: '1px 7px',
                  borderRadius: 999,
                }}
              >
                Edited before apply
              </span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {isDirty && (
              <button
                type="button"
                onClick={resetDraft}
                aria-label="Reset edited action fields"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 3,
                  fontSize: 11,
                  fontWeight: 600,
                  color: '#64748b',
                  background: 'transparent',
                  border: '1px solid #e2e8f0',
                  borderRadius: 6,
                  padding: '2px 7px',
                  cursor: 'pointer',
                }}
              >
                <RotateCcw size={10} /> Reset
              </button>
            )}
            <button
              type="button"
              onClick={() => setIsEditing((v) => !v)}
              data-testid="toggle-edit-confirmation-btn"
              aria-label={isEditing ? 'Finish editing action fields' : 'Edit action fields before applying'}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 4,
                fontSize: 11,
                fontWeight: 700,
                color: isEditing ? '#ffffff' : '#6d28d9',
                background: isEditing ? '#7c3aed' : '#f5f3ff',
                border: '1px solid #c4b5fd',
                borderRadius: 6,
                padding: '2px 8px',
                cursor: 'pointer',
              }}
            >
              <Pencil size={10} /> {isEditing ? 'Done Editing' : 'Edit Fields'}
            </button>
          </div>
        </div>
      )}

      {isSpreadsheetImport && (
        <div className={styles.csvPreviewBox} data-testid="copilot-csv-repair-preview">
          <div className={styles.csvSummaryPills}>
            <span className={styles.csvPillViolet}>
              <CheckCircle2 size={11} /> {activePayload.valid_rows_count ?? previewRows!.length} Valid
            </span>
            {Number(activePayload.repaired_rows_count || repairsApplied?.length || 0) > 0 && (
              <span className={styles.csvPillAmber}>
                <Wrench size={11} /> {activePayload.repaired_rows_count ?? repairsApplied?.length} Auto-Repaired
              </span>
            )}
            {Number(activePayload.invalid_rows_count || issues?.length || 0) > 0 && (
              <span className={styles.csvPillRose}>
                <AlertTriangle size={11} /> {activePayload.invalid_rows_count ?? issues?.length} Flagged
              </span>
            )}
          </div>

          {quotaCheck && typeof quotaCheck === 'object' && (
            <div className={styles.csvQuotaNote}>
              Quota check: <strong>{quotaCheck.status || (quotaCheck.within_quota ? 'Within Plan Quota' : 'Over Quota')}</strong>
              {quotaCheck.detail ? ` — ${quotaCheck.detail}` : ''}
            </div>
          )}

          {repairsApplied && repairsApplied.length > 0 && (
            <div className={styles.csvRepairList}>
              <div className={styles.csvSubHeading}>Auto-Repairs Applied ({repairsApplied.length})</div>
              {repairsApplied.slice(0, 5).map((r: any, idx: number) => (
                <div key={idx} className={styles.csvRepairItem}>
                  Row {r.row ?? idx + 1} · <code>{r.field}</code>: &ldquo;{String(r.before ?? '')}&rdquo; →{' '}
                  <strong>&ldquo;{String(r.after ?? '')}&rdquo;</strong>
                </div>
              ))}
              {repairsApplied.length > 5 && (
                <div style={{ fontSize: 11, color: '#64748b', marginTop: 4 }}>
                  +{repairsApplied.length - 5} more repairs
                </div>
              )}
            </div>
          )}

          <div className={styles.vizTableWrap}>
            <table className={styles.vizTable}>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Dept / Sec</th>
                </tr>
              </thead>
              <tbody>
                {previewRows!.slice(0, 8).map((row: any, idx: number) => (
                  <tr key={idx}>
                    <td>
                      {isEditing ? (
                        <input
                          value={row.name || ''}
                          onChange={(e) => updateCsvCell(idx, 'name', e.target.value)}
                          style={{ width: '100%', padding: '2px 5px', fontSize: 11.5, border: '1px solid #cbd5e1', borderRadius: 4 }}
                        />
                      ) : (
                        row.name || '—'
                      )}
                    </td>
                    <td>
                      {isEditing ? (
                        <input
                          value={row.email || ''}
                          onChange={(e) => updateCsvCell(idx, 'email', e.target.value)}
                          style={{ width: '100%', padding: '2px 5px', fontSize: 11.5, border: '1px solid #cbd5e1', borderRadius: 4 }}
                        />
                      ) : (
                        row.email || '—'
                      )}
                    </td>
                    <td>{row.role || 'student'}</td>
                    <td>{[row.department, row.section].filter(Boolean).join(' / ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {previewRows!.length > 8 && (
            <div style={{ marginTop: 6, fontSize: 11, color: '#64748b', textAlign: 'right' }}>
              +{previewRows!.length - 8} more rows
            </div>
          )}
        </div>
      )}

      {flatEntries.map(([k, v]) => {
        const isEditableScalar = isEditing && (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean');
        return (
          <div key={`flat-${k}`} className={styles.actionKeyVal}>
            <span className={styles.actionKey}>{k.replace(/_/g, ' ')}:</span>
            {isEditableScalar ? (
              typeof v === 'boolean' ? (
                <input
                  type="checkbox"
                  checked={v}
                  onChange={(e) => updateField(k, e.target.checked, false)}
                />
              ) : (
                <input
                  type={typeof v === 'number' ? 'number' : 'text'}
                  value={String(v)}
                  onChange={(e) => updateField(k, typeof v === 'number' ? Number(e.target.value) : e.target.value, false)}
                  data-testid={`confirm-field-${k}`}
                  style={{
                    flex: 1,
                    padding: '3px 7px',
                    fontSize: 12,
                    border: '1px solid #c4b5fd',
                    borderRadius: 6,
                    background: '#fff',
                  }}
                />
              )
            ) : (
              <span className={styles.actionVal}>{formatReadableValue(v)}</span>
            )}
          </div>
        );
      })}

      {argEntries.map(([k, v]) => {
        const isEditableScalar = isEditing && (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean');
        return (
          <div key={`arg-${k}`} className={styles.actionKeyVal}>
            <span className={styles.actionKey}>{k.replace(/_/g, ' ')}:</span>
            {isEditableScalar ? (
              typeof v === 'boolean' ? (
                <input
                  type="checkbox"
                  checked={v}
                  onChange={(e) => updateField(k, e.target.checked, true)}
                />
              ) : (
                <input
                  type={typeof v === 'number' ? 'number' : 'text'}
                  value={String(v)}
                  onChange={(e) => updateField(k, typeof v === 'number' ? Number(e.target.value) : e.target.value, true)}
                  data-testid={`confirm-arg-${k}`}
                  style={{
                    flex: 1,
                    padding: '3px 7px',
                    fontSize: 12,
                    border: '1px solid #c4b5fd',
                    borderRadius: 6,
                    background: '#fff',
                  }}
                />
              )
            ) : (
              <span className={styles.actionVal}>{formatReadableValue(v)}</span>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function SourceCitationPills({ sources }: { sources: HarnessSource[] }) {
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  if (!Array.isArray(sources) || sources.length === 0) return null;

  const toggleIdx = (idx: number) => {
    setExpandedIdx((prev) => (prev === idx ? null : idx));
  };

  return (
    <div className={styles.sourcesContainer} data-testid="copilot-rag-citations">
      <div className={styles.sourcesTitle}>
        <FileText size={12} />
        <span>Sources &amp; References ({sources.length})</span>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {sources.map((src, sIdx) => {
          const isDoc =
            src.type === 'document' ||
            Boolean(src.doc_title || src.filename || src.page_number != null || src.page != null || src.section_title);
          const docName = src.doc_title || src.filename || src.title || 'Document';
          const pageNum = src.page_number ?? src.page;
          const sectionTitle = (src.section_title || '').trim();
          const excerpt = (src.excerpt || src.text || src.snippet || '').trim();
          const safeHref = safeUrl(src.url);
          const isExpanded = expandedIdx === sIdx;

          if (isDoc) {
            const labelParts = [docName];
            if (pageNum != null && String(pageNum).trim() !== '') {
              labelParts.push(`p.${pageNum}`);
            }
            if (sectionTitle) {
              labelParts.push(sectionTitle);
            }
            const label = labelParts.join(' · ');

            if (excerpt) {
              return (
                <button
                  key={sIdx}
                  type="button"
                  onClick={() => toggleIdx(sIdx)}
                  className={styles.sourcePill}
                  title={excerpt}
                  aria-expanded={isExpanded}
                  aria-label={`Citation: ${label}. Click to ${isExpanded ? 'hide' : 'view'} excerpt.`}
                  data-testid="rag-citation-chip"
                  style={{
                    cursor: 'pointer',
                    background: isExpanded ? '#ede9fe' : undefined,
                    borderColor: isExpanded ? '#a78bfa' : undefined,
                    color: isExpanded ? '#4c1d95' : undefined,
                    fontWeight: isExpanded ? 600 : 500,
                    textAlign: 'left',
                  }}
                >
                  <FileText size={11} color="#7c3aed" style={{ flexShrink: 0 }} />
                  <span style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {label}
                  </span>
                  {isExpanded ? <ChevronUp size={11} style={{ flexShrink: 0 }} /> : <ChevronDown size={11} style={{ flexShrink: 0 }} />}
                </button>
              );
            }

            if (safeHref) {
              return (
                <a
                  key={sIdx}
                  href={safeHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={styles.sourcePill}
                  title={label}
                  data-testid="rag-citation-chip"
                >
                  <FileText size={11} color="#7c3aed" style={{ flexShrink: 0 }} />
                  <span style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {label}
                  </span>
                  <ExternalLink size={10} style={{ flexShrink: 0 }} />
                </a>
              );
            }

            return (
              <div
                key={sIdx}
                className={styles.sourcePill}
                title={label}
                data-testid="rag-citation-chip"
              >
                <FileText size={11} color="#7c3aed" style={{ flexShrink: 0 }} />
                <span style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {label}
                </span>
              </div>
            );
          }

          return (
            <a
              key={sIdx}
              href={safeHref || undefined}
              target={safeHref && /^https?:\/\//i.test(safeHref) ? '_blank' : undefined}
              rel={safeHref && /^https?:\/\//i.test(safeHref) ? 'noopener noreferrer' : undefined}
              className={styles.sourcePill}
              title={excerpt || src.title || src.url}
              data-testid="web-citation-chip"
            >
              <Globe size={11} color="#7c3aed" style={{ flexShrink: 0 }} />
              <span style={{ maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {src.title || src.url || 'Reference'}
              </span>
              {safeHref && <ExternalLink size={10} style={{ flexShrink: 0 }} />}
            </a>
          );
        })}
      </div>

      {expandedIdx !== null && sources[expandedIdx] && (() => {
        const active = sources[expandedIdx];
        const docName = active.doc_title || active.filename || active.title || 'Document';
        const pageNum = active.page_number ?? active.page;
        const sectionTitle = (active.section_title || '').trim();
        const excerpt = (active.excerpt || active.text || active.snippet || '').trim();
        const safeHref = safeUrl(active.url);
        if (!excerpt) return null;

        return (
          <div
            role="region"
            aria-label={`Excerpt from ${docName}`}
            data-testid="rag-citation-excerpt"
            style={{
              marginTop: 4,
              padding: '8px 10px',
              borderRadius: 8,
              background: '#faf5ff',
              border: '1px solid #ddd6fe',
              fontSize: 11.5,
              lineHeight: 1.5,
              color: '#334155',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 4 }}>
              <span style={{ fontWeight: 700, color: '#5b21b6', fontSize: 11 }}>
                {docName}
                {pageNum != null && String(pageNum).trim() !== '' ? ` · p.${pageNum}` : ''}
                {sectionTitle ? ` · ${sectionTitle}` : ''}
              </span>
              {safeHref && (
                <a
                  href={safeHref}
                  target={/^https?:\/\//i.test(safeHref) ? '_blank' : undefined}
                  rel={/^https?:\/\//i.test(safeHref) ? 'noopener noreferrer' : undefined}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 3,
                    fontSize: 10.5,
                    fontWeight: 600,
                    color: '#6d28d9',
                    textDecoration: 'underline',
                    flexShrink: 0,
                  }}
                >
                  Open <ExternalLink size={10} />
                </a>
              )}
            </div>
            <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{excerpt}</div>
          </div>
        );
      })()}
    </div>
  );
}
