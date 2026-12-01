// /practice/library/[slug] — Individual user Problem Solver
'use client';
import { use, useEffect } from 'react';
import IndividualShell from '@/components/layout/IndividualShell';
import ProblemSolverPage from '@/components/practice/ProblemSolverPage';

export default function IndividualProblemSolverPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = use(params);
  const prettyTitle = slug.replace(/-/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  useEffect(() => {
    const t = setTimeout(() => {
      document.title = `${prettyTitle} | Practice Library | NexLab`;
    }, 0);
    return () => clearTimeout(t);
  }, [prettyTitle]);
  return (
    <IndividualShell
      activePage="library"
      breadcrumbs={[
        { label: 'Practice', href: '/practice/dashboard' },
        { label: 'Practice Library', href: '/practice/library' },
        { label: prettyTitle },
      ]}
    >
      <ProblemSolverPage slug={slug} baseRoute="/practice/library" />
    </IndividualShell>
  );
}
