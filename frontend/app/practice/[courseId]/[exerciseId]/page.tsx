'use client';

import { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import IndividualShell from '@/components/layout/IndividualShell';
import { useAuthStore } from '@/store/auth-store';
import { authService } from '@/services/auth.service';
import { platformUserService } from '@/services/platform-user.service';
import Cookies from 'js-cookie';
import ExerciseWorkspace from '@/components/exercise/ExerciseWorkspace';

export default function ExercisePage() {
  const { courseId, exerciseId } = useParams<{ courseId: string; exerciseId: string }>();
  const router = useRouter();
  const { user, isAuthenticated, hasHydrated, setUser } = useAuthStore();
  const [mounted, setMounted] = useState(false);
  const [courseTitle, setCourseTitle] = useState('');

  useEffect(() => {
    setMounted(true);
  }, []);

  const isReady = mounted && (hasHydrated || typeof window !== 'undefined');

  useEffect(() => {
    if (!isReady) return;

    const token = Boolean(Cookies.get('csrf_access_token') || Cookies.get('access_token') || (typeof window !== 'undefined' && localStorage.getItem('access_token')));

    if (!token && !isAuthenticated) {
      router.replace(`/login?next=${encodeURIComponent(typeof window !== 'undefined' ? window.location.pathname : '/practice')}`);
      return;
    }

    if (token && !user) {
      authService.getMe()
        .then((u) => setUser(u))
        .catch(() => router.replace(`/login?next=${encodeURIComponent(typeof window !== 'undefined' ? window.location.pathname : '/practice')}`));
    }
  }, [isReady, isAuthenticated, user, router, setUser]);

  useEffect(() => {
    if (courseId) {
      platformUserService.getCourse(courseId)
        .then(d => {
          if (d.course?.title) setCourseTitle(d.course.title);
        })
        .catch(() => {});
    }
  }, [courseId]);

  if (!isReady) {
    return (
      <IndividualShell
        activePage="courses"
        breadcrumbs={[
          { label: 'Practice', href: '/practice' },
          { label: 'Courses', href: '/practice' },
        ]}
      >
        <div style={{ minHeight: '360px', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b' }}>
          Loading exercise…
        </div>
      </IndividualShell>
    );
  }

  return (
    <IndividualShell
      activePage="courses"
      breadcrumbs={[
        { label: 'Practice', href: '/practice' },
        { label: 'Courses', href: '/practice' },
        ...(courseTitle ? [{ label: courseTitle, href: `/practice/${courseId}` }] : []),
      ]}
    >
      <ExerciseWorkspace
        courseId={courseId}
        exerciseId={exerciseId}
        basePath="/practice"
      />
    </IndividualShell>
  );
}
