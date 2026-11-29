// /practice/library — Individual platform user Practice Library
'use client';
import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import IndividualShell from '@/components/layout/IndividualShell';
import PracticeLibraryPage from '@/components/practice/PracticeLibraryPage';

// Required because PracticeLibraryPage uses useSearchParams()
export const dynamic = 'force-dynamic';

function IndividualPracticeContent() {
  const searchParams = useSearchParams();
  const tab = (searchParams.get('tab') || '').toLowerCase();
  const activePage = tab === 'plans' ? 'plans' : 'library';
  return (
    <IndividualShell activePage={activePage}>
      <PracticeLibraryPage baseRoute="/practice/library" />
    </IndividualShell>
  );
}

export default function IndividualPracticePage() {
  return (
    <Suspense
      fallback={
        <IndividualShell activePage="library">
          <div style={{ padding: '2rem', color: '#9891a6' }}>Loading…</div>
        </IndividualShell>
      }
    >
      <IndividualPracticeContent />
    </Suspense>
  );
}
