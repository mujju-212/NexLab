import { redirect } from 'next/navigation';

export default function StudentStudyPlansRedirect() {
  redirect('/student/practice?tab=plans');
}
