'use client';

import React, { useState, useMemo } from 'react';
import { Plus, Search, Trash2, Loader2, ArrowRight } from 'lucide-react';
import { experienceService } from '@/services/experience.service';
import styles from '../class-management.module.css';

interface ExperimentOption {
  id: string;
  title: string;
  expNumber?: number;
}

interface DeadlineReliefTabProps {
  extensions: any[];
  experiments?: ExperimentOption[];
  onOpenGrantModal: () => void;
  onRefresh?: () => void;
  onNotify?: (msg: string) => void;
  onSelectStudent: (studentId: string) => void;
}

export const DeadlineReliefTab: React.FC<DeadlineReliefTabProps> = ({
  extensions,
  experiments = [],
  onOpenGrantModal,
  onRefresh,
  onNotify,
  onSelectStudent,
}) => {
  const [search, setSearch] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [expFilter, setExpFilter] = useState<string>('all');
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const experimentOptions = useMemo(() => {
    const map = new Map<string, string>();
    experiments.forEach((e) => {
      if (e.id) map.set(e.id, e.expNumber != null ? `Exp ${e.expNumber}: ${e.title}` : e.title);
    });
    (extensions ?? []).forEach((ext: any) => {
      if (ext.experiment_id && !map.has(ext.experiment_id)) {
        map.set(ext.experiment_id, ext.experiment_title || ext.experiment || 'Lab Assignment');
      }
    });
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }));
  }, [experiments, extensions]);

  const displayList = useMemo(() => {
    const raw = extensions ?? [];

    return raw.filter((item: any) => {
      const q = search.toLowerCase().trim();
      if (q) {
        const nameMatch = (item.student_name || '').toLowerCase().includes(q);
        const expMatch = (item.experiment_title || '').toLowerCase().includes(q);
        const rollMatch = (item.roll_number || '').toLowerCase().includes(q);
        if (!nameMatch && !expMatch && !rollMatch) return false;
      }
      if (expFilter !== 'all' && item.experiment_id !== expFilter) {
        return false;
      }
      if (statusFilter !== 'all') {
        const isExpired = new Date(item.extension_until || '') < new Date();
        const itemStatus = item.status || (isExpired ? 'Expired' : 'Active');
        if (statusFilter.toLowerCase() !== itemStatus.toLowerCase()) return false;
      }
      return true;
    });
  }, [extensions, search, expFilter, statusFilter]);

  const handleRevoke = async (ext: any) => {
    if (!ext?.id) return;
    const ok = window.confirm(`Revoke deadline relief for ${ext.student_name || 'this student'} on "${ext.experiment_title || 'this experiment'}"?`);
    if (!ok) return;
    setRevokingId(ext.id);
    try {
      await experienceService.revokeExtension(ext.id);
      onNotify?.('Deadline relief revoked.');
      onRefresh?.();
    } catch (err: any) {
      onNotify?.(err?.response?.data?.error || 'Failed to revoke deadline relief.');
    } finally {
      setRevokingId(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* ── TOP ACTION & CONTROLS ROW ─────────────────────────────────── */}
      <div className={styles.filterPillsRow}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div className={styles.searchBox}>
            <Search size={14} color="#94a3b8" />
            <input
              type="text"
              placeholder="Search students or experiments..."
              className={styles.searchInput}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <select
            aria-label="Filter by experiment"
            className={styles.filterSelect}
            value={expFilter}
            onChange={(e) => setExpFilter(e.target.value)}
          >
            <option value="all">All Experiments ({experimentOptions.length})</option>
            {experimentOptions.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by status"
            className={styles.filterSelect}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="all">All Status</option>
            <option value="active">Active</option>
            <option value="expired">Expired</option>
          </select>
        </div>

        <button
          type="button"
          className={styles.btnPrimary}
          onClick={onOpenGrantModal}
        >
          <Plus size={15} /> Grant Relief
        </button>
      </div>

      {/* ── DEADLINE RELIEF TABLE (Desktop) ──────────────────────────── */}
      <div className={styles.desktopTableView}>
        <div className={styles.tableWrapper} style={{ overflowX: "auto" }}>
          <table className={styles.dataTable}>
            <thead>
              <tr>
                <th style={{ width: 44, textAlign: 'center' }}>#</th>
                <th>Student</th>
                <th>Experiment</th>
                <th>Type</th>
                <th>Original Deadline</th>
                <th>New Deadline</th>
                <th>Reason</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {displayList.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: 'center', padding: '2.5rem 0', color: '#94a3b8' }}>
                    No deadline relief records match the current filters.
                  </td>
                </tr>
              ) : (
                displayList.map((item: any, idx: number) => {
                  const isExpired = new Date(item.extension_until || '') < new Date();
                  const statusStr = item.status || (isExpired ? 'Expired' : 'Active');
                  const isStatusActive = statusStr.toLowerCase() === 'active';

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
                            padding: '0.2rem 0.55rem',
                            borderRadius: 6,
                            background: '#f8fafc',
                            color: '#334155',
                            border: '1px solid #e2e8f0',
                          }}
                        >
                          {item.experiment_title || item.experiment || 'Lab Assignment'}
                        </span>
                      </td>

                      <td>
                        <span style={{ fontSize: '0.76rem', color: '#64748b', fontWeight: 500 }}>
                          {item.excused ? 'Excused Absence' : (item.type || 'Extension')}
                        </span>
                      </td>

                      <td>
                        <span style={{ fontSize: '0.76rem', color: '#64748b' }}>
                          {item.original_deadline ? new Date(item.original_deadline).toLocaleDateString() : '—'}
                        </span>
                      </td>

                      <td>
                        <span style={{ fontSize: '0.76rem', fontWeight: 600, color: '#0f172a' }}>
                          {item.extension_until ? new Date(item.extension_until).toLocaleDateString() : '—'}
                        </span>
                      </td>

                      <td>
                        <span
                          style={{
                            fontSize: '0.72rem',
                            fontWeight: 600,
                            padding: '0.2rem 0.55rem',
                            borderRadius: 6,
                            background: '#f1f5f9',
                            color: '#475569',
                          }}
                        >
                          {item.reason || '—'}
                        </span>
                      </td>

                      <td>
                        <span
                          style={{
                            fontSize: '0.72rem',
                            fontWeight: 600,
                            padding: '0.2rem 0.6rem',
                            borderRadius: 20,
                            background: isStatusActive ? '#ecfdf5' : '#fef2f2',
                            color: isStatusActive ? '#059669' : '#dc2626',
                            border: isStatusActive ? '1px solid #a7f3d0' : '1px solid #fecaca',
                          }}
                        >
                          {statusStr}
                        </span>
                      </td>

                      <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                          <button
                            type="button"
                            className={styles.btnActionView}
                            onClick={() => item.student_id && onSelectStudent(item.student_id)}
                          >
                            View
                          </button>
                          {item.id && (
                            <button
                              type="button"
                              className={styles.btnActionView}
                              style={{ color: '#dc2626', borderColor: '#fecaca', display: 'inline-flex', alignItems: 'center', gap: 4 }}
                              disabled={revokingId === item.id}
                              onClick={() => handleRevoke(item)}
                            >
                              {revokingId === item.id ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
                              Revoke
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── MOBILE DEADLINE RELIEF CARDS ─────────────────────────────── */}
      <div className={styles.mobileStudentCards}>
        {displayList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: '#fff', borderRadius: 14, color: '#94a3b8' }}>
            No deadline relief records match the current filters.
          </div>
        ) : (
          displayList.map((item: any, idx: number) => {
            const isExpired = new Date(item.extension_until || '') < new Date();
            const statusStr = item.status || (isExpired ? 'Expired' : 'Active');
            const isStatusActive = statusStr.toLowerCase() === 'active';

            return (
              <div key={item.id || idx} className={styles.mobileStudentCard}>
                <div className={styles.mobileCardTop}>
                  <div className={styles.studentCell}>
                    <div className={styles.studentAvatar}>
                      {(item.student_name || 'S').slice(0, 2).toUpperCase()}
                    </div>
                    <div className={styles.studentMeta}>
                      <span className={styles.studentName}>{item.student_name || 'Student'}</span>
                      <span className={styles.studentRoll}>{item.roll_number || '—'}</span>
                    </div>
                  </div>
                  <span className={`${styles.riskPill} ${isStatusActive ? styles.riskOk : styles.riskCritical}`}>
                    {statusStr}
                  </span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, background: '#f8fafc', padding: '10px 12px', borderRadius: 12, fontSize: 12, color: '#475569' }}>
                  <div><strong>Experiment:</strong> {item.experiment_title || item.experiment || 'Lab Assignment'}</div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <span>Original: <strong>{item.original_deadline ? new Date(item.original_deadline).toLocaleDateString() : '—'}</strong></span>
                    <span>New: <strong>{item.extension_until ? new Date(item.extension_until).toLocaleDateString() : '—'}</strong></span>
                  </div>
                  <div><strong>Reason:</strong> {item.reason || '—'}</div>
                </div>

                <div className={styles.mobileCardFooter} style={{ gap: '0.5rem' }}>
                  {item.id && (
                    <button
                      type="button"
                      className={styles.mobileCardActionBtn}
                      style={{ color: '#dc2626', borderColor: '#fecaca' }}
                      disabled={revokingId === item.id}
                      onClick={() => handleRevoke(item)}
                    >
                      {revokingId === item.id ? 'Revoking...' : 'Revoke'}
                    </button>
                  )}
                  <button
                    type="button"
                    className={styles.mobileCardActionBtn}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                    onClick={() => item.student_id && onSelectStudent(item.student_id)}
                  >
                    Dossier 360° <ArrowRight size={12} />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
