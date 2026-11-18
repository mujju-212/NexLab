'use client';

import React, { useRef, useState } from 'react';
import { SlidersHorizontal, BookOpen, X, AlertTriangle } from 'lucide-react';
import hub from '@/app/instructor/grading/hub.module.css';

interface RubricsViewProps {
  editingRubric: {
    test_cases: number;
    lab_report: number;
    code_quality: number;
    viva: number;
    quiz: number;
  };
  setEditingRubric: React.Dispatch<React.SetStateAction<{
    test_cases: number;
    lab_report: number;
    code_quality: number;
    viva: number;
    quiz: number;
  }>>;
  selectedComponent: 'test_cases' | 'lab_report' | 'code_quality' | 'viva' | 'quiz';
  setSelectedComponent: (comp: 'test_cases' | 'lab_report' | 'code_quality' | 'viva' | 'quiz') => void;
  publicTestWeight: number;
  setPublicTestWeight: (w: number) => void;
  hiddenTestWeight: number;
  setHiddenTestWeight: (w: number) => void;
  passFailCriteria: string;
  setPassFailCriteria: (c: string) => void;
  applyTimeLimits: boolean;
  setApplyTimeLimits: (b: boolean) => void;
  onSaveRubric: () => void;
  saving: boolean;
  onCopyDefaults: () => void;
}

const clampPct = (raw: string): number => {
  const n = Number(raw);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, Math.round(n)));
};

const COMPONENT_META: Record<string, { description: string; guidance: string }> = {
  test_cases: {
    description: 'Automated evaluation using public and hidden test cases executed in isolated environment.',
    guidance: 'Configure public/hidden test split, pass thresholds, and runtime enforcement below.',
  },
  lab_report: {
    description: 'Manual instructor review of submitted lab report, methodology, and conclusions.',
    guidance: 'Evaluated during grading from the student lab report submission. Adjust the component weight on the left.',
  },
  code_quality: {
    description: 'Static analysis, readability, modularity, and code style evaluation.',
    guidance: 'Scored from code structure and style checks during review. Adjust the component weight on the left.',
  },
  viva: {
    description: 'AI-assisted or live oral viva evaluation of conceptual understanding.',
    guidance: 'Calculated from the student viva session score (0–10 scaled to this weight).',
  },
  quiz: {
    description: 'Pre-lab and post-lab concept quiz score.',
    guidance: 'Calculated from the student concept quiz results for this experiment.',
  },
};

