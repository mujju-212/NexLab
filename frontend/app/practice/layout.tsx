import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: {
    default: 'Practice',
    template: '%s | NexLab',
  },
  description: 'Interactive coding practice, daily challenges, guided quests, and private Creator Workspace on NexLab',
};

/**
 * Practice layout — the public catalog is open to everyone; opening a
 * course, exercise, or the private Creator Workspace requires sign-in.
 */
export default function PracticeLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
