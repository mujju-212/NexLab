'use client';

import InstructorShell from '@/components/layout/InstructorShell';

export default function ExperimentEditLoading() {
  return (
    <InstructorShell activePage="Experiments">
      <div style={{ padding: '20px 24px', maxWidth: 1360, margin: '0 auto' }} aria-busy="true" aria-label="Loading experiment studio">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18, gap: 12 }}>
          <div style={{ height: 32, width: 280, borderRadius: 10, background: '#ede9fe' }} />
          <div style={{ display: 'flex', gap: 10 }}>
            <div style={{ height: 36, width: 110, borderRadius: 10, background: '#e2e8f0' }} />
            <div style={{ height: 36, width: 120, borderRadius: 10, background: '#ddd6fe' }} />
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, marginBottom: 20 }}>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} style={{ height: 36, width: 130, borderRadius: 10, background: '#f1f5f9' }} />
          ))}
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 360px', gap: 20 }}>
          <div style={{ height: 520, borderRadius: 18, background: '#fff', border: '1px solid #ede8f5', padding: 20 }}>
            <div style={{ height: 22, width: '40%', borderRadius: 8, background: '#ede9fe', marginBottom: 16 }} />
            <div style={{ height: 140, borderRadius: 12, background: '#f8fafc', marginBottom: 14 }} />
            <div style={{ height: 240, borderRadius: 12, background: '#f8fafc' }} />
          </div>
          <div style={{ height: 520, borderRadius: 18, background: '#fff', border: '1px solid #ede8f5', padding: 20 }}>
            <div style={{ height: 20, width: '55%', borderRadius: 8, background: '#ede9fe', marginBottom: 14 }} />
            {[0, 1, 2, 3].map((r) => (
              <div key={r} style={{ height: 48, borderRadius: 10, background: '#f8fafc', marginBottom: 10 }} />
            ))}
          </div>
        </div>
      </div>
    </InstructorShell>
  );
}