export default function RubricsView({
  editingRubric,
  setEditingRubric,
  selectedComponent,
  setSelectedComponent,
  publicTestWeight,
  setPublicTestWeight,
  hiddenTestWeight,
  setHiddenTestWeight,
  passFailCriteria,
  setPassFailCriteria,
  applyTimeLimits,
  setApplyTimeLimits,
  onSaveRubric,
  saving,
  onCopyDefaults,
}: RubricsViewProps) {
  const [previewOpen, setPreviewOpen] = useState(false);
  const lastWeightsRef = useRef<Record<string, number>>({
    test_cases: 40,
    lab_report: 20,
    code_quality: 15,
    viva: 15,
    quiz: 10,
  });
  const totalWeight = editingRubric.test_cases + editingRubric.lab_report + editingRubric.code_quality + editingRubric.viva + editingRubric.quiz;

  const toggleComponent = (key: keyof typeof editingRubric) => {
    setEditingRubric(prev => {
      const curr = prev[key];
      if (curr > 0) {
        lastWeightsRef.current[key] = curr;
        return { ...prev, [key]: 0 };
      }
      const restored = lastWeightsRef.current[key] || 10;
      return { ...prev, [key]: restored };
    });
  };

  return (
    <div className={hub.viewContainer}>
      {/* Header Banner */}
      <div className={hub.rubricHeaderCard}>
        <div className={hub.rubricHeaderLeft}>
          <div className={hub.rubricIconBox}>
            <SlidersHorizontal size={20} />
          </div>
          <div>
            <div style={{ fontSize: 16, fontWeight: 750, color: '#0f172a' }}>
              Rubric Configuration
            </div>
            <div style={{ fontSize: 12.5, color: '#64748b' }}>
              Configure assessment components, weights, and grading rules.
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <button
            type="button"
            className={hub.iconBtn}
            onClick={onCopyDefaults}
          >
            Copy from Existing
          </button>
          <button
            type="button"
            className={hub.primaryBtn}
            disabled={saving}
            onClick={onSaveRubric}
          >
            {saving ? 'Saving…' : 'Save Rubric'}
          </button>
        </div>
      </div>

      {/* Split Two-Column Layout */}
      <div className={hub.rubricSplitLayout}>
        {/* Left Column: Rubric Components (Total: 100%) */}
        <div className={hub.whiteCard}>
          <div className={hub.cardHeaderRow}>
            <div className={hub.cardHeading}>
              Rubric Components (Total: {totalWeight}%)
            </div>
            <button
              type="button"
              className={hub.cardLinkBtn}
              onClick={() => setPreviewOpen(true)}
            >
              Preview Rubric
            </button>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {[
              { key: 'test_cases', name: 'Test Cases', sub: 'Auto-evaluated' },
              { key: 'lab_report', name: 'Lab Report', sub: 'Manual review' },
              { key: 'code_quality', name: 'Code Quality', sub: 'Static analysis' },
              { key: 'viva', name: 'Oral Viva', sub: 'AI/Live viva' },
              { key: 'quiz', name: 'Pre/Post Quiz', sub: 'Quiz score' },
            ].map(comp => {
              const isSelected = selectedComponent === comp.key;
              const weightVal = editingRubric[comp.key as keyof typeof editingRubric];

              return (
                <div
                  key={comp.key}
                  className={`${hub.rubricComponentRow} ${isSelected ? hub.rubricComponentRowSelected : ''}`}
                  onClick={() => setSelectedComponent(comp.key as any)}
                  style={{ cursor: 'pointer' }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div className={`${hub.kpiCardIconBox} ${hub.kpiIconBlue}`} style={{ width: 32, height: 32 }}>
                      <BookOpen size={15} />
                    </div>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>{comp.name}</div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{comp.sub}</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                    {/* Toggle switch */}
                    <button
                      type="button"
                      role="switch"
                      aria-checked={weightVal > 0}
                      aria-label={`Toggle ${comp.name}`}
                      className={`${hub.toggleSwitch} ${weightVal > 0 ? hub.toggleSwitchActive : ''}`}
                      style={{ border: 'none', padding: 0, cursor: 'pointer' }}
                      onClick={e => {
                        e.stopPropagation();
                        toggleComponent(comp.key as keyof typeof editingRubric);
                      }}
                    >
                      <div className={hub.toggleSwitchKnob} />
                    </button>

                    {/* Weight input */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <input
                        type="number"
                        min={0}
                        max={100}
                        className={hub.weightInput}
                        value={weightVal}
                        onChange={e => {
                          const val = clampPct(e.target.value);
                          setEditingRubric(prev => ({ ...prev, [comp.key]: val }));
                        }}
                        onClick={e => e.stopPropagation()}
                      />
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#64748b' }}>%</span>
                    </div>

                    <button
                      type="button"
                      className={hub.tableActionBtn}
                      style={{ height: 26, fontSize: 11 }}
                      onClick={e => {
                        e.stopPropagation();
                        setSelectedComponent(comp.key as any);
                      }}
                    >
                      Edit
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: 14, borderTop: '1px solid #f1f5f9' }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: '#64748b' }}>Total Weightage</span>
            <span style={{ fontSize: 15, fontWeight: 800, color: totalWeight === 100 ? '#16a34a' : '#ea580c' }}>
              {totalWeight}%
            </span>
          </div>
        </div>

        {/* Right Column: Component Settings */}
        <div className={hub.whiteCard}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div className={`${hub.kpiCardIconBox} ${hub.kpiIconBlue}`}>
                <BookOpen size={16} />
              </div>
              <div>
                <div className={hub.cardHeading} style={{ textTransform: 'capitalize' }}>
                  {selectedComponent.replace('_', ' ')}
                </div>
                <div className={hub.cardSubheading}>
                  {(COMPONENT_META[selectedComponent] ?? COMPONENT_META.test_cases).description}
                </div>
              </div>
            </div>
            <span className={`${hub.kpiCardBadge} ${hub.kpiBadgeGreen}`} style={{ fontSize: 12 }}>
              {editingRubric[selectedComponent]}%
            </span>
          </div>

          {selectedComponent === 'test_cases' ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginTop: 10 }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <label style={{ fontSize: 12, fontWeight: 650, color: '#334155' }}>
                    Public test cases weight
                  </label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      className={hub.filterSelect}
                      style={{ width: '100%' }}
                      value={publicTestWeight}
                      onChange={e => setPublicTestWeight(clampPct(e.target.value))}
                    />
                    <span style={{ fontSize: 13, fontWeight: 600, color: '#64748b' }}>%</span>
                  </div>
                  <span style={{ fontSize: 11, color: '#94a3b8' }}>Weight of visible sample test cases</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <label style={{ fontSize: 12, fontWeight: 650, color: '#334155' }}>
                    Hidden test cases weight
                  </label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      className={hub.filterSelect}
                      style={{ width: '100%' }}
                      value={hiddenTestWeight}
                      onChange={e => setHiddenTestWeight(clampPct(e.target.value))}
                    />
                    <span style={{ fontSize: 13, fontWeight: 600, color: '#64748b' }}>%</span>
                  </div>
                  <span style={{ fontSize: 11, color: '#94a3b8' }}>Weight of hidden evaluation test cases</span>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <label style={{ fontSize: 12, fontWeight: 650, color: '#334155' }}>
                  Pass/Fail criteria (optional)
                </label>
                <select
                  className={hub.filterSelect}
                  style={{ width: '100%' }}
                  value={passFailCriteria}
                  onChange={e => setPassFailCriteria(e.target.value)}
                >
                  <option value="none">No minimum required</option>
                  <option value="50pct">Minimum 50% test cases passed</option>
                  <option value="all_public">Must pass all public test cases</option>
                  <option value="100pct">Must pass 100% of test cases</option>
                </select>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 4 }}>
                <input
                  type="checkbox"
                  id="applyTimeLimits"
                  checked={applyTimeLimits}
                  onChange={e => setApplyTimeLimits(e.target.checked)}
                  style={{ width: 16, height: 16, accentColor: '#7c3aed' }}
                />
                <label htmlFor="applyTimeLimits" style={{ fontSize: 12.5, fontWeight: 600, color: '#334155', cursor: 'pointer' }}>
                  Apply execution time limits <span style={{ color: '#94a3b8', fontWeight: 400 }}>(Consider runtime for scoring)</span>
                </label>
              </div>
            </div>
          ) : (
            <div style={{ marginTop: 14, padding: '14px 16px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 13, color: '#475569', lineHeight: 1.55 }}>
              {(COMPONENT_META[selectedComponent] ?? COMPONENT_META.test_cases).guidance}
            </div>
          )}
        </div>
      </div>

      {previewOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Rubric Preview"
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 11000,
            background: 'rgba(15, 23, 42, 0.55)',
            backdropFilter: 'blur(3px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: 16,
          }}
          onClick={() => setPreviewOpen(false)}
        >
          <div
            style={{
              width: '100%',
              maxWidth: 460,
              background: '#ffffff',
              borderRadius: 16,
              padding: 24,
              boxShadow: '0 24px 60px rgba(15, 23, 42, 0.25)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
              <h3 style={{ margin: 0, fontSize: 16.5, fontWeight: 800, color: '#0f172a' }}>Rubric Breakdown Preview</h3>
              <button
                type="button"
                onClick={() => setPreviewOpen(false)}
                aria-label="Close preview"
                style={{ background: 'none', border: 'none', color: '#64748b', cursor: 'pointer', padding: 4 }}
              >
                <X size={18} />
              </button>
            </div>

            {totalWeight !== 100 && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px', borderRadius: 8, background: '#fef3c7', border: '1px solid #fde68a', color: '#92400e', fontSize: 12.5, marginBottom: 14 }}>
                <AlertTriangle size={15} />
                <span>Total weight is {totalWeight}%. Adjust components to equal 100% before saving.</span>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 16 }}>
              {[
                { label: 'Test Cases', weight: editingRubric.test_cases },
                { label: 'Lab Report', weight: editingRubric.lab_report },
                { label: 'Code Quality', weight: editingRubric.code_quality },
                { label: 'Oral Viva', weight: editingRubric.viva },
                { label: 'Pre/Post Quiz', weight: editingRubric.quiz },
              ].map((row) => (
                <div key={row.label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                  <span style={{ fontSize: 13, fontWeight: 600, color: row.weight > 0 ? '#0f172a' : '#94a3b8' }}>{row.label}</span>
                  <span style={{ fontSize: 13, fontWeight: 700, color: row.weight > 0 ? '#7c3aed' : '#94a3b8' }}>{row.weight}%</span>
                </div>
              ))}
            </div>

            <div style={{ fontSize: 12.5, color: '#475569', background: '#f8fafc', borderRadius: 8, padding: '10px 12px', marginBottom: 16, lineHeight: 1.6 }}>
              <div><strong>Test Case Split:</strong> Public {publicTestWeight}% / Hidden {hiddenTestWeight}%</div>
              <div><strong>Pass/Fail Criteria:</strong> {passFailCriteria || 'Standard threshold'}</div>
              <div><strong>Execution Time Limits:</strong> {applyTimeLimits ? 'Enforced' : 'Disabled'}</div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button
                type="button"
                className={hub.primaryBtn}
                onClick={() => setPreviewOpen(false)}
              >
                Close Preview
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
