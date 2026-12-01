'use client';

/**
 * Shell widgets — the notification bell (with a real unread badge, a real
 * dropdown and mark-as-read) and a live search box, shared by every role
 * shell. Previously each shell rendered a dead <span>Search</span> and a
 * bell with a hardcoded red dot.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Bell, Search, CheckCircle2, Calendar, Trophy, AlertTriangle,
  Megaphone, RotateCcw, FlaskConical, BookOpen, GraduationCap, X, Radio, User, Settings, LogOut, ChevronDown,
  CreditCard, Boxes, LifeBuoy, ShieldAlert, Flame, Trash2, Mail, MailOpen,
} from 'lucide-react';
import { notificationService, type NotificationRow } from '@/services/notification.service';
import { getGlobalSocket } from '@/lib/socket';

// ── helpers ──────────────────────────────────────────────────────────────────

export function timeAgo(iso?: string | null): string {
  if (!iso) return '';
  const sec = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (sec < 60) return 'just now';
  if (sec < 3600) return `${Math.floor(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`;
  return `${Math.floor(sec / 86400)}d ago`;
}

const NOTIF_META: Record<string, { Icon: typeof Bell; color: string; bg: string }> = {
  session_reminder:  { Icon: Calendar,      color: '#7c3aed', bg: 'rgba(124,58,237,.09)' },
  session_scheduled: { Icon: Calendar,      color: '#7c3aed', bg: 'rgba(124,58,237,.09)' },
  session_started:   { Icon: Radio,         color: '#16a34a', bg: 'rgba(22,163,74,.12)' },
  session_ended:     { Icon: CheckCircle2,  color: '#64748b', bg: 'rgba(100,116,139,.12)' },
  grade_published:   { Icon: Trophy,        color: '#d97706', bg: 'rgba(217,119,6,.09)'  },
  alert:             { Icon: AlertTriangle, color: '#dc2626', bg: 'rgba(239,68,68,.09)'  },
  announcement:      { Icon: Megaphone,     color: '#0ea5e9', bg: 'rgba(14,165,233,.09)' },
  catchup_available: { Icon: RotateCcw,     color: '#059669', bg: 'rgba(16,185,129,.09)' },
  billing:           { Icon: CreditCard,    color: '#7c3aed', bg: 'rgba(124,58,237,.09)' },
  environment:       { Icon: Boxes,         color: '#6d28d9', bg: 'rgba(109,40,217,.09)' },
  support:           { Icon: LifeBuoy,      color: '#0284c7', bg: 'rgba(2,132,199,.10)'  },
  security:          { Icon: ShieldAlert,   color: '#dc2626', bg: 'rgba(220,38,38,.10)'  },
  incident:          { Icon: Flame,         color: '#ea580c', bg: 'rgba(234,88,12,.10)'  },
};

// ── Notification bell + dropdown ─────────────────────────────────────────────

export function ShellNotifications({
  buttonClass,
  dotClass,
  role,
}: {
  buttonClass?: string;
  dotClass?: string;
  role: 'student' | 'instructor' | 'institution_admin' | 'platform_admin' | 'platform_user';
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState<NotificationRow[]>([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const wrapRef = useRef<HTMLDivElement>(null);


  const refreshFull = useCallback(async (): Promise<boolean> => {
    try {
      const res = await notificationService.list();
      setRows(res.notifications ?? []);
      setUnread(res.unread ?? 0);
      setLoadError(null);
      return true;
    } catch {
      setLoadError('Could not load notifications. Try again.');
      return false;
    }
  }, []);

  const refreshUnread = useCallback(async () => {
    try {
      setUnread(await notificationService.unreadCount());
    } catch { /* keep the last known badge count */ }
  }, []);

  useEffect(() => {
    refreshUnread();
    const onSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (detail && typeof detail.unread === 'number') {
        setUnread(detail.unread);
        if (detail.unread === 0) setRows(curr => curr.map(r => ({ ...r, is_read: true })));
      } else if (detail && typeof detail.delta === 'number') {
        setUnread(curr => Math.max(0, curr + detail.delta));
      } else {
        refreshUnread();
      }
    };
    window.addEventListener('nexlab:notifications-updated', onSync);
    const t = setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      if (open) refreshFull();
      else refreshUnread();
    }, 120_000);
    return () => {
      window.removeEventListener('nexlab:notifications-updated', onSync);
      clearInterval(t);
    };
  }, [open, refreshUnread, refreshFull]);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    setActionError(null);
    refreshFull().finally(() => setLoading(false));
  }, [open, refreshFull]);

  useEffect(() => {
    const socket = getGlobalSocket();
    if (!socket) return;
    const onIncoming = () => open ? refreshFull() : refreshUnread();
    socket.on('notification', onIncoming);
    socket.on('new_notification', onIncoming);
    socket.on('new_announcement', onIncoming);
    socket.on('session_started', onIncoming);
    socket.on('session_ended', onIncoming);
    if (role === 'platform_admin') {
      socket.on('platform_incident', onIncoming);
    }
    return () => {
      socket.off('notification', onIncoming);
      socket.off('new_notification', onIncoming);
      socket.off('new_announcement', onIncoming);
      socket.off('session_started', onIncoming);
      socket.off('session_ended', onIncoming);
      if (role === 'platform_admin') {
        socket.off('platform_incident', onIncoming);
      }
    };
  }, [open, role, refreshFull, refreshUnread]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const routeFor = (type: string): string => {
    if (role === 'platform_admin') {
      if (type === 'support') return '/admin/support';
      if (type === 'billing') return '/admin/approvals';
      if (type === 'environment') return '/admin/environments';
      if (type === 'incident') return '/admin/monitoring?tab=incidents';
      if (type === 'security') return '/admin/monitoring';
      if (type === 'announcement') return '/admin/announcements';
    }
    if (role === 'institution_admin') {
      if (type === 'support') return '/institution/help';
      if (type === 'billing') return '/institution/billing';
      if (type === 'environment') return '/institution/environments';
      if (type === 'announcement') return '/institution/notifications';
      if (type === 'security') return '/institution/settings';
    }
    if (role === 'student') {
      if (type === 'announcement') return '/student/announcements';
      if (type === 'billing' || type === 'security') return '/student/profile';
      if (type === 'support') return '/student/profile';
    }
    if (role === 'platform_user') {
      if (type === 'support') return '/practice/support';
      if (type === 'billing') return '/practice/profile';
      if (type === 'announcement') return '/practice/dashboard';
    }
    if (type === 'announcement') {
      if (role === 'instructor') return '/instructor/announcements';
      return '/admin/announcements';
    }
    if (type.startsWith('session_') || type === 'session_reminder' || type === 'session_scheduled') {
      if (role === 'student') return '/student/live-lab';
      if (role === 'instructor') return '/instructor/sessions';
      if (role === 'institution_admin') return '/institution/sessions?tab=history';
      if (role === 'platform_user') return '/practice/dashboard';
      return '/admin/monitoring';
    }
    if (role === 'student') return '/student/dashboard';
    if (role === 'instructor') return '/instructor/analytics';
    if (role === 'institution_admin') return '/institution/dashboard';
    if (role === 'platform_user') return '/practice/dashboard';
    return '/admin/dashboard';
  };

  const openNotification = async (n: NotificationRow) => {
    if (!n.is_read) {
      try {
        await notificationService.markRead(n.id);
        setRows(current => current.map(row => row.id === n.id ? { ...row, is_read: true } : row));
        setUnread(current => Math.max(0, current - 1));
      } catch {
        setActionError('Could not mark this notification as read.');
      }
    }
    const href = routeFor(n.type);
    setOpen(false);
    router.push(href);
  };

  const markAllRead = async () => {
    try {
      await notificationService.markAllRead();
      setRows(current => current.map(row => ({ ...row, is_read: true })));
      setUnread(0);
      setActionError(null);
    } catch {
      setActionError('Could not mark notifications as read. Try again.');
    }
  };

  const toggleRead = async (e: React.MouseEvent, n: NotificationRow) => {
    e.stopPropagation();
    try {
      if (n.is_read) {
        await notificationService.markUnread(n.id);
        setRows(current => current.map(row => row.id === n.id ? { ...row, is_read: false } : row));
        setUnread(current => current + 1);
      } else {
        await notificationService.markRead(n.id);
        setRows(current => current.map(row => row.id === n.id ? { ...row, is_read: true } : row));
        setUnread(current => Math.max(0, current - 1));
      }
      setActionError(null);
    } catch {
      setActionError('Could not update notification status.');
    }
  };

  const deleteOne = async (e: React.MouseEvent, n: NotificationRow) => {
    e.stopPropagation();
    try {
      await notificationService.deleteNotification(n.id);
      setRows(current => current.filter(row => row.id !== n.id));
      if (!n.is_read) setUnread(current => Math.max(0, current - 1));
      setActionError(null);
    } catch {
      setActionError('Could not delete notification.');
    }
  };

  const clearRead = async () => {
    try {
      await notificationService.clearRead();
      setRows(current => current.filter(row => !row.is_read));
      setActionError(null);
    } catch {
      setActionError('Could not clear read notifications.');
    }
  };

  const hasRead = rows.some(r => r.is_read);

  return (
    <div ref={wrapRef} style={{ position: 'relative' }}>
      <button
        type="button"
        className={buttonClass}
        onClick={() => setOpen(o => !o)}
        aria-label="Notifications"
        aria-expanded={open}
        aria-haspopup="dialog"
        title={unread > 0 ? `${unread} unread notification(s)` : 'Notifications'}
      >
        <Bell size={16} strokeWidth={1.9} />
        {unread > 0 && (
          <span className={dotClass} data-count={unread > 9 ? '9+' : unread}
            style={{ display: 'flex', width: unread > 9 ? 20 : 16, height: 16, alignItems: 'center', justifyContent: 'center', borderRadius: 999, color: '#fff', fontSize: 9, lineHeight: 1, fontWeight: 800 }} title={`${unread} unread`}>{unread > 9 ? '9+' : unread}</span>
        )}
      </button>

      {open && (
        <section
          role="dialog"
          aria-label="Notifications"
          style={{
            position: 'absolute', right: 0, top: 'calc(100% + 10px)', zIndex: 200,
            width: 'min(380px, calc(100vw - 24px))', background: '#fff', borderRadius: 14,
            border: '1px solid #e2e8f0', boxShadow: '0 18px 44px -12px rgba(15,23,42,.18)', overflow: 'hidden',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 16px', borderBottom: '1px solid #f1f5f9', gap: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: '#0f172a' }}>Notifications</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              {unread > 0 && <button type="button" onClick={markAllRead} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#7c3aed', fontSize: 11.5, fontWeight: 700, padding: 0 }}>Mark all read</button>}
              {hasRead && <button type="button" onClick={clearRead} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#475569', fontSize: 11.5, fontWeight: 600, padding: 0 }}>Clear Read</button>}
              <button type="button" onClick={() => setOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#64748b', padding: 2 }} aria-label="Close notifications"><X size={14} /></button>
            </div>
          </div>
          {actionError && <p role="alert" style={{ margin: 0, padding: '8px 16px', color: '#b91c1c', fontSize: 11.5, background: '#fef2f2' }}>{actionError}</p>}
          <div style={{ maxHeight: 380, overflowY: 'auto' }}>
            {loading ? (
              <p style={{ padding: 20, textAlign: 'center', fontSize: 12.5, color: '#64748b' }}>Loading…</p>
            ) : loadError ? (
              <div style={{ padding: '24px 16px', textAlign: 'center' }}>
                <p role="alert" style={{ margin: '0 0 10px', fontSize: 12.5, color: '#b91c1c' }}>{loadError}</p>
                <button type="button" onClick={() => { setLoading(true); refreshFull().finally(() => setLoading(false)); }} style={{ border: '1px solid #ddd6fe', borderRadius: 8, background: '#faf5ff', color: '#7c3aed', padding: '7px 10px', cursor: 'pointer', fontSize: 12, fontWeight: 700 }}>Retry</button>
              </div>
            ) : rows.length === 0 ? (
              <div style={{ padding: '32px 16px', textAlign: 'center' }}>
                <div style={{ width: 42, height: 42, borderRadius: 12, background: 'rgba(124,58,237,0.08)', color: '#7c3aed', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', marginBottom: 10 }}>
                  <Bell size={20} />
                </div>
                <p style={{ margin: '0 0 2px', fontSize: 13, fontWeight: 700, color: '#0f172a' }}>You&apos;re all caught up</p>
                <p style={{ margin: 0, fontSize: 11.5, color: '#64748b' }}>New announcements and alerts will appear here.</p>
              </div>
            ) : (
              rows.map(n => {
                const meta = NOTIF_META[n.type] ?? NOTIF_META.alert;
                return (
                  <div
                    key={n.id}
                    style={{
                      display: 'flex', alignItems: 'flex-start', width: '100%', gap: 10, padding: '11px 12px 11px 16px',
                      borderBottom: '1px solid #f1f5f9',
                      background: n.is_read ? '#fff' : 'rgba(124,58,237,.045)',
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => openNotification(n)}
                      style={{
                        display: 'flex', flex: 1, minWidth: 0, gap: 11, textAlign: 'left',
                        border: 0, background: 'transparent', padding: 0, cursor: 'pointer',
                      }}
                    >
                      <span style={{ width: 30, height: 30, borderRadius: 9, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: meta.bg, color: meta.color }}><meta.Icon size={14} /></span>
                      <span style={{ flex: 1, minWidth: 0 }}>
                        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          {!n.is_read && <span style={{ width: 6, height: 6, borderRadius: 3, background: '#7c3aed', flexShrink: 0 }} />}
                          <span style={{ fontSize: 13, fontWeight: 700, color: '#0f172a', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{n.title}</span>
                        </span>
                        <span style={{ display: 'block', fontSize: 12, color: '#475569', marginTop: 2, whiteSpace: 'pre-wrap' }}>{n.message}</span>
                        <span style={{ display: 'block', fontSize: 10.5, color: '#64748b', marginTop: 4 }}>{timeAgo(n.created_at)}</span>
                      </span>
                    </button>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 2, flexShrink: 0 }}>
                      <button
                        type="button"
                        onClick={(e) => toggleRead(e, n)}
                        title={n.is_read ? 'Mark as unread' : 'Mark as read'}
                        aria-label={n.is_read ? 'Mark as unread' : 'Mark as read'}
                        style={{
                          border: 0, background: 'transparent', color: n.is_read ? '#64748b' : '#7c3aed',
                          width: 26, height: 26, borderRadius: 6, display: 'inline-flex',
                          alignItems: 'center', justifyContent: 'center', cursor: 'pointer',
                        }}
                      >
                        {n.is_read ? <Mail size={13} /> : <MailOpen size={13} />}
                      </button>
                      <button
                        type="button"
                        onClick={(e) => deleteOne(e, n)}
                        title="Delete notification"
                        aria-label="Delete notification"
                        style={{
                          border: 0, background: 'transparent', color: '#64748b',
                          width: 26, height: 26, borderRadius: 6, display: 'inline-flex',
                          alignItems: 'center', justifyContent: 'center', cursor: 'pointer',
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export function ShellProfileMenu({
  name,
  email,
  initials,
  roleLabel,
  profileHref,
  settingsHref,
  buttonClass,
  avatarClass,
  onSignOut,
  avatarStyle,
}: {
  name: string;
  email?: string | null;
  initials: string;
  roleLabel: string;
  profileHref: string;
  settingsHref?: string;
  buttonClass?: string;
  avatarClass?: string;
  onSignOut: () => void;
  avatarStyle?: React.CSSProperties;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('click', close);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('click', close); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const go = (href: string) => { setOpen(false); router.push(href); };
  return (
    <div ref={wrapRef} style={{ position: 'relative' }}>
      <button type="button" className={buttonClass} onClick={() => setOpen(v => !v)} aria-label={`${name || 'Account'} menu`} aria-expanded={open} aria-haspopup="menu" style={{ font: 'inherit', color: 'inherit' }}>
        <div className={avatarClass} style={avatarStyle} aria-hidden="true">{initials || 'U'}</div>
        <span className="shellProfileName" style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600 }}>{name || 'Account'}</span>
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div role="menu" style={{ position: 'absolute', right: 0, top: 'calc(100% + 8px)', zIndex: 220, width: 240, background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, boxShadow: '0 18px 44px -12px rgba(15,23,42,.18)', overflow: 'hidden' }}>
          <div style={{ padding: '13px 15px', borderBottom: '1px solid #f1f5f9' }}>
            <p style={{ margin: 0, fontSize: 13, fontWeight: 800, color: '#0f172a', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{name || 'Account'}</p>
            <p style={{ margin: '3px 0 0', fontSize: 11.5, color: '#475569', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{email || roleLabel}</p>
            <p style={{ margin: '4px 0 0', fontSize: 10.5, color: '#7c3aed', fontWeight: 700 }}>{roleLabel}</p>
          </div>
          <button type="button" role="menuitem" onClick={() => go(profileHref)} style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', border: 0, background: '#fff', padding: '10px 15px', textAlign: 'left', cursor: 'pointer', color: '#0f172a', fontSize: 12.5 }}><User size={14} color="#7c3aed" /> My Profile</button>
          {settingsHref && <button type="button" role="menuitem" onClick={() => go(settingsHref)} style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', border: 0, background: '#fff', padding: '10px 15px', textAlign: 'left', cursor: 'pointer', color: '#0f172a', fontSize: 12.5 }}><Settings size={14} color="#7c3aed" /> Settings</button>}
          <div style={{ height: 1, background: '#f1f5f9' }} />
          <button type="button" role="menuitem" onClick={() => { setOpen(false); onSignOut(); }} style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', border: 0, background: '#fff', padding: '10px 15px', textAlign: 'left', cursor: 'pointer', color: '#b91c1c', fontSize: 12.5 }}><LogOut size={14} /> Sign Out</button>
        </div>
      )}
    </div>
  );
}

export interface SearchHit {
  type: string;
  id: string;
  label: string;
  sub_label?: string | null;
  link?: string;
}

const HIT_ICONS: Record<string, typeof Search> = {
  user: GraduationCap,
  student: GraduationCap,
  section: BookOpen,
  experiment: FlaskConical,
  session: Calendar,
  problem: BookOpen,
};

export function ShellSearchBox({
  className, placeholder = 'Search…', fetcher, onSelect, kbd, enableShortcut = true,
}: {
  className?: string;
  placeholder?: string;
  fetcher: (q: string) => Promise<SearchHit[]>;
  onSelect: (hit: SearchHit) => void;
  kbd?: string;
  enableShortcut?: boolean;
}) {
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [open, setOpen] = useState(false);
  const [resolvedKbd, setResolvedKbd] = useState(kbd || 'Ctrl+K');
  useEffect(() => {
    if (kbd) {
      setResolvedKbd(kbd);
      return;
    }
    const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
    setResolvedKbd(isMac ? '⌘K' : 'Ctrl+K');
  }, [kbd]);
  const [loading, setLoading] = useState(false);
  const [activeIdx, setActiveIdx] = useState(0);
  const modalInputRef = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const openModal = useCallback(() => {
    setOpen(true);
    setTimeout(() => modalInputRef.current?.focus(), 20);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (enableShortcut && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openModal();
      } else if (e.key === 'Escape' && open) {
        setOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [enableShortcut, open, openModal]);

  useEffect(() => {
    if (!open) return;
    if (timer.current) clearTimeout(timer.current);
    const query = q.trim();
    setLoading(true);
    timer.current = setTimeout(async () => {
      const res = await fetcher(query).catch(() => [] as SearchHit[]);
      setHits(res);
      setActiveIdx(0);
      setLoading(false);
    }, query ? 180 : 0);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [q, open, fetcher]);

  const handleSelect = (hit: SearchHit) => {
    setOpen(false);
    setQ('');
    onSelect(hit);
  };

  const onModalKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') {
      setOpen(false);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIdx((i) => (hits.length ? (i + 1) % hits.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIdx((i) => (hits.length ? (i - 1 + hits.length) % hits.length : 0));
    } else if (e.key === 'Enter' && hits[activeIdx]) {
      e.preventDefault();
      handleSelect(hits[activeIdx]);
    }
  };

  return (
    <>
      <button
        type="button"
        className={className}
        onClick={openModal}
        style={{
          cursor: 'pointer',
          textAlign: 'left',
          background: undefined,
        }}
      >
        <Search size={14} strokeWidth={2} className="searchIcon" />
        <span
          style={{
            flex: 1,
            fontSize: 13,
            color: '#64748b',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            fontFamily: "'Manrope', sans-serif",
          }}
        >
          {placeholder}
        </span>
        <kbd className="searchKbd">{resolvedKbd}</kbd>
      </button>

      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Quick Search Command Palette"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setOpen(false);
          }}
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 9999,
            background: 'rgba(15, 23, 42, 0.38)',
            backdropFilter: 'blur(4px)',
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'center',
            paddingTop: '12vh',
            paddingLeft: 16,
            paddingRight: 16,
          }}
        >
          <div
            style={{
              width: 'min(580px, 100%)',
              background: '#ffffff',
              borderRadius: 16,
              border: '1px solid #e2e8f0',
              boxShadow: '0 24px 60px -12px rgba(15, 23, 42, 0.28)',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                padding: '14px 16px',
                borderBottom: '1px solid #f1f5f9',
              }}
            >
              <Search size={17} color="#7c3aed" strokeWidth={2.2} />
              <input
                ref={modalInputRef}
                type="text"
                role="combobox"
                aria-expanded="true"
                aria-autocomplete="list"
                aria-controls="nexlab-cmd-listbox"
                aria-activedescendant={hits[activeIdx] ? `nexlab-cmd-opt-${activeIdx}` : undefined}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={onModalKeyDown}
                placeholder="Search courses, practice problems, or jump to a page…"
                style={{
                  flex: 1,
                  border: 'none',
                  outline: 'none',
                  fontSize: 14.5,
                  color: '#0f172a',
                  background: 'transparent',
                }}
              />
              {q && (
                <button
                  type="button"
                  onClick={() => { setQ(''); modalInputRef.current?.focus(); }}
                  aria-label="Clear search"
                  style={{
                    border: 'none',
                    background: '#f1f5f9',
                    color: '#64748b',
                    borderRadius: 6,
                    width: 22,
                    height: 22,
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                  }}
                >
                  <X size={13} />
                </button>
              )}
              <kbd
                style={{
                  fontSize: 11,
                  fontWeight: 600,
                  color: '#64748b',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: 6,
                  padding: '2px 7px',
                }}
              >
                ESC
              </kbd>
            </div>

            <div id="nexlab-cmd-listbox" role="listbox" aria-label="Search results" style={{ maxHeight: 336, overflowY: 'auto', padding: 0 }}>
              {loading && hits.length === 0 ? (
                <p style={{ margin: 0, padding: '18px 16px', fontSize: 13, color: '#64748b', textAlign: 'center' }}>
                  Searching…
                </p>
              ) : hits.length === 0 ? (
                <p style={{ margin: 0, padding: '22px 16px', fontSize: 13, color: '#64748b', textAlign: 'center' }}>
                  No results found for &ldquo;{q}&rdquo;.
                </p>
              ) : (
                hits.map((hit, idx) => {
                  const HitIcon = HIT_ICONS[hit.type] ?? Search;
                  const active = idx === activeIdx;
                  return (
                    <button
                      key={`${hit.type}-${hit.id}`}
                      id={`nexlab-cmd-opt-${idx}`}
                      type="button"
                      role="option"
                      aria-selected={active}
                      data-selected={active ? 'true' : 'false'}
                      onMouseEnter={() => setActiveIdx(idx)}
                      onMouseDown={(e) => {
                        e.preventDefault();
                        handleSelect(hit);
                      }}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 12,
                        width: '100%',
                        padding: '10px 16px',
                        background: active ? '#f5f3ff' : '#ffffff',
                        border: 'none',
                        cursor: 'pointer',
                        textAlign: 'left',
                      }}
                    >
                      <span
                        style={{
                          width: 30,
                          height: 30,
                          borderRadius: 9,
                          flexShrink: 0,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          background: active ? '#ede9fe' : '#f8fafc',
                          color: '#7c3aed',
                        }}
                      >
                        <HitIcon size={15} />
                      </span>
                      <span style={{ flex: 1, minWidth: 0 }}>
                        <span
                          style={{
                            display: 'block',
                            fontSize: 13.5,
                            fontWeight: 700,
                            color: '#0f172a',
                            whiteSpace: 'nowrap',
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                          }}
                        >
                          {hit.label}
                        </span>
                        <span
                          style={{
                            display: 'block',
                            fontSize: 12,
                            color: '#64748b',
                            whiteSpace: 'nowrap',
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                          }}
                        >
                          {hit.sub_label || hit.type}
                        </span>
                      </span>
                      <span
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          color: '#6d28d9',
                          background: '#f5f3ff',
                          border: '1px solid #ede9fe',
                          borderRadius: 999,
                          padding: '2px 8px',
                          textTransform: 'capitalize',
                          flexShrink: 0,
                        }}
                      >
                        {hit.type}
                      </span>
                    </button>
                  );
                })
              )}
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '8px 16px',
                borderTop: '1px solid #f1f5f9',
                background: '#fafafa',
                fontSize: 11.5,
                color: '#64748b',
              }}
            >
              <span>↑↓ Navigate · ↵ Open · ESC Close</span>
              <span>NexLab Quick Search</span>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
