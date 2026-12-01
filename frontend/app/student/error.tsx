'use client';

import { useEffect } from 'react';

export default function StudentError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error('StudentError:', error);
  }, [error]);

  const isChunkError =
    error?.name === 'ChunkLoadError' || /Loading chunk .* failed/i.test(error?.message || '');

  const displayMsg = isChunkError
    ? 'A newer version of NexLab is available. Reload the page to continue.'
    : process.env.NODE_ENV !== 'production' && error?.message
      ? error.message
      : 'An unexpected error occurred while rendering this page.';

  return (
    <div style={{ minHeight: '60vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '24px' }}>
      <div style={{ maxWidth: 460, width: '100%', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 16, padding: 28, textAlign: 'center', boxShadow: '0 8px 24px rgba(15, 23, 42, 0.06)' }}>
        <h2 style={{ margin: '0 0 8px', fontSize: 18, fontWeight: 700, color: '#0f172a' }}>
          {isChunkError ? 'Update available' : 'Something went wrong'}
        </h2>
        <p style={{ margin: '0 0 20px', fontSize: 13.5, color: '#475569', lineHeight: 1.5 }}>
          {displayMsg}
        </p>
        <button
          type="button"
          onClick={() => (isChunkError ? window.location.reload() : reset())}
          style={{
            padding: '10px 20px',
            borderRadius: 10,
            border: 'none',
            background: '#7c3aed',
            color: '#ffffff',
            fontSize: 13.5,
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          {isChunkError ? 'Reload page' : 'Try again'}
        </button>
      </div>
    </div>
  );
}
