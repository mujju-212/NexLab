'use client';

import { confirmDialog } from '@/components/ui/confirm';
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Plus, Trash2, Save, Loader2, Flag, Lock, ShieldCheck,
  Layers, PieChart, Check, Sparkles, Monitor, Maximize2, FileText,
  BrainCircuit, Camera, Copy, Trophy, ChevronUp, ChevronDown,
  Code2, Zap, HelpCircle, BookOpen, FlaskConical, MessageSquare, Globe
} from 'lucide-react';
import { experienceService, type Checkpoint } from '@/services/experience.service';
import { experimentService } from '@/services/experiment.service';
import { instructorService } from '@/services/instructor.service';

interface Props {
  experimentId: string;
  onToast: (msg: string) => void;
  onSaved?: () => void;
}

interface ExpExtras {
  experiment_type: string;
  rubric: { test_cases: number; lab_report: number; code_quality: number; viva: number; quiz: number; sum: number };
  proctor_defaults: Record<string, boolean>;
  ranking_visible?: boolean;
  weightage: number;
  grade_scale: number;
}

interface ContentPageOption {
  id: string;
  title: string;
}

const PROCTOR_FIELDS = [
  { key: 'lockdown_fullscreen', label: 'Lockdown Fullscreen', desc: 'Force browser into exclusive fullscreen mode during lab.', icon: Maximize2, color: '#6366f1' },
  { key: 'block_copy_paste',    label: 'Block Copy / Paste', desc: 'Disable clipboard copy, paste, and right-click actions.', icon: Copy, color: '#ec4899' },
  { key: 'block_tab_switch',    label: 'Block Tab Switching', desc: 'Prevent opening external browser tabs or switching apps.', icon: Monitor, color: '#f59e0b' },
  { key: 'plagiarism_scan',     label: 'Plagiarism AI Scan', desc: 'Automatically scan submitted code for cross-student similarity.', icon: FileText, color: '#10b981' },
  { key: 'focus_ml',            label: 'Focus ML Monitoring', desc: 'Detect off-screen gaze and focus loss using ML heuristics.', icon: BrainCircuit, color: '#8b5cf6' },
  { key: 'webcam_required',     label: 'Webcam Verification', desc: 'Require live video stream for identity verification.', icon: Camera, color: '#ef4444' },
];

const TYPES = [
  { value: 'coding',    label: 'Coding',    desc: 'Test cases, checkpoints, IDE editor & automated execution engine.', icon: Code2, color: '#6366f1' },
  { value: 'mixed',     label: 'Mixed',     desc: 'Code solution + required MCQ quiz; all rubric dimensions active.', icon: Zap, color: '#8b5cf6' },
  { value: 'quiz_only', label: 'Quiz Only', desc: 'Theoretical assessment; quiz scores drive student evaluation.', icon: HelpCircle, color: '#06b6d4' },
  { value: 'reading',   label: 'Reading',   desc: 'Content pre-read only; completion-based, no exec engine needed.', icon: BookOpen, color: '#10b981' },
];

const RUBRIC_FIELDS = [
  { key: 'test_cases',   label: 'Code (Test Cases)', icon: FlaskConical, color: '#7c3aed' },
  { key: 'quiz',         label: 'MCQ Quiz',          icon: HelpCircle,   color: '#0891b2' },
  { key: 'viva',         label: 'Oral Viva',         icon: MessageSquare, color: '#059669' },
  { key: 'code_quality', label: 'Code Quality',      icon: Sparkles,     color: '#d97706' },
  { key: 'lab_report',   label: 'Lab Report',        icon: FileText,     color: '#4f46e5' },
] as const;

