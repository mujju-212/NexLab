import { redirect } from 'next/navigation';

export default function AdminAssignmentsRedirect() {
  redirect('/admin/content');
}
