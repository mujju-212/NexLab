'use client';

import { useCallback, useEffect, useState, useMemo, useRef } from 'react';
import StudentShell from '@/components/layout/StudentShell';
import AttachmentPreview from '@/components/announcements/AttachmentPreview';
import { studentService } from '@/services/student.service';
import { getGlobalSocket } from '@/lib/socket';
import {
  Megaphone, Check, CheckCheck, ThumbsUp, Paperclip,
  Loader2, Search, Pin, AlertCircle, AlertTriangle, Flame, Eye, X, Users
} from 'lucide-react';
import { toast } from '@/components/ui/toast';
import styles from './page.module.css';
import { getAvatarInitials } from '@/lib/name-utils';

interface Announcement {
  id: string;
  title: string;
  message: string;
  priority: 'normal' | 'important' | 'urgent';
  category?: string | null;
  source?: 'platform' | 'institution' | 'class';
  scope?: 'platform' | 'institution' | 'class';
  author_name?: string | null;
  author_role?: string | null;
  audience_label?: string | null;
  is_pinned?: boolean;
  attachment_name?: string | null;
  attachment_url?: string | null;
  attachment_size?: string | null;
  sent_at?: string | null;
  created_at?: string | null;
  likes_count: number;
  is_read: boolean;
  is_liked: boolean;
}

type FilterKey = 'all' | 'unread' | 'important' | 'exam' | 'schedule' | 'event';
type SourceKey = 'all' | 'platform' | 'institution' | 'instructor';

