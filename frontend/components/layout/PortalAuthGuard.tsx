'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Cookies from 'js-cookie';
import { useAuthStore } from '@/store/auth-store';
import { authService } from '@/services/auth.service';
import RouteSkeleton from '@/components/layout/RouteSkeleton';

const ROLE_HOME: Record<string, string> = {
  platform_admin: '/admin/dashboard',
  institution_admin: '/institution/dashboard',
  instructor: '/instructor/dashboard',
  student: '/student/dashboard',
  platform_user: '/practice/dashboard',
};

function getStoredToken(): string | null {
  return (
    Cookies.get('access_token') ||
    (typeof window !== 'undefined' ? localStorage.getItem('access_token') : null)
  );
}

interface PortalAuthGuardProps {
  requiredRole: 'platform_admin' | 'institution_admin' | 'instructor' | 'student';
  loadingLabel: string;
  children: React.ReactNode;
}

export default function PortalAuthGuard({
  requiredRole,
  loadingLabel,
  children,
}: PortalAuthGuardProps) {
  const { user, isAuthenticated, hasHydrated, setUser, clearAuth } = useAuthStore();
  const router = useRouter();
  const [mounted, setMounted] = useState(false);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isReady = mounted && hasHydrated;

  useEffect(() => {
    if (!isReady) return;

    const token = getStoredToken();
    if (!token && !isAuthenticated) {
      router.replace('/login');
      return;
    }

    if (token && (!isAuthenticated || !user)) {
      let active = true;
      setChecking(true);
      authService
        .getMe()
        .then((u) => {
          if (!active) return;
          setUser(u);
          if (u.role !== requiredRole) {
            router.replace(ROLE_HOME[u.role] ?? '/login');
          }
        })
        .catch(() => {
          if (!active) return;
          Cookies.remove('access_token', { path: '/' });
          if (typeof window !== 'undefined') localStorage.removeItem('access_token');
          clearAuth();
          router.replace('/login');
        })
        .finally(() => {
          if (active) setChecking(false);
        });
      return () => {
        active = false;
      };
    }

    if (user && user.role !== requiredRole) {
      router.replace(ROLE_HOME[user.role] ?? '/login');
    }
  }, [isReady, isAuthenticated, user, requiredRole, router, setUser, clearAuth]);

  if (!isReady || checking) {
    return <RouteSkeleton label={loadingLabel} />;
  }
  if (!isAuthenticated || !user || user.role !== requiredRole) {
    return <RouteSkeleton label="Redirecting…" />;
  }

  return <>{children}</>;
}
