import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: {
    default: 'Practice Library',
    template: '%s · Practice | NexLab',
  },
  description: 'Interactive coding practice, daily challenges, and guided quests on NexLab',
};

/**
 * Practice layout — the public catalog is open to everyone; opening a
 * course or exercise requires sign-in and redirects to /login with a
 * return path, then back here after auth.
 */
export default function PracticeLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
