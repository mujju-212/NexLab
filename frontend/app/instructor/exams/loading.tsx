'use client';

import InstructorShell from '@/components/layout/InstructorShell';

export default function ExamsLoading() {
  return (
    <InstructorShell activePage="Experiments">
      <div style={{ padding: '20px 24px', maxWidth: 1280, margin: '0 auto' }} aria-busy="true" aria-label="Loading timed exams">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
          <div style={{ height: 34, width: 220, borderRadius: 10, background: '#ede9fe' }} />
          <div style={{ height: 38, width: 140, borderRadius: 10, background: '#ddd6fe' }} />
        </div>
        <div style={{ height: 52, borderRadius: 14, background: '#fff', border: '1px solid #ede8f5', marginBottom: 18 }} />
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {[0, 1, 2].map((i) => (
            <div key={i} style={{ height: 112, borderRadius: 16, background: '#fff', border: '1px solid #ede8f5', padding: 18, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, width: '60%' }}>
                <div style={{ height: 18, width: '65%', borderRadius: 6, background: '#e2e8f0' }} />
                <div style={{ height: 13, width: '45%', borderRadius: 6, background: '#f1f5f9' }} />
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <div style={{ height: 34, width: 84, borderRadius: 8, background: '#ede9fe' }} />
                <div style={{ height: 34, width: 84, borderRadius: 8, background: '#f1f5f9' }} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </InstructorShell>
  );
}
