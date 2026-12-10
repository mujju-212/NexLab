import type { Metadata } from 'next';
import { DocsShell } from '@/components/docs/DocsShell';
import { getManualTree } from '@/lib/user-manual';

export const metadata: Metadata = {
  title: {
    default: 'User Manual & Documentation',
    template: '%s | NexLab User Manual',
  },
  description:
    'Complete NexLab operational user manual covering all 137 routes across Platform Admin, Institution Admin, Instructor, Student, and Individual Learner portals.',
};

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  const sections = getManualTree();
  return <DocsShell sections={sections}>{children}</DocsShell>;
}
