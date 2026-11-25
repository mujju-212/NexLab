import InstructorShell from '@/components/layout/InstructorShell';
import DashboardSkeleton from './DashboardSkeleton';

export default function Loading() {
  return (
    <InstructorShell activePage="Dashboard">
      <DashboardSkeleton />
    </InstructorShell>
  );
}
