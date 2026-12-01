'use client';

import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { TablePagination } from '@/components/ui/TablePagination';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import {
  Search, Users as UsersIcon, ShieldCheck, ShieldOff, KeyRound, LogOut,
  Loader2, RefreshCw, X, Copy, Check, Plus, Download, Eye, MoreHorizontal,
} from 'lucide-react';
import {
  adminService, adminUsersService, downloadAdminBlob,
  type AdminDirectoryUser,
} from '@/services/admin.service';
import styles from './page.module.css';

type SegmentKey =
  | 'all'
  | 'direct'
  | 'student'
  | 'instructor'
  | 'institution_admin'
  | 'platform_admin';

const SEGMENTS: { key: SegmentKey; label: string; role?: string; institution_id?: string }[] = [
  { key: 'all', label: 'All Users' },
  { key: 'direct', label: 'Direct Platform Users', institution_id: 'direct' },
  { key: 'student', label: 'Students', role: 'student' },
  { key: 'instructor', label: 'Instructors', role: 'instructor' },
  { key: 'institution_admin', label: 'Institution Admins', role: 'institution_admin' },
  { key: 'platform_admin', label: 'Platform Admins', role: 'platform_admin' },
];

const STATUS_OPTIONS = ['active', 'inactive', 'suspended', 'pending_deletion'];

