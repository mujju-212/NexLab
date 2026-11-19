import type { Metadata } from 'next';
import PortalAuthGuard from '@/components/layout/PortalAuthGuard';

export const metadata: Metadata = {
  title: {
    default: 'Student Portal',
    template: '%s · Student | NexLab',
  },
};

export default function StudentLayout({ children }: { children: React.ReactNode }) {
  return (
    <PortalAuthGuard
      requiredRole="student"
      loadingLabel="Loading student workspace…"
    >
      {children}
    </PortalAuthGuard>
  );
}