export default function ExperimentDesign({ experimentId, onToast, onSaved }: Props) {
  const [subtab, setSubtab] = useState<'all' | 'checkpoints' | 'rubric' | 'proctor' | 'type'>('all');

  // ── Checkpoints state ─────────────────────────────────────────────────────
  const [checkpoints, setCheckpoints] = useState<Checkpoint[]>([]);
  const [cpLoading, setCpLoading] = useState(true);
  const [reorderingId, setReorderingId] = useState<string | null>(null);
  const [testCases, setTestCases] = useState<{ id: string; description: string | null; is_hidden: boolean }[]>([]);
  const [pages, setPages] = useState<ContentPageOption[]>([]);
  const [editing, setEditing] = useState<Partial<Checkpoint> | null>(null);

  // ── Extras state ──────────────────────────────────────────────────────────
  const [extras, setExtras] = useState<ExpExtras | null>(null);
  const [exLoading, setExLoading] = useState(true);
  const [savingRubric, setSavingRubric] = useState(false);
  const [savingProctor, setSavingProctor] = useState(false);

  const loadAll = useCallback(async () => {
    setCpLoading(true); setExLoading(true);
    try {
      const [cps, tcs, expDetail, contentRes] = await Promise.all([
        experienceService.listCheckpoints(experimentId),
        experimentService.getTestCases(experimentId),
        experimentService.getById(experimentId),
        instructorService.listContent(experimentId).catch(() => ({ pages: [] })),
      ]);
      const sorted = [...(cps ?? [])].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
      setCheckpoints(sorted);
      setTestCases((tcs as { id: string; description: string | null; is_hidden: boolean }[]) ?? []);
      const rawPages = ((contentRes as { pages?: Array<{ id?: string | null; title?: string }> })?.pages ?? [])
        .filter((p): p is { id: string; title: string } => typeof p.id === 'string' && p.id.length > 0 && typeof p.title === 'string');
      setPages(rawPages);
      if (expDetail) {
        const d = expDetail as unknown as ExpExtras & {
          rubric_test_cases?: number;
          rubric_lab_report?: number;
          rubric_code_quality?: number;
          rubric_viva?: number;
          rubric_quiz?: number;
        };
        const rubric = d.rubric ?? {
          test_cases: d.rubric_test_cases ?? 60,
          lab_report: d.rubric_lab_report ?? 20,
          code_quality: d.rubric_code_quality ?? 10,
          viva: d.rubric_viva ?? 10,
          quiz: d.rubric_quiz ?? 0,
          sum: (d.rubric_test_cases ?? 60) + (d.rubric_lab_report ?? 20) + (d.rubric_code_quality ?? 10) + (d.rubric_viva ?? 10) + (d.rubric_quiz ?? 0),
        };
        setExtras({
          experiment_type: d.experiment_type || 'coding',
          rubric,
          proctor_defaults: d.proctor_defaults || {},
          ranking_visible: d.ranking_visible ?? true,
          weightage: d.weightage ?? 100,
          grade_scale: d.grade_scale ?? 100,
        });
      }
    } catch { /* ignore */ }
    finally { setCpLoading(false); setExLoading(false); }
  }, [experimentId]);

  useEffect(() => { loadAll(); }, [loadAll]);

  const pageTitleById = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of pages) map.set(p.id, p.title);
    return map;
  }, [pages]);

  // ── Checkpoint CRUD ───────────────────────────────────────────────────────
  const saveCheckpoint = async () => {
    if (!editing?.title?.trim()) { onToast('Checkpoint title required.'); return; }
    try {
      const payload = {
        ...editing,
        page_id: editing.page_id || null,
      };
      if (editing.id) {
        await experienceService.updateCheckpoint(experimentId, editing.id, payload);
        onToast('Checkpoint updated.');
      } else {
        await experienceService.createCheckpoint(experimentId, payload);
        onToast('Checkpoint created.');
      }
      setEditing(null);
      await loadAll();
      onSaved?.();
    } catch (e: unknown) {
      const err = e as { response?: { data?: { error?: string } } };
      onToast(err?.response?.data?.error || 'Failed to save checkpoint.');
    }
  };

  const removeCheckpoint = async (cp: Checkpoint) => {
    if (!(await confirmDialog({ title: 'Delete checkpoint?', message: `Delete checkpoint "${cp.title}"?`, confirmLabel: 'Delete', danger: true }))) return;
    try {
      await experienceService.deleteCheckpoint(experimentId, cp.id);
      await loadAll();
      onSaved?.();
    } catch {
      onToast('Failed to delete.');
    }
  };

  const moveCheckpoint = async (index: number, delta: -1 | 1) => {
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= checkpoints.length) return;
    const current = checkpoints[index];
    const neighbor = checkpoints[targetIdx];
    const nextOrderCurrent = neighbor.order === current.order ? targetIdx + 1 : neighbor.order;
    const nextOrderNeighbor = neighbor.order === current.order ? index + 1 : current.order;
    setReorderingId(current.id);
    try {
      await Promise.all([
        experienceService.updateCheckpoint(experimentId, current.id, { order: nextOrderCurrent }),
        experienceService.updateCheckpoint(experimentId, neighbor.id, { order: nextOrderNeighbor }),
      ]);
      await loadAll();
      onSaved?.();
    } catch {
      onToast('Could not reorder checkpoints.');
    } finally {
      setReorderingId(null);
    }
  };

  const toggleEditingTestCase = (tcId: string) => {
    setEditing(prev => {
      if (!prev) return prev;
      const current = prev.test_case_ids ?? [];
      const next = current.includes(tcId)
        ? current.filter(id => id !== tcId)
        : [...current, tcId];
      return { ...prev, test_case_ids: next };
    });
  };

  // ── Extras (rubric/type/proctor) ──────────────────────────────────────────
  const saveExtras = async (payload: Record<string, unknown>) => {
    try {
      const res = await experienceService.patchExperimentExtras(experimentId, payload);
      const warn = (res as { warnings?: string[] }).warnings?.[0];
      if (warn) onToast(warn);
      else onToast('Saved successfully.');
      await loadAll();
      onSaved?.();
    } catch (e: unknown) {
      const err = e as { response?: { data?: { error?: string } } };
      onToast(err?.response?.data?.error || 'Failed to save settings.');
    }
  };

  const setRubric = (key: string, val: number) =>
    setExtras(prev => prev ? {
      ...prev,
      rubric: { ...prev.rubric, [key]: Math.min(100, Math.max(0, val)), sum: 0 },
    } : prev);

  const rubricSum = useMemo(() => extras ? Object.entries(extras.rubric)
    .filter(([k]) => k !== 'sum')
    .reduce((s, [, v]) => s + (Number(v) || 0), 0) : 0, [extras]);

  const saveRubric = async () => {
    setSavingRubric(true);
    await saveExtras({ rubric: extras?.rubric });
    setSavingRubric(false);
  };

  const setProctor = (key: string, val: boolean) =>
    setExtras(prev => prev ? {
      ...prev,
      proctor_defaults: { ...prev.proctor_defaults, [key]: val },
    } : prev);

  const saveProctor = async () => {
    setSavingProctor(true);
    await saveExtras({ proctor_defaults: extras?.proctor_defaults });
    setSavingProctor(false);
  };

  if (cpLoading || exLoading) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: 240, gap: 12, color: '#64748b' }}>
        <Loader2 size={24} style={{ animation: 'spin 1s linear infinite', color: '#7c3aed' }} />
        <span style={{ fontSize: 13, fontWeight: 600 }}>Loading experiment design &amp; rubrics…</span>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      {/* ── Sub Navigation Header Cards ── */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
        {[
          { key: 'checkpoints', label: 'Checkpoints (SPARK)', sub: 'Milestones during the lab', icon: Flag, count: `${checkpoints.length} Active` },
          { key: 'rubric',      label: 'Rubric',              sub: 'Scoring distribution',   icon: PieChart, count: `${rubricSum}/100%` },
          { key: 'proctor',     label: 'Proctoring',          sub: 'Security & monitoring',  icon: ShieldCheck, count: '6 Controls' },
          { key: 'type',        label: 'Type',               sub: 'Experiment behavior',    icon: Layers, count: extras?.experiment_type?.toUpperCase() || 'CODING' },
        ].map(t => {
          const Icon = t.icon;
          const isActive = subtab === t.key || subtab === 'all';
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setSubtab(subtab === t.key ? 'all' : (t.key as typeof subtab))}
              style={{
                display: 'flex', flexDirection: 'column', gap: 10, padding: '14px 16px', borderRadius: 12, textAlign: 'left',
                background: isActive ? '#ffffff' : '#f8fafc',
                border: subtab === t.key ? '2px solid #7c3aed' : '1px solid #e2e8f0',
                boxShadow: subtab === t.key ? '0 4px 14px rgba(124, 58, 237, 0.12)' : '0 1px 3px rgba(0,0,0,0.03)',
                cursor: 'pointer', transition: 'all 0.2s ease', minWidth: 0
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, width: '100%' }}>
                <div style={{ width: 36, height: 36, borderRadius: 10, background: subtab === t.key ? '#ede9fe' : '#f1f5f9', color: subtab === t.key ? '#7c3aed' : '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                  <Icon size={18} />
                </div>
                <span style={{ fontSize: 11, fontWeight: 700, color: subtab === t.key ? '#7c3aed' : '#475569', background: subtab === t.key ? '#f3e8ff' : '#e2e8f0', padding: '3px 8px', borderRadius: 6, flexShrink: 0, whiteSpace: 'nowrap' }}>
                  {t.count}
                </span>
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a', lineHeight: 1.25 }}>{t.label}</div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{t.sub}</div>
              </div>
            </button>
          );
        })}
      </div>

      {/* ══ 1. CHECKPOINTS (SPARK) SECTION ════════════════════════════════════ */}
      {(subtab === 'all' || subtab === 'checkpoints') && (
        <div style={{ background: '#ffffff', borderRadius: 14, border: '1px solid #e2e8f0', padding: 22, boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div style={{ width: 36, height: 36, borderRadius: 10, background: '#ede9fe', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Flag size={18} />
              </div>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <h3 style={{ fontSize: 16, fontWeight: 800, color: '#0f172a', margin: 0 }}>Checkpoints (SPARK)</h3>
                </div>
                <p style={{ fontSize: 12.5, color: '#64748b', margin: '2px 0 0' }}>
                  Milestones students complete during the live lab. Verified by test cases or manual review; gated steps unlock the linked page once passed.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setEditing({ order: checkpoints.length + 1, weight: 10, is_gated: false, test_case_ids: [], page_id: null })}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 16px', borderRadius: 8, background: '#7c3aed', color: '#ffffff', fontSize: 13, fontWeight: 700, border: 'none', cursor: 'pointer', boxShadow: '0 2px 6px rgba(124,58,237,0.25)' }}
            >
              <Plus size={15} /> New Checkpoint
            </button>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 14 }}>
            {checkpoints.length === 0 && (
              <div style={{ textAlign: 'center', padding: '32px 16px', background: '#f8fafc', borderRadius: 10, border: '1px dashed #cbd5e1', color: '#64748b' }}>
                <Sparkles size={24} style={{ color: '#7c3aed', marginBottom: 6, margin: '0 auto' }} />
                <div style={{ fontSize: 13, fontWeight: 600 }}>No checkpoints defined yet</div>
                <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 2 }}>Add your first checkpoint milestone to power the live SPARK evaluation grid.</div>
              </div>
            )}

            {checkpoints.map((cp, idx) => (
              <div
                key={cp.id}
                style={{
                  display: 'flex', alignItems: 'center', gap: 12, padding: '14px 16px', background: '#ffffff', borderRadius: 10,
                  border: '1px solid #e2e8f0', boxShadow: '0 1px 3px rgba(0,0,0,0.02)', transition: 'all 0.15s ease'
                }}
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <button
                    type="button"
                    aria-label={`Move checkpoint ${cp.title} up`}
                    disabled={idx === 0 || reorderingId !== null}
                    onClick={() => moveCheckpoint(idx, -1)}
                    style={{
                      width: 24, height: 20, borderRadius: 5, border: '1px solid #e2e8f0',
                      background: idx === 0 ? '#f8fafc' : '#ffffff', color: idx === 0 ? '#cbd5e1' : '#475569',
                      display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                      cursor: idx === 0 ? 'not-allowed' : 'pointer', padding: 0,
                    }}
                  >
                    <ChevronUp size={13} />
                  </button>
                  <button
                    type="button"
                    aria-label={`Move checkpoint ${cp.title} down`}
                    disabled={idx === checkpoints.length - 1 || reorderingId !== null}
                    onClick={() => moveCheckpoint(idx, 1)}
                    style={{
                      width: 24, height: 20, borderRadius: 5, border: '1px solid #e2e8f0',
                      background: idx === checkpoints.length - 1 ? '#f8fafc' : '#ffffff', color: idx === checkpoints.length - 1 ? '#cbd5e1' : '#475569',
                      display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                      cursor: idx === checkpoints.length - 1 ? 'not-allowed' : 'pointer', padding: 0,
                    }}
                  >
                    <ChevronDown size={13} />
                  </button>
                </div>

                <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#7c3aed', color: '#ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 800, flexShrink: 0 }}>
                  {cp.order}
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>{cp.title}</span>
                    {cp.is_gated && (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11, fontWeight: 700, color: '#b45309', background: '#fffbeb', padding: '2px 8px', borderRadius: 6, border: '1px solid #fde68a' }}>
                        <Lock size={11} /> Gated Step
                      </span>
                    )}
                  </div>
                  {cp.description && <div style={{ fontSize: 12, color: '#64748b', marginTop: 3 }}>{cp.description}</div>}
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12, fontSize: 11.5, color: '#64748b', marginTop: 6, flexWrap: 'wrap' }}>
                    <span style={{ background: '#f1f5f9', padding: '2px 8px', borderRadius: 4, fontWeight: 600 }}>Weight: {cp.weight}%</span>
                    <span>{cp.test_case_ids?.length ?? 0} test case(s) verify</span>
                    <span>Page: {cp.page_id ? (pageTitleById.get(cp.page_id) || 'Linked') : 'Global'}</span>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <button
                    type="button"
                    onClick={() => setEditing(cp)}
                    style={{ padding: '6px 12px', borderRadius: 6, background: '#f1f5f9', border: '1px solid #cbd5e1', color: '#334155', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete checkpoint ${cp.title}`}
                    onClick={() => removeCheckpoint(cp)}
                    style={{ padding: '6px 10px', borderRadius: 6, background: '#fef2f2', border: '1px solid #fecaca', color: '#ef4444', cursor: 'pointer' }}
                    title="Delete checkpoint"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* Edit Checkpoint Modal / Panel */}
          {editing && (
            <div style={{ marginTop: 18, padding: 18, border: '1.5px solid #d8b4fe', borderRadius: 12, background: '#faf5ff' }}>
              <h4 style={{ fontSize: 14, fontWeight: 800, color: '#581c87', margin: '0 0 14px 0', display: 'flex', alignItems: 'center', gap: 6 }}>
                <Flag size={16} /> {editing.id ? 'Edit Checkpoint' : 'Create New Checkpoint'}
              </h4>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 4 }}>Checkpoint Title</label>
                  <input
                    value={editing.title || ''}
                    placeholder="e.g. Implement push and pop correctly"
                    onChange={e => setEditing(p => ({ ...p, title: e.target.value }))}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, boxSizing: 'border-box', background: '#ffffff' }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 4 }}>Description</label>
                  <textarea
                    value={editing.description || ''}
                    placeholder="Brief description of what is evaluated..."
                    onChange={e => setEditing(p => ({ ...p, description: e.target.value }))}
                    style={{ width: '100%', minHeight: 60, padding: '8px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, boxSizing: 'border-box', background: '#ffffff' }}
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 14 }}>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 4 }}>Step Order #</label>
                    <input
                      type="number"
                      min={0}
                      value={editing.order ?? 0}
                      onChange={e => {
                        const v = parseInt(e.target.value, 10);
                        setEditing(p => ({ ...p, order: Number.isNaN(v) ? 0 : Math.max(0, v) }));
                      }}
                      style={{ width: '100%', padding: '8px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, boxSizing: 'border-box', background: '#ffffff' }}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 4 }}>Weight (% of code score)</label>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={editing.weight ?? 10}
                      onChange={e => {
                        const v = parseInt(e.target.value, 10);
                        setEditing(p => ({ ...p, weight: Number.isNaN(v) ? 0 : Math.min(100, Math.max(0, v)) }));
                      }}
                      style={{ width: '100%', padding: '8px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, boxSizing: 'border-box', background: '#ffffff' }}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 4 }}>Linked Content Page</label>
                    <select
                      value={editing.page_id || ''}
                      onChange={e => setEditing(p => ({ ...p, page_id: e.target.value || null }))}
                      style={{ width: '100%', padding: '8px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, boxSizing: 'border-box', background: '#ffffff' }}
                    >
                      <option value="">None (Global)</option>
                      {pages.map(pg => (
                        <option key={pg.id} value={pg.id}>{pg.title}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 700, color: '#374151', marginBottom: 6 }}>
                    Verification Test Cases ({editing.test_case_ids?.length ?? 0} selected)
                  </label>
                  {testCases.length === 0 ? (
                    <div style={{ padding: '10px 12px', borderRadius: 8, border: '1px dashed #cbd5e1', background: '#ffffff', fontSize: 12, color: '#64748b' }}>
                      No test cases exist for this experiment yet. Add test cases inside a Code Assignment block or verify this checkpoint manually during the live session.
                    </div>
                  ) : (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                      {testCases.map(tc => {
                        const checked = (editing.test_case_ids ?? []).includes(tc.id);
                        return (
                          <button
                            key={tc.id}
                            type="button"
                            onClick={() => toggleEditingTestCase(tc.id)}
                            aria-pressed={checked}
                            style={{
                              display: 'inline-flex', alignItems: 'center', gap: 6,
                              padding: '6px 11px', borderRadius: 8, fontSize: 12, fontWeight: 600,
                              cursor: 'pointer', transition: 'all 0.15s ease',
                              border: checked ? '1.5px solid #7c3aed' : '1px solid #cbd5e1',
                              background: checked ? '#ede9fe' : '#ffffff',
                              color: checked ? '#5b21b6' : '#334155',
                            }}
                          >
                            {checked ? <Check size={13} /> : (tc.is_hidden ? <Lock size={12} color="#64748b" /> : <Globe size={12} color="#64748b" />)}
                            <span>{tc.description || `Case ${tc.id.slice(0, 8)}`}</span>
                            <span style={{ fontSize: 10.5, opacity: 0.75 }}>({tc.is_hidden ? 'Hidden' : 'Public'})</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5, fontWeight: 600, color: '#374151', cursor: 'pointer', marginTop: 4 }}>
                  <input
                    type="checkbox"
                    checked={!!editing.is_gated}
                    onChange={e => setEditing(p => ({ ...p, is_gated: e.target.checked }))}
                  />
                  <span>Lock next page until this checkpoint passes (Gated milestone)</span>
                </label>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 8 }}>
                  <button
                    type="button"
                    onClick={() => setEditing(null)}
                    style={{ padding: '8px 16px', borderRadius: 8, background: '#ffffff', border: '1px solid #cbd5e1', color: '#374151', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={saveCheckpoint}
                    style={{ padding: '8px 18px', borderRadius: 8, background: '#7c3aed', color: '#ffffff', fontSize: 12.5, fontWeight: 700, border: 'none', cursor: 'pointer' }}
                  >
                    {editing.id ? 'Update Checkpoint' : 'Create Checkpoint'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ══ 2. RUBRIC DISTRIBUTION SECTION ═════════════════════════════════════ */}
      {(subtab === 'all' || subtab === 'rubric') && extras && (
        <div style={{ background: '#ffffff', borderRadius: 14, border: '1px solid #e2e8f0', padding: 22, boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div style={{ width: 36, height: 36, borderRadius: 10, background: '#f0fdf4', color: '#16a34a', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <PieChart size={18} />
              </div>
              <div>
                <h3 style={{ fontSize: 16, fontWeight: 800, color: '#0f172a', margin: 0 }}>Rubric Scoring Distribution</h3>
                <p style={{ fontSize: 12.5, color: '#64748b', margin: '2px 0 0' }}>
                  Define how marks are distributed across evaluation components. Total must sum to 100%.
                </p>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ fontSize: 13, fontWeight: 800, color: rubricSum === 100 ? '#15803d' : '#b91c1c', background: rubricSum === 100 ? '#f0fdf4' : '#fef2f2', padding: '4px 12px', borderRadius: 6, border: `1px solid ${rubricSum === 100 ? '#bbf7d0' : '#fecaca'}` }}>
                {rubricSum === 100 ? 'Total: 100/100%' : `Total: ${rubricSum}/100%`}
              </span>
              <button
                type="button"
                onClick={saveRubric}
                disabled={rubricSum !== 100 || savingRubric}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 16px', borderRadius: 8, background: rubricSum === 100 ? '#16a34a' : '#94a3b8', color: '#ffffff', fontSize: 13, fontWeight: 700, border: 'none', cursor: rubricSum === 100 ? 'pointer' : 'not-allowed' }}
              >
                {savingRubric ? <Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} /> : <Save size={14} />}
                Save Rubric
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 14, marginTop: 14 }}>
            {RUBRIC_FIELDS.map(f => {
              const IconComp = f.icon;
              return (
                <div key={f.key} style={{ background: '#f8fafc', borderRadius: 10, border: '1px solid #e2e8f0', padding: '12px 14px' }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#334155', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
                    <IconComp size={14} color={f.color} /> {f.label}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={extras.rubric?.[f.key] ?? 0}
                      onChange={e => {
                        const v = parseInt(e.target.value, 10);
                        setRubric(f.key, Number.isNaN(v) ? 0 : v);
                      }}
                      style={{ width: '100%', padding: '6px 10px', borderRadius: 6, border: '1px solid #cbd5e1', fontSize: 14, fontWeight: 700, textAlign: 'center', background: '#ffffff' }}
                    />
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#64748b' }}>%</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ══ 3. PROCTORING SECURITY SECTION ═════════════════════════════════════ */}
      {(subtab === 'all' || subtab === 'proctor') && extras && (
        <div style={{ background: '#ffffff', borderRadius: 14, border: '1px solid #e2e8f0', padding: 22, boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div style={{ width: 36, height: 36, borderRadius: 10, background: '#eff6ff', color: '#2563eb', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <ShieldCheck size={18} />
              </div>
              <div>
                <h3 style={{ fontSize: 16, fontWeight: 800, color: '#0f172a', margin: 0 }}>Proctoring Security &amp; Monitoring</h3>
                <p style={{ fontSize: 12.5, color: '#64748b', margin: '2px 0 0' }}>
                  Default proctoring policy for this experiment — overridable per live session from the Conductor dashboard.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={saveProctor}
              disabled={savingProctor}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 16px', borderRadius: 8, background: '#2563eb', color: '#ffffff', fontSize: 13, fontWeight: 700, border: 'none', cursor: 'pointer' }}
            >
              {savingProctor ? <Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} /> : <Save size={14} />}
              Save Proctoring Settings
            </button>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12, marginTop: 14 }}>
            {PROCTOR_FIELDS.map(f => {
              const IconComp = f.icon;
              const isEnabled = !!extras.proctor_defaults?.[f.key];
              return (
                <div
                  key={f.key}
                  onClick={() => setProctor(f.key, !isEnabled)}
                  role="switch"
                  aria-checked={isEnabled}
                  tabIndex={0}
                  onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setProctor(f.key, !isEnabled); } }}
                  style={{
                    display: 'flex', alignItems: 'flex-start', gap: 12, padding: '14px 16px', borderRadius: 10,
                    background: isEnabled ? '#f8fafc' : '#ffffff', border: isEnabled ? '1.5px solid #2563eb' : '1px solid #cbd5e1',
                    cursor: 'pointer', transition: 'all 0.15s ease'
                  }}
                >
                  <div style={{ width: 34, height: 34, borderRadius: 8, background: isEnabled ? '#dbeafe' : '#f1f5f9', color: isEnabled ? '#2563eb' : '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    <IconComp size={18} />
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{f.label}</div>
                    <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 2, lineHeight: 1.4 }}>{f.desc}</div>
                  </div>
                  <div
                    style={{
                      width: 42, height: 22, borderRadius: 11, padding: 2, transition: 'all .2s ease', flexShrink: 0,
                      background: isEnabled ? '#2563eb' : '#cbd5e1', marginTop: 2
                    }}
                  >
                    <div
                      style={{
                        width: 18, height: 18, borderRadius: 9, background: '#ffffff', transition: 'all .2s ease',
                        marginLeft: isEnabled ? '20px' : '0px', boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ══ 4. EXPERIMENT TYPE & BEHAVIOR SECTION ══════════════════════════════ */}
      {(subtab === 'all' || subtab === 'type') && extras && (
        <div style={{ background: '#ffffff', borderRadius: 14, border: '1px solid #e2e8f0', padding: 22, boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
            <div style={{ width: 36, height: 36, borderRadius: 10, background: '#faf5ff', color: '#9333ea', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Layers size={18} />
            </div>
            <div>
              <h3 style={{ fontSize: 16, fontWeight: 800, color: '#0f172a', margin: 0 }}>Experiment Mode &amp; Behavior</h3>
              <p style={{ fontSize: 12.5, color: '#64748b', margin: '2px 0 0' }}>
                Select the experiment mode. Drives student UI layout, execution engine invocation, and scoring logic.
              </p>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 14 }}>
            {TYPES.map(t => {
              const IconComp = t.icon;
              const isSelected = extras.experiment_type === t.value;
              return (
                <button
                  key={t.value}
                  type="button"
                  onClick={() => saveExtras({ experiment_type: t.value })}
                  style={{
                    display: 'flex', flexDirection: 'column', gap: 8, padding: '16px 18px', borderRadius: 12, textAlign: 'left',
                    background: isSelected ? '#ffffff' : '#f8fafc', border: isSelected ? '2px solid #9333ea' : '1px solid #cbd5e1',
                    boxShadow: isSelected ? '0 4px 14px rgba(147, 51, 234, 0.12)' : 'none', cursor: 'pointer', transition: 'all 0.15s ease'
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <div style={{ width: 34, height: 34, borderRadius: 9, background: isSelected ? '#f3e8ff' : '#e2e8f0', color: isSelected ? t.color : '#475569', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <IconComp size={18} />
                    </div>
                    {isSelected && (
                      <span style={{ fontSize: 11, fontWeight: 800, color: '#9333ea', background: '#f3e8ff', padding: '2px 8px', borderRadius: 6 }}>
                        Active Mode
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>{t.label}</div>
                  <div style={{ fontSize: 12, color: '#64748b', lineHeight: 1.4 }}>{t.desc}</div>
                </button>
              );
            })}
          </div>

          {/* Public Rankings Toggle Card */}
          <div
            onClick={() => saveExtras({ ranking_visible: !(extras.ranking_visible ?? true) })}
            role="switch"
            aria-checked={extras.ranking_visible ?? true}
            tabIndex={0}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); saveExtras({ ranking_visible: !(extras.ranking_visible ?? true) }); } }}
            style={{
              display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 14, padding: '14px 18px', borderRadius: 10,
              background: '#f8fafc', border: '1px solid #e2e8f0', marginTop: 16, cursor: 'pointer'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <Trophy size={20} color="#eab308" />
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>Show Public Rankings for this Experiment</div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                  When disabled, student performance in this experiment remains hidden from the subject leaderboard.
                </div>
              </div>
            </div>

            <div
              style={{
                width: 42, height: 22, borderRadius: 11, padding: 2, transition: 'all .2s ease', flexShrink: 0,
                background: (extras.ranking_visible ?? true) ? '#9333ea' : '#cbd5e1'
              }}
            >
              <div
                style={{
                  width: 18, height: 18, borderRadius: 9, background: '#ffffff', transition: 'all .2s ease',
                  marginLeft: (extras.ranking_visible ?? true) ? '20px' : '0px', boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
