'use client';

import AdminShell from '@/components/layout/AdminShell';
import AccountProfileForm from '@/components/account/AccountProfileForm';

export default function AdminProfilePage() {
  return (
    <AdminShell activePage="Profile">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, width: '100%', paddingBottom: 32 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
            My Profile
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
            Manage your personal platform administrator account details and password. Platform controls remain under Platform Settings.
          </p>
        </div>
        <AccountProfileForm
          roleLabel="Platform administrator account"
          emailHelperText="Primary login email is managed at the system level."
        />
      </div>
    </AdminShell>
  );
}
