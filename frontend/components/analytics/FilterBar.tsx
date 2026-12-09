'use client';

import React, { useEffect, useRef, useState } from 'react';
import {
  Calendar,
  RefreshCw,
  SlidersHorizontal,
  ChevronDown,
  X,
  RotateCcw,
} from 'lucide-react';
import styles from './analytics.module.css';

interface DepartmentOption {
  id: string;
  name: string;
}

interface SectionOption {
  id: string;
  name: string;
}

interface BatchOption {
  id: string;
  name: string;
}

interface SubjectOption {
  id: string;
  name: string;
}

interface AcademicYearOption {
  id: string;
  name: string;
  is_active?: boolean;
}

interface FilterBarProps {
  days: number;
  onDaysChange: (days: number) => void;
  academicYears?: AcademicYearOption[];
  selectedAcademicYear?: string;
  onAcademicYearChange?: (yearId: string) => void;
  departments?: DepartmentOption[];
  selectedDepartment?: string;
  onDepartmentChange?: (deptId: string) => void;
  sections?: SectionOption[];
  selectedSection?: string;
  onSectionChange?: (secId: string) => void;
  batches?: BatchOption[];
  selectedBatch?: string;
  onBatchChange?: (batchId: string) => void;
  subjects?: SubjectOption[];
  selectedSubject?: string;
  onSubjectChange?: (subjectId: string) => void;
  comparePeriod?: boolean;
  onComparePeriodChange?: (enabled: boolean) => void;
  onRefresh?: () => void;
  onExportAll?: () => void;
  onRunSnapshots?: () => void;
  isRefreshing?: boolean;
}

const selectStyle = (active: boolean): React.CSSProperties => ({
  width: '100%',
  minHeight: 40,
  padding: '0 24px 0 10px',
  borderRadius: 8,
  border: active ? '1px solid #a78bfa' : '1px solid #e2e8f0',
  background: active ? '#faf5ff' : '#ffffff',
  fontSize: '0.78rem',
  fontWeight: 600,
  color: '#0f172a',
  outline: 'none',
  appearance: 'none',
  WebkitAppearance: 'none',
  MozAppearance: 'none',
  cursor: 'pointer',
  whiteSpace: 'nowrap',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
});

