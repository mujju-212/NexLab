'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  CheckCheck,
  CircleAlert,
  Mail,
  RefreshCw,
  Send,
  Loader2,
  Check,
  Trash2,
  Search,
  LifeBuoy,
  CreditCard,
  Cpu,
  Calendar,
  ShieldCheck,
  Sliders,
  ArrowUpRight,
  RotateCcw,
  MailOpen,
  Save,
} from 'lucide-react';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { institutionService, type InAppAlertPreferences } from '@/services/institution.service';
import { notificationService, type NotificationRow } from '@/services/notification.service';
import { useAuthStore } from '@/store/auth-store';
import { toast } from '@/components/ui/toast';
import { SkeletonBlock, ErrorRetryBanner } from '@/components/ui/Skeleton';
import styles from './notifications.module.css';

const DEFAULT_ALERT_PREFS: InAppAlertPreferences = {
  support_updates: true,
  billing_alerts: true,
  environment_updates: true,
  session_alerts: true,
  announcements: true,
  security_alerts: true,
};

const PREF_ITEMS: Array<{
  key: keyof InAppAlertPreferences;
  title: string;
  desc: string;
}> = [
  {
    key: 'support_updates',
    title: 'Support Ticket Replies & Resolutions',
    desc: 'Receive in-app notices when NexLab Platform Support replies to or resolves your institution tickets.',
  },
  {
    key: 'environment_updates',
    title: 'Environment Request Decisions',
    desc: 'Notify admins when custom Docker lab environment requests are approved or rejected.',
  },
  {
    key: 'billing_alerts',
    title: 'Billing, Plan & Quota Alerts',
    desc: 'Notify on new invoices, plan tier changes, and high seat or AI token utilization.',
  },
  {
    key: 'session_alerts',
    title: 'Lab Session Activity',
    desc: 'Notify on scheduled, started, or completed campus lab sessions.',
  },
  {
    key: 'announcements',
    title: 'Platform & Campus Announcements',
    desc: 'Deliver platform-wide broadcasts and campus notices to your inbox.',
  },
  {
    key: 'security_alerts',
    title: 'Security & User Onboarding Events',
    desc: 'Alerts for domain policy blocks, security updates, and high-severity audit events.',
  },
];

const CATEGORY_FILTERS = [
  { id: 'all', label: 'All Types' },
  { id: 'support', label: 'Support' },
  { id: 'alert', label: 'Alerts' },
  { id: 'announcement', label: 'Announcements' },
  { id: 'environment', label: 'Environments' },
  { id: 'billing', label: 'Billing' },
  { id: 'sessions', label: 'Sessions' },
];

