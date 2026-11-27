'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

export interface TablePaginationProps {
  page: number;
  totalItems: number;
  pageSize: number;
  onPageChange: (nextPage: number) => void;
  onPageSizeChange?: (nextSize: number) => void;
  pageSizeOptions?: number[];
  itemLabel?: string;
  compact?: boolean;
  hideIfSinglePage?: boolean;
}

export function usePagination<T>(items: readonly T[], initialPageSize = 10) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(initialPageSize);

  const totalItems = items.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages);
    }
  }, [page, totalPages]);

  const pageItems = useMemo(() => {
    const start = (page - 1) * pageSize;
    return items.slice(start, start + pageSize);
  }, [items, page, pageSize]);

  const handlePageSizeChange = (nextSize: number) => {
    setPageSize(nextSize);
    setPage(1);
  };

  return {
    page,
    setPage,
    pageSize,
    setPageSize: handlePageSizeChange,
    totalItems,
    totalPages,
    pageItems,
  };
}

export function TablePagination({
  page,
  totalItems,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 20, 50],
  itemLabel = 'items',
  compact = false,
  hideIfSinglePage = false,
}: TablePaginationProps) {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);

  if (totalItems === 0) return null;
  if (hideIfSinglePage && totalPages <= 1 && !onPageSizeChange) return null;

  const start = (safePage - 1) * pageSize + 1;
  const end = Math.min(totalItems, safePage * pageSize);

  const buildPageNumbers = (): Array<number | 'ellipsis'> => {
    if (totalPages <= 5) {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }
    const pages: Array<number | 'ellipsis'> = [1];
    const windowStart = Math.max(2, safePage - 1);
    const windowEnd = Math.min(totalPages - 1, safePage + 1);
    if (windowStart > 2) pages.push('ellipsis');
    for (let p = windowStart; p <= windowEnd; p += 1) pages.push(p);
    if (windowEnd < totalPages - 1) pages.push('ellipsis');
    pages.push(totalPages);
    return pages;
  };

  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: compact ? '0.5rem' : '0.75rem',
        padding: compact ? '0.625rem 0.75rem' : '0.75rem 1rem',
        borderTop: '1px solid #e2e8f0',
        background: '#fafbfc',
        fontSize: '0.8125rem',
        color: '#475569',
        borderBottomLeftRadius: 'inherit',
        borderBottomRightRadius: 'inherit',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
        <span>
          Showing <strong style={{ color: '#0f172a', fontWeight: 600 }}>{start}–{end}</strong> of{' '}
          <strong style={{ color: '#0f172a', fontWeight: 600 }}>{totalItems}</strong> {itemLabel}
        </span>
        {onPageSizeChange && totalItems > Math.min(...pageSizeOptions) && (
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.375rem', fontSize: '0.75rem', color: '#64748b' }}>
            <span>Rows:</span>
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              aria-label="Rows per page"
              style={{
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                background: '#ffffff',
                color: '#0f172a',
                fontSize: '0.75rem',
                padding: '0.2rem 0.4rem',
                cursor: 'pointer',
              }}
            >
              {pageSizeOptions.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {totalPages > 1 && (
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
          <button
            type="button"
            onClick={() => onPageChange(safePage - 1)}
            disabled={safePage <= 1}
            aria-label="Previous page"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              height: '28px',
              padding: '0 0.5rem',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              background: safePage <= 1 ? '#f8fafc' : '#ffffff',
              color: safePage <= 1 ? '#94a3b8' : '#334155',
              cursor: safePage <= 1 ? 'not-allowed' : 'pointer',
              fontSize: '0.75rem',
              fontWeight: 500,
              gap: '0.15rem',
            }}
          >
            <ChevronLeft size={14} />
            {!compact && <span>Prev</span>}
          </button>

          {buildPageNumbers().map((entry, idx) =>
            entry === 'ellipsis' ? (
              <span key={`e-${idx}`} style={{ padding: '0 0.25rem', color: '#94a3b8' }}>
                …
              </span>
            ) : (
              <button
                key={entry}
                type="button"
                onClick={() => onPageChange(entry)}
                aria-current={entry === safePage ? 'page' : undefined}
                style={{
                  minWidth: '28px',
                  height: '28px',
                  padding: '0 0.45rem',
                  borderRadius: '6px',
                  border: entry === safePage ? '1px solid #4f46e5' : '1px solid #cbd5e1',
                  background: entry === safePage ? '#4f46e5' : '#ffffff',
                  color: entry === safePage ? '#ffffff' : '#334155',
                  cursor: 'pointer',
                  fontSize: '0.75rem',
                  fontWeight: entry === safePage ? 600 : 500,
                }}
              >
                {entry}
              </button>
            ),
          )}

          <button
            type="button"
            onClick={() => onPageChange(safePage + 1)}
            disabled={safePage >= totalPages}
            aria-label="Next page"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              height: '28px',
              padding: '0 0.5rem',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              background: safePage >= totalPages ? '#f8fafc' : '#ffffff',
              color: safePage >= totalPages ? '#94a3b8' : '#334155',
              cursor: safePage >= totalPages ? 'not-allowed' : 'pointer',
              fontSize: '0.75rem',
              fontWeight: 500,
              gap: '0.15rem',
            }}
          >
            {!compact && <span>Next</span>}
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  );
}

export default TablePagination;
