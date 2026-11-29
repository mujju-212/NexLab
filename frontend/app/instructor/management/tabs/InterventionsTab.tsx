'use client';

import React, { useMemo, useState } from 'react';
import { Plus, HeartHandshake, CheckCircle2, Clock, Check, Loader2, Search, ArrowRight } from 'lucide-react';
import { experienceService } from '@/services/experience.service';
import styles from '../class-management.module.css';

interface InterventionsTabProps {
  interventions: any[];
  onOpenAddModal: () => void;
  onRefresh: () => void;
  onNotify?: (msg: string) => void;
  onSelectStudent: (studentId: string) => void;
}

export const InterventionsTab: React.FC<InterventionsTabProps> = ({
  interventions,
  onOpenAddModal,
  onRefresh,
  onNotify,
  onSelectStudent,
}) => {
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [search, setSearch] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'closed'>('all');
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [resolveOutcome, setResolveOutcome] = useState<'improved' | 'no_change' | 'worsened'>('improved');
  const [resolveNote, setResolveNote] = useState<string>('');

  // Metrics
  const metrics = useMemo(() => {
    let openCount = 0;
    let pendingCount = 0;
    let closedCount = 0;
    let improvedCount = 0;

    interventions.forEach((item) => {
      const outcome = (item.outcome || 'open').toLowerCase();
      if (outcome === 'open') {
        openCount++;
        if (item.follow_up_at && new Date(item.follow_up_at) <= new Date()) {
          pendingCount++;
        }
      } else {
        closedCount++;
        if (outcome === 'improved') {
          improvedCount++;
        }
      }
    });

    const successRate = closedCount > 0 ? Math.round((improvedCount / closedCount) * 100) : 0;

    return {
      open: openCount,
      pending: pendingCount,
      closed: closedCount,
      successRate: successRate,
    };
  }, [interventions]);

  const handleUpdateOutcome = async (id: string, outcome: 'improved' | 'no_change' | 'worsened', note?: string) => {
    setUpdatingId(id);
    try {
      await experienceService.setInterventionOutcome(id, outcome, note?.trim() || undefined);
      setResolvingId(null);
      setResolveNote('');
      onNotify?.(`Intervention marked as ${outcome.replace('_', ' ')}.`);
      onRefresh();
    } catch (err: any) {
      onNotify?.(err?.response?.data?.error || 'Failed to update intervention outcome.');
    } finally {
      setUpdatingId(null);
    }
  };

  const displayList = useMemo(() => {
    const q = search.toLowerCase().trim();
    return (interventions ?? []).filter((item: any) => {
      const isClosed = (item.outcome || 'open').toLowerCase() !== 'open';
      if (statusFilter === 'open' && isClosed) return false;
      if (statusFilter === 'closed' && !isClosed) return false;
      if (q) {
        const nameMatch = (item.student_name || '').toLowerCase().includes(q);
        const rollMatch = (item.roll_number || '').toLowerCase().includes(q);
        const actionMatch = (item.action_type || '').toLowerCase().includes(q);
        if (!nameMatch && !rollMatch && !actionMatch) return false;
      }
      return true;
    });
  }, [interventions, search, statusFilter]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── TOP ACTION & FILTER ROW ───────────────────────────────────── */}
      <div className={styles.filterPillsRow}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div className={styles.searchBox}>
            <Search size={14} color="#94a3b8" />
            <input
              type="text"
              placeholder="Search student, roll number, or action..."
              className={styles.searchInput}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            aria-label="Filter interventions by status"
            className={styles.filterSelect}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | 'open' | 'closed')}
          >
            <option value="all">All Status</option>
            <option value="open">Open</option>
            <option value="closed">Closed</option>
          </select>
        </div>

        <button
          type="button"
          className={styles.btnPrimary}
          onClick={onOpenAddModal}
        >
          <Plus size={15} /> Add Intervention
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
        {/* Open */}
        <div className={styles.kpiCard}>
          <div className={styles.kpiHeader}>
            <span className={styles.kpiLabel}>Open Interventions</span>
            <div className={styles.kpiIconWrap} style={{ background: '#fef3c7', color: '#d97706' }}>
              <Clock size={18} />
            </div>
          </div>
          <div className={styles.kpiValueRow}>
            <span className={styles.kpiValue} style={{ color: '#d97706' }}>{metrics.open}</span>
          </div>
          <p className={styles.kpiSubText}>Active remedial plans</p>
        </div>

        {/* Pending Follow-up */}
        <div className={styles.kpiCard}>
          <div className={styles.kpiHeader}>
            <span className={styles.kpiLabel}>Pending Follow-up</span>
            <div className={styles.kpiIconWrap} style={{ background: '#eff6ff', color: '#2563eb' }}>
              <HeartHandshake size={18} />
            </div>
          </div>
          <div className={styles.kpiValueRow}>
            <span className={styles.kpiValue}>{metrics.pending}</span>
          </div>
          <p className={styles.kpiSubText}>Review date reached</p>
        </div>

        {/* Closed This Term */}
        <div className={styles.kpiCard}>
          <div className={styles.kpiHeader}>
            <span className={styles.kpiLabel}>Closed This Term</span>
            <div className={styles.kpiIconWrap} style={{ background: '#ecfdf5', color: '#059669' }}>
              <CheckCircle2 size={18} />
            </div>
          </div>
          <div className={styles.kpiValueRow}>
            <span className={styles.kpiValue}>{metrics.closed}</span>
          </div>
          <p className={styles.kpiSubText}>Successfully resolved cases</p>
        </div>

        {/* Success Rate */}
        <div className={styles.kpiCard}>
          <div className={styles.kpiHeader}>
            <span className={styles.kpiLabel}>Success Rate</span>
            <div className={styles.kpiIconWrap} style={{ background: '#faf5ff', color: '#7c3aed' }}>
              <Check size={18} />
            </div>
          </div>
          <div className={styles.kpiValueRow}>
            <span className={styles.kpiValue} style={{ color: '#7c3aed' }}>{metrics.successRate}%</span>
          </div>
          <p className={styles.kpiSubText}>Demonstrated grade improvement</p>
        </div>
      </div>

      {/* ── INLINE RESOLVE PANEL ─────────────────────────────────────── */}
      {resolvingId && (
        <div
          role="dialog"
          aria-label="Resolve intervention"
          style={{
            background: '#faf5ff',
            border: '1px solid #ddd6fe',
            borderRadius: 12,
            padding: '1rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            flexWrap: 'wrap',
          }}
        >
          <span style={{ fontSize: '0.82rem', fontWeight: 600, color: '#5b21b6' }}>Select Outcome:</span>
          <select
            aria-label="Intervention outcome"
            className={styles.filterSelect}
            value={resolveOutcome}
            onChange={(e) => setResolveOutcome(e.target.value as 'improved' | 'no_change' | 'worsened')}
          >
            <option value="improved">Improved</option>
            <option value="no_change">No Change</option>
            <option value="worsened">Worsened</option>
          </select>
          <input
            type="text"
            className={styles.formInput}
            style={{ flex: 1, minWidth: 200 }}
            placeholder="Optional outcome note..."
            value={resolveNote}
            onChange={(e) => setResolveNote(e.target.value)}
          />
          <button
            type="button"
            className={styles.btnPrimary}
            disabled={updatingId === resolvingId}
            onClick={() => handleUpdateOutcome(resolvingId, resolveOutcome, resolveNote)}
          >
            {updatingId === resolvingId ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
            Confirm
          </button>
          <button
            type="button"
            className={styles.btnSecondary}
            onClick={() => {
              setResolvingId(null);
              setResolveNote('');
            }}
          >
            Cancel
          </button>
        </div>
      )}

      {/* ── INTERVENTIONS DATA TABLE (Desktop) ───────────────────────── */}
      <div className={styles.desktopTableView}>
        <div className={styles.tableWrapper}>
          <table className={styles.dataTable}>
          <thead>
            <tr>
              <th style={{ width: 44, textAlign: 'center' }}>#</th>
              <th>Student</th>
              <th>Action Type</th>
              <th>Assigned To</th>
              <th>Target Date</th>
              <th>Status</th>
              <th>Outcome</th>
              <th style={{ textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {displayList.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: '2.5rem 0', color: '#94a3b8' }}>
                  No interventions match the current filters.
                </td>
              </tr>
            ) : (
              displayList.map((item: any, idx: number) => {
                const outcome = item.outcome || 'open';
                const isClosed = outcome !== 'open';
                const statusLabel = isClosed ? 'Closed' : (item.status || 'Open');

                return (
                  <tr key={item.id || idx}>
                    <td style={{ textAlign: 'center', color: '#94a3b8', fontSize: '0.78rem' }}>
                      {idx + 1}
                    </td>

                    <td>
                      <div className={styles.studentCell}>
                        <div className={styles.studentAvatar}>
                          {(item.student_name || 'S').slice(0, 2).toUpperCase()}
                        </div>
                        <div className={styles.studentMeta}>
                          <button
                            type="button"
                            className={styles.studentName}
                            style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', textAlign: 'left' }}
                            onClick={() => item.student_id && onSelectStudent(item.student_id)}
                          >
                            {item.student_name || 'Student'}
                          </button>
                          <span className={styles.studentRoll}>
                            {item.roll_number || '—'}
                          </span>
                        </div>
                      </div>
                    </td>

                    <td>
                      <span
                        style={{
                          fontSize: '0.74rem',
                          fontWeight: 600,
                          padding: '0.2rem 0.6rem',
                          borderRadius: 6,
                          background: '#f5f3ff',
                          color: '#6d28d9',
                          border: '1px solid #ede9fe',
                        }}
                      >
                        {item.action_type?.replace(/_/g, ' ') || 'Diagnostic review'}
                      </span>
                    </td>

                    <td>
                      <span style={{ fontSize: '0.78rem', color: '#334155', fontWeight: 500 }}>
                        {item.assigned_to || item.created_by_name || 'Instructor'}
                      </span>
                    </td>

                    <td>
                      <span style={{ fontSize: '0.76rem', color: '#64748b' }}>
                        {item.target_date || (item.follow_up_at ? new Date(item.follow_up_at).toLocaleDateString() : '—')}
                      </span>
                    </td>

                    <td>
                      <span
                        style={{
                          fontSize: '0.72rem',
                          fontWeight: 600,
                          padding: '0.2rem 0.6rem',
                          borderRadius: 20,
                          background: isClosed ? '#ecfdf5' : '#fffbeb',
                          color: isClosed ? '#059669' : '#b45309',
                          border: isClosed ? '1px solid #a7f3d0' : '1px solid #fde68a',
                        }}
                      >
                        {statusLabel}
                      </span>
                    </td>

                    <td>
                      <span
                        style={{
                          fontSize: '0.72rem',
                          fontWeight: 600,
                          padding: '0.2rem 0.55rem',
                          borderRadius: 6,
                          background: outcome === 'improved' ? '#ecfdf5' : (outcome === 'worsened' ? '#fef2f2' : (outcome === 'no_change' ? '#f1f5f9' : '#fefce8')),
                          color: outcome === 'improved' ? '#059669' : (outcome === 'worsened' ? '#dc2626' : (outcome === 'no_change' ? '#64748b' : '#ca8a04')),
                        }}
                      >
                        {outcome === 'improved' ? 'Improved' : (outcome === 'worsened' ? 'Worsened' : (outcome === 'no_change' ? 'No change' : 'Pending'))}
                      </span>
                    </td>

                    <td style={{ textAlign: 'right' }}>
                      {!isClosed && item.id ? (
                        <button
                          type="button"
                          className={styles.btnActionView}
                          disabled={updatingId === item.id}
                          onClick={() => {
                            setResolvingId(item.id);
                            setResolveOutcome('improved');
                            setResolveNote('');
                          }}
                        >
                          {updatingId === item.id ? <Loader2 size={12} className="animate-spin" /> : 'Resolve'}
                        </button>
                      ) : (
                        <button
                          type="button"
                          className={styles.btnActionView}
                          onClick={() => item.student_id && onSelectStudent(item.student_id)}
                        >
                          View
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
        </div>
      </div>

      {/* ── MOBILE INTERVENTION CARDS (≤768px native mobile ergonomics) ── */}
      <div className={styles.mobileStudentCards}>
        {displayList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: '#fff', borderRadius: 14, color: '#94a3b8' }}>
            No interventions match the current filters.
          </div>
        ) : (
          displayList.map((item: any, idx: number) => {
            const outcome = item.outcome || 'open';
            const isClosed = outcome !== 'open';
            const statusLabel = isClosed ? 'Closed' : (item.status || 'Open');

            return (
              <div key={item.id || idx} className={styles.mobileStudentCard}>
                <div className={styles.mobileCardTop}>
                  <div className={styles.studentCell}>
                    <div className={styles.studentAvatar}>
                      {(item.student_name || 'S').slice(0, 2).toUpperCase()}
                    </div>
                    <div className={styles.studentMeta}>
                      <span className={styles.studentName}>
                        {item.student_name || 'Student'}
                      </span>
                      <span className={styles.studentRoll}>{item.roll_number || '—'}</span>
                    </div>
                  </div>
                  <span
                    className={`${styles.riskPill} ${
                      statusLabel.toLowerCase() === 'open'
                        ? styles.riskWatch
                        : (statusLabel.toLowerCase() === 'closed' ? styles.riskOk : styles.riskCritical)
                    }`}
                  >
                    {statusLabel}
                  </span>
                </div>

                {/* Action type and Target Date */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, background: '#f8fafc', padding: '10px 12px', borderRadius: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Action Plan</span>
                    <span style={{ fontSize: 12, fontWeight: 700, color: '#6d28d9', background: '#f5f3ff', padding: '2px 8px', borderRadius: 6 }}>
                      {item.action_type?.replace(/_/g, ' ') || 'Diagnostic review'}
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 12, color: '#475569' }}>
                    <span>Assigned: <strong>{item.assigned_to || item.created_by_name || 'Instructor'}</strong></span>
                    <span>Target: <strong>{item.target_date || (item.follow_up_at ? new Date(item.follow_up_at).toLocaleDateString() : '—')}</strong></span>
                  </div>
                </div>

                <div className={styles.mobileCardFooter}>
                  <span style={{ fontSize: 11.5, fontWeight: 700, color: outcome === 'improved' ? '#16a34a' : (outcome === 'worsened' ? '#dc2626' : '#ea580c') }}>
                    Outcome: {outcome === 'improved' ? 'Improved' : (outcome === 'worsened' ? 'Worsened' : (outcome === 'no_change' ? 'No change' : 'Pending Review'))}
                  </span>
                  {!isClosed && item.id ? (
                    <button
                      type="button"
                      className={styles.mobileCardActionBtn}
                      style={{ background: '#7c3aed', color: '#ffffff', border: 'none', display: 'inline-flex', alignItems: 'center', gap: 4 }}
                      disabled={updatingId === item.id}
                      onClick={() => {
                        setResolvingId(item.id);
                        setResolveOutcome('improved');
                        setResolveNote('');
                      }}
                    >
                      {updatingId === item.id ? <Loader2 size={12} className="animate-spin" /> : <>Resolve <Check size={12} /></>}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={styles.mobileCardActionBtn}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                      onClick={() => item.student_id && onSelectStudent(item.student_id)}
                    >
                      Dossier 360° <ArrowRight size={12} />
                    </button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