function relativeTime(value: string | null) {
  if (!value) return 'Recently';
  const age = Math.max(0, Date.now() - new Date(value).getTime());
  const mins = Math.floor(age / 60_000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function getNotifMeta(type: string): {
  icon: React.ReactNode;
  iconClass: string;
  label: string;
  href?: string;
  cta?: string;
} {
  switch (type) {
    case 'support':
      return { icon: <LifeBuoy size={16} />, iconClass: styles.iconGreen, label: 'Support', href: '/institution/help?tab=tickets', cta: 'Open Support Tickets' };
    case 'announcement':
      return { icon: <Mail size={16} />, iconClass: styles.iconBlue, label: 'Announcement', href: '/institution/announcements', cta: 'View Announcements' };
    case 'billing':
      return { icon: <CreditCard size={16} />, iconClass: styles.iconAmber, label: 'Billing', href: '/institution/billing', cta: 'Open Billing & Plan' };
    case 'environment':
      return { icon: <Cpu size={16} />, iconClass: styles.iconPurple, label: 'Environment', href: '/institution/environments', cta: 'View Environments' };
    case 'session_reminder':
    case 'session_scheduled':
    case 'session_started':
    case 'session_ended':
    case 'catchup_available':
      return { icon: <Calendar size={16} />, iconClass: styles.iconBlue, label: 'Session', href: '/institution/sessions', cta: 'Open Sessions' };
    case 'security':
      return { icon: <ShieldCheck size={16} />, iconClass: styles.iconRose, label: 'Security', href: '/institution/security', cta: 'Open Security' };
    default:
      return { icon: <Bell size={16} />, iconClass: styles.iconPurple, label: 'Alert' };
  }
}

export default function InstitutionNotificationsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const user = useAuthStore(s => s.user);
  const [activeTab, setActiveTab] = useState<'inbox' | 'preferences'>('inbox');

  // Filter / UI state
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<'all' | 'unread' | 'read'>('all');
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [sendingTest, setSendingTest] = useState(false);

  // Alert preferences local draft state
  const [draftPrefs, setDraftPrefs] = useState<InAppAlertPreferences | null>(null);
  const [savingPrefs, setSavingPrefs] = useState(false);

  const {
    data: notifData,
    isLoading: loading,
    isFetching: refreshing,
    error: notifQueryError,
    refetch: refetchNotifs,
  } = useQuery({
    queryKey: ['institution', 'notifications', { filter, typeFilter, search: search.trim(), page }],
    queryFn: () =>
      notificationService.list({
        filter,
        type: typeFilter !== 'all' ? typeFilter : undefined,
        q: search.trim() || undefined,
        page,
        per_page: 20,
      }),
    staleTime: 60 * 1000,
  });

  const rows: NotificationRow[] = notifData?.notifications || [];
  const unread = notifData?.unread || 0;
  const total = notifData?.total ?? rows.length;
  const pages = notifData?.pages ?? 1;
  const typeCounts: Record<string, number> = notifData?.type_counts || {};
  const loadError = notifQueryError
    ? ((notifQueryError as { response?: { data?: { error?: string } }; message?: string })?.response?.data?.error ||
      (notifQueryError as Error)?.message ||
      'Could not load notifications.')
    : '';

  const {
    data: prefsData,
    isLoading: loadingPrefs,
    error: prefsQueryError,
    refetch: refetchPrefs,
  } = useQuery({
    queryKey: ['institution', 'notifications', 'prefs'],
    queryFn: () => institutionService.getInAppAlertPreferences(),
    staleTime: 60 * 1000,
  });

  const savedPrefs: InAppAlertPreferences = prefsData?.preferences || DEFAULT_ALERT_PREFS;
  const prefs: InAppAlertPreferences = draftPrefs || savedPrefs;
  const prefsDirty = JSON.stringify(prefs) !== JSON.stringify(savedPrefs);
  const activePrefCount = Object.values(prefs).filter(Boolean).length;

  const setPrefs = (updater: (prev: InAppAlertPreferences) => InAppAlertPreferences) => {
    setDraftPrefs(prev => updater(prev || savedPrefs));
  };

  const sendTest = async () => {
    setSendingTest(true);
    try {
      await institutionService.sendTestNotification('in_app', user?.email || '');
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('nexlab:notifications-updated', { detail: { refresh: true } }));
      }
      setActiveTab('inbox');
      setFilter('all');
      setTypeFilter('all');
      setPage(1);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications'] });
      toast.success('Test notification added to your inbox and header bell.');
    } catch (error) {
      const e = error as { response?: { data?: { error?: string } }; message?: string };
      toast.error(e.response?.data?.error || e.message || 'Could not create a test notification.');
    } finally {
      setSendingTest(false);
    }
  };

  const toggleRead = async (row: NotificationRow) => {
    try {
      if (row.is_read) {
        await notificationService.markUnread(row.id);
      } else {
        await notificationService.markRead(row.id);
      }
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications'] });
    } catch {
      toast.error('Could not update notification status.');
    }
  };

  const deleteOne = async (id: string) => {
    try {
      await notificationService.deleteNotification(id);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications'] });
      toast.success('Notification deleted.');
    } catch {
      toast.error('Could not delete notification.');
    }
  };

  const markAllRead = async () => {
    try {
      await notificationService.markAllRead();
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications'] });
      toast.success('All notifications marked as read.');
    } catch {
      toast.error('Could not mark notifications as read.');
    }
  };

  const handleSavePrefs = async () => {
    setSavingPrefs(true);
    try {
      await institutionService.updateInAppAlertPreferences(prefs);
      setDraftPrefs(null);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications', 'prefs'] });
      toast.success('In-app alert preferences saved.');
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not save preferences.');
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleResetPrefs = async () => {
    setSavingPrefs(true);
    try {
      await institutionService.resetInAppAlertPreferences();
      setDraftPrefs(null);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications', 'prefs'] });
      toast.success('Alert preferences reset to defaults.');
    } catch {
      toast.error('Could not reset preferences.');
    } finally {
      setSavingPrefs(false);
    }
  };

  const getCategoryCount = (catId: string): number => {
    if (catId === 'all') return Object.values(typeCounts).reduce((a, b) => a + b, 0);
    if (catId === 'sessions') {
      return (
        (typeCounts.session_reminder || 0) +
        (typeCounts.session_scheduled || 0) +
        (typeCounts.session_started || 0) +
        (typeCounts.session_ended || 0) +
        (typeCounts.catchup_available || 0)
      );
    }
    return typeCounts[catId] || 0;
  };

  return (
    <InstitutionShell
      activePage="Notifications"
      title="Notifications"
      subtitle="Track campus alerts, filter by category, and control which in-app notifications are delivered to your admin team."
    >
      <div className={styles.pageContainer}>
        {/* Tab Bar */}
        <div className={styles.tabsRow} role="tablist" aria-label="Notification sections">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'inbox'}
            className={`${styles.tabBtn} ${activeTab === 'inbox' ? styles.tabBtnActive : ''}`}
            onClick={() => setActiveTab('inbox')}
          >
            <Bell size={15} />
            <span>Inbox</span>
            {unread > 0 && <span className={styles.tabBadge}>{unread}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'preferences'}
            className={`${styles.tabBtn} ${activeTab === 'preferences' ? styles.tabBtnActive : ''}`}
            onClick={() => setActiveTab('preferences')}
          >
            <Sliders size={15} />
            <span>Alert Preferences</span>
            <span className={styles.tabBadge}>{activePrefCount}/6</span>
          </button>
        </div>

        <div className={styles.pageGrid}>
          {activeTab === 'inbox' ? (
            <section className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.titleGroup}>
                  <h2 className={styles.cardTitle}>In-app notification inbox</h2>
                  <p className={styles.cardSubtitle}>
                    {unread} unread · {total} matching notices
                  </p>
                </div>
                <div className={styles.headerRow}>
                  <button
                    type="button"
                    aria-label="Refresh notifications"
                    className={styles.actionBtn}
                    onClick={() => void refetchNotifs()}
                    disabled={refreshing}
                  >
                    <RefreshCw size={13} className={refreshing ? 'animate-spin' : undefined} /> Refresh
                  </button>
                  {unread > 0 && (
                    <button type="button" className={styles.primaryBtn} onClick={() => void markAllRead()}>
                      <CheckCheck size={13} /> Mark all read
                    </button>
                  )}
                  {rows.some(r => r.is_read) && (
                    <button
                      type="button"
                      className={styles.actionBtn}
                      onClick={async () => {
                        try {
                          await notificationService.clearRead();
                          setPage(1);
                          await queryClient.invalidateQueries({ queryKey: ['institution', 'notifications'] });
                          toast.success('Cleared read notifications.');
                        } catch {
                          toast.error('Could not clear read notifications.');
                        }
                      }}
                    >
                      Clear read
                    </button>
                  )}
                </div>
              </div>

              {/* Status pills + Search */}
              <div className={styles.toolbarRow}>
                <div className={styles.pillsGroup}>
                  {(['all', 'unread', 'read'] as const).map(f => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => { setFilter(f); setPage(1); }}
                      className={`${styles.pill} ${filter === f ? styles.pillActive : ''}`}
                      style={{ textTransform: 'capitalize' }}
                    >
                      {f}{f === 'unread' && unread > 0 ? ` (${unread})` : ''}
                    </button>
                  ))}
                </div>
                <div className={styles.searchWrap}>
                  <Search size={14} className={styles.searchIcon} />
                  <input
                    type="text"
                    value={search}
                    onChange={e => { setSearch(e.target.value); setPage(1); }}
                    placeholder="Search notices..."
                    aria-label="Search notifications"
                    className={styles.searchInput}
                  />
                </div>
              </div>

              {/* Category filter pills */}
              <div className={styles.categoryRow}>
                {CATEGORY_FILTERS.map(cat => {
                  const cnt = getCategoryCount(cat.id);
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => { setTypeFilter(cat.id); setPage(1); }}
                      className={`${styles.pill} ${typeFilter === cat.id ? styles.pillActive : ''}`}
                    >
                      {cat.label}{cnt > 0 ? ` (${cnt})` : ''}
                    </button>
                  );
                })}
              </div>

              {loadError && (
                <div style={{ marginBottom: 12 }}>
                  <ErrorRetryBanner message={loadError} onRetry={() => void refetchNotifs()} />
                </div>
              )}

              {loading ? (
                <div className={styles.recentNotifList}>
                  <SkeletonBlock width="100%" height="68px" borderRadius="12px" />
                  <SkeletonBlock width="100%" height="68px" borderRadius="12px" />
                  <SkeletonBlock width="100%" height="68px" borderRadius="12px" />
                </div>
              ) : rows.length === 0 ? (
                <div style={{ padding: '44px 18px', borderRadius: 14, border: '1px dashed #ddd6e8', background: '#faf9fc', textAlign: 'center' }}>
                  <Bell size={28} color="#a99fba" style={{ margin: '0 auto 10px' }} />
                  <p style={{ margin: '0 0 4px', color: '#494156', fontSize: 14, fontWeight: 700 }}>No notifications found</p>
                  <p style={{ margin: 0, color: '#475569', fontSize: 12.5 }}>
                    {search || filter !== 'all' || typeFilter !== 'all'
                      ? 'Try clearing your active filter or search term.'
                      : 'Support replies, environment decisions, billing updates, and announcements will appear here.'}
                  </p>
                </div>
              ) : (
                <>
                  <div className={styles.recentNotifList}>
                    {rows.map(row => {
                      const isExpanded = expandedId === row.id;
                      const meta = getNotifMeta(row.type);
                      return (
                        <article
                          key={row.id}
                          className={`${styles.recentNotifItem} ${!row.is_read ? styles.recentNotifItemUnread : ''}`}
                        >
                          <span className={`${styles.recentNotifIconBox} ${meta.iconClass}`}>
                            {meta.icon}
                          </span>
                          <div
                            className={styles.recentNotifContent}
                            onClick={() => setExpandedId(isExpanded ? null : row.id)}
                          >
                            <div className={styles.notifTopRow}>
                              <h3 className={styles.recentNotifTitle}>{row.title}</h3>
                              <span className={styles.typeTag}>{meta.label}</span>
                              <time className={styles.recentNotifTime}>{relativeTime(row.created_at)}</time>
                            </div>
                            <p className={`${styles.recentNotifMsg} ${isExpanded ? styles.recentNotifMsgExpanded : ''}`}>
                              {row.message}
                            </p>
                            {meta.href && meta.cta && (
                              <button
                                type="button"
                                className={styles.deepLinkBtn}
                                onClick={e => {
                                  e.stopPropagation();
                                  router.push(meta.href!);
                                }}
                              >
                                <span>{meta.cta}</span>
                                <ArrowUpRight size={12} />
                              </button>
                            )}
                          </div>
                          <div className={styles.itemActions}>
                            <button
                              type="button"
                              aria-label={row.is_read ? `Mark ${row.title} unread` : `Mark ${row.title} read`}
                              title={row.is_read ? 'Mark as unread' : 'Mark as read'}
                              onClick={() => void toggleRead(row)}
                              className={styles.iconActionBtn}
                            >
                              {row.is_read ? <MailOpen size={14} /> : <Check size={15} />}
                            </button>
                            <button
                              type="button"
                              aria-label={`Delete ${row.title}`}
                              title="Delete notification"
                              onClick={() => void deleteOne(row.id)}
                              className={styles.iconActionBtn}
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>

                  {pages > 1 && (
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 14, paddingTop: 12, borderTop: '1px solid #f1f5f9', fontSize: 12.5, color: '#64748b' }}>
                      <span>Page {page} of {pages}</span>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <button type="button" disabled={page <= 1} onClick={() => setPage(p => Math.max(1, p - 1))} className={styles.actionBtn}>
                          Previous
                        </button>
                        <button type="button" disabled={page >= pages} onClick={() => setPage(p => Math.min(pages, p + 1))} className={styles.actionBtn}>
                          Next
                        </button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </section>
          ) : (
            <section className={styles.sectionCard}>
              <div className={styles.cardHeader}>
                <div className={styles.titleGroup}>
                  <h2 className={styles.cardTitle}>In-App Alert Routing Preferences</h2>
                  <p className={styles.cardSubtitle}>
                    Choose which event categories generate in-app notifications for your institution&apos;s administrators.
                  </p>
                </div>
                <div className={styles.headerRow}>
                  <button type="button" className={styles.actionBtn} onClick={() => void handleResetPrefs()} disabled={savingPrefs}>
                    <RotateCcw size={13} /> Reset Defaults
                  </button>
                  <button type="button" className={styles.primaryBtn} onClick={() => void handleSavePrefs()} disabled={savingPrefs || !prefsDirty}>
                    {savingPrefs ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
                    <span>{prefsDirty ? 'Save Preferences' : 'Saved'}</span>
                  </button>
                </div>
              </div>

              {prefsQueryError && (
                <div style={{ marginBottom: 12 }}>
                  <ErrorRetryBanner
                    message="Could not load alert preferences. Please try again."
                    onRetry={() => void refetchPrefs()}
                  />
                </div>
              )}

              {loadingPrefs ? (
                <div className={styles.prefList}>
                  <SkeletonBlock width="100%" height="56px" borderRadius="10px" />
                  <SkeletonBlock width="100%" height="56px" borderRadius="10px" />
                </div>
              ) : (
                <div className={styles.prefList}>
                  {PREF_ITEMS.map(item => {
                    const enabled = Boolean(prefs[item.key]);
                    return (
                      <div key={item.key} className={styles.prefRow}>
                        <div className={styles.prefInfo}>
                          <span className={styles.prefTitle}>{item.title}</span>
                          <span className={styles.prefDesc}>{item.desc}</span>
                        </div>
                        <button
                          type="button"
                          role="switch"
                          aria-checked={enabled}
                          aria-label={item.title}
                          className={`${styles.switchBtn} ${enabled ? styles.switchBtnOn : ''}`}
                          onClick={() => setPrefs(prev => ({ ...prev, [item.key]: !prev[item.key] }))}
                        >
                          <span className={styles.switchKnob} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          <aside className={styles.rightColumn}>
            <section className={styles.sectionCard}>
              <div className={styles.cardHeader} style={{ marginBottom: 12 }}>
                <div className={styles.titleGroup}>
                  <h2 className={styles.cardTitle}>Test the in-app bell</h2>
                  <p className={styles.cardSubtitle}>Creates one test notice for your account.</p>
                </div>
              </div>
              <button type="button" className={styles.sendTestBtn} onClick={() => void sendTest()} disabled={sendingTest}>
                {sendingTest ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                <span>Send test notification</span>
              </button>
            </section>

            <section className={styles.sectionCard}>
              <h2 className={styles.cardTitle} style={{ marginBottom: 10 }}>Inbox Summary</h2>
              <div className={styles.summaryRow}>
                <span style={{ color: '#64748b' }}>Unread Notices</span>
                <strong style={{ color: '#6d28d9' }}>{unread}</strong>
              </div>
              <div className={styles.summaryRow}>
                <span style={{ color: '#64748b' }}>Support Notices</span>
                <strong style={{ color: '#0f172a' }}>{typeCounts.support || 0}</strong>
              </div>
              <div className={styles.summaryRow}>
                <span style={{ color: '#64748b' }}>Active Alert Rules</span>
                <strong style={{ color: '#15803d' }}>{activePrefCount} of 6</strong>
              </div>
            </section>

            <section className={styles.sectionCard}>
              <h2 className={styles.cardTitle} style={{ marginBottom: 12 }}>Delivery channels</h2>
              <div className={styles.channelsGrid}>
                <div className={styles.channelCard}>
                  <div className={styles.channelTopRow}>
                    <span className={styles.channelIconBox}><Bell size={15} /></span>
                    <span className={styles.channelTitle}>In-app bell</span>
                    <span className={styles.channelCheckBadge}>ACTIVE</span>
                  </div>
                  <p className={styles.channelDesc}>Real-time delivery to your header bell and this inbox, filtered by your Alert Preferences.</p>
                </div>
                <div className={styles.channelCard}>
                  <div className={styles.channelTopRow}>
                    <span className={styles.channelIconBox}><Mail size={15} /></span>
                    <span className={styles.channelTitle}>Email / SMS / Push</span>
                    <span className={styles.channelMutedBadge}>NOT CONNECTED</span>
                  </div>
                  <p className={styles.channelDesc}>
                    <CircleAlert size={13} style={{ verticalAlign: -2, marginRight: 4 }} />
                    External SMTP/SMS gateways are not configured on this deployment.
                  </p>
                </div>
              </div>
            </section>
          </aside>
        </div>
      </div>
    </InstitutionShell>
  );
}
