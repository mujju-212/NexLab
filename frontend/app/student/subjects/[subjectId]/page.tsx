'use client';
import { useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';

export default function SubjectDetailRedirectPage() {
  const router = useRouter();
  const params = useParams();
  useEffect(() => {
    const id = params?.subjectId ? String(params.subjectId) : '';
    router.replace(id ? `/student/subjects?subject=${encodeURIComponent(id)}` : '/student/subjects');
  }, [router, params]);
  return null;
}
