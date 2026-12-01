'use client';
import { useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { Loader2 } from 'lucide-react';
import StudentShell from '@/components/layout/StudentShell';

export default function SubjectDetailRedirectPage() {
  const router = useRouter();
  const params = useParams();
  useEffect(() => {
    const id = params?.subjectId ? String(params.subjectId) : '';
    router.replace(id ? `/student/subjects?subject=${encodeURIComponent(id)}` : '/student/subjects');
  }, [router, params]);

  return (
    <StudentShell activePage="My Subjects">
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '50vh',
        padding: 24,
      }}>
        <div
          role="status"
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 12,
            padding: '32px 40px',
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 16,
            boxShadow: '0 4px 20px rgba(15, 23, 42, 0.04)',
          }}
        >
          <Loader2 size={24} className="animate-spin" style={{ color: '#7c3aed' }} />
          <span style={{ fontSize: 14, fontWeight: 600, color: '#475569' }}>
            Opening subject experiments…
          </span>
        </div>
      </div>
    </StudentShell>
  );
}