const fmtDate = (iso: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

const getInitials = (name: string | null | undefined, email: string) => {
  const src = (name || email || '?').trim();
  const parts = src.split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return src.slice(0, 2).toUpperCase();
};

const getPlanBadge = (u: AdminDirectoryUser & { plan_key?: string | null; plan?: string | null }) => {
  if (u.account_type !== 'direct' || u.role === 'platform_admin') return null;
  const raw = (u.plan_key || u.plan || 'individual_free').toLowerCase();
  const isPro = raw.includes('pro') || raw.includes('plus') || raw.includes('enterprise');
  return isPro
    ? { label: 'Pro', cls: styles.pillIndigo }
    : { label: 'Free', cls: styles.pillGray };
};

type Modal =
  | { kind: 'suspend'; user: AdminDirectoryUser }
  | { kind: 'reset'; user: AdminDirectoryUser; temp?: string }
  | { kind: 'force-logout'; user: AdminDirectoryUser }
  | null;

export default function UserManagementPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [segment, setSegment] = useState<SegmentKey>('all');
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [institutionId, setInstitutionId] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  const [modal, setModal] = useState<Modal>(null);
  const [suspendReason, setSuspendReason] = useState('');
  const [suspendUntil, setSuspendUntil] = useState('');
  const [copied, setCopied] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({ email: '', full_name: '', role: 'student', institution_id: '' });
  const [createdCredentials, setCreatedCredentials] = useState<{ email: string; full_name: string; temp_password: string } | null>(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  // 300ms debounce search
  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedQ(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const activeSegment = useMemo(
    () => SEGMENTS.find((s) => s.key === segment) ?? SEGMENTS[0],
    [segment],
  );

  const effectiveRole = activeSegment.role || undefined;
  const effectiveInstitution =
    activeSegment.institution_id === 'direct'
      ? 'direct'
      : institutionId || undefined;

  const { data: institutions = [] } = useQuery({
    queryKey: ['admin-institutions-list'],
    queryFn: () => adminService.listInstitutions(),
    staleTime: 60_000,
  });

  const {
    data: directory,
    isLoading,
    isFetching,
    isError,
    refetch,
  } = useQuery({
    queryKey: ['admin-users', { q: debouncedQ, role: effectiveRole, institutionId: effectiveInstitution, status, page, pageSize }],
    queryFn: () =>
      adminUsersService.listUsers({
        q: debouncedQ || undefined,
        role: effectiveRole,
        institution_id: effectiveInstitution,
        status: status || undefined,
        page,
        per_page: pageSize,
      }),
    placeholderData: (prev) => prev,
  });

  const users = directory?.users ?? [];
  const total = directory?.total ?? 0;

  const allVisibleSelected = users.length > 0 && users.every((u) => selectedIds.has(u.id));

  const toggleSelectAll = () => {
    if (allVisibleSelected) {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        users.forEach((u) => next.delete(u.id));
        return next;
      });
    } else {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        users.forEach((u) => next.add(u.id));
        return next;
      });
    }
  };

  const toggleSelectOne = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const invalidateUsers = () => queryClient.invalidateQueries({ queryKey: ['admin-users'] });

  const suspendMutation = useMutation({
    mutationFn: ({ userId, reason, until }: { userId: string; reason: string; until?: string }) =>
      adminUsersService.suspendUser(userId, reason, until),
    onSuccess: (_, vars) => {
      toast.success('User suspended.');
      setModal(null);
      setSelectedIds((prev) => { const n = new Set(prev); n.delete(vars.userId); return n; });
      void invalidateUsers();
    },
    onError: (e: unknown) => {
      toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not suspend user.');
    },
  });

  const activateMutation = useMutation({
    mutationFn: (userId: string) => adminUsersService.activateUser(userId),
    onSuccess: () => {
      toast.success('User reactivated.');
      void invalidateUsers();
    },
    onError: (e: unknown) => {
      toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not reactivate user.');
    },
  });

  const resetMutation = useMutation({
    mutationFn: (userId: string) => adminUsersService.resetUserPassword(userId),
    onSuccess: (res, userId) => {
      const user = users.find((u) => u.id === userId);
      if (user) setModal({ kind: 'reset', user, temp: res.temp_password });
      toast.success('Temporary password issued.');
      void invalidateUsers();
    },
    onError: (e: unknown) => {
      toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not reset password.');
    },
  });

  const forceLogoutMutation = useMutation({
    mutationFn: (userId: string) => adminUsersService.forceLogoutUser(userId),
    onSuccess: () => {
      toast.success('All active sessions ended.');
      setModal(null);
    },
    onError: (e: unknown) => {
      toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not force logout.');
    },
  });

  const createMutation = useMutation({
    mutationFn: (dto: { email: string; full_name: string; role: string; institution_id?: string }) =>
      adminUsersService.createUser(dto),
    onSuccess: (result) => {
      setCreateOpen(false);
      setCreatedCredentials({
        email: result.user.email,
        full_name: result.user.full_name,
        temp_password: result.temp_password,
      });
      setCreateForm({ email: '', full_name: '', role: 'student', institution_id: '' });
      toast.success('User created. Share the one-time password securely.');
      void invalidateUsers();
    },
    onError: (e: unknown) => {
      toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not create user.');
    },
  });

  const handleBulkExportSelected = () => {
    const rows = users.filter((u) => selectedIds.has(u.id));
    if (rows.length === 0) return;
    const header = ['ID', 'Name', 'Email', 'Role', 'Account Type', 'Institution', 'Status', 'Joined'];
    const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const csv = [
      header.join(','),
      ...rows.map((u) =>
        [u.id, u.full_name, u.email, u.role, u.account_type, u.institution_name || 'Direct', u.status, u.created_at || ''].map(esc).join(','),
      ),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nexlab-users-selected-${rows.length}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast.success(`Exported ${rows.length} selected user(s).`);
  };

  const handleExportAllCsv = async () => {
    setExportingCsv(true);
    try {
      await downloadAdminBlob('/admin/analytics/export?report=users', 'nexlab-users.csv');
      toast.success('Users CSV downloaded.');
    } catch {
      // Fallback to exporting current view
      const header = ['ID', 'Name', 'Email', 'Role', 'Account Type', 'Institution', 'Status', 'Joined'];
      const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
      const csv = [
        header.join(','),
        ...users.map((u) =>
          [u.id, u.full_name, u.email, u.role, u.account_type, u.institution_name || 'Direct', u.status, u.created_at || ''].map(esc).join(','),
        ),
      ].join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'nexlab-users-page.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast.info('Exported current page as CSV.');
    } finally {
      setExportingCsv(false);
    }
  };

  const [bulkBusy, setBulkBusy] = useState<'suspend' | 'activate' | null>(null);

  const handleBulkSuspend = async () => {
    const targets = users.filter((u) => selectedIds.has(u.id) && u.role !== 'platform_admin' && u.status !== 'suspended');
    if (targets.length === 0) {
      toast.info('No eligible active users selected.');
      return;
    }
    const ok = await confirmDialog({
      title: `Suspend ${targets.length} selected user${targets.length === 1 ? '' : 's'}?`,
      message: 'Selected accounts will be blocked from signing in and active sessions will be revoked.',
      confirmLabel: 'Suspend selected',
      danger: true,
    });
    if (!ok) return;
    setBulkBusy('suspend');
    let done = 0;
    for (const u of targets) {
      try {
        await adminUsersService.suspendUser(u.id, 'Bulk administrative suspension');
        done += 1;
      } catch {
        // continue with remaining users
      }
    }
    setBulkBusy(null);
    setSelectedIds(new Set());
    void invalidateUsers();
    if (done === targets.length) toast.success(`Suspended ${done} user(s).`);
    else toast.info(`Suspended ${done} of ${targets.length} user(s).`);
  };

  const handleBulkActivate = async () => {
    const targets = users.filter((u) => selectedIds.has(u.id) && u.status !== 'active');
    if (targets.length === 0) {
      toast.info('No suspended or inactive users selected.');
      return;
    }
    const ok = await confirmDialog({
      title: `Activate ${targets.length} selected user${targets.length === 1 ? '' : 's'}?`,
      message: 'Selected accounts will regain access immediately.',
      confirmLabel: 'Activate selected',
    });
    if (!ok) return;
    setBulkBusy('activate');
    let done = 0;
    for (const u of targets) {
      try {
        await adminUsersService.activateUser(u.id);
        done += 1;
      } catch {
        // continue with remaining users
      }
    }
    setBulkBusy(null);
    setSelectedIds(new Set());
    void invalidateUsers();
    if (done === targets.length) toast.success(`Activated ${done} user(s).`);
    else toast.info(`Activated ${done} of ${targets.length} user(s).`);
  };

  const roleChip = (r: string) => {
    const clsMap: Record<string, string> = {
      platform_admin: styles.pillIndigo,
      institution_admin: styles.pillIndigo,
      instructor: styles.pillGreen,
      student: styles.pillAmber,
      platform_user: styles.pillGray,
    };
    const labelMap: Record<string, string> = {
      platform_admin: 'Platform Admin',
      institution_admin: 'Institution Admin',
      instructor: 'Instructor',
      student: 'Student',
      platform_user: 'Platform User',
    };
    const label = labelMap[r] || r.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
    return <span className={`${styles.pill} ${clsMap[r] || styles.pillGray}`}>{label}</span>;
  };

  const statusPill = (s: string) => {
    const meta: Record<string, { label: string; cls: string }> = {
      active: { label: 'Active', cls: styles.pillGreen },
      inactive: { label: 'Inactive', cls: styles.pillGray },
      suspended: { label: 'Suspended', cls: styles.pillRed },
      pending_deletion: { label: 'Pending deletion', cls: styles.pillAmber },
    };
    const item = meta[s] ?? { label: s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()), cls: styles.pillGray };
    return <span className={`${styles.pill} ${item.cls}`}>● {item.label}</span>;
  };

  if (isLoading && !directory) {
    return (
      <AdminShell activePage="Users">
        <RouteSkeleton label="Loading user directory…" variant="table" />
      </AdminShell>
    );
  }

  return (
    <AdminShell activePage="Users">
      <div className={styles.pageContainer}>
      <div className={styles.pageHeader}>
        <div>
          <h1 className={styles.pageTitle}>Users</h1>
          <p className={styles.pageSubtitle}>
            Global directory across institutions and direct platform learners. {total.toLocaleString()} total matching accounts.
          </p>
        </div>
        <div className={styles.headerActions}>
          <button type="button" className={styles.btnSecondary} onClick={handleExportAllCsv} disabled={exportingCsv}>
            {exportingCsv ? <Loader2 size={14} className="spin" /> : <Download size={14} />}
            Export CSV
          </button>
          <button type="button" className={styles.btnSecondary} onClick={() => void refetch()} disabled={isFetching}>
            <RefreshCw size={14} className={isFetching ? 'spin' : undefined} />
            Refresh
          </button>
          <button type="button" className={styles.btnPrimary} onClick={() => setCreateOpen(true)}>
            <Plus size={14} />
            Add user
          </button>
        </div>
      </div>

      {/* Segment Tabs */}
      <div className={styles.tabs} role="tablist" aria-label="User segments" style={{ marginBottom: 14 }}>
        {SEGMENTS.map((seg) => (
          <button
            key={seg.key}
            type="button"
            role="tab"
            aria-selected={segment === seg.key}
            className={`${styles.tab} ${segment === seg.key ? styles.tabActive : ''}`}
            onClick={() => {
              setSegment(seg.key);
              if (seg.institution_id === 'direct') setInstitutionId('');
              setPage(1);
              setSelectedIds(new Set());
            }}
          >
            {seg.label}
          </button>
        ))}
      </div>

      {/* Filter Bar */}
      <div className={styles.toolBar}>
        <div className={styles.searchBox}>
          <Search size={15} color="#64748b" />
          <input
            className={styles.searchInput}
            placeholder="Search name or email…"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            aria-label="Search users"
          />
          {searchInput && (
            <button
              type="button"
              onClick={() => setSearchInput('')}
              aria-label="Clear search"
              style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#64748b', display: 'flex' }}
            >
              <X size={14} />
            </button>
          )}
        </div>
        <div className={styles.toolRight}>
          {activeSegment.institution_id !== 'direct' && (
            <select
              className={styles.select}
              value={institutionId}
              onChange={(e) => { setInstitutionId(e.target.value); setPage(1); }}
              aria-label="Filter by institution"
              style={{ maxWidth: 220 }}
            >
              <option value="">All institutions</option>
              <option value="direct">Direct (no institution)</option>
              {institutions.map((i) => (
                <option key={i.id} value={i.id}>{i.name}</option>
              ))}
            </select>
          )}
          <select
            className={styles.select}
            value={status}
            onChange={(e) => { setStatus(e.target.value); setPage(1); }}
            aria-label="Filter by status"
          >
            <option value="">Any status</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Bulk selection bar */}
      {selectedIds.size > 0 && (
        <div className={styles.bulkBar}>
          <span style={{ fontVariantNumeric: 'tabular-nums' }}>{selectedIds.size} user{selectedIds.size === 1 ? '' : 's'} selected</span>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`${styles.btnSecondary} ${styles.actionBtnSuccess}`}
              disabled={bulkBusy !== null}
              onClick={() => void handleBulkActivate()}
            >
              {bulkBusy === 'activate' ? <Loader2 size={13} className="spin" /> : <ShieldCheck size={13} />}
              Bulk Activate
            </button>
            <button
              type="button"
              className={`${styles.btnSecondary} ${styles.actionBtnDanger}`}
              disabled={bulkBusy !== null}
              onClick={() => void handleBulkSuspend()}
            >
              {bulkBusy === 'suspend' ? <Loader2 size={13} className="spin" /> : <ShieldOff size={13} />}
              Bulk Suspend
            </button>
            <button type="button" className={styles.btnSecondary} disabled={bulkBusy !== null} onClick={handleBulkExportSelected}>
              <Download size={13} /> Export selected CSV
            </button>
            <button type="button" className={styles.btnSecondary} disabled={bulkBusy !== null} onClick={() => setSelectedIds(new Set())}>
              Clear selection
            </button>
          </div>
        </div>
      )}

      {isError && (
        <div className={styles.alertError}>
          <span>Could not load the user directory. Check your connection and retry.</span>
          <button type="button" className={styles.btnSecondary} onClick={() => void refetch()}>Retry</button>
        </div>
      )}

      {/* Table */}
      <div className={styles.tableWrap}>
        {users.length === 0 ? (
          <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b', fontWeight: 500 }}>
            <UsersIcon size={24} style={{ marginBottom: 8, opacity: 0.45 }} />
            <div>No users match these filters.</div>
          </div>
        ) : (
          <>
            <div className={styles.desktopTableWrap}>
            <div className={styles.scrollHint} aria-hidden="true">
              <span>Swipe horizontally to view all columns &amp; actions →</span>
            </div>
            <div className={styles.tableScroll}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th style={{ width: 38 }}>
                    <input
                      type="checkbox"
                      checked={allVisibleSelected}
                      onChange={toggleSelectAll}
                      aria-label="Select all visible users"
                    />
                  </th>
                  <th>User</th>
                  <th>Role</th>
                  <th>Tenant / Direct</th>
                  <th>Plan</th>
                  <th>Status</th>
                  <th>Joined</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const plan = getPlanBadge(u as AdminDirectoryUser & { plan_key?: string | null; plan?: string | null });
                  return (
                    <tr
                      key={u.id}
                      style={{ cursor: 'pointer' }}
                      onClick={() => router.push(`/admin/users/${u.id}`)}
                    >
                      <td onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={selectedIds.has(u.id)}
                          onChange={() => toggleSelectOne(u.id)}
                          aria-label={`Select ${u.full_name || u.email}`}
                        />
                      </td>
                      <td>
                        <div className={styles.userCell}>
                          <div className={styles.avatar}>{getInitials(u.full_name, u.email)}</div>
                          <div>
                            <p className={styles.userName}>{u.full_name || '—'}</p>
                            <p className={styles.userEmail}>{u.email}</p>
                          </div>
                        </div>
                      </td>
                      <td>{roleChip(u.role)}</td>
                      <td>
                        {u.account_type === 'direct' ? (
                          <span className={`${styles.pill} ${styles.pillIndigo}`}>Direct</span>
                        ) : (
                          <span title={u.institution_name || 'Institution'} style={{ fontSize: 12.5, color: '#334155', fontWeight: 600, display: 'inline-block', maxWidth: 210, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', verticalAlign: 'middle' }}>{u.institution_name || 'Institution'}</span>
                        )}
                      </td>
                      <td>
                        {plan ? (
                          <span className={`${styles.pill} ${plan.cls}`}>{plan.label}</span>
                        ) : (
                          <span style={{ color: '#94a3b8', fontSize: 12.5 }}>—</span>
                        )}
                      </td>
                      <td>{statusPill(u.status)}</td>
                      <td style={{ whiteSpace: 'nowrap', color: '#475569' }}>{fmtDate(u.created_at)}</td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className={styles.actions}>
                          <button
                            type="button"
                            className={styles.actionBtn}
                            onClick={() => router.push(`/admin/users/${u.id}`)}
                            title="View User-360"
                          >
                            <Eye size={13} /> 360°
                          </button>
                          {u.role !== 'platform_admin' && (
                            <div className={styles.overflowWrap}>
                              <button
                                type="button"
                                className={styles.overflowTrigger}
                                onClick={() => setOpenMenuId(prev => prev === u.id ? null : u.id)}
                                aria-label={`More actions for ${u.full_name || u.email}`}
                                aria-expanded={openMenuId === u.id}
                              >
                                <MoreHorizontal size={15} />
                              </button>
                              {openMenuId === u.id && (
                                <div className={styles.overflowMenu} role="menu">
                                  <button
                                    type="button"
                                    role="menuitem"
                                    className={styles.overflowItem}
                                    onClick={() => { setOpenMenuId(null); setModal({ kind: 'reset', user: u }); }}
                                  >
                                    <KeyRound size={13} /> Reset Password
                                  </button>
                                  <button
                                    type="button"
                                    role="menuitem"
                                    className={styles.overflowItem}
                                    onClick={() => { setOpenMenuId(null); setModal({ kind: 'force-logout', user: u }); }}
                                  >
                                    <LogOut size={13} /> Force Logout
                                  </button>
                                  {u.status === 'suspended' || u.status === 'inactive' ? (
                                    <button
                                      type="button"
                                      role="menuitem"
                                      className={`${styles.overflowItem} ${styles.overflowItemSuccess}`}
                                      onClick={() => { setOpenMenuId(null); activateMutation.mutate(u.id); }}
                                      disabled={activateMutation.isPending}
                                    >
                                      <ShieldCheck size={13} /> Activate User
                                    </button>
                                  ) : (
                                    <button
                                      type="button"
                                      role="menuitem"
                                      className={`${styles.overflowItem} ${styles.overflowItemDanger}`}
                                      onClick={() => { setOpenMenuId(null); setSuspendReason(''); setSuspendUntil(''); setModal({ kind: 'suspend', user: u }); }}
                                    >
                                      <ShieldOff size={13} /> Suspend User
                                    </button>
                                  )}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </div>
          <div className={styles.mobileCards} aria-label="Users list">
            {users.map((u) => {
              const plan = getPlanBadge(u as AdminDirectoryUser & { plan_key?: string | null; plan?: string | null });
              return (
                <article
                  key={`m-${u.id}`}
                  className={styles.mobileCard}
                  onClick={() => router.push(`/admin/users/${u.id}`)}
                >
                  <div className={styles.mobileCardHead}>
                    <div className={styles.mobileCardIdentity}>
                      <div className={styles.avatar}>{getInitials(u.full_name, u.email)}</div>
                      <div style={{ minWidth: 0 }}>
                        <p className={styles.userName}>{u.full_name || '—'}</p>
                        <p className={styles.userEmail}>{u.email}</p>
                      </div>
                    </div>
                    <input
                      type="checkbox"
                      checked={selectedIds.has(u.id)}
                      onClick={(e) => e.stopPropagation()}
                      onChange={() => toggleSelectOne(u.id)}
                      aria-label={`Select ${u.full_name || u.email}`}
                      style={{ flexShrink: 0, marginTop: 4 }}
                    />
                  </div>
                  <div className={styles.mobileCardMeta}>
                    {roleChip(u.role)}
                    {statusPill(u.status)}
                    {plan && <span className={`${styles.pill} ${plan.cls}`}>{plan.label}</span>}
                  </div>
                  <div className={styles.mobileCardSub}>
                    <span>
                      {u.account_type === 'direct' ? 'Direct Platform' : (u.institution_name || 'Institution')}
                    </span>
                    <span>Joined {fmtDate(u.created_at)}</span>
                  </div>
                  <div className={styles.mobileCardActions} onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      className={styles.actionBtn}
                      onClick={() => router.push(`/admin/users/${u.id}`)}
                    >
                      <Eye size={13} /> 360°
                    </button>
                    {u.role !== 'platform_admin' && (
                      <div className={styles.overflowWrap}>
                        <button
                          type="button"
                          className={styles.overflowTrigger}
                          onClick={() => setOpenMenuId(prev => prev === `m-${u.id}` ? null : `m-${u.id}`)}
                          aria-label={`More actions for ${u.full_name || u.email}`}
                          aria-expanded={openMenuId === `m-${u.id}`}
                        >
                          <MoreHorizontal size={15} />
                        </button>
                        {openMenuId === `m-${u.id}` && (
                          <div className={styles.overflowMenu} role="menu">
                            <button
                              type="button"
                              role="menuitem"
                              className={styles.overflowItem}
                              onClick={() => { setOpenMenuId(null); setModal({ kind: 'reset', user: u }); }}
                            >
                              <KeyRound size={13} /> Reset Password
                            </button>
                            <button
                              type="button"
                              role="menuitem"
                              className={styles.overflowItem}
                              onClick={() => { setOpenMenuId(null); setModal({ kind: 'force-logout', user: u }); }}
                            >
                              <LogOut size={13} /> Force Logout
                            </button>
                            {u.status === 'suspended' || u.status === 'inactive' ? (
                              <button
                                type="button"
                                role="menuitem"
                                className={`${styles.overflowItem} ${styles.overflowItemSuccess}`}
                                onClick={() => { setOpenMenuId(null); activateMutation.mutate(u.id); }}
                                disabled={activateMutation.isPending}
                              >
                                <ShieldCheck size={13} /> Activate User
                              </button>
                            ) : (
                              <button
                                type="button"
                                role="menuitem"
                                className={`${styles.overflowItem} ${styles.overflowItemDanger}`}
                                onClick={() => { setOpenMenuId(null); setSuspendReason(''); setSuspendUntil(''); setModal({ kind: 'suspend', user: u }); }}
                              >
                                <ShieldOff size={13} /> Suspend User
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          </>
        )}
        <TablePagination
          page={page}
          totalItems={total}
          pageSize={pageSize}
          onPageChange={setPage}
          onPageSizeChange={(s) => { setPageSize(s); setPage(1); }}
          pageSizeOptions={[10, 20, 50]}
          itemLabel="users"
        />
      </div>

      {/* Action Modals */}
      {modal && (
        <div
          className={styles.modalBackdrop}
          onClick={() => !suspendMutation.isPending && !resetMutation.isPending && !forceLogoutMutation.isPending && setModal(null)}
        >
          <div className={styles.modalCard} onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
            {modal.kind === 'suspend' && (
              <>
                <div className={styles.modalHeader}>
                  <div>
                    <h2 className={styles.modalTitle}>Suspend account</h2>
                    <p className={styles.modalSubtitle}>
                      {modal.user.full_name} · {modal.user.email} — blocks login and revokes live sessions.
                    </p>
                  </div>
                  <button type="button" className={styles.actionBtn} onClick={() => setModal(null)} aria-label="Close"><X size={14} /></button>
                </div>
                <label className={styles.fieldLabel} htmlFor="suspend-reason">Reason (required, audited)</label>
                <textarea
                  id="suspend-reason"
                  className={styles.fieldInput}
                  rows={3}
                  value={suspendReason}
                  onChange={(e) => setSuspendReason(e.target.value)}
                  placeholder="Why is this account being suspended?"
                />
                <label className={styles.fieldLabel} style={{ marginTop: 12 }} htmlFor="suspend-until">
                  Lift automatically at (optional)
                </label>
                <input
                  id="suspend-until"
                  type="datetime-local"
                  className={styles.fieldInput}
                  value={suspendUntil}
                  onChange={(e) => setSuspendUntil(e.target.value)}
                />
                <div style={{ display: 'flex', gap: 8, marginTop: 20, justifyContent: 'flex-end' }}>
                  <button type="button" className={styles.btnSecondary} onClick={() => setModal(null)}>Cancel</button>
                  <button
                    type="button"
                    className={styles.btnDanger}
                    disabled={suspendMutation.isPending || !suspendReason.trim()}
                    onClick={() =>
                      suspendMutation.mutate({
                        userId: modal.user.id,
                        reason: suspendReason.trim(),
                        until: suspendUntil ? new Date(suspendUntil).toISOString() : undefined,
                      })
                    }
                  >
                    {suspendMutation.isPending ? <Loader2 size={14} className="spin" /> : <ShieldOff size={14} />}
                    Suspend user
                  </button>
                </div>
              </>
            )}

            {modal.kind === 'reset' && !modal.temp && (
              <>
                <div className={styles.modalHeader}>
                  <div>
                    <h2 className={styles.modalTitle}>Reset password</h2>
                    <p className={styles.modalSubtitle}>
                      Issue a one-time temporary password for {modal.user.full_name} ({modal.user.email}).
                    </p>
                  </div>
                  <button type="button" className={styles.actionBtn} onClick={() => setModal(null)} aria-label="Close"><X size={14} /></button>
                </div>
                <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 }}>
                  <button type="button" className={styles.btnSecondary} onClick={() => setModal(null)}>Cancel</button>
                  <button
                    type="button"
                    className={styles.btnPrimary}
                    disabled={resetMutation.isPending}
                    onClick={() => resetMutation.mutate(modal.user.id)}
                  >
                    {resetMutation.isPending ? <Loader2 size={14} className="spin" /> : <KeyRound size={14} />}
                    Issue temp password
                  </button>
                </div>
              </>
            )}

            {modal.kind === 'reset' && modal.temp && (
              <>
                <div className={styles.modalHeader}>
                  <div>
                    <h2 className={styles.modalTitle}>Temporary password issued</h2>
                    <p className={styles.modalSubtitle}>Shown once — copy and share it securely with {modal.user.full_name}.</p>
                  </div>
                  <button type="button" className={styles.actionBtn} onClick={() => setModal(null)} aria-label="Close"><X size={14} /></button>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '12px 14px', borderRadius: 10, background: '#f8fafc', border: '1px dashed #cbd5e1' }}>
                  <code style={{ flex: 1, fontSize: 15, fontWeight: 700, color: '#7c3aed', wordBreak: 'break-all' }}>{modal.temp}</code>
                  <button
                    type="button"
                    className={styles.actionBtn}
                    onClick={() => {
                      void navigator.clipboard.writeText(modal.temp!);
                      setCopied(true);
                      setTimeout(() => setCopied(false), 1500);
                    }}
                  >
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                  </button>
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
                  <button type="button" className={styles.btnPrimary} onClick={() => setModal(null)}>Done</button>
                </div>
              </>
            )}

            {modal.kind === 'force-logout' && (
              <>
                <div className={styles.modalHeader}>
                  <div>
                    <h2 className={styles.modalTitle}>Force logout</h2>
                    <p className={styles.modalSubtitle}>
                      End every active session for {modal.user.full_name}? They can sign back in with their password.
                    </p>
                  </div>
                  <button type="button" className={styles.actionBtn} onClick={() => setModal(null)} aria-label="Close"><X size={14} /></button>
                </div>
                <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 }}>
                  <button type="button" className={styles.btnSecondary} onClick={() => setModal(null)}>Cancel</button>
                  <button
                    type="button"
                    className={styles.btnPrimary}
                    disabled={forceLogoutMutation.isPending}
                    onClick={() => forceLogoutMutation.mutate(modal.user.id)}
                  >
                    {forceLogoutMutation.isPending ? <Loader2 size={14} className="spin" /> : <LogOut size={14} />}
                    Force logout
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Create User Modal */}
      {createOpen && (
        <div
          className={styles.modalBackdrop}
          onClick={() => !createMutation.isPending && setCreateOpen(false)}
        >
          <section className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2 className={styles.modalTitle}>Add user</h2>
                <p className={styles.modalSubtitle}>A unique temporary password is generated and shown once.</p>
              </div>
              <button type="button" className={styles.actionBtn} onClick={() => setCreateOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const inst = createForm.role === 'platform_user' ? undefined : createForm.institution_id || undefined;
                if (createForm.role !== 'platform_user' && !inst) {
                  toast.error('Select an institution for this account.');
                  return;
                }
                createMutation.mutate({
                  email: createForm.email.trim(),
                  full_name: createForm.full_name.trim(),
                  role: createForm.role,
                  institution_id: inst,
                });
              }}
            >
              <label className={styles.fieldLabel} htmlFor="new-user-name">Full name</label>
              <input
                id="new-user-name"
                className={styles.fieldInput}
                required
                value={createForm.full_name}
                onChange={(e) => setCreateForm((f) => ({ ...f, full_name: e.target.value }))}
              />
              <label className={styles.fieldLabel} style={{ marginTop: 12 }} htmlFor="new-user-email">Email</label>
              <input
                id="new-user-email"
                type="email"
                className={styles.fieldInput}
                required
                value={createForm.email}
                onChange={(e) => setCreateForm((f) => ({ ...f, email: e.target.value }))}
              />
              <label className={styles.fieldLabel} style={{ marginTop: 12 }} htmlFor="new-user-role">Role</label>
              <select
                id="new-user-role"
                className={styles.fieldInput}
                value={createForm.role}
                onChange={(e) => setCreateForm((f) => ({ ...f, role: e.target.value, institution_id: e.target.value === 'platform_user' ? '' : f.institution_id }))}
              >
                <option value="student">Student</option>
                <option value="instructor">Instructor</option>
                <option value="institution_admin">Institution admin</option>
                <option value="platform_user">Direct platform user</option>
              </select>
              {createForm.role !== 'platform_user' && (
                <>
                  <label className={styles.fieldLabel} style={{ marginTop: 12 }} htmlFor="new-user-institution">Institution</label>
                  <select
                    id="new-user-institution"
                    className={styles.fieldInput}
                    required
                    value={createForm.institution_id}
                    onChange={(e) => setCreateForm((f) => ({ ...f, institution_id: e.target.value }))}
                  >
                    <option value="">Select an active institution</option>
                    {institutions.filter((i) => i.is_active).map((i) => (
                      <option key={i.id} value={i.id}>{i.name} ({i.code})</option>
                    ))}
                  </select>
                </>
              )}
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 20 }}>
                <button type="button" className={styles.btnSecondary} onClick={() => setCreateOpen(false)}>Cancel</button>
                <button type="submit" className={styles.btnPrimary} disabled={createMutation.isPending}>
                  {createMutation.isPending ? <Loader2 size={14} className="spin" /> : <Plus size={14} />}
                  Create account
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Created Credentials Modal */}
      {createdCredentials && (
        <div className={styles.modalBackdrop} onClick={() => setCreatedCredentials(null)}>
          <section className={styles.modalCard} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2 className={styles.modalTitle}>User created</h2>
                <p className={styles.modalSubtitle}>
                  Share these credentials securely with {createdCredentials.full_name}. Password change is required on first login.
                </p>
              </div>
              <button type="button" className={styles.actionBtn} onClick={() => setCreatedCredentials(null)} aria-label="Close"><X size={14} /></button>
            </div>
            <div style={{ display: 'grid', gap: 10, padding: 14, background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10 }}>
              <div>
                <span className={styles.fieldLabel} style={{ marginBottom: 2 }}>Email</span>
                <div style={{ fontWeight: 700, color: '#0f172a' }}>{createdCredentials.email}</div>
              </div>
              <div>
                <span className={styles.fieldLabel} style={{ marginBottom: 2 }}>One-time password</span>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <code style={{ flex: 1, fontSize: 14, fontWeight: 700, color: '#7c3aed', wordBreak: 'break-all' }}>{createdCredentials.temp_password}</code>
                  <button
                    type="button"
                    className={styles.actionBtn}
                    onClick={() => {
                      void navigator.clipboard.writeText(`Email: ${createdCredentials.email}\nTemporary password: ${createdCredentials.temp_password}`);
                      setCopied(true);
                      setTimeout(() => setCopied(false), 1500);
                    }}
                  >
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                  </button>
                </div>
              </div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
              <button type="button" className={styles.btnPrimary} onClick={() => setCreatedCredentials(null)}>Done</button>
            </div>
          </section>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
