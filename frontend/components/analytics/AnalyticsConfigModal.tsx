'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { createPortal } from 'react-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { X, Sliders, Save, RotateCcw, AlertCircle, CheckCircle2, Lock } from 'lucide-react';
import { institutionService, type AnalyticsConfig } from '@/services/institution.service';
import { toast } from '@/components/ui/toast';

interface AnalyticsConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const DEFAULT_WEIGHTS: Record<string, number> = {
  grade: 0.30,
  attendance: 0.25,
  mastery: 0.20,
  focus: 0.15,
  recency: 0.10,
};

const WEIGHT_LABELS: { key: string; label: string; desc: string }[] = [
  { key: 'grade',      label: 'Academic Grades',    desc: 'Weighted lab & exam scores' },
  { key: 'attendance', label: 'Session Attendance', desc: 'Credit-weighted presence (Present 1.0, Late 0.8)' },
  { key: 'mastery',    label: 'Concept Mastery',    desc: 'Recency-weighted mastery across lab concepts' },
  { key: 'focus',      label: 'Focus Telemetry',    desc: 'Measured IDE focus score (auto-rescaled if offline)' },
  { key: 'recency',    label: 'Submission Recency', desc: 'Recent lab activity & timely submissions' },
];

export function AnalyticsConfigModal({ isOpen, onClose }: AnalyticsConfigModalProps) {
  const [mounted, setMounted] = useState(false);
  const queryClient = useQueryClient();

  const [passThreshold, setPassThreshold] = useState<number>(50);
  const [halflifeDays, setHalflifeDays] = useState<number>(30);
  const [minSampleSize, setMinSampleSize] = useState<number>(3);
  const [bands, setBands] = useState({ critical: 70, high: 50, watch: 35 });
  const [weights, setWeights] = useState<Record<string, number>>(DEFAULT_WEIGHTS);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  const { data, isLoading } = useQuery({
    queryKey: ['institution', 'analytics', 'config'],
    queryFn: () => institutionService.getAnalyticsConfig(),
    enabled: isOpen,
    staleTime: 30 * 1000,
  });

  useEffect(() => {
    if (data?.config) {
      const c = data.config;
      setPassThreshold(c.pass_threshold ?? 50);
      setHalflifeDays(c.mastery_halflife_days ?? 30);
      setMinSampleSize(c.min_sample_size ?? 3);
      if (c.risk_bands) {
        setBands({
          critical: c.risk_bands.critical ?? 70,
          high: c.risk_bands.high ?? 50,
          watch: c.risk_bands.watch ?? 35,
        });
      }
      if (c.risk_weights) {
        const rw = c.risk_weights as Record<string, number>;
        setWeights({
          grade: rw.grade ?? DEFAULT_WEIGHTS.grade,
          attendance: rw.attendance ?? DEFAULT_WEIGHTS.attendance,
          mastery: rw.mastery ?? DEFAULT_WEIGHTS.mastery,
          focus: rw.focus ?? DEFAULT_WEIGHTS.focus,
          recency: rw.recency ?? DEFAULT_WEIGHTS.recency,
        });
      }
    }
  }, [data]);

  const weightSum = Object.values(weights).reduce((acc, v) => acc + (Number(v) || 0), 0);
  const weightsValid = Math.abs(weightSum - 1.0) <= 0.02;
  const bandsValid = bands.watch < bands.high && bands.high < bands.critical;

  const saveMutation = useMutation({
    mutationFn: (payload: Partial<AnalyticsConfig>) => institutionService.updateAnalyticsConfig(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['institution', 'analytics'] });
      toast.success('Canonical analytics formulas & thresholds saved.');
      onClose();
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.error || 'Failed to save analytics configuration.');
    },
  });

  const handleSave = () => {
    setErrorMsg(null);
    if (passThreshold < 10 || passThreshold > 100) {
      setErrorMsg('Pass threshold must be between 10% and 100%.');
      return;
    }
    if (!bandsValid) {
      setErrorMsg('Risk bands must strictly increase: Watch < High < Critical.');
      return;
    }
    if (!weightsValid) {
      setErrorMsg(`Risk weights must sum to 1.00 (currently ${weightSum.toFixed(2)}).`);
      return;
    }
    saveMutation.mutate({
      pass_threshold: passThreshold,
      mastery_halflife_days: halflifeDays,
      min_sample_size: minSampleSize,
      risk_bands: bands,
      risk_weights: weights as any,
    });
  };

  const handleResetDefaults = () => {
    setPassThreshold(50);
    setHalflifeDays(30);
    setMinSampleSize(3);
    setBands({ critical: 70, high: 50, watch: 35 });
    setWeights(DEFAULT_WEIGHTS);
    setErrorMsg(null);
  };

  if (!mounted || !isOpen) return null;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Analytics Formulas and Thresholds"
      onClick={e => {
        if (e.target === e.currentTarget) onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(15, 23, 42, 0.55)',
        backdropFilter: 'blur(6px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
    >
      <div
        className="nexlab-config-modal"
        style={{
          width: '100%',
          maxWidth: 668,
          maxHeight: '95vh',
          background: '#ffffff',
          borderRadius: 16,
          border: '1px solid #e2e8f0',
          boxShadow: '0 24px 60px rgba(15, 23, 42, 0.22)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
        }}
      >
        <style>{`.nexlab-config-modal input[type="number"]::-webkit-inner-spin-button,.nexlab-config-modal input[type="number"]::-webkit-outer-spin-button{-webkit-appearance:none;margin:0;}.nexlab-config-modal input[type="number"]{-moz-appearance:textfield;}`}</style>
        {/* Header */}
        <div
          style={{
            padding: '11px 20px',
            borderBottom: '1px solid #f1f5f9',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: '#ffffff',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 10,
                background: 'rgba(124, 58, 237, 0.12)',
                color: '#7c3aed',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Sliders size={18} />
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800, color: '#0f172a' }}>
                Canonical Analytics Formulas &amp; Thresholds
              </h2>
              <p style={{ margin: '2px 0 0', fontSize: '0.76rem', color: '#64748b' }}>
                Applies consistently across Institution Admin, Instructor, and Student dashboards.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close formula settings"
            style={{
              width: 32,
              height: 32,
              borderRadius: 9,
              border: '1px solid #e2e8f0',
              background: '#ffffff',
              color: '#475569',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Body */}
        <div style={{ padding: '10px 20px 12px 20px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
          {isLoading ? (
            <div style={{ padding: 36, textAlign: 'center', color: '#64748b' }}>Loading configuration...</div>
          ) : (
            <>
              {errorMsg && (
                <div
                  style={{
                    padding: '10px 14px',
                    borderRadius: 10,
                    background: '#fef2f2',
                    border: '1px solid #fecaca',
                    color: '#b91c1c',
                    fontSize: '0.8rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <AlertCircle size={15} />
                  <span>{errorMsg}</span>
                </div>
              )}

              {/* Core Academic Thresholds */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <label style={{ fontSize: '0.75rem', fontWeight: 700, color: '#334155' }}>
                    Pass Threshold (%)
                  </label>
                  <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                    <input
                      type="number"
                      min={10}
                      max={100}
                      step={1}
                      value={passThreshold}
                      onChange={e => setPassThreshold(Number(e.target.value))}
                      style={{
                        width: '100%',
                        height: 32,
                        padding: '0 26px 0 10px',
                        borderRadius: 8,
                        border: '1px solid #cbd5e1',
                        fontSize: '0.86rem',
                        fontWeight: 700,
                        color: '#0f172a',
                        fontVariantNumeric: 'tabular-nums',
                      }}
                    />
                    <span style={{ position: 'absolute', right: 10, fontSize: '0.76rem', fontWeight: 700, color: '#64748b', pointerEvents: 'none' }}>%</span>
                  </div>
                  <span style={{ fontSize: '0.69rem', color: '#64748b' }}>Default 50% (10–100)</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <label style={{ fontSize: '0.75rem', fontWeight: 700, color: '#334155' }}>
                    Mastery Half-Life (Days)
                  </label>
                  <input
                    type="number"
                    min={7}
                    max={180}
                    value={halflifeDays}
                    onChange={e => setHalflifeDays(Number(e.target.value))}
                    style={{
                      height: 32,
                      padding: '0 10px',
                      borderRadius: 8,
                      border: '1px solid #cbd5e1',
                      fontSize: '0.86rem',
                      fontWeight: 700,
                      color: '#0f172a',
                    }}
                  />
                  <span style={{ fontSize: '0.69rem', color: '#64748b' }}>Exponential decay window</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <label style={{ fontSize: '0.75rem', fontWeight: 700, color: '#334155' }}>
                    Min Sample Size
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={minSampleSize}
                    onChange={e => setMinSampleSize(Number(e.target.value))}
                    style={{
                      height: 32,
                      padding: '0 10px',
                      borderRadius: 8,
                      border: '1px solid #cbd5e1',
                      fontSize: '0.86rem',
                      fontWeight: 700,
                      color: '#0f172a',
                    }}
                  />
                  <span style={{ fontSize: '0.69rem', color: '#64748b' }}>Records before full confidence</span>
                </div>
              </div>

              {/* Risk Band Cutoffs */}
              <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10 }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 700, color: '#0f172a', marginBottom: 6 }}>
                  Risk Band Cutoffs (0–100 Risk Score)
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
                  <div>
                    <label style={{ fontSize: '0.72rem', fontWeight: 700, color: '#059669' }}>Healthy (&lt;{bands.watch})</label>
                    <div style={{ width: '100%', height: 31, padding: '0 10px', borderRadius: 8, border: '1px dashed #86efac', background: '#f0fdf4', color: '#047857', marginTop: 3, display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.8rem', fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                      <span>0–{(Math.max(0, bands.watch - 0.1)).toFixed(1)}</span>
                      <span style={{ fontSize: '0.62rem', fontWeight: 600, color: '#059669', opacity: 0.8 }}>Auto</span>
                    </div>
                  </div>
                  <div>
                    <label style={{ fontSize: '0.72rem', fontWeight: 700, color: '#ca8a04' }}>Watch ({bands.watch}–{(Math.max(bands.watch, bands.high - 0.1)).toFixed(1)})</label>
                    <input
                      type="number"
                      min={1}
                      max={95}
                      value={bands.watch}
                      onChange={e => setBands(b => ({ ...b, watch: Number(e.target.value) }))}
                      style={{ width: '100%', height: 31, padding: '0 10px', borderRadius: 8, border: '1px solid #fde047', marginTop: 3 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: '0.72rem', fontWeight: 700, color: '#ea580c' }}>High ({bands.high}–{(Math.max(bands.high, bands.critical - 0.1)).toFixed(1)})</label>
                    <input
                      type="number"
                      min={2}
                      max={98}
                      value={bands.high}
                      onChange={e => setBands(b => ({ ...b, high: Number(e.target.value) }))}
                      style={{ width: '100%', height: 31, padding: '0 10px', borderRadius: 8, border: '1px solid #fdba74', marginTop: 3 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: '0.72rem', fontWeight: 700, color: '#dc2626' }}>Critical (≥{bands.critical})</label>
                    <input
                      type="number"
                      min={3}
                      max={100}
                      value={bands.critical}
                      onChange={e => setBands(b => ({ ...b, critical: Number(e.target.value) }))}
                      style={{ width: '100%', height: 31, padding: '0 10px', borderRadius: 8, border: '1px solid #fca5a5', marginTop: 3 }}
                    />
                  </div>
                </div>
              </div>

              {/* Risk Weights */}
              <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontSize: '0.82rem', fontWeight: 700, color: '#0f172a' }}>
                    Composite Risk Formula Weights
                  </span>
                  <span
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 5,
                      fontSize: '0.75rem',
                      fontWeight: 700,
                      padding: '2px 9px',
                      borderRadius: 9999,
                      background: weightsValid ? '#dcfce7' : '#fef2f2',
                      color: weightsValid ? '#15803d' : '#b91c1c',
                    }}
                  >
                    {weightsValid ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />}
                    Total: {(weightSum * 100).toFixed(0)}%
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 6 }}>
                  {WEIGHT_LABELS.map((item) => (
                    <div
                      key={item.key}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        padding: '5px 9px',
                        borderRadius: 8,
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: '0.76rem', fontWeight: 700, color: '#0f172a', lineHeight: 1.2 }}>{item.label}</div>
                        <div style={{ fontSize: '0.65rem', color: '#64748b', lineHeight: 1.25 }}>{item.desc}</div>
                      </div>
                      <div style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', flexShrink: 0 }}>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={5}
                          aria-label={`${item.label} weight percentage`}
                          value={Math.round((weights[item.key] ?? 0) * 100)}
                          onChange={e =>
                            setWeights(w => ({ ...w, [item.key]: Math.max(0, Math.min(100, Number(e.target.value))) / 100 }))
                          }
                          style={{
                            width: 66,
                            height: 28,
                            padding: '0 20px 0 8px',
                            borderRadius: 7,
                            border: '1px solid #cbd5e1',
                            background: '#ffffff',
                            fontWeight: 700,
                            fontSize: '0.78rem',
                            textAlign: 'right',
                            fontVariantNumeric: 'tabular-nums',
                          }}
                        />
                        <span style={{ position: 'absolute', right: 7, fontSize: '0.7rem', fontWeight: 700, color: '#64748b', pointerEvents: 'none' }}>%</span>
                      </div>
                    </div>
                  ))}
                  <div
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'center',
                      padding: '6px 10px',
                      borderRadius: 8,
                      background: '#f5f3ff',
                      border: '1px dashed #ddd6fe',
                    }}
                  >
                    <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#5b21b6', lineHeight: 1.2 }}>Auto-Renormalization</div>
                    <div style={{ fontSize: '0.64rem', color: '#6d28d9', lineHeight: 1.25, marginTop: 2 }}>
                      Unmeasured signals automatically rescale active weights to 100%.
                    </div>
                  </div>
                </div>
              </div>

              {/* Integrity & AI Policy Formulas */}
              <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#0f172a' }}>
                    Integrity &amp; AI Governance Rules
                  </span>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: '0.66rem', fontWeight: 600, color: '#64748b', background: '#f1f5f9', border: '1px solid #e2e8f0', padding: '1px 7px', borderRadius: 9999 }}>
                    <Lock size={10} />
                    Read-only canonical policy
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                  <div style={{ padding: '8px 10px', borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.73rem', fontWeight: 700, color: '#0f172a', marginBottom: 2 }}>
                      Integrity Index Penalties (0–100)
                    </div>
                    <div style={{ fontSize: '0.68rem', color: '#475569', lineHeight: 1.4 }}>
                      Starts at 100. <strong style={{ whiteSpace: 'nowrap' }}>Crit −15</strong> · <strong style={{ whiteSpace: 'nowrap' }}>High −6</strong> · <strong style={{ whiteSpace: 'nowrap' }}>Med −2.5</strong> · <strong style={{ whiteSpace: 'nowrap' }}>Low −1</strong>.
                    </div>
                  </div>
                  <div style={{ padding: '8px 10px', borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.73rem', fontWeight: 700, color: '#0f172a', marginBottom: 2 }}>
                      High AI Reliance Threshold
                    </div>
                    <div style={{ fontSize: '0.68rem', color: '#475569', lineHeight: 1.4 }}>
                      Flagged for review when <strong>&gt;70%</strong> of experiments used AI help.
                    </div>
                  </div>
                </div>
              </div>

              {/* Governance Audit & Impact Preview */}
              <div style={{ padding: '8px 11px', borderRadius: 8, background: '#fffbeb', border: '1px solid #fde68a', fontSize: '0.69rem', color: '#92400e', lineHeight: 1.4, display: 'flex', flexDirection: 'column', gap: 2 }}>
                <div>
                  <strong>Campus-wide impact:</strong> Active cutoffs (Pass ≥{passThreshold}% · Watch ≥{bands.watch} · High ≥{bands.high} · Critical ≥{bands.critical}) apply immediately across Admin, Instructor, and Student dashboards.
                </div>
                <div style={{ color: '#b45309', fontSize: '0.66rem', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                  <span>
                    Audit trail: {(data?.config as any)?.updated_at ? `Last updated ${new Date((data?.config as any).updated_at).toLocaleDateString()}` : 'Canonical institution defaults active'} · Every save is logged with admin identity &amp; timestamp.
                  </span>
                  <Link href="/institution/audit-log" onClick={onClose} style={{ color: '#92400e', fontWeight: 700, textDecoration: 'underline', whiteSpace: 'nowrap' }}>
                    View Audit Log →
                  </Link>
                </div>
              </div>
            </>
          )}
        </div>

        {/* Footer */}
        <div
          style={{
            padding: '10px 20px',
            borderTop: '1px solid #e2e8f0',
            boxShadow: '0 -4px 12px rgba(15, 23, 42, 0.04)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 10,
            background: '#fafafb',
          }}
        >
          <button
            type="button"
            onClick={handleResetDefaults}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              padding: '8px 12px',
              borderRadius: 9,
              border: '1px solid #e2e8f0',
              background: '#ffffff',
              color: '#475569',
              fontSize: '0.78rem',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            <RotateCcw size={13} />
            Reset Defaults
          </button>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: '8px 14px',
                borderRadius: 9,
                border: '1px solid #e2e8f0',
                background: '#ffffff',
                color: '#475569',
                fontSize: '0.8rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saveMutation.isPending}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 18px',
                borderRadius: 9,
                border: 'none',
                background: '#7c3aed',
                color: '#ffffff',
                fontSize: '0.8rem',
                fontWeight: 700,
                cursor: saveMutation.isPending ? 'wait' : 'pointer',
                boxShadow: '0 2px 8px rgba(124, 58, 237, 0.25)',
              }}
            >
              <Save size={14} />
              <span>{saveMutation.isPending ? 'Saving...' : 'Save Formulas'}</span>
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}
