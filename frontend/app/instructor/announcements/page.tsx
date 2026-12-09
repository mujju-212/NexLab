'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle, AlertTriangle, Bell, Check, Clock, FileText, Flame, Loader2, Megaphone,
  MessageSquareText, Paperclip, Pencil, Pin, RefreshCw, Search,
  Send, ThumbsUp, Trash2, Users, X
} from 'lucide-react';
import InstructorShell from '@/components/layout/InstructorShell';
import AttachmentPreview, {
  ACCEPTED_ANNOUNCEMENT_FILES,
  MAX_ANNOUNCEMENT_FILE_MB,
} from '@/components/announcements/AttachmentPreview';
import { confirmDialog } from '@/components/ui/confirm';
import { getGlobalSocket } from '@/lib/socket';
import { experienceService } from '@/services/experience.service';
import styles from './announcements.module.css';

type Recipient = {
  section_subject_id: string;
  subject_name: string;
  section_name: string;
  student_count: number;
};

type Notice = {
  id: string;
  title: string;
  message: string;
  author_name?: string;
  author_role?: string;
  priority?: 'normal' | 'important' | 'urgent';
  category?: 'general' | 'cancellation' | 'schedule' | 'exam' | 'event' | 'platform';
  source?: 'platform' | 'institution' | 'class';
  scope?: 'platform' | 'institution' | 'class';
  status?: 'sent' | 'scheduled' | 'draft';
  is_pinned?: boolean;
  is_mine?: boolean;
  audience_label?: string;
  section_id?: string | null;
  section_subject_id?: string | null;
  attachment_name?: string | null;
  attachment_url?: string | null;
  attachment_size?: string | null;
  send_at?: string | null;
  sent_at?: string | null;
  created_at?: string | null;
  reach_count?: number;
  views_count?: number;
  likes_count?: number;
  is_read?: boolean;
  is_liked?: boolean;
};

