'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  Users, CheckCircle2, Clock, FileCode, Flag, BookOpen,
  ChevronDown, ChevronRight, ExternalLink, RefreshCw, AlertCircle
} from 'lucide-react';
import { experimentService } from '@/services/experiment.service';

interface Props {
  experimentId: string;
}

function formatAnswerValue(val: unknown): string {
  if (val == null) return '—';
  if (typeof val === 'string') return val.length > 160 ? `${val.slice(0, 160)}…` : val;
  if (typeof val === 'number' || typeof val === 'boolean') return String(val);
  if (Array.isArray(val)) return val.map(v => formatAnswerValue(v)).join(', ');
  if (typeof val === 'object') {
    try {
      const s = JSON.stringify(val);
      return s.length > 180 ? `${s.slice(0, 180)}…` : s;
    } catch {
      return '[Object]';
    }
  }
  return String(val);
}

export default function ExperimentResponsesPanel({ experimentId }: Props) {
  const router = useRouter();
  const [section, setSection] = useState<'modules' | 'checkpoints' | 'submissions'>('submissions');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['instructor', 'experiment', experimentId, 'component-responses'],
    queryFn: () => experimentService.getComponentResponses(experimentId),
    staleTime: 30 * 1000,
  });

  if (isLoading) {
    return (
      <div style={{ maxWidth: 1080, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 14 }} aria-busy="true">
        {[0, 1, 2].map(i => (
          <div key={i} style={{ height: 84, borderRadius: 16, background: '#fff', border: '1px solid #ede8f5', opacity: 0.65 }} />
        ))}
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div style={{ maxWidth: 1080, margin: '0 auto', padding: 24, borderRadius: 16, background: '#fef2f2', border: '1px solid #fecaca', color: '#991b1b', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
          <AlertCircle size={16} /> Could not load student component responses.
        </span>
        <button type="button" onClick={() => refetch()} style={{ padding: '6px 14px', borderRadius: 8, border: '1px solid #fca5a5', background: '#fff', color: '#991b1b', fontWeight: 700, cursor: 'pointer' }}>
          Retry
        </button>
      </div>
    );
  }

  const submittedCount = data.submissions.filter(s => s.has_submission).length;
  const gradedCount = data.submissions.filter(s => s.final_grade !== null).length;

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', paddingBottom: 80, display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Summary Header */}
      <div style={{ background: '#fff', border: '1px solid #ede8f5', borderRadius: 16, padding: '16px 20px', display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 14 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center' }}>
          <div>
            <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Enrolled</div>
            <div style={{ fontSize: 20, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>{data.enrolled_count}</div>
          </div>
          <div>
            <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Submitted Code</div>
            <div style={{ fontSize: 20, fontWeight: 800, color: '#7c3aed', fontVariantNumeric: 'tabular-nums' }}>{submittedCount}</div>
          </div>
          <div>
            <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Graded</div>
            <div style={{ fontSize: 20, fontWeight: 800, color: '#059669', fontVariantNumeric: 'tabular-nums' }}>{gradedCount}</div>
          </div>
          <div>
            <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Modules / Checkpoints</div>
            <div style={{ fontSize: 20, fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>{data.modules.length} / {data.checkpoints.length}</div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => refetch()}
          disabled={isFetching}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 10, border: '1px solid #e2e8f0', background: '#fff', fontSize: 12.5, fontWeight: 700, color: '#334155', cursor: 'pointer' }}
        >
          <RefreshCw size={14} /> {isFetching ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {/* Component Switcher */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {([
          { id: 'submissions', label: `Code & Rubric Grades (${data.submissions.length})`, icon: FileCode },
          { id: 'modules', label: `Content & Quiz Blocks (${data.modules.length})`, icon: BookOpen },
          { id: 'checkpoints', label: `Checkpoints (${data.checkpoints.length})`, icon: Flag },
        ] as const).map(tab => {
          const Icon = tab.icon;
          const active = section === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => { setSection(tab.id); setExpandedId(null); }}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: 7,
                padding: '9px 15px', borderRadius: 10, fontSize: 13, fontWeight: 700, cursor: 'pointer',
                border: active ? '1px solid #7c3aed' : '1px solid #e2e8f0',
                background: active ? '#f5f3ff' : '#fff',
                color: active ? '#6d28d9' : '#475569',
              }}
            >
              <Icon size={15} /> {tab.label}
            </button>
          );
        })}
      </div>

      {/* 1. Code & Rubric Grades */}
      {section === 'submissions' && (
        <div style={{ background: '#fff', border: '1px solid #ede8f5', borderRadius: 16, overflowX: 'auto' }}>
          {data.submissions.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: '#64748b', fontSize: 13.5 }}>
              <Users size={28} style={{ margin: '0 auto 8px', opacity: 0.5 }} />
              No enrolled students or submissions found for this experiment yet.
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left' }}>
                  <th style={{ padding: '12px 14px', fontWeight: 700, color: '#475569' }}>Student</th>
                  <th style={{ padding: '12px 10px', fontWeight: 700, color: '#475569' }}>Test Cases</th>
                  <th style={{ padding: '12px 10px', fontWeight: 700, color: '#475569' }}>Auto</th>
                  <th style={{ padding: '12px 10px', fontWeight: 700, color: '#475569' }}>Quality</th>
                  <th style={{ padding: '12px 10px', fontWeight: 700, color: '#475569' }}>Viva / Quiz</th>
                  <th style={{ padding: '12px 10px', fontWeight: 700, color: '#475569' }}>Final</th>
                  <th style={{ padding: '12px 14px', fontWeight: 700, color: '#475569', textAlign: 'right' }}>Review</th>
                </tr>
              </thead>
              <tbody>
                {data.submissions.map(row => (
                  <tr key={row.student_id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                    <td style={{ padding: '11px 14px' }}>
                      <div style={{ fontWeight: 700, color: '#0f172a' }}>{row.student_name}</div>
                      <div style={{ fontSize: 11.5, color: '#64748b' }}>{row.student_email}</div>
                    </td>
                    <td style={{ padding: '11px 10px', fontVariantNumeric: 'tabular-nums' }}>
                      {row.has_submission ? (
                        <span style={{
                          padding: '3px 8px', borderRadius: 6, fontSize: 12, fontWeight: 700,
                          background: row.test_cases_total > 0 && row.test_cases_passed === row.test_cases_total ? '#dcfce7' : '#fef3c7',
                          color: row.test_cases_total > 0 && row.test_cases_passed === row.test_cases_total ? '#15803d' : '#b45309',
                        }}>
                          {row.test_cases_passed}/{row.test_cases_total} {row.language ? `(${row.language})` : ''}
                        </span>
                      ) : (
                        <span style={{ color: '#94a3b8', fontSize: 12 }}>Not submitted</span>
                      )}
                    </td>
                    <td style={{ padding: '11px 10px', fontVariantNumeric: 'tabular-nums' }}>{row.auto_grade != null ? `${Math.round(row.auto_grade)}%` : '—'}</td>
                    <td style={{ padding: '11px 10px', fontVariantNumeric: 'tabular-nums' }}>{row.code_quality_grade != null ? `${Math.round(row.code_quality_grade)}%` : '—'}</td>
                    <td style={{ padding: '11px 10px', fontVariantNumeric: 'tabular-nums' }}>
                      {row.viva_grade != null ? `V:${Math.round(row.viva_grade)}%` : '—'} / {row.quiz_grade != null ? `Q:${Math.round(row.quiz_grade)}%` : '—'}
                    </td>
                    <td style={{ padding: '11px 10px', fontWeight: 800, color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>
                      {row.final_grade != null ? `${Math.round(row.final_grade)}%` : '—'}
                    </td>
                    <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                      <button
                        type="button"
                        disabled={!row.has_submission}
                        title={row.has_submission ? 'Inspect student submission in Grading Hub' : 'No submission to inspect yet'}
                        onClick={() => router.push(`/instructor/grading?experimentId=${encodeURIComponent(experimentId)}&studentId=${encodeURIComponent(row.student_id)}`)}
                        style={{
                          display: 'inline-flex', alignItems: 'center', gap: 5, padding: '6px 10px', borderRadius: 8,
                          border: row.has_submission ? '1px solid #ddd6fe' : '1px solid #e2e8f0',
                          background: row.has_submission ? '#f5f3ff' : '#f8fafc',
                          color: row.has_submission ? '#6d28d9' : '#94a3b8',
                          fontSize: 12, fontWeight: 700,
                          cursor: row.has_submission ? 'pointer' : 'not-allowed',
                          opacity: row.has_submission ? 1 : 0.7,
                        }}
                      >
                        Inspect <ExternalLink size={12} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* 2. Content & Quiz Blocks */}
      {section === 'modules' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {data.modules.length === 0 ? (
            <div style={{ background: '#fff', border: '1px dashed #cbd5e1', borderRadius: 14, padding: 36, textAlign: 'center', color: '#64748b', fontSize: 13.5 }}>
              No pre-lab content blocks added yet. Add blocks in the Pre-lab Content tab to track per-component responses.
            </div>
          ) : data.modules.map(m => {
            const isOpen = expandedId === m.id;
            const pct = m.total_enrolled > 0 ? Math.round((m.completed_count / m.total_enrolled) * 100) : 0;
            return (
              <div key={m.id} style={{ background: '#fff', border: '1px solid #ede8f5', borderRadius: 14, overflow: 'hidden' }}>
                <button
                  type="button"
                  onClick={() => setExpandedId(isOpen ? null : m.id)}
                  style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', gap: 12 }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                    {isOpen ? <ChevronDown size={16} color="#64748b" /> : <ChevronRight size={16} color="#64748b" />}
                    <span style={{ fontSize: 11, fontWeight: 800, textTransform: 'uppercase', padding: '2px 8px', borderRadius: 6, background: '#f3e8ff', color: '#7c3aed' }}>
                      {m.module_type}
                    </span>
                    <span style={{ fontWeight: 700, color: '#0f172a', fontSize: 14 }}>{m.title}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexShrink: 0, fontSize: 12.5, fontVariantNumeric: 'tabular-nums' }}>
                    <span style={{ color: '#059669', fontWeight: 700 }}>{m.completed_count}/{m.total_enrolled} ({pct}%)</span>
                    {m.avg_score != null && <span style={{ color: '#6d28d9', fontWeight: 700 }}>Avg {m.avg_score}%</span>}
                  </div>
                </button>
                {isOpen && (
                  <div style={{ borderTop: '1px solid #f1f5f9', padding: '12px 18px', background: '#fafafc' }}>
                    {m.responses.length === 0 ? (
                      <div style={{ fontSize: 12.5, color: '#64748b' }}>No student interactions recorded for this component yet.</div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {[...m.responses].sort((a, b) => (a.student_name || '').localeCompare(b.student_name || '')).map(r => {
                          const answerEntries = r.answers && typeof r.answers === 'object'
                            ? Object.entries(r.answers).filter(([, v]) => v !== null && v !== undefined && v !== '')
                            : [];
                          return (
                            <div key={r.student_id} style={{ display: 'flex', flexDirection: 'column', gap: 8, padding: '10px 12px', background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0' }}>
                              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                                <div>
                                  <span style={{ fontWeight: 700, color: '#0f172a', fontSize: 13 }}>{r.student_name}</span>
                                  {r.student_email && <span style={{ marginLeft: 8, fontSize: 11.5, color: '#64748b' }}>{r.student_email}</span>}
                                </div>
                                <div style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 12 }}>
                                  <span style={{ fontWeight: 700, color: r.completed ? '#15803d' : '#b45309' }}>
                                    {r.completed ? 'Completed' : 'In Progress'}
                                  </span>
                                  {r.score != null && <span style={{ fontWeight: 700, color: '#6d28d9' }}>Score: {Math.round(r.score)}%</span>}
                                  {r.attempts != null && <span style={{ color: '#64748b' }}>{r.attempts} att.</span>}
                                  {r.watch_pct != null && <span style={{ color: '#64748b' }}>{Math.round(r.watch_pct)}% watched</span>}
                                </div>
                              </div>
                              {answerEntries.length > 0 && (
                                <div style={{ padding: '8px 10px', borderRadius: 8, background: '#f8fafc', border: '1px solid #f1f5f9', display: 'flex', flexWrap: 'wrap', gap: 8, fontSize: 12 }}>
                                  {answerEntries.map(([k, v]) => (
                                    <span key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 6, background: '#ffffff', border: '1px solid #e2e8f0', color: '#334155' }}>
                                      <strong style={{ color: '#6d28d9' }}>{k}:</strong>
                                      <span>{formatAnswerValue(v)}</span>
                                    </span>
                                  ))}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* 3. Checkpoints */}
      {section === 'checkpoints' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {data.checkpoints.length === 0 ? (
            <div style={{ background: '#fff', border: '1px dashed #cbd5e1', borderRadius: 14, padding: 36, textAlign: 'center', color: '#64748b', fontSize: 13.5 }}>
              No checkpoints configured for this experiment yet. Add checkpoints in Rubrics &amp; Checkpoints.
            </div>
          ) : data.checkpoints.map(cp => {
            const isOpen = expandedId === cp.id;
            const pct = cp.total_enrolled > 0 ? Math.round((cp.passed_count / cp.total_enrolled) * 100) : 0;
            return (
              <div key={cp.id} style={{ background: '#fff', border: '1px solid #ede8f5', borderRadius: 14, overflow: 'hidden' }}>
                <button
                  type="button"
                  onClick={() => setExpandedId(isOpen ? null : cp.id)}
                  style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left' }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    {isOpen ? <ChevronDown size={16} color="#64748b" /> : <ChevronRight size={16} color="#64748b" />}
                    <span style={{ fontWeight: 700, color: '#0f172a', fontSize: 14 }}>{cp.title}</span>
                    {cp.is_required && <span style={{ fontSize: 10.5, fontWeight: 700, color: '#b45309', background: '#fef3c7', padding: '2px 7px', borderRadius: 6 }}>Required</span>}
                  </div>
                  <span style={{ fontSize: 12.5, fontWeight: 700, color: '#059669', fontVariantNumeric: 'tabular-nums' }}>
                    {cp.passed_count}/{cp.total_enrolled} passed ({pct}%)
                  </span>
                </button>
                {isOpen && (
                  <div style={{ borderTop: '1px solid #f1f5f9', padding: '12px 18px', background: '#fafafc' }}>
                    {cp.responses.length === 0 ? (
                      <div style={{ fontSize: 12.5, color: '#64748b' }}>No students have reached this checkpoint yet.</div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {[...cp.responses].sort((a, b) => (a.student_name || '').localeCompare(b.student_name || '')).map(r => (
                          <div key={r.student_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 13 }}>
                            <span style={{ fontWeight: 700, color: '#0f172a' }}>{r.student_name}</span>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontWeight: 700, color: r.passed ? '#15803d' : '#64748b', fontSize: 12 }}>
                              {r.passed ? <CheckCircle2 size={14} /> : <Clock size={14} />}
                              {r.passed ? 'Passed' : 'Pending'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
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
