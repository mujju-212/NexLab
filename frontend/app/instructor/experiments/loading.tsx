'use client';

import InstructorShell from '@/components/layout/InstructorShell';

export default function ExperimentsLoading() {
  return (
    <InstructorShell activePage="Experiments">
      <div style={{ padding: '20px 24px', maxWidth: 1320, margin: '0 auto' }} aria-busy="true" aria-label="Loading experiments and subjects">
        <div style={{ height: 112, borderRadius: 18, background: 'linear-gradient(90deg, #ede9fe 25%, #f5f3ff 50%, #ede9fe 75%)', backgroundSize: '200% 100%', marginBottom: 20 }} />
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 14, marginBottom: 22 }}>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} style={{ height: 92, borderRadius: 16, background: '#fff', border: '1px solid #ede8f5', padding: 16, display: 'flex', gap: 12, alignItems: 'center' }}>
              <div style={{ width: 42, height: 42, borderRadius: 12, background: '#ede9fe', flexShrink: 0 }} />
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ height: 12, width: '60%', borderRadius: 6, background: '#ede9fe' }} />
                <div style={{ height: 22, width: '38%', borderRadius: 6, background: '#e2e8f0' }} />
              </div>
            </div>
          ))}
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 18 }}>
          {[0, 1, 2].map((i) => (
            <div key={i} style={{ height: 210, borderRadius: 18, background: '#fff', border: '1px solid #ede8f5', padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                <div style={{ width: 48, height: 48, borderRadius: 14, background: '#ede9fe' }} />
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div style={{ height: 16, width: '70%', borderRadius: 6, background: '#e2e8f0' }} />
                  <div style={{ height: 12, width: '45%', borderRadius: 6, background: '#f1f5f9' }} />
                </div>
              </div>
              <div style={{ height: 12, width: '92%', borderRadius: 6, background: '#f1f5f9' }} />
              <div style={{ height: 12, width: '75%', borderRadius: 6, background: '#f1f5f9' }} />
              <div style={{ marginTop: 'auto', height: 34, borderRadius: 10, background: '#ede9fe' }} />
            </div>
          ))}
        </div>
      </div>
    </InstructorShell>
  );
}