function toDatetimeLocalValue(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function InstructorAnnouncementsPage() {
  const [recipients, setRecipients] = useState<Recipient[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);

  // Composer state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingStatus, setEditingStatus] = useState<'sent' | 'scheduled' | 'draft' | null>(null);
  const [target, setTarget] = useState('');
  const [title, setTitle] = useState('');
  const [message, setMessage] = useState('');
  const [priority, setPriority] = useState<'normal' | 'important' | 'urgent'>('normal');
  const [category, setCategory] = useState<'general' | 'cancellation' | 'schedule' | 'exam' | 'event'>('general');
  const [isPinned, setIsPinned] = useState(false);
  const [isScheduled, setIsScheduled] = useState(false);
  const [sendAtLocal, setSendAtLocal] = useState('');
  const [attachment, setAttachment] = useState<{ name: string; url: string; size: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Feed filter state
  const [feedTab, setFeedTab] = useState<'all' | 'institution' | 'mine' | 'drafts'>('all');
  const [searchQuery, setSearchQuery] = useState('');

  // Status state (separate feed error from composer error)
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  const load = useCallback(async (showRefresh = false) => {
    if (showRefresh) setRefreshing(true);
    else setLoading(true);
    setFeedError(null);
    try {
      const [recipientResult, noticeResult] = await Promise.all([
        experienceService.announcementRecipients(),
        experienceService.listInstructorAnnouncements(),
      ]);
      const recs = recipientResult.recipients || [];
      setRecipients(recs);
      setNotices(noticeResult.announcements || []);
      setTarget(current => current || recs[0]?.section_subject_id || '');
    } catch (e) {
      const err = e as { response?: { data?: { error?: string } }; message?: string };
      setFeedError(err.response?.data?.error || err.message || 'Could not load announcements.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Real-time Socket.IO listener for new institution announcements
  useEffect(() => {
    const socket = getGlobalSocket();
    if (!socket) return;
    const handleNew = () => {
      void load(true);
    };
    socket.on('new_announcement', handleNew);
    return () => {
      socket.off('new_announcement', handleNew);
    };
  }, [load]);

  const resetComposer = () => {
    setEditingId(null);
    setEditingStatus(null);
    setTitle('');
    setMessage('');
    setPriority('normal');
    setCategory('general');
    setIsPinned(false);
    setIsScheduled(false);
    setSendAtLocal('');
    setAttachment(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFormError(null);
    if (file.size > MAX_ANNOUNCEMENT_FILE_MB * 1024 * 1024) {
      setFormError(`File exceeds the ${MAX_ANNOUNCEMENT_FILE_MB} MB limit.`);
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    setUploading(true);
    try {
      const res = await experienceService.uploadAnnouncementFile(file);
      setAttachment({ name: res.filename, url: res.url, size: res.size });
    } catch (err) {
      const ex = err as { response?: { data?: { error?: string } }; message?: string };
      setFormError(ex.response?.data?.error || ex.message || 'File upload failed.');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const submitAnnouncement = async (saveAsDraft = false) => {
    setFormError(null);
    setFormSuccess(null);

    if (!editingId && !target) {
      setFormError('Choose an assigned class first.');
      return;
    }
    if (!title.trim()) {
      setFormError('Enter an announcement title.');
      return;
    }
    if (!saveAsDraft && !message.trim()) {
      setFormError('Enter the announcement message.');
      return;
    }

    const statusValue: 'sent' | 'scheduled' | 'draft' =
      editingId && editingStatus === 'sent'
        ? 'sent'
        : saveAsDraft
          ? 'draft'
          : isScheduled
            ? 'scheduled'
            : 'sent';

    let sendAtIso: string | undefined;
    if (statusValue === 'scheduled') {
      if (!sendAtLocal) {
        setFormError('Choose a future date and time for scheduled delivery.');
        return;
      }
      const when = new Date(sendAtLocal);
      if (Number.isNaN(when.getTime()) || when.getTime() <= Date.now()) {
        setFormError('Scheduled delivery must be in the future.');
        return;
      }
      sendAtIso = when.toISOString();
    }

    setSending(true);
    try {
      if (editingId) {
        await experienceService.updateInstructorAnnouncement(editingId, {
          title: title.trim(),
          message: message.trim(),
          priority,
          category,
          is_pinned: isPinned,
          status: statusValue,
          send_at: sendAtIso,
          attachment_name: attachment?.name ?? null,
          attachment_url: attachment?.url ?? null,
          attachment_size: attachment?.size ?? null,
        });
        setFormSuccess(
          statusValue === 'sent' && editingStatus !== 'sent'
            ? 'Announcement published to class.'
            : 'Announcement updated.'
        );
      } else {
        const result = await experienceService.instructorAnnounce({
          section_subject_id: target,
          title: title.trim(),
          message: message.trim(),
          priority,
          category,
          is_pinned: isPinned,
          status: statusValue,
          send_at: sendAtIso,
          attachment_name: attachment?.name,
          attachment_url: attachment?.url,
          attachment_size: attachment?.size,
        });
        if (statusValue === 'draft') {
          setFormSuccess('Saved announcement to Drafts.');
        } else if (statusValue === 'scheduled') {
          setFormSuccess('Scheduled class announcement.');
        } else {
          setFormSuccess(`Announcement sent to ${result.sent_to} enrolled student${result.sent_to === 1 ? '' : 's'}.`);
        }
      }
      resetComposer();
      await load(true);
    } catch (e) {
      const err = e as { response?: { data?: { error?: string } }; message?: string };
      setFormError(err.response?.data?.error || err.message || 'Could not save announcement.');
    } finally {
      setSending(false);
    }
  };

  const startEdit = (notice: Notice) => {
    setFormError(null);
    setFormSuccess(null);
    setEditingId(notice.id);
    setEditingStatus((notice.status as 'sent' | 'scheduled' | 'draft') || 'sent');
    setTitle(notice.title);
    setMessage(notice.message || '');
    setPriority(notice.priority || 'normal');
    setCategory(notice.category === 'platform' ? 'general' : (notice.category || 'general'));
    setIsPinned(Boolean(notice.is_pinned));
    if (notice.status === 'scheduled' && notice.send_at) {
      setIsScheduled(true);
      setSendAtLocal(toDatetimeLocalValue(notice.send_at));
    } else {
      setIsScheduled(false);
      setSendAtLocal('');
    }
    if (notice.attachment_name && notice.attachment_url) {
      setAttachment({
        name: notice.attachment_name,
        url: notice.attachment_url,
        size: notice.attachment_size || 'File',
      });
    } else {
      setAttachment(null);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handlePublishDraft = async (notice: Notice) => {
    setBusyId(notice.id);
    try {
      await experienceService.updateInstructorAnnouncement(notice.id, { status: 'sent' });
      setFormSuccess(`Published "${notice.title}".`);
      await load(true);
    } catch {
      setFeedError('Could not publish draft.');
    } finally {
      setBusyId(null);
    }
  };

  const handleTogglePin = async (notice: Notice) => {
    setBusyId(notice.id);
    try {
      await experienceService.updateInstructorAnnouncement(notice.id, { is_pinned: !notice.is_pinned });
      await load(true);
    } catch {
      setFeedError('Could not update pin status.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (notice: Notice) => {
    if (!(await confirmDialog({
      title: 'Delete class announcement?',
      message: `"${notice.title}" will be permanently removed.`,
      confirmLabel: 'Delete',
      danger: true,
    }))) return;
    setBusyId(notice.id);
    try {
      await experienceService.deleteInstructorAnnouncement(notice.id);
      if (editingId === notice.id) resetComposer();
      await load(true);
    } catch {
      setFeedError('Could not delete announcement.');
    } finally {
      setBusyId(null);
    }
  };

  const markRead = async (notice: Notice) => {
    if (notice.is_read) return;
    try {
      await experienceService.markInstructorAnnouncementRead(notice.id);
      setNotices(items => items.map(item => item.id === notice.id ? { ...item, is_read: true } : item));
    } catch {
      setFeedError('Could not update read status.');
    }
  };

  const toggleLike = async (notice: Notice) => {
    try {
      const result = await experienceService.toggleInstructorAnnouncementLike(notice.id);
      setNotices(items => items.map(item => item.id === notice.id ? { ...item, is_liked: result.liked, likes_count: result.likes_count } : item));
    } catch {
      setFeedError('Could not update like.');
    }
  };

  const selected = recipients.find(item => item.section_subject_id === target);
  const unread = notices.filter(item => !item.is_read && item.status === 'sent').length;
  const draftsCount = notices.filter(item => item.is_mine && (item.status === 'draft' || item.status === 'scheduled')).length;

  const filteredNotices = useMemo(() => {
    return notices.filter(n => {
      if (feedTab === 'institution' && n.is_mine) return false;
      if (feedTab === 'mine' && !n.is_mine) return false;
      if (feedTab === 'drafts' && !(n.is_mine && (n.status === 'draft' || n.status === 'scheduled'))) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hit =
          (n.title || '').toLowerCase().includes(q) ||
          (n.message || '').toLowerCase().includes(q) ||
          (n.audience_label || '').toLowerCase().includes(q);
        if (!hit) return false;
      }
      return true;
    });
  }, [notices, feedTab, searchQuery]);

  return (
    <InstructorShell
      activePage="Announcements"
      title="Announcements"
      subtitle="Communicate with your assigned classes, attach files or media, draft or schedule updates, and follow institution-wide notices."
    >
      <div className={styles.layout}>
        {/* Left: Composer Card */}
        <section className={styles.card} aria-labelledby="compose-announcement-title">
          <div className={styles.cardHeader}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className={styles.iconBadge}><Megaphone size={20} /></span>
              <div>
                <h2 id="compose-announcement-title" className={styles.cardTitle}>
                  {editingId ? 'Edit Announcement' : 'Compose Class Notice'}
                </h2>
                <p className={styles.cardSub}>
                  {editingId
                    ? `Updating your ${editingStatus || 'class'} announcement.`
                    : 'Only students enrolled in the selected class receive it.'}
                </p>
              </div>
            </div>
            {editingId && (
              <button type="button" className={styles.secondaryBtn} onClick={resetComposer}>
                Cancel
              </button>
            )}
          </div>

          <form onSubmit={e => { e.preventDefault(); void submitAnnouncement(false); }}>
            {!editingId && (
              <div className={styles.fieldGroup}>
                <label className={styles.label} htmlFor="announcement-target">Assigned class</label>
                <select
                  id="announcement-target"
                  className={`${styles.input} ${styles.selectInput}`}
                  value={target}
                  onChange={e => setTarget(e.target.value)}
                  required
                >
                  <option value="">Select a class</option>
                  {recipients.map(item => (
                    <option key={item.section_subject_id} value={item.section_subject_id}>
                      {item.subject_name} · {item.section_name?.startsWith('Section') ? item.section_name : `Section ${item.section_name}`} · {item.student_count} students
                    </option>
                  ))}
                </select>
                {selected && (
                  <p className={styles.hint}>
                    <Users size={12} /> {selected.student_count} enrolled recipient{selected.student_count === 1 ? '' : 's'}
                  </p>
                )}
              </div>
            )}

            <div className={styles.fieldGroup}>
              <span className={styles.label}>Priority</span>
              <div className={`${styles.chipRow} ${styles.priorityChipRow}`}>
                {(['normal', 'important', 'urgent'] as const).map(p => (
                  <button
                    key={p}
                    type="button"
                    className={`${styles.chip} ${priority === p ? (p === 'urgent' ? styles.chipUrgent : p === 'important' ? styles.chipImportant : styles.chipActive) : ''}`}
                    onClick={() => setPriority(p)}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      {p === 'urgent' ? <><Flame size={12} /> Urgent</> : p === 'important' ? <><AlertTriangle size={12} /> Important</> : 'Normal'}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.fieldGroup}>
              <span className={styles.label}>Category</span>
              <div className={`${styles.chipRow} ${styles.categoryChipRow}`}>
                {(['general', 'cancellation', 'schedule', 'exam', 'event'] as const).map(c => (
                  <button
                    key={c}
                    type="button"
                    className={`${styles.chip} ${category === c ? styles.chipActive : ''}`}
                    onClick={() => setCategory(c)}
                  >
                    {c.charAt(0).toUpperCase() + c.slice(1)}
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.fieldGroup}>
              <label className={styles.label} htmlFor="announcement-title">Title</label>
              <input
                id="announcement-title"
                className={styles.input}
                value={title}
                maxLength={255}
                onChange={e => setTitle(e.target.value)}
                placeholder="e.g. Lab preparation reminder"
                required
              />
            </div>

            <div className={styles.fieldGroup}>
              <label className={styles.label} htmlFor="announcement-message">Message</label>
              <textarea
                id="announcement-message"
                className={`${styles.input} ${styles.textarea}`}
                value={message}
                maxLength={20000}
                onChange={e => setMessage(e.target.value)}
                placeholder="Write the update, include a date or next step if students need to act…"
                required
              />
              <div className={styles.charCount}>{message.length.toLocaleString()} / 20,000</div>
            </div>

            {/* File & Media Attachment */}
            <div className={styles.fieldGroup}>
              <span className={styles.label}>Attachment (optional, max {MAX_ANNOUNCEMENT_FILE_MB} MB)</span>
              <input
                type="file"
                ref={fileInputRef}
                style={{ display: 'none' }}
                accept={ACCEPTED_ANNOUNCEMENT_FILES}
                onChange={e => void handleFileUpload(e)}
              />
              {attachment ? (
                <div className={styles.attachPreviewWrap}>
                  <AttachmentPreview name={attachment.name} url={attachment.url} size={attachment.size} compact />
                  <button
                    type="button"
                    className={styles.removeAttachBtn}
                    onClick={() => {
                      setAttachment(null);
                      if (fileInputRef.current) fileInputRef.current.value = '';
                    }}
                  >
                    <X size={13} /> Remove attachment
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className={styles.uploadBtn}
                  disabled={uploading}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {uploading ? <Loader2 size={14} className="animate-spin" /> : <Paperclip size={14} />}
                  {uploading ? 'Uploading…' : 'Attach PDF, Image, Video, Audio, or Doc'}
                </button>
              )}
            </div>

            {/* Pin & Schedule Options */}
            <div className={styles.toggleRow}>
              <label className={styles.checkLabel}>
                <input type="checkbox" checked={isPinned} onChange={e => setIsPinned(e.target.checked)} />
                <span>Pin to top of class feed</span>
              </label>
            </div>

            {(!editingId || editingStatus !== 'sent') && (
              <div className={styles.toggleRow}>
                <label className={styles.checkLabel}>
                  <input type="checkbox" checked={isScheduled} onChange={e => setIsScheduled(e.target.checked)} />
                  <span>Schedule for later</span>
                </label>
                {isScheduled && (
                  <input
                    type="datetime-local"
                    className={styles.input}
                    style={{ marginTop: 8 }}
                    value={sendAtLocal}
                    onChange={e => setSendAtLocal(e.target.value)}
                  />
                )}
              </div>
            )}

            {formError && (
              <p role="alert" className={styles.alertError}>
                <AlertCircle size={15} /> {formError}
              </p>
            )}
            {formSuccess && (
              <p role="status" className={styles.alertSuccess}>
                <Check size={15} /> {formSuccess}
              </p>
            )}

            <div className={styles.actionRow}>
              {(!editingId || editingStatus !== 'sent') && (
                <button
                  type="button"
                  className={styles.secondaryBtn}
                  disabled={sending || uploading || !title.trim() || (!editingId && !recipients.length)}
                  onClick={() => void submitAnnouncement(true)}
                >
                  <FileText size={14} /> {editingId ? 'Save Draft' : 'Save Draft'}
                </button>
              )}
              <button
                type="submit"
                className={styles.primaryBtn}
                disabled={sending || uploading || (!editingId && !recipients.length)}
              >
                {sending ? (
                  <><Loader2 size={15} className="animate-spin" /> Saving…</>
                ) : editingId && editingStatus === 'sent' ? (
                  <><Check size={15} /> Save Changes</>
                ) : isScheduled ? (
                  <><Clock size={15} /> {editingId ? 'Update Schedule' : 'Schedule Notice'}</>
                ) : (
                  <><Send size={15} /> {editingId ? 'Publish Now' : 'Send to Class'}</>
                )}
              </button>
            </div>
            {!loading && !recipients.length && (
              <p style={{ margin: '10px 0 0', color: '#9a6b16', fontSize: 12 }}>
                No assigned classes are available for announcements yet.
              </p>
            )}
          </form>
        </section>

        {/* Right: Announcement Feed */}
        <section className={styles.card} aria-labelledby="announcement-history-title">
          <div className={styles.feedHeader}>
            <div className={styles.feedHeaderTop}>
              <h2 id="announcement-history-title" className={styles.cardTitle}>Announcement Feed</h2>
              <button
                type="button"
                onClick={() => void load(true)}
                disabled={refreshing}
                aria-label="Refresh announcements"
                className={`${styles.secondaryBtn} ${styles.refreshBtn}`}
              >
                <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>
            <p className={styles.cardSub}>
              {unread} unread · Institution notices, department updates, and your class posts.
            </p>
          </div>

          <div className={styles.feedControls}>
            <div className={styles.tabRow}>
              <button
                type="button"
                className={`${styles.tabBtn} ${feedTab === 'all' ? styles.tabActive : ''}`}
                onClick={() => setFeedTab('all')}
              >
                All ({notices.length})
              </button>
              <button
                type="button"
                className={`${styles.tabBtn} ${feedTab === 'institution' ? styles.tabActive : ''}`}
                onClick={() => setFeedTab('institution')}
              >
                Institution Notices
              </button>
              <button
                type="button"
                className={`${styles.tabBtn} ${feedTab === 'mine' ? styles.tabActive : ''}`}
                onClick={() => setFeedTab('mine')}
              >
                My Class Posts
              </button>
              <button
                type="button"
                className={`${styles.tabBtn} ${feedTab === 'drafts' ? styles.tabActive : ''}`}
                onClick={() => setFeedTab('drafts')}
              >
                Drafts & Scheduled ({draftsCount})
              </button>
            </div>

            <div className={styles.searchBox}>
              <Search size={14} color="#8b8494" />
              <input
                type="text"
                className={styles.searchInput}
                placeholder="Search title, message, or audience..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
              />
            </div>
          </div>

          {feedError && (
            <div role="alert" className={styles.feedErrorBanner}>
              <span><AlertCircle size={15} /> {feedError}</span>
              <button type="button" className={styles.secondaryBtn} onClick={() => void load(true)}>Retry</button>
            </div>
          )}

          {loading ? (
            <div style={{ padding: 36, textAlign: 'center', color: '#8b8494' }}>
              <Loader2 size={19} className="animate-spin" style={{ margin: '0 auto 8px' }} />
              <p style={{ fontSize: 12, margin: 0 }}>Loading feed…</p>
            </div>
          ) : filteredNotices.length === 0 ? (
            <div className={styles.emptyState}>
              <MessageSquareText size={28} color="#a99fba" style={{ margin: '0 auto 10px' }} />
              <p style={{ margin: '0 0 4px', fontSize: 14, fontWeight: 700, color: '#494156' }}>No matching announcements</p>
              <p style={{ margin: 0, fontSize: 12, color: '#8b8494' }}>
                {searchQuery ? 'Try clearing your search or switching tabs.' : 'New class and institution announcements will appear here.'}
              </p>
            </div>
          ) : (
            <div className={styles.feedList}>
              {filteredNotices.map(notice => {
                const busy = busyId === notice.id;
                const status = notice.status || 'sent';
                const timestamp = status === 'scheduled' && notice.send_at
                  ? `Scheduled: ${new Date(notice.send_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
                  : new Date(notice.sent_at || notice.created_at || Date.now()).toLocaleString('en-IN', {
                      day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
                    });

                return (
                  <article
                    key={notice.id}
                    className={styles.noticeCard}
                    style={{
                      borderColor: notice.is_read || notice.is_mine ? '#eeeaf3' : '#ddd0fb',
                      background: notice.is_read || notice.is_mine ? '#fff' : '#fcfaff',
                      borderLeftColor: notice.priority === 'urgent' ? '#dc2626' : notice.priority === 'important' ? '#f59e0b' : '#8b5cf6',
                    }}
                  >
                    <div className={styles.noticeTop}>
                      <div style={{ minWidth: 0 }}>
                        <div className={styles.badgeLine}>
                          {notice.is_pinned && (
                            <span className={styles.pinBadge}><Pin size={10} /> Pinned</span>
                          )}
                          {status !== 'sent' && (
                            <span className={status === 'scheduled' ? styles.statusScheduled : styles.statusDraft}>
                              {status === 'scheduled' ? 'Scheduled' : 'Draft'}
                            </span>
                          )}
                          {(notice.source === 'platform' || notice.scope === 'platform' || notice.author_role === 'platform_admin') ? (
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: '#ede9fe', color: '#6d28d9' }}>
                              <Megaphone size={10} /> Platform
                            </span>
                          ) : (notice.source === 'institution' || notice.scope === 'institution' || notice.author_role === 'institution_admin') ? (
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: '#eff6ff', color: '#1d4ed8' }}>
                              Institution
                            </span>
                          ) : (
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: '#f0fdf4', color: '#15803d' }}>
                              Class
                            </span>
                          )}
                          {notice.priority && notice.priority !== 'normal' && (
                            <span className={notice.priority === 'urgent' ? styles.badgeUrgent : styles.badgeImportant} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                              {notice.priority === 'urgent' ? <><Flame size={10} /> Urgent</> : <><AlertTriangle size={10} /> Important</>}
                            </span>
                          )}
                          {notice.audience_label && (
                            <span className={styles.audiencePill}>{notice.audience_label}</span>
                          )}
                        </div>
                        <h3 className={styles.noticeTitle}>{notice.title}</h3>
                        <p className={styles.noticeMeta}>
                          {notice.author_name || 'NexLab'} · {timestamp}
                        </p>
                      </div>
                      {!notice.is_read && !notice.is_mine && status === 'sent' && (
                        <span className={styles.newPill}>NEW</span>
                      )}
                    </div>

                    <p className={styles.noticeBody}>{notice.message}</p>

                    {notice.attachment_name && notice.attachment_url && (
                      <div style={{ marginBottom: 10 }}>
                        <AttachmentPreview
                          name={notice.attachment_name}
                          url={notice.attachment_url}
                          size={notice.attachment_size}
                          compact
                        />
                      </div>
                    )}

                    <div className={styles.noticeFooter}>
                      <span>
                        {status === 'sent'
                          ? `${notice.reach_count ?? 0} recipient${(notice.reach_count ?? 0) === 1 ? '' : 's'} · ${notice.views_count ?? 0} view${(notice.views_count ?? 0) === 1 ? '' : 's'}`
                          : status === 'scheduled'
                            ? 'Queued for automatic delivery'
                            : 'Saved draft (not yet visible to students)'}
                      </span>

                      <div className={styles.noticeActions}>
                        {notice.is_mine ? (
                          <>
                            {status === 'draft' && (
                              <button
                                type="button"
                                className={styles.smallBtnPrimary}
                                disabled={busy}
                                onClick={() => void handlePublishDraft(notice)}
                              >
                                <Send size={11} /> Publish
                              </button>
                            )}
                            <button
                              type="button"
                              className={styles.smallBtn}
                              disabled={busy}
                              onClick={() => void handleTogglePin(notice)}
                              title={notice.is_pinned ? 'Unpin' : 'Pin'}
                            >
                              <Pin size={12} color={notice.is_pinned ? '#7c3aed' : undefined} />
                            </button>
                            <button
                              type="button"
                              className={styles.smallBtn}
                              disabled={busy}
                              onClick={() => startEdit(notice)}
                              title="Edit"
                            >
                              <Pencil size={12} />
                            </button>
                            <button
                              type="button"
                              className={styles.smallBtn}
                              disabled={busy}
                              onClick={() => void handleDelete(notice)}
                              title="Delete"
                            >
                              <Trash2 size={12} color="#dc2626" />
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              className={styles.smallBtn}
                              onClick={() => void toggleLike(notice)}
                              style={{ color: notice.is_liked ? '#7c3aed' : '#70697d' }}
                            >
                              <ThumbsUp size={12} /> {notice.likes_count || 0}
                            </button>
                            <button
                              type="button"
                              className={styles.smallBtn}
                              onClick={() => void markRead(notice)}
                              disabled={notice.is_read}
                              style={{ color: notice.is_read ? '#15803d' : '#70697d' }}
                            >
                              {notice.is_read ? <Check size={12} /> : <Bell size={12} />}
                              {notice.is_read ? 'Read' : 'Mark read'}
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </InstructorShell>
  );
}
