import type { Metadata } from 'next';
import PortalAuthGuard from '@/components/layout/PortalAuthGuard';

export const metadata: Metadata = {
  title: {
    default: 'Platform Admin',
    template: '%s · Admin | NexLab',
  },
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <PortalAuthGuard
      requiredRole="platform_admin"
      loadingLabel="Loading platform admin…"
    >
      {children}
    </PortalAuthGuard>
  );
}
