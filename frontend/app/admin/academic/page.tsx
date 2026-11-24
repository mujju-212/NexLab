import { redirect } from 'next/navigation';

export default function AdminAcademicRedirect() {
  redirect('/admin/content');
}
