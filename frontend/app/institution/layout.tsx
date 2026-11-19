import type { Metadata } from 'next';
import PortalAuthGuard from '@/components/layout/PortalAuthGuard';

export const metadata: Metadata = {
  title: {
    default: 'Institution Portal',
    template: '%s · Institution | NexLab',
  },
};

export default function InstitutionLayout({ children }: { children: React.ReactNode }) {
  return (
    <PortalAuthGuard
      requiredRole="institution_admin"
      loadingLabel="Loading institution portal…"
    >
      {children}
    </PortalAuthGuard>
  );
}
