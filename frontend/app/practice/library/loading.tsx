import { LibrarySkeleton } from '@/components/practice/PracticeSkeletons';

export default function Loading() {
  return (
    <div style={{ width: '100%', maxWidth: '100%', minWidth: 0, overflow: 'hidden' }}>
      <LibrarySkeleton />
    </div>
  );
}
