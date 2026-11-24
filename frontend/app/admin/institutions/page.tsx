import { Suspense } from 'react';
import InstitutionsClient from './InstitutionsClient';
import RouteSkeleton from '@/components/layout/RouteSkeleton';

export const metadata = {
  title: 'Institutions — NexLab Platform Admin',
  description: 'Manage all registered institutions on the NexLab platform',
};

export default function InstitutionsPage() {
  return (
    <Suspense fallback={<RouteSkeleton label="Loading institutions…" variant="table" />}>
      <InstitutionsClient />
    </Suspense>
  );
}
