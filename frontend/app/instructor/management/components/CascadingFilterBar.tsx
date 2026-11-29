'use client';

import React, { useState, useMemo } from 'react';
import { Building2, Calendar, Layers, Hash, BookOpen, SlidersHorizontal, X } from 'lucide-react';
import styles from '../class-management.module.css';

export interface FilterOption {
  id: string;
  name: string;
  code?: string;
}

interface CascadingFilterBarProps {
  departments: FilterOption[];
  years: FilterOption[];
  batches: FilterOption[];
  sections: FilterOption[];
  subjects: FilterOption[];
  selectedDept: string;
  onSelectDept: (val: string) => void;
  selectedYear: string;
  onSelectYear: (val: string) => void;
  selectedBatch: string;
  onSelectBatch: (val: string) => void;
  selectedSection: string;
  onSelectSection: (val: string) => void;
  selectedSubject: string;
  onSelectSubject: (val: string) => void;
}

export const CascadingFilterBar: React.FC<CascadingFilterBarProps> = ({
  departments,
  years,
  batches,
  sections,
  subjects,
  selectedDept,
  onSelectDept,
  selectedYear,
  onSelectYear,
  selectedBatch,
  onSelectBatch,
  selectedSection,
  onSelectSection,
  selectedSubject,
  onSelectSubject,
}) => {
  const [isMobileOpen, setIsMobileOpen] = useState(false);

  const activeCount = useMemo(() => {
    let count = 0;
    if (selectedDept !== 'all') count++;
    if (selectedYear !== 'all') count++;
    if (selectedBatch !== 'all') count++;
    if (selectedSection !== 'all') count++;
    if (selectedSubject !== 'all') count++;
    return count;
  }, [selectedDept, selectedYear, selectedBatch, selectedSection, selectedSubject]);

  const scopeSummary = useMemo(() => {
    const parts = [];
    if (selectedDept !== 'all') parts.push(selectedDept);
    if (selectedYear !== 'all') parts.push(selectedYear);
    if (selectedSection !== 'all') {
      const sec = sections.find((item) => item.id === selectedSection);
      parts.push(sec ? `Sec ${sec.name}` : `Sec ${selectedSection}`);
    }
    if (selectedSubject !== 'all') {
      const s = subjects.find(sub => sub.id === selectedSubject);
      parts.push(s ? s.name : selectedSubject);
    }
    return parts.length > 0 ? parts.join(' • ') : 'All Classes & Sections';
  }, [selectedDept, selectedYear, selectedSection, sections, selectedSubject, subjects]);

  return (
    <>
      {/* ── NATIVE MOBILE FILTER SCOPE BAR (Shown on phones) ───────── */}
      <div className={styles.mobileFilterSummaryBar}>
        <div className={styles.mobileFilterScopeText}>
          <span style={{ color: '#7c3aed' }}>Scope:</span>
          <span>{scopeSummary}</span>
        </div>
        <button
          type="button"
          className={styles.mobileFilterToggleBtn}
          onClick={() => setIsMobileOpen(prev => !prev)}
        >
          {isMobileOpen ? (
            <>
              <X size={13} /> Close
            </>
          ) : (
            <>
              <SlidersHorizontal size={13} /> Filters{activeCount > 0 ? ` (${activeCount})` : ''}
            </>
          )}
        </button>
      </div>

      <div className={`${styles.filterRibbon} ${isMobileOpen ? styles.filterRibbonMobileOpen : ''}`}>
      {/* 1. Department */}
      <div className={styles.filterGroup}>
        <label htmlFor="mgmt-filter-dept" className={styles.filterLabel}>
          <Building2 size={12} /> Department
        </label>
        <select
          id="mgmt-filter-dept"
          className={styles.filterSelect}
          value={selectedDept}
          onChange={(e) => onSelectDept(e.target.value)}
        >
          <option value="all">All Departments ({departments.length})</option>
          {departments.map((d) => (
            <option key={d.id || d.code} value={d.id || d.code}>
              {d.name}
            </option>
          ))}
        </select>
      </div>

      {/* 2. Academic Year */}
      <div className={styles.filterGroup}>
        <label htmlFor="mgmt-filter-year" className={styles.filterLabel}>
          <Calendar size={12} /> Academic Year
        </label>
        <select
          id="mgmt-filter-year"
          className={styles.filterSelect}
          value={selectedYear}
          onChange={(e) => onSelectYear(e.target.value)}
        >
          <option value="all">All Years</option>
          {years.map((y) => (
            <option key={y.id} value={y.id}>
              {y.name}
            </option>
          ))}
        </select>
      </div>

      {/* 3. Batch */}
      <div className={styles.filterGroup}>
        <label htmlFor="mgmt-filter-batch" className={styles.filterLabel}>
          <Layers size={12} /> Batch
        </label>
        <select
          id="mgmt-filter-batch"
          className={styles.filterSelect}
          value={selectedBatch}
          onChange={(e) => onSelectBatch(e.target.value)}
        >
          <option value="all">All Batches ({batches.length})</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
      </div>

      {/* 4. Section */}
      <div className={styles.filterGroup}>
        <label htmlFor="mgmt-filter-section" className={styles.filterLabel}>
          <Hash size={12} /> Section
        </label>
        <select
          id="mgmt-filter-section"
          className={styles.filterSelect}
          value={selectedSection}
          onChange={(e) => onSelectSection(e.target.value)}
        >
          <option value="all">All Sections ({sections.length})</option>
          {sections.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </div>

      {/* 5. Subject */}
      <div className={styles.filterGroup}>
        <label htmlFor="mgmt-filter-subject" className={styles.filterLabel}>
          <BookOpen size={12} /> Subject
        </label>
        <select
          id="mgmt-filter-subject"
          className={styles.filterSelect}
          value={selectedSubject}
          onChange={(e) => onSelectSubject(e.target.value)}
        >
          <option value="all">All Subjects ({subjects.length})</option>
          {subjects.map((sub) => (
            <option key={sub.id} value={sub.id}>
              {sub.name}
            </option>
          ))}
        </select>
      </div>
    </div>
  </>
  );
};
