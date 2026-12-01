// /practice/library/study-plans/[slug]
'use client';
import { use } from 'react';
import IndividualShell from '@/components/layout/IndividualShell';
import StudyPlanDetailPage from '@/components/practice/StudyPlanDetailPage';

export default function IndividualStudyPlanPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = use(params);
  const ACRONYMS: Record<string, string> = {
    nexlab: 'NexLab',
    sql: 'SQL',
    dp: 'DP',
    dsa: 'DSA',
    api: 'API',
    llm: 'LLM',
  };
  const prettyTitle = slug
    .replace(/-/g, ' ')
    .replace(/\b[a-z]+\b/gi, (word) => ACRONYMS[word.toLowerCase()] ?? (word.charAt(0).toUpperCase() + word.slice(1)));
  return (
    <IndividualShell
      activePage="plans"
      breadcrumbs={[
        { label: 'Practice', href: '/practice/dashboard' },
        { label: 'Study Plans', href: '/practice/library?tab=plans' },
        { label: prettyTitle },
      ]}
    >
      <StudyPlanDetailPage planSlug={slug} baseRoute="/practice/library" />
    </IndividualShell>
  );
}