export default function StudentAnnouncementsPage() {
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [markingAll, setMarkingAll] = useState(false);

  const [filter, setFilter] = useState<FilterKey>('all');
  const [sourceFilter, setSourceFilter] = useState<SourceKey>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedNotice, setSelectedNotice] = useState<Announcement | null>(null);

  const loadData = useCallback(async () => {
    setLoadError(null);
    try {
      const res = await studentService.getAnnouncements();
      setAnnouncements(res.announcements || []);
      setUnreadCount(res.unread_count || 0);
    } catch (e) {
      const err = e as { response?: { data?: { error?: string } }; message?: string };
      setLoadError(err?.response?.data?.error || err?.message || 'Unable to load announcements.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();

    const socket = getGlobalSocket();
    if (socket) {
      const handleNew = (data: any) => {
        toast.info(`New Announcement: ${data?.title || 'Update received'}`);
        void loadData();
      };
      socket.on('new_announcement', handleNew);
      return () => {
        socket.off('new_announcement', handleNew);
      };
    }
  }, [loadData]);

  // Close modal on Escape
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && selectedNotice) setSelectedNotice(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedNotice]);

  const inFlightReadRef = useRef<Set<string>>(new Set());

  const handleMarkRead = async (id: string) => {
    const previous = announcements.find(a => a.id === id);
    if (!previous || previous.is_read || inFlightReadRef.current.has(id)) return;
    inFlightReadRef.current.add(id);
    setAnnouncements(prev => prev.map(a => a.id === id ? { ...a, is_read: true } : a));
    setSelectedNotice(prev => prev && prev.id === id ? { ...prev, is_read: true } : prev);
    setUnreadCount(prev => Math.max(0, prev - 1));
    try {
      await studentService.markAnnouncementRead(id);
    } catch {
      setAnnouncements(prev => prev.map(a => a.id === id ? { ...a, is_read: false } : a));
      setSelectedNotice(prev => prev && prev.id === id ? { ...prev, is_read: false } : prev);
      setUnreadCount(prev => prev + 1);
      toast.error('Could not mark this announcement as read.');
    } finally {
      inFlightReadRef.current.delete(id);
    }
  };

  const handleMarkAllRead = async () => {
    if (unreadCount === 0 || markingAll) return;
    setMarkingAll(true);
    try {
      await studentService.markAllAnnouncementsRead();
      setAnnouncements(prev => prev.map(a => ({ ...a, is_read: true })));
      setUnreadCount(0);
      toast.success('All announcements marked as read.');
    } catch {
      toast.error('Could not mark all announcements as read.');
    } finally {
      setMarkingAll(false);
    }
  };

  const handleToggleLike = async (id: string) => {
    const previous = announcements.find(a => a.id === id);
    if (!previous) return;
    const nextLiked = !previous.is_liked;
    const nextLikes = nextLiked ? previous.likes_count + 1 : Math.max(0, previous.likes_count - 1);
    setAnnouncements(prev => prev.map(a => a.id === id ? { ...a, is_liked: nextLiked, likes_count: nextLikes } : a));
    setSelectedNotice(prev => prev && prev.id === id ? { ...prev, is_liked: nextLiked, likes_count: nextLikes } : prev);
    try {
      const result = await studentService.toggleAnnouncementLike(id);
      setAnnouncements(prev => prev.map(a => a.id === id ? { ...a, is_liked: result.liked, likes_count: result.likes_count } : a));
      setSelectedNotice(prev => prev && prev.id === id ? { ...prev, is_liked: result.liked, likes_count: result.likes_count } : prev);
    } catch {
      setAnnouncements(prev => prev.map(a => a.id === id ? { ...a, is_liked: previous.is_liked, likes_count: previous.likes_count } : a));
      setSelectedNotice(prev => prev && prev.id === id ? { ...prev, is_liked: previous.is_liked, likes_count: previous.likes_count } : prev);
      toast.error('Could not update the announcement like.');
    }
  };

  const openNotice = (ann: Announcement) => {
    setSelectedNotice(ann);
    if (!ann.is_read) void handleMarkRead(ann.id);
  };

  const filtered = useMemo(() => {
    return announcements.filter(a => {
      const cat = (a.category || 'general').toLowerCase();
      const role = (a.author_role || '').toLowerCase();
      if (filter === 'unread' && a.is_read) return false;
      if (filter === 'important' && a.priority !== 'important' && a.priority !== 'urgent') return false;
      if (filter === 'exam' && cat !== 'exam') return false;
      if (filter === 'schedule' && cat !== 'schedule' && cat !== 'cancellation') return false;
      if (filter === 'event' && cat !== 'event') return false;

      const isPlatform = a.source === 'platform' || a.scope === 'platform' || role === 'platform_admin';
      if (sourceFilter === 'platform' && !isPlatform) return false;
      if (sourceFilter === 'instructor' && role !== 'instructor') return false;
      if (sourceFilter === 'institution' && (role === 'instructor' || isPlatform)) return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hit =
          (a.title || '').toLowerCase().includes(q) ||
          (a.message || '').toLowerCase().includes(q) ||
          (a.author_name || '').toLowerCase().includes(q) ||
          (a.audience_label || '').toLowerCase().includes(q);
        if (!hit) return false;
      }
      return true;
    });
  }, [announcements, filter, sourceFilter, searchQuery]);

  return (
    <StudentShell activePage="Announcements">
      <div className={styles.container}>
        <div className={styles.headerRow}>
          <div>
            <h1 className={styles.headerTitle}>Campus & Lab Announcements</h1>
            <p className={styles.headerSub}>
              {unreadCount > 0 ? `You have ${unreadCount} unread announcement${unreadCount === 1 ? '' : 's'}` : 'You are all caught up!'}
            </p>
          </div>

          {unreadCount > 0 && (
            <button
              type="button"
              className={styles.markAllBtn}
              disabled={markingAll}
              onClick={() => void handleMarkAllRead()}
            >
              {markingAll ? <Loader2 size={14} className="animate-spin" /> : <CheckCheck size={14} />}
              Mark All Read
            </button>
          )}
        </div>

        {/* Search + Source Filter + Category Chips */}
        <div className={styles.controlsBar}>
          <div className={styles.searchWrap}>
            <Search size={15} color="#9ca3af" />
            <input
              type="text"
              className={styles.searchInput}
              placeholder="Search announcements, authors, or topics..."
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
            />
          </div>

          <div className={styles.sourceGroup}>
            {([
              { id: 'all', label: 'All Sources' },
              { id: 'platform', label: 'Platform' },
              { id: 'institution', label: 'Institution' },
              { id: 'instructor', label: 'Instructors' },
            ] as const).map(s => (
              <button
                key={s.id}
                type="button"
                className={`${styles.sourceBtn} ${sourceFilter === s.id ? styles.sourceBtnActive : ''}`}
                onClick={() => setSourceFilter(s.id)}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <div className={styles.filterChips}>
          {([
            { id: 'all', label: `All (${announcements.length})` },
            { id: 'unread', label: `Unread (${unreadCount})` },
            { id: 'important', label: 'Important' },
            { id: 'exam', label: 'Exams' },
            { id: 'schedule', label: 'Schedules' },
            { id: 'event', label: 'Events' },
          ] as const).map(chip => (
            <button
              key={chip.id}
              type="button"
              className={`${styles.filterChip} ${filter === chip.id ? styles.filterChipActive : ''}`}
              onClick={() => setFilter(chip.id)}
            >
              {chip.label}
            </button>
          ))}
        </div>

        {loadError && (
          <div role="alert" className={styles.errorBanner}>
            <span><AlertCircle size={16} /> {loadError}</span>
            <button type="button" className={styles.retryBtn} onClick={() => { setLoading(true); void loadData(); }}>
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div style={{ textAlign: 'center', padding: '60px 20px', color: '#6b7280' }}>
            <Loader2 size={24} className="animate-spin" style={{ margin: '0 auto 12px' }} />
            <p style={{ margin: 0, fontSize: 14 }}>Loading your announcements...</p>
          </div>
        ) : filtered.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '60px 20px', background: '#fff', borderRadius: 16, border: '1px solid #ede8f5' }}>
            <Megaphone size={32} color="#9ca3af" style={{ margin: '0 auto 12px' }} />
            <h3 style={{ margin: '0 0 6px', fontSize: 16, fontWeight: 700, color: '#111827' }}>No announcements found</h3>
            <p style={{ margin: 0, fontSize: 13, color: '#6b7280' }}>
              {searchQuery ? 'Try adjusting your search query or filters.' : 'There are currently no notices matching this filter.'}
            </p>
          </div>
        ) : (
          <div className={styles.announcementsList}>
            {filtered.map(ann => {
              const dateStr = ann.sent_at || ann.created_at;
              const formattedDate = dateStr
                ? new Date(dateStr).toLocaleDateString('en-IN', {
                    day: 'numeric', month: 'short', year: 'numeric',
                    hour: '2-digit', minute: '2-digit',
                  })
                : 'Recent';
              const roleLabel = (ann.author_role || 'admin').replace(/_/g, ' ');
              const catLabel = ann.category
                ? ann.category.charAt(0).toUpperCase() + ann.category.slice(1)
                : 'General';

              return (
                <article
                  key={ann.id}
                  className={`${styles.announcementCard} ${!ann.is_read ? styles.announcementCardUnread : ''}`}
                >
                  {!ann.is_read && <div className={styles.unreadDot} title="Unread" />}

                  <div className={styles.cardTopRow}>
                    <div className={styles.authorMeta}>
                      <div className={styles.authorAvatar}>
                        {getAvatarInitials(ann.author_name, 'NL')}
                      </div>
                      <div>
                        <p className={styles.authorName}>{ann.author_name || 'NexLab Admin'}</p>
                        <p className={styles.sentTime}>{formattedDate} • {roleLabel}</p>
                      </div>
                    </div>

                    <div className={styles.badgeRow}>
                      {(ann.source === 'platform' || ann.scope === 'platform' || ann.author_role === 'platform_admin') ? (
                        <span className={styles.priorityBadge} style={{ background: '#ede9fe', color: '#6d28d9', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <Megaphone size={10} /> Platform
                        </span>
                      ) : (ann.source === 'institution' || ann.scope === 'institution' || ann.author_role === 'institution_admin') ? (
                        <span className={styles.priorityBadge} style={{ background: '#eff6ff', color: '#1d4ed8' }}>
                          Institution
                        </span>
                      ) : (
                        <span className={styles.priorityBadge} style={{ background: '#f0fdf4', color: '#15803d' }}>
                          Class
                        </span>
                      )}
                      {ann.is_pinned && (
                        <span className={`${styles.priorityBadge} ${styles.pinBadge}`}>
                          <Pin size={10} /> Pinned
                        </span>
                      )}
                      {ann.priority === 'urgent' && (
                        <span className={`${styles.priorityBadge} ${styles.priorityUrgent}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <Flame size={10} /> Urgent
                        </span>
                      )}
                      {ann.priority === 'important' && (
                        <span className={`${styles.priorityBadge} ${styles.priorityImportant}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <AlertTriangle size={10} /> Important
                        </span>
                      )}
                      {catLabel.toLowerCase() !== 'platform' && (
                        <span className={`${styles.priorityBadge} ${styles.priorityNormal}`}>
                          {catLabel}
                        </span>
                      )}
                    </div>
                  </div>

                  <h3 className={styles.cardTitle}>{ann.title}</h3>
                  <p className={styles.cardMessage}>{ann.message}</p>

                  {ann.attachment_name && ann.attachment_url && (
                    <AttachmentPreview
                      name={ann.attachment_name}
                      url={ann.attachment_url}
                      size={ann.attachment_size}
                      compact
                    />
                  )}

                  <div className={styles.cardBottomRow}>
                    <div className={styles.bottomActions}>
                      <button
                        type="button"
                        className={`${styles.actionBtn} ${ann.is_liked ? styles.actionBtnLiked : ''}`}
                        onClick={() => void handleToggleLike(ann.id)}
                      >
                        <ThumbsUp size={13} fill={ann.is_liked ? '#dc2626' : 'none'} />
                        <span>{ann.likes_count > 0 ? ann.likes_count : 'Like'}</span>
                      </button>

                      <button
                        type="button"
                        className={`${styles.actionBtn} ${ann.is_read ? styles.actionBtnActive : ''}`}
                        onClick={() => void handleMarkRead(ann.id)}
                      >
                        <Check size={13} />
                        <span>{ann.is_read ? 'Read' : 'Mark as Read'}</span>
                      </button>

                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={() => openNotice(ann)}
                      >
                        <Eye size={13} />
                        <span>View Details</span>
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Announcement Detail Modal */}
      {selectedNotice && (
        <div
          className={styles.modalBackdrop}
          onClick={() => setSelectedNotice(null)}
          role="dialog"
          aria-modal="true"
          aria-label="Announcement details"
        >
          <div className={styles.modalCard} onClick={e => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2 className={styles.modalTitle}>{selectedNotice.title}</h2>
                <p className={styles.sentTime} style={{ marginTop: 6 }}>
                  {selectedNotice.author_name || 'NexLab Admin'} • {(selectedNotice.author_role || 'admin').replace(/_/g, ' ')}
                  {selectedNotice.sent_at || selectedNotice.created_at
                    ? ` • ${new Date(selectedNotice.sent_at || selectedNotice.created_at || '').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })}`
                    : ''}
                </p>
              </div>
              <button
                type="button"
                className={styles.closeModalBtn}
                onClick={() => setSelectedNotice(null)}
                aria-label="Close modal"
              >
                <X size={18} />
              </button>
            </div>

            <div className={styles.modalMetaStrip}>
              <div className={styles.badgeRow} style={{ flexWrap: 'wrap' }}>
                {selectedNotice.is_pinned && (
                  <span className={`${styles.priorityBadge} ${styles.pinBadge}`}><Pin size={10} /> Pinned</span>
                )}
                {selectedNotice.priority === 'urgent' && (
                  <span className={`${styles.priorityBadge} ${styles.priorityUrgent}`}><Flame size={10} /> Urgent</span>
                )}
                {selectedNotice.priority === 'important' && (
                  <span className={`${styles.priorityBadge} ${styles.priorityImportant}`}><AlertTriangle size={10} /> Important</span>
                )}
                {selectedNotice.category && (
                  <span className={`${styles.priorityBadge} ${styles.priorityNormal}`}>
                    {selectedNotice.category.charAt(0).toUpperCase() + selectedNotice.category.slice(1)}
                  </span>
                )}
                {selectedNotice.audience_label && (
                  <span className={`${styles.priorityBadge} ${styles.priorityNormal}`}>
                    <Users size={11} /> {selectedNotice.audience_label}
                  </span>
                )}
              </div>
            </div>

            <div className={styles.modalContentWrap}>
              <p className={styles.modalBody}>{selectedNotice.message}</p>

              {selectedNotice.attachment_name && selectedNotice.attachment_url && (
                <div className={styles.modalAttachmentSection}>
                  <p style={{ fontSize: 12, fontWeight: 700, color: '#374151', margin: '0 0 8px', display: 'flex', alignItems: 'center', gap: 5 }}>
                    <Paperclip size={13} /> Attachment
                  </p>
                  <AttachmentPreview
                    name={selectedNotice.attachment_name}
                    url={selectedNotice.attachment_url}
                    size={selectedNotice.attachment_size}
                  />
                </div>
              )}
            </div>

            <div className={styles.modalFooter}>
              <div className={styles.bottomActions}>
                <button
                  type="button"
                  className={`${styles.actionBtn} ${selectedNotice.is_liked ? styles.actionBtnLiked : ''}`}
                  onClick={() => void handleToggleLike(selectedNotice.id)}
                >
                  <ThumbsUp size={13} fill={selectedNotice.is_liked ? '#dc2626' : 'none'} />
                  <span>{selectedNotice.likes_count > 0 ? selectedNotice.likes_count : 'Like'}</span>
                </button>
                <span className={`${styles.actionBtn} ${selectedNotice.is_read ? styles.actionBtnActive : ''}`} style={{ cursor: 'default' }}>
                  <Check size={13} /> {selectedNotice.is_read ? 'Read' : 'Marking…'}
                </span>
              </div>
              <button
                type="button"
                className={styles.closeActionBtn}
                onClick={() => setSelectedNotice(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </StudentShell>
  );
}
