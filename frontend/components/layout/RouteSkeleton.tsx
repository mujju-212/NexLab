'use client';

export type RouteSkeletonVariant = 'dashboard' | 'table' | 'form' | 'detail' | 'help';

interface RouteSkeletonProps {
  label?: string;
  variant?: RouteSkeletonVariant;
  kpiCount?: number;
  columns?: number;
}

/**
 * Shared layout-aware navigation skeleton rendered while a route chunk
 * compiles or streams inside InstitutionShell. Uses a crisp neutral slate
 * shimmer without a duplicate fake top bar.
 */
export default function RouteSkeleton({
  label = 'Loading…',
  variant = 'dashboard',
  kpiCount = 5,
  columns = 5,
}: RouteSkeletonProps) {
  const safeKpiCount = Math.max(1, Math.min(8, Math.round(kpiCount)));
  const safeColumns = Math.max(2, Math.min(10, Math.round(columns)));
  const tableGridCols =
    safeColumns === 5
      ? '2fr 1.2fr 1fr 1fr 0.8fr'
      : `2fr repeat(${Math.max(1, safeColumns - 2)}, 1fr) 0.8fr`;

  return (
    <div
      style={{
        width: '100%',
        padding: '20px 24px 32px',
        maxWidth: 1360,
        margin: '0 auto',
        display: 'flex',
        flexDirection: 'column',
        gap: 20,
        fontFamily: 'var(--font-sans)',
      }}
      aria-busy="true"
      aria-label={label}
    >
      {/* Page Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div className="nl-skel" style={{ width: 220, height: 24, borderRadius: 8 }} />
          <div className="nl-skel" style={{ width: 340, maxWidth: '75vw', height: 13, borderRadius: 6 }} />
        </div>
        {(variant === 'table' || variant === 'dashboard') && (
          <div className="nl-skel" style={{ width: 132, height: 36, borderRadius: 10 }} />
        )}
      </div>

      {variant === 'dashboard' && (
        <>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: 14,
            }}
          >
            {Array.from({ length: safeKpiCount }, (_, i) => (
              <div
                key={i}
                style={{
                  background: '#ffffff',
                  border: '1px solid #e2e8f0',
                  borderRadius: 14,
                  padding: '16px 18px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div className="nl-skel" style={{ width: '48%', height: 12, borderRadius: 6 }} />
                <div className="nl-skel" style={{ width: '36%', height: 26, borderRadius: 8 }} />
                <div className="nl-skel" style={{ width: '64%', height: 11, borderRadius: 6 }} />
              </div>
            ))}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16 }}>
            <div className="nl-skel" style={{ height: 256, borderRadius: 16 }} />
            <div className="nl-skel" style={{ height: 256, borderRadius: 16 }} />
            <div className="nl-skel" style={{ height: 256, borderRadius: 16 }} />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16 }}>
            <div className="nl-skel" style={{ height: 190, borderRadius: 16 }} />
            <div className="nl-skel" style={{ height: 190, borderRadius: 16 }} />
          </div>
        </>
      )}

      {variant === 'table' && (
        <>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <div className="nl-skel" style={{ flex: '1 1 240px', height: 38, borderRadius: 10 }} />
            <div className="nl-skel" style={{ width: 130, height: 38, borderRadius: 10 }} />
            <div className="nl-skel" style={{ width: 130, height: 38, borderRadius: 10 }} />
            <div className="nl-skel" style={{ width: 110, height: 38, borderRadius: 10 }} />
          </div>
          <div
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 14,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: tableGridCols,
                gap: 12,
                padding: '14px 16px',
                background: '#f8fafc',
                borderBottom: '1px solid #e2e8f0',
              }}
            >
              {Array.from({ length: safeColumns }, (_, c) => (
                <div key={c} className="nl-skel" style={{ width: '65%', height: 12, borderRadius: 6 }} />
              ))}
            </div>
            {[0, 1, 2, 3, 4, 5, 6].map((r) => (
              <div
                key={r}
                style={{
                  display: 'grid',
                  gridTemplateColumns: tableGridCols,
                  gap: 12,
                  padding: '14px 16px',
                  borderBottom: r < 6 ? '1px solid #f1f5f9' : 'none',
                  alignItems: 'center',
                }}
              >
                {Array.from({ length: safeColumns }, (_, c) => {
                  if (c === 0) {
                    return <div key={c} className="nl-skel" style={{ width: r % 2 === 0 ? '82%' : '68%', height: 14, borderRadius: 6 }} />;
                  }
                  if (c === safeColumns - 1) {
                    return <div key={c} className="nl-skel" style={{ width: 64, height: 26, borderRadius: 8 }} />;
                  }
                  if (c === Math.floor(safeColumns / 2)) {
                    return <div key={c} className="nl-skel" style={{ width: '56%', height: 20, borderRadius: 999 }} />;
                  }
                  return <div key={c} className="nl-skel" style={{ width: '62%', height: 14, borderRadius: 6 }} />;
                })}
              </div>
            ))}
          </div>
        </>
      )}

      {variant === 'form' && (
        <div
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 16,
            padding: 24,
            maxWidth: 860,
            display: 'flex',
            flexDirection: 'column',
            gap: 20,
          }}
        >
          {[0, 1, 2, 3].map((row) => (
            <div key={row} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="nl-skel" style={{ width: 150, height: 12, borderRadius: 6 }} />
              <div className="nl-skel" style={{ width: '100%', height: row === 3 ? 88 : 40, borderRadius: 10 }} />
            </div>
          ))}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, paddingTop: 8, borderTop: '1px solid #f1f5f9' }}>
            <div className="nl-skel" style={{ width: 96, height: 38, borderRadius: 10 }} />
            <div className="nl-skel" style={{ width: 128, height: 38, borderRadius: 10 }} />
          </div>
        </div>
      )}

      {variant === 'detail' && (
        <>
          <div
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 16,
              padding: 22,
              display: 'flex',
              alignItems: 'center',
              gap: 18,
              flexWrap: 'wrap',
            }}
          >
            <div className="nl-skel" style={{ width: 64, height: 64, borderRadius: '50%', flexShrink: 0 }} />
            <div style={{ flex: 1, minWidth: 200, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="nl-skel" style={{ width: 220, height: 22, borderRadius: 8 }} />
              <div className="nl-skel" style={{ width: 300, maxWidth: '80%', height: 13, borderRadius: 6 }} />
              <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                <div className="nl-skel" style={{ width: 84, height: 22, borderRadius: 999 }} />
                <div className="nl-skel" style={{ width: 110, height: 22, borderRadius: 999 }} />
              </div>
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="nl-skel" style={{ height: 92, borderRadius: 14 }} />
            ))}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16 }}>
            <div className="nl-skel" style={{ height: 260, borderRadius: 16 }} />
            <div className="nl-skel" style={{ height: 260, borderRadius: 16 }} />
          </div>
        </>
      )}

      {variant === 'help' && (
        <>
          <div className="nl-skel" style={{ width: '100%', maxWidth: 640, height: 46, borderRadius: 12 }} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 16 }}>
            {[0, 1, 2].map((i) => (
              <div key={i} className="nl-skel" style={{ height: 132, borderRadius: 14 }} />
            ))}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxWidth: 820 }}>
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="nl-skel" style={{ height: 56, borderRadius: 12 }} />
            ))}
          </div>
        </>
      )}

      <style jsx global>{`
        .nl-skel {
          background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
          background-size: 200% 100%;
          animation: nl-shimmer 1.4s ease-in-out infinite;
          display: block;
        }
        @keyframes nl-shimmer {
          0% { background-position: 200% 0; }
          100% { background-position: -200% 0; }
        }
        @media (prefers-reduced-motion: reduce) {
          .nl-skel {
            background: #e2e8f0;
            animation: none;
          }
        }
      `}</style>
    </div>
  );
}
