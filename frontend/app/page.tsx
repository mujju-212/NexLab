import type { Metadata } from 'next';
import { LandingPage } from '@/components/landing/LandingPage';

export const metadata: Metadata = {
  title: 'NexLab — The connected learning platform',
  description:
    'One platform for self-directed learners and connected institutions. Build skills, conduct live labs, measure learning, and put role-aware AI to work.',
};

export default function HomePage() {
  return <LandingPage />;
}
