'use client';

import AdminShell from '@/components/layout/AdminShell';
import AccountProfileForm from '@/components/account/AccountProfileForm';

export default function AdminProfilePage() {
  return (
    <AdminShell activePage="Profile">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 920 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
            My Profile
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
            Manage your personal platform administrator account details and password. Platform controls remain under Settings.
          </p>
        </div>
        <div
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 12,
            padding: 20,
          }}
        >
          <AccountProfileForm roleLabel="Platform administrator account" />
        </div>
      </div>
    </AdminShell>
  );
}
