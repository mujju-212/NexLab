import type { Metadata } from 'next';
import PortalAuthGuard from '@/components/layout/PortalAuthGuard';

export const metadata: Metadata = {
  title: {
    default: 'Instructor Studio',
    template: '%s · Instructor | NexLab',
  },
};

export default function InstructorLayout({ children }: { children: React.ReactNode }) {
  return (
    <PortalAuthGuard
      requiredRole="instructor"
      loadingLabel="Loading instructor studio…"
    >
      {children}
    </PortalAuthGuard>
  );
}
