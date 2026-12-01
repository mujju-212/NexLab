import { redirect } from 'next/navigation';

/** List redirect (IndividualShell nav points here) to main library page with Study Plans tab pre-selected. */
export default function IndividualStudyPlansListPage() {
  redirect('/practice/library?tab=plans');
}
