import { redirect } from 'next/navigation';

// Grading detail is handled inline by the Grading page inspector.
export default async function GradeSubmissionPage({
  params,
}: {
  params: Promise<{ submissionId: string }>;
}) {
  const { submissionId } = await params;
  redirect(`/instructor/grading?submissionId=${encodeURIComponent(submissionId)}`);
}