export function FilterBar({
  days,
  onDaysChange,
  academicYears = [],
  selectedAcademicYear = '',
  onAcademicYearChange,
  departments = [],
  selectedDepartment = '',
  onDepartmentChange,
  sections = [],
  selectedSection = '',
  onSectionChange,
  batches = [{ id: 'all', name: 'All Batches' }],
  selectedBatch = 'all',
  onBatchChange,
  subjects = [],
  selectedSubject = '',
  onSubjectChange,
  comparePeriod = false,
  onComparePeriodChange,
  onRefresh,
  isRefreshing = false,
}: FilterBarProps) {
  const [internalSpinning, setInternalSpinning] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mql = window.matchMedia('(max-width: 768px)');
    const sync = () => setIsMobile(mql.matches);
    sync();
    mql.addEventListener('change', sync);
    return () => mql.removeEventListener('change', sync);
  }, []);

  useEffect(() => {
    if (!moreOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMoreOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    window.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      window.removeEventListener('keydown', onKey);
    };
  }, [moreOpen]);

  const handleRefreshClick = () => {
    setInternalSpinning(true);
    if (onRefresh) onRefresh();
    setTimeout(() => setInternalSpinning(false), 700);
  };

  const secondaryCount =
    (selectedBatch && selectedBatch !== 'all' ? 1 : 0) +
    (selectedSubject ? 1 : 0) +
    (comparePeriod ? 1 : 0);

  const totalActiveCount =
    (selectedAcademicYear ? 1 : 0) +
    (selectedDepartment ? 1 : 0) +
    (selectedSection ? 1 : 0) +
    secondaryCount;

  const handleResetAll = () => {
    onAcademicYearChange?.('');
    onDepartmentChange?.('');
    onSectionChange?.('');
    onBatchChange?.('all');
    onSubjectChange?.('');
    onComparePeriodChange?.(false);
    onDaysChange(30);
  };

  const activeYearLabel = selectedAcademicYear
    ? academicYears.find(y => y.id === selectedAcademicYear)?.name || 'Selected Year'
    : 'All Years';
  const daysLabel = days >= 365 ? 'All Time' : `${days}d`;

  // ── MOBILE COMPACT TOOLBAR (< 768px) ──
  // Keeps mobile chrome to a single 42px row so KPI cards sit immediately above the fold.
  if (isMobile) {
    return (
      <div className={styles.analyticsFilterBar} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 12,
            padding: '8px 12px', minHeight: 40,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 8,
          }}
        >
          <button
            type="button"
            onClick={() => setMobileFiltersOpen(prev => !prev)}
            aria-expanded={mobileFiltersOpen}
            style={{
              flex: 1,
              minHeight: 40,
              padding: '0 10px',
              borderRadius: 8,
              border: totalActiveCount > 0 ? '1px solid #a78bfa' : '1px solid #e2e8f0',
              background: totalActiveCount > 0 ? '#faf5ff' : '#f8fafc',
              color: '#0f172a',
              fontSize: '0.78rem',
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 8,
              cursor: 'pointer',
              minWidth: 0,
            }}
          >
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0, overflow: 'hidden' }}>
              <SlidersHorizontal size={13} style={{ color: '#7c3aed', flexShrink: 0 }} />
              <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                Filters · {activeYearLabel} · {daysLabel}
              </span>
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
              {totalActiveCount > 0 && (
                <span
                  style={{
                    background: '#7c3aed',
                    color: '#ffffff',
                    fontSize: '0.68rem',
                    fontWeight: 700,
                    padding: '1px 6px',
                    borderRadius: 9999,
                  }}
                >
                  {totalActiveCount}
                </span>
              )}
              <ChevronDown
                size={13}
                style={{
                  color: '#64748b',
                  transform: mobileFiltersOpen ? 'rotate(180deg)' : 'none',
                  transition: 'transform 0.15s ease',
                }}
              />
            </span>
          </button>

          {onRefresh && (
            <button
              type="button"
              onClick={handleRefreshClick}
              disabled={isRefreshing}
              aria-label="Refresh analytics"
              style={{
                minHeight: 40,
                padding: '0 12px',
                borderRadius: 8,
                background: '#ffffff',
                color: '#334155',
                border: '1px solid #cbd5e1',
                fontWeight: 600,
                fontSize: '0.76rem',
                display: 'inline-flex',
                alignItems: 'center',
                gap: 5,
                cursor: isRefreshing ? 'wait' : 'pointer',
                flexShrink: 0,
              }}
            >
              <RefreshCw
                size={13}
                style={{
                  transition: 'transform 0.6s ease',
                  transform: isRefreshing || internalSpinning ? 'rotate(360deg)' : 'none',
                }}
              />
              <span>Refresh</span>
            </button>
          )}
        </div>

        {mobileFiltersOpen && (
          <div
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 12,
              padding: 12,
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: 10,
              boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
            }}
          >
            {academicYears.length > 0 && onAcademicYearChange && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Academic Year</label>
                <div style={{ position: 'relative' }}>
                  <select
                    value={selectedAcademicYear}
                    onChange={e => onAcademicYearChange(e.target.value)}
                    aria-label="Academic Year"
                    style={selectStyle(!!selectedAcademicYear)}
                  >
                    <option value="">All Years</option>
                    {academicYears.map(yr => (
                      <option key={yr.id} value={yr.id}>
                        {yr.name}{yr.is_active === false ? ' (Archived)' : yr.is_active === true ? ' (Current)' : ''}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
                </div>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Date Range</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={days}
                  onChange={e => onDaysChange(Number(e.target.value))}
                  aria-label="Date Range"
                  style={selectStyle(days !== 30)}
                >
                  <option value={7}>Last 7 Days</option>
                  <option value={14}>Last 14 Days</option>
                  <option value={30}>Last 30 Days</option>
                  <option value={60}>Last 60 Days</option>
                  <option value={90}>Last 90 Days</option>
                  <option value={365}>All Time</option>
                </select>
                <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Department</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedDepartment}
                  onChange={e => onDepartmentChange?.(e.target.value)}
                  aria-label="Department"
                  style={selectStyle(!!selectedDepartment)}
                >
                  <option value="">All Departments</option>
                  {departments.map(d => (
                    <option key={d.id} value={d.id}>
                      {d.name.replace('& Engineering', '').replace('& Communication', '& Comm')}
                    </option>
                  ))}
                </select>
                <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Section</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedSection}
                  onChange={e => onSectionChange?.(e.target.value)}
                  aria-label="Section"
                  style={selectStyle(!!selectedSection)}
                >
                  <option value="">All Sections</option>
                  {sections.map(s => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
                <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Batch</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedBatch}
                  onChange={e => onBatchChange?.(e.target.value)}
                  aria-label="Batch"
                  style={selectStyle(!!selectedBatch && selectedBatch !== 'all')}
                >
                  {!batches.some(b => b.id === 'all') && <option value="all">All Batches</option>}
                  {batches.map(b => (
                    <option key={b.id} value={b.id}>{b.name}</option>
                  ))}
                </select>
                <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <label style={{ fontSize: '0.68rem', fontWeight: 600, color: '#64748b' }}>Subject</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedSubject}
                  onChange={e => onSubjectChange?.(e.target.value)}
                  aria-label="Subject"
                  style={selectStyle(!!selectedSubject)}
                >
                  <option value="">All Subjects</option>
                  {subjects.map(sub => (
                    <option key={sub.id} value={sub.id}>{sub.name}</option>
                  ))}
                </select>
                <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
              </div>
            </div>

            {onComparePeriodChange && (
              <div style={{ gridColumn: '1 / -1', display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingTop: 4, borderTop: '1px solid #f1f5f9' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: '0.76rem', fontWeight: 600, color: '#334155' }}>
                  <input
                    type="checkbox"
                    checked={comparePeriod}
                    onChange={e => onComparePeriodChange(e.target.checked)}
                    style={{ accentColor: '#7c3aed', width: 15, height: 15 }}
                  />
                  Compare with previous period
                </label>
                {totalActiveCount > 0 && (
                  <button
                    type="button"
                    onClick={handleResetAll}
                    style={{ background: 'none', border: 'none', color: '#7c3aed', fontSize: '0.74rem', fontWeight: 600, cursor: 'pointer' }}
                  >
                    Reset
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  // ── DESKTOP SINGLE-ROW ENTERPRISE TOOLBAR (>= 768px) ──
  return (
    <div
      className={styles.analyticsFilterBar}
      style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 12,
        padding: '8px 12px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 8,
        boxShadow: '0 1px 3px rgba(15, 23, 42, 0.03)',
      }}
    >
      {/* Primary Single-Row Inline Controls */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: 1, minWidth: 0, flexWrap: 'wrap' }}>
        {academicYears.length > 0 && onAcademicYearChange && (
          <div style={{ position: 'relative', minWidth: 168, flex: '0 1 188px' }}>
            <select
              value={selectedAcademicYear}
              onChange={e => onAcademicYearChange(e.target.value)}
              aria-label="Academic Year"
              title="Academic Year"
              style={{ ...selectStyle(!!selectedAcademicYear), paddingLeft: 28 }}
            >
              <option value="">All Academic Years</option>
              {academicYears.map(yr => (
                <option key={yr.id} value={yr.id}>
                  {yr.name}{yr.is_active === false ? ' (Archived)' : yr.is_active === true ? ' (Current)' : ''}
                </option>
              ))}
            </select>
            <Calendar size={13} style={{ position: 'absolute', left: 9, top: 10.5, color: '#7c3aed', pointerEvents: 'none' }} />
            <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
          </div>
        )}

        <div style={{ position: 'relative', minWidth: 126, flex: '0 1 136px' }}>
          <select
            value={days}
            onChange={e => onDaysChange(Number(e.target.value))}
            aria-label="Date Range"
            title={selectedAcademicYear ? 'Window within selected academic year' : 'Rolling date window'}
            style={selectStyle(days !== 30)}
          >
            <option value={7}>Last 7 Days</option>
            <option value={14}>Last 14 Days</option>
            <option value={30}>Last 30 Days</option>
            <option value={60}>Last 60 Days</option>
            <option value={90}>Last 90 Days</option>
            <option value={365}>All Time</option>
          </select>
          <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
        </div>

        <div style={{ position: 'relative', minWidth: 142, flex: '0 1 168px' }}>
          <select
            value={selectedDepartment}
            onChange={e => onDepartmentChange?.(e.target.value)}
            aria-label="Department"
            style={selectStyle(!!selectedDepartment)}
          >
            <option value="">All Departments</option>
            {departments.map(d => (
              <option key={d.id} value={d.id}>
                {d.name.replace('& Engineering', '').replace('& Communication', '& Comm')}
              </option>
            ))}
          </select>
          <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
        </div>

        <div style={{ position: 'relative', minWidth: 120, flex: '0 1 142px' }}>
          <select
            value={selectedSection}
            onChange={e => onSectionChange?.(e.target.value)}
            aria-label="Section"
            style={selectStyle(!!selectedSection)}
          >
            <option value="">All Sections</option>
            {sections.map(s => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
        </div>

        {/* More Filters Popover (Batch, Subject, Compare Period) */}
        <div ref={popoverRef} style={{ position: 'relative' }}>
          <button
            type="button"
            onClick={() => setMoreOpen(prev => !prev)}
            aria-expanded={moreOpen}
            style={{
              minHeight: 40,
              padding: '0 11px',
              borderRadius: 8,
              border: secondaryCount > 0 || moreOpen ? '1px solid #a78bfa' : '1px solid #e2e8f0',
              background: secondaryCount > 0 || moreOpen ? '#faf5ff' : '#ffffff',
              color: secondaryCount > 0 || moreOpen ? '#6d28d9' : '#334155',
              fontSize: '0.78rem',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            <SlidersHorizontal size={13} />
            <span>More</span>
            {secondaryCount > 0 && (
              <span
                style={{
                  background: '#7c3aed',
                  color: '#ffffff',
                  fontSize: '0.67rem',
                  fontWeight: 700,
                  padding: '0 5px',
                  lineHeight: '16px',
                  borderRadius: 9999,
                }}
              >
                {secondaryCount}
              </span>
            )}
          </button>

          {moreOpen && (
            <div
              style={{
                position: 'absolute',
                top: 'calc(100% + 6px)',
                left: 0,
                width: 280,
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: 12,
                padding: 14,
                boxShadow: '0 14px 36px rgba(15, 23, 42, 0.12)',
                zIndex: 60,
                display: 'flex',
                flexDirection: 'column',
                gap: 12,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span style={{ fontSize: '0.76rem', fontWeight: 700, color: '#0f172a' }}>Additional Filters</span>
                <button
                  type="button"
                  onClick={() => setMoreOpen(false)}
                  aria-label="Close filters"
                  style={{ background: 'none', border: 'none', color: '#475569', cursor: 'pointer', padding: 2, display: 'flex' }}
                >
                  <X size={14} />
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <label style={{ fontSize: '0.7rem', fontWeight: 600, color: '#64748b' }}>Batch</label>
                <div style={{ position: 'relative' }}>
                  <select
                    value={selectedBatch}
                    onChange={e => onBatchChange?.(e.target.value)}
                    style={selectStyle(!!selectedBatch && selectedBatch !== 'all')}
                  >
                    {!batches.some(b => b.id === 'all') && <option value="all">All Batches</option>}
                    {batches.map(b => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                  <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <label style={{ fontSize: '0.7rem', fontWeight: 600, color: '#64748b' }}>Subject</label>
                <div style={{ position: 'relative' }}>
                  <select
                    value={selectedSubject}
                    onChange={e => onSubjectChange?.(e.target.value)}
                    style={selectStyle(!!selectedSubject)}
                  >
                    <option value="">All Subjects</option>
                    {subjects.map(sub => (
                      <option key={sub.id} value={sub.id}>{sub.name}</option>
                    ))}
                  </select>
                  <ChevronDown size={12} style={{ position: 'absolute', right: 8, top: 11, color: '#475569', pointerEvents: 'none' }} />
                </div>
              </div>

              {onComparePeriodChange && (
                <div style={{ paddingTop: 8, borderTop: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.76rem', fontWeight: 600, color: '#334155' }}>Compare previous period</span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={comparePeriod}
                    onClick={() => onComparePeriodChange(!comparePeriod)}
                    style={{
                      width: 34,
                      height: 19,
                      borderRadius: 9999,
                      border: 'none',
                      padding: 0,
                      background: comparePeriod ? '#7c3aed' : '#cbd5e1',
                      position: 'relative',
                      cursor: 'pointer',
                      transition: 'background 0.15s ease',
                    }}
                  >
                    <span
                      style={{
                        width: 15,
                        height: 15,
                        borderRadius: 9999,
                        background: '#ffffff',
                        position: 'absolute',
                        top: 2,
                        left: comparePeriod ? 17 : 2,
                        transition: 'left 0.15s ease',
                        boxShadow: '0 1px 2px rgba(0,0,0,0.2)',
                      }}
                    />
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {totalActiveCount > 0 && (
          <button
            type="button"
            onClick={handleResetAll}
            title="Reset all filters"
            style={{
              minHeight: 40,
              padding: '0 9px',
              borderRadius: 8,
              border: 'none',
              background: 'transparent',
              color: '#64748b',
              fontSize: '0.75rem',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            <RotateCcw size={12} />
            <span>Reset</span>
          </button>
        )}
      </div>

      {/* Right Side Action */}
      {onRefresh && (
        <button
          type="button"
          onClick={handleRefreshClick}
          disabled={isRefreshing}
          style={{
            minHeight: 40,
            padding: '0 13px',
            borderRadius: 8,
            background: '#ffffff',
            color: '#334155',
            border: '1px solid #cbd5e1',
            fontWeight: 600,
            fontSize: '0.78rem',
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            cursor: isRefreshing ? 'wait' : 'pointer',
            flexShrink: 0,
            transition: 'background 0.15s ease',
          }}
        >
          <RefreshCw
            size={13}
            style={{
              transition: 'transform 0.6s ease',
              transform: isRefreshing || internalSpinning ? 'rotate(360deg)' : 'none',
            }}
          />
          <span>Refresh</span>
        </button>
      )}
    </div>
  );
}
