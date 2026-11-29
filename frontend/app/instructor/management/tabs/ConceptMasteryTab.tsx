'use client';

import React, { useState, useMemo, useEffect } from 'react';
import { Search } from 'lucide-react';
import styles from '../class-management.module.css';

interface ConceptMasteryTabProps {
  masteryData: any;
  trendsData: any;
  onSelectStudent: (studentId: string) => void;
}

export const ConceptMasteryTab: React.FC<ConceptMasteryTabProps> = ({
  masteryData,
  trendsData,
  onSelectStudent,
}) => {
  const [conceptSearch, setConceptSearch] = useState<string>('');
  const [selectedConcept, setSelectedConcept] = useState<string>('');
  const [selectedExpFilter, setSelectedExpFilter] = useState<string>('all');
  const [showAllStudents, setShowAllStudents] = useState<boolean>(false);

  // Concepts list derived from backend masteryData
  const concepts = useMemo(() => {
    const sw = masteryData?.top_strengths_and_weaknesses;
    const strengths = sw?.strengths || masteryData?.top_strengths || [];
    const weaknesses = sw?.weaknesses || masteryData?.top_weaknesses || [];
    const all = [...strengths, ...weaknesses];
    if (all.length > 0) {
      const seen = new Set<string>();
      return all
        .map((c: any) => ({
          name: c.name || c.concept,
          pct: Math.round(c.mastery ?? c.avg_mastery ?? c.avg ?? c.mastery_score ?? 0),
          ratio:
            c.total_students != null
              ? `${Math.round(c.mastered_students ?? 0)}/${c.total_students}`
              : (c.students != null ? `${c.students} stu` : '—'),
        }))
        .filter((c) => {
          if (!c.name || seen.has(c.name)) return false;
          seen.add(c.name);
          return true;
        });
    }
    return [];
  }, [masteryData]);

  useEffect(() => {
    if (concepts.length > 0 && (!selectedConcept || !concepts.some((c) => c.name === selectedConcept))) {
      setSelectedConcept(concepts[0].name);
    }
  }, [concepts, selectedConcept]);

  const filteredConcepts = useMemo(() => {
    return concepts.filter((c) =>
      c.name.toLowerCase().includes(conceptSearch.toLowerCase().trim())
    );
  }, [concepts, conceptSearch]);

  // Students Heatmap Matrix derived strictly from live backend trendsData.students_heatmap
  const heatmapRows = useMemo(() => {
    return trendsData?.students_heatmap ?? [];
  }, [trendsData]);

  const allExpCols = useMemo(() => {
    const sample = heatmapRows[0]?.experiments;
    if (Array.isArray(sample) && sample.length > 0) {
      return sample.map((e: any, idx: number) => ({
        index: idx,
        label: e.exp_label || `Exp ${e.exp_num ?? idx + 1}`,
        title: e.exp_title || e.exp_label || `Experiment ${idx + 1}`,
      }));
    }
    return [];
  }, [heatmapRows]);

  const visibleExpCols = useMemo(() => {
    if (selectedExpFilter === 'exp1') return allExpCols.slice(0, 4);
    if (selectedExpFilter === 'exp2') return allExpCols.slice(4, 8);
    return allExpCols;
  }, [allExpCols, selectedExpFilter]);

  const visibleRows = useMemo(
    () => (showAllStudents ? heatmapRows : heatmapRows.slice(0, 10)),
    [heatmapRows, showAllStudents]
  );

  const getCellClass = (score: number | null | undefined) => {
    if (score == null) return styles.cellNone;
    if (score >= 75) return styles.cellHigh;
    if (score >= 50) return styles.cellMed;
    return styles.cellLow;
  };

  return (
    <div className={styles.twoColGrid}>
      {/* ── LEFT PANE: CONCEPTS LIST ─────────────────────────────────── */}
      <div className={styles.conceptListPane}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <h4 className={styles.cardTitle}>Concepts</h4>
          <span style={{ fontSize: '0.72rem', color: '#64748b' }}>Mastery rate</span>
        </div>

        <div className={styles.searchBox} style={{ width: '100%', minWidth: 'unset' }}>
          <Search size={14} color="#94a3b8" />
          <input
            type="text"
            placeholder="Search concepts..."
            className={styles.searchInput}
            value={conceptSearch}
            onChange={(e) => setConceptSearch(e.target.value)}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', marginTop: '0.35rem' }}>
          {filteredConcepts.length === 0 ? (
            <div style={{ fontSize: '0.78rem', color: '#94a3b8', padding: '1rem 0', textAlign: 'center' }}>
              No concepts recorded yet.
            </div>
          ) : (
            filteredConcepts.map((c) => {
              const isSelected = selectedConcept === c.name;
              return (
                <button
                  type="button"
                  key={c.name}
                  className={`${styles.conceptItem} ${isSelected ? styles.conceptItemActive : ''}`}
                  style={{ width: '100%', textAlign: 'left', background: isSelected ? undefined : 'transparent' }}
                  onClick={() => setSelectedConcept(c.name)}
                >
                  <span>{c.name}</span>
                  <div className={styles.conceptItemMeta}>
                    <span style={{ color: isSelected ? '#7c3aed' : '#0f172a' }}>
                      {c.pct}%
                    </span>
                    <span style={{ fontSize: '0.7rem', color: '#94a3b8' }}>
                      ({c.ratio})
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* ── RIGHT PANE: HEATMAP MATRIX ───────────────────────────────── */}
      <div className={styles.heatmapMatrixCard}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <h4 className={styles.cardTitle}>
              Student × Experiment Heatmap
            </h4>
            {selectedConcept && (
              <span style={{ fontSize: '0.78rem', color: '#7c3aed', fontWeight: 600, background: '#f5f3ff', padding: '0.15rem 0.5rem', borderRadius: 6 }}>
                {selectedConcept}
              </span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <select
              aria-label="Filter experiments"
              className={styles.filterSelect}
              value={selectedExpFilter}
              onChange={(e) => setSelectedExpFilter(e.target.value)}
            >
              <option value="all">All Experiments ({allExpCols.length})</option>
              <option value="exp1">Exp 1 – 4</option>
              {allExpCols.length > 4 && <option value="exp2">Exp 5 – 8</option>}
            </select>
            {heatmapRows.length > 10 && (
              <button
                type="button"
                className={styles.btnSecondary}
                onClick={() => setShowAllStudents((prev) => !prev)}
              >
                {showAllStudents ? 'Show Top 10' : `Show All (${heatmapRows.length})`}
              </button>
            )}
          </div>
        </div>

        {/* Heatmap Table */}
        <div style={{ overflowX: 'auto', marginTop: '0.5rem' }}>
          {visibleRows.length === 0 || visibleExpCols.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '2.5rem 0', color: '#94a3b8', fontSize: '0.84rem' }}>
              No heatmap data available for the selected class scope.
            </div>
          ) : (
            <table className={styles.heatmapTable}>
              <thead>
                <tr>
                  <th style={{ width: 160 }}>Student</th>
                  {visibleExpCols.map((col) => (
                    <th key={col.index} title={col.title}>{col.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row: any, rIdx: number) => {
                  const sName = row.student_alias || row.full_name || `Student ${rIdx + 1}`;
                  const exps = row.experiments || [];

                  return (
                    <tr key={row.student_id || rIdx}>
                      <td style={{ fontSize: '0.78rem', fontWeight: 600, color: '#334155', whiteSpace: 'nowrap' }}>
                        <button
                          type="button"
                          style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', font: 'inherit', color: 'inherit', textAlign: 'left' }}
                          onClick={() => row.student_id && onSelectStudent(row.student_id)}
                        >
                          {sName}
                        </button>
                      </td>
                      {visibleExpCols.map((col) => {
                        const expCell = exps[col.index];
                        const score = expCell?.score;
                        return (
                          <td key={col.index} style={{ padding: '2px 3px' }}>
                            <div
                              className={`${styles.heatmapCell} ${getCellClass(score)}`}
                              title={score != null ? `${col.title}: ${score}%` : `${col.title}: Not Attempted`}
                            >
                              {score != null ? `${Math.round(score)}%` : '—'}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {/* Legend */}
        <div className={styles.heatmapLegend}>
          <div className={styles.heatmapLegendItem}>
            <span className={`${styles.heatmapLegendSwatch} ${styles.cellHigh}`} />
            <span>High (&gt; 75%)</span>
          </div>
          <div className={styles.heatmapLegendItem}>
            <span className={`${styles.heatmapLegendSwatch} ${styles.cellMed}`} />
            <span>Medium (50–74%)</span>
          </div>
          <div className={styles.heatmapLegendItem}>
            <span className={`${styles.heatmapLegendSwatch} ${styles.cellLow}`} />
            <span>Low (&lt; 50%)</span>
          </div>
          <div className={styles.heatmapLegendItem}>
            <span className={`${styles.heatmapLegendSwatch} ${styles.cellNone}`} />
            <span>Not Attempted</span>
          </div>
        </div>
      </div>
    </div>
  );
};
