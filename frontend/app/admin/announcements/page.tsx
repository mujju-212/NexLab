'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  Megaphone,
  RefreshCw,
  RotateCcw,
  Send,
  Users,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import TablePagination, { usePagination } from '@/components/ui/TablePagination';
import { confirmDialog } from '@/components/ui/confirm';
import { toast } from '@/components/ui/toast';
import { apiClient } from '@/services/api-client';
import { adminOpsService } from '@/services/admin.service';
import styles from './page.module.css';

interface AnnouncementRow {
  id: string;
  title: string;
  body?: string;
  message?: string;
  priority?: string;
  audience_type?: string;
  status?: string;
  recipient_count?: number;
  sent_to?: number;
  scheduled_for?: string | null;
  sent_at?: string | null;
  created_at?: string | null;
  retry_count?: number;
  last_error?: string | null;
}

const AUDIENCE_OPTIONS = [
  { value: 'all', label: 'All Active Users' },
  { value: 'institution_admins', label: 'Institution Admins' },
  { value: 'instructors', label: 'Instructors' },
  { value: 'students', label: 'Students' },
  { value: 'platform_users', label: 'Direct Platform Users' },
  { value: 'plan', label: 'Institutions by Plan' },
  { value: 'institution', label: 'Specific Institution' },
];

const STATUS_PILL: Record<string, { bg: string; color: string; border: string }> = {
  sent: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' },
  scheduled: { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe' },
  draft: { bg: '#f8fafc', color: '#475569', border: '#cbd5e1' },
  failed: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' },
};

export default function PlatformAnnouncementsPage() {
  const queryClient = useQueryClient();

  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [priority, setPriority] = useState<'info' | 'warning' | 'critical'>('info');
  const [audienceType, setAudienceType] = useState('institution_admins');
  const [planFilter, setPlanFilter] = useState('pro');
  const [institutionFilter, setInstitutionFilter] = useState('');
  const [scheduledFor, setScheduledFor] = useState('');
  const [saveAsDraft, setSaveAsDraft] = useState(false);
  const [historyFilter, setHistoryFilter] = useState<'all' | 'sent' | 'scheduled' | 'draft' | 'failed'>('all');

  const formatRecipientLabel = (n: number) => `${n} matching recipient${n === 1 ? '' : 's'}`;
  const localTz = typeof Intl !== 'undefined' ? Intl.DateTimeFormat().resolvedOptions().timeZone : 'UTC';
  const tzHelper = localTz === 'UTC'
    ? 'Scheduled in UTC'
    : `Your local time (${localTz}) — converted to UTC on submit`;

  const previewQuery = useQuery<{ recipient_count: number }>({
    queryKey: ['admin-announcement-preview', audienceType, planFilter, institutionFilter],
    queryFn: async () => {
      const { data } = await apiClient.get<{ recipient_count: number }>('/admin/announcements/preview', {
        params: {
          audience_type: audienceType,
          plan: audienceType === 'plan' ? planFilter : undefined,
          institution_id: audienceType === 'institution' && institutionFilter.trim() ? institutionFilter.trim() : undefined,
        },
      });
      return data;
    },
  });

  const historyQuery = useQuery<AnnouncementRow[]>({
    queryKey: ['admin-announcements'],
    queryFn: async () => {
      const { data } = await apiClient.get<{ announcements: AnnouncementRow[] }>('/admin/announcements');
      return data.announcements ?? [];
    },
  });

  const sendMutation = useMutation({
    mutationFn: async () => {
      const target_filter: Record<string, string> = {};
      if (audienceType === 'plan') target_filter.plan = planFilter;
      if (audienceType === 'institution' && institutionFilter.trim()) {
        target_filter.institution_id = institutionFilter.trim();
      }
      const payload: Record<string, unknown> = {
        title: title.trim(),
        body: body.trim(),
        priority,
        audience_type: audienceType,
        target_filter,
      };
      if (saveAsDraft) {
        payload.status = 'draft';
      } else if (scheduledFor) {
        payload.scheduled_for = new Date(scheduledFor).toISOString();
      } else if (typeof previewQuery.data?.recipient_count === 'number') {
        payload.expected_recipients = previewQuery.data.recipient_count;
      }
      const { data } = await apiClient.post('/admin/announcements', payload);
      return data;
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-announcements'] });
      setTitle('');
      setBody('');
      setScheduledFor('');
      setSaveAsDraft(false);
      const sentCount = res.sent_to ?? 0;
      toast.success(
        res.status === 'draft'
          ? 'Announcement saved as draft.'
          : res.status === 'scheduled'
            ? 'Announcement scheduled.'
            : `Announcement sent to ${sentCount} recipient${sentCount === 1 ? '' : 's'}.`,
      );
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not submit announcement.';
      toast.error(msg);
      void previewQuery.refetch();
    },
  });

  const retryMutation = useMutation({
    mutationFn: async (id: string) => adminOpsService.retryAnnouncement(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-announcements'] });
      toast.success('Announcement delivery retried.');
    },
    onError: () => toast.error('Retry failed.'),
  });

  const history = historyQuery.data ?? [];
  const filteredHistory = historyFilter === 'all'
    ? history
    : history.filter((item) => (item.status || 'sent').toLowerCase() === historyFilter);
  const pagination = usePagination(filteredHistory, 10);
  const recipientCount = previewQuery.data?.recipient_count ?? null;

  const statusCounts = history.reduce<Record<string, number>>((acc, item) => {
    const key = (item.status || 'sent').toLowerCase();
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});

  const handleSubmit = async () => {
    if (!title.trim() || !body.trim()) {
      toast.error('Enter both a title and a message.');
      return;
    }
    if (!saveAsDraft && !scheduledFor) {
      const ok = await confirmDialog({
        title: 'Broadcast announcement now?',
        message: `Send "${title.trim()}" to ${formatRecipientLabel(recipientCount ?? 0)}?`,
        confirmLabel: 'Send Broadcast',
        danger: priority === 'critical',
      });
      if (!ok) return;
    }
    sendMutation.mutate();
  };

  return (
    <AdminShell activePage="Announcements">
      <div className={styles.pageContainer}>
        {/* Header */}
        <div className={styles.pageHeader}>
          <div className={styles.headerText}>
            <h1 className={styles.headerTitle} style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
              Platform Announcements
            </h1>
            <p className={styles.headerSubtitle}>
              Broadcast targeted notices to institutions, roles, plans, or direct learners with optional scheduling and delivery retry.
            </p>
          </div>
          <button
            type="button"
            className={styles.refreshBtn}
            onClick={() => { void previewQuery.refetch(); void historyQuery.refetch(); }}
          >
            <RefreshCw size={14} /> Refresh
          </button>
        </div>

        {/* Compose Card */}
        <section className={styles.composeSection}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Megaphone size={18} color="#7c3aed" />
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Compose Broadcast</h2>
          </div>

          <div className={styles.composeGrid}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
              Target Audience
              <select
                className={styles.formControl}
                value={audienceType}
                onChange={(e) => setAudienceType(e.target.value)}
              >
                {AUDIENCE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </label>

            {audienceType === 'plan' && (
              <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
                Subscription Plan
                <select
                  className={styles.formControl}
                  value={planFilter}
                  onChange={(e) => setPlanFilter(e.target.value)}
                >
                  <option value="free">Free</option>
                  <option value="starter">Starter</option>
                  <option value="pro">Pro</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </label>
            )}

            {audienceType === 'institution' && (
              <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
                Institution ID
                <input
                  type="text"
                  className={styles.formControl}
                  value={institutionFilter}
                  onChange={(e) => setInstitutionFilter(e.target.value)}
                  placeholder="Enter institution UUID..."
                />
              </label>
            )}

            <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
              Priority
              <select
                className={styles.formControl}
                value={priority}
                onChange={(e) => setPriority(e.target.value as 'info' | 'warning' | 'critical')}
              >
                <option value="info">Info</option>
                <option value="warning">Warning</option>
                <option value="critical">Critical</option>
              </select>
            </label>

            <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
              Schedule (optional)
              <input
                type="datetime-local"
                className={styles.formControl}
                value={scheduledFor}
                onChange={(e) => setScheduledFor(e.target.value)}
                disabled={saveAsDraft}
              />
              <span style={{ fontSize: 11, fontWeight: 500, color: '#64748b' }}>
                {tzHelper}
              </span>
            </label>
          </div>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
            <span style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>Title</span>
              <span style={{ fontSize: 11, fontWeight: 500, color: title.length >= 150 ? '#b45309' : '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                {title.length} / 160
              </span>
            </span>
            <input
              type="text"
              className={styles.formControl}
              value={title}
              maxLength={160}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Scheduled maintenance window on Saturday..."
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12, fontWeight: 600, color: '#475569' }}>
            <span style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>Message</span>
              <span style={{ fontSize: 11, fontWeight: 500, color: body.length >= 4800 ? '#b45309' : '#64748b', fontVariantNumeric: 'tabular-nums' }}>
                {body.length} / 5000
              </span>
            </span>
            <textarea
              rows={4}
              className={styles.formControl}
              value={body}
              maxLength={5000}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Write your announcement message..."
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
            />
          </label>

          <div className={styles.composeActionRow}>
            <div className={styles.composeMetaGroup}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: '#475569', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 999, padding: '4px 10px' }}>
                <Users size={13} color="#7c3aed" />
                {previewQuery.isFetching ? 'Calculating…' : (
                  <>
                    <strong style={{ color: '#0f172a', fontVariantNumeric: 'tabular-nums' }}>{recipientCount ?? 0}</strong>{' '}
                    matching recipient{(recipientCount ?? 0) === 1 ? '' : 's'}
                  </>
                )}
              </span>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: '#475569', cursor: 'pointer', minHeight: 32 }}>
                <input type="checkbox" checked={saveAsDraft} onChange={(e) => setSaveAsDraft(e.target.checked)} />
                Save as draft
              </label>
            </div>
            <button
              type="button"
              className={styles.submitBtn}
              disabled={sendMutation.isPending || !title.trim() || !body.trim()}
              onClick={() => void handleSubmit()}
            >
              {sendMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : scheduledFor && !saveAsDraft ? <Clock size={14} /> : <Send size={14} />}
              {saveAsDraft ? 'Save Draft' : scheduledFor ? 'Schedule Broadcast' : 'Send Broadcast'}
            </button>
          </div>
        </section>

        {/* History Table */}
        <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
          <div className={styles.historyHeader}>
            <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 700, color: '#0f172a' }}>Announcement History</h2>
            {history.length > 0 && (
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {([
                  { key: 'all', label: `All (${history.length})` },
                  { key: 'sent', label: `Sent (${statusCounts.sent || 0})` },
                  { key: 'scheduled', label: `Scheduled (${statusCounts.scheduled || 0})` },
                  { key: 'draft', label: `Draft (${statusCounts.draft || 0})` },
                  { key: 'failed', label: `Failed (${statusCounts.failed || 0})` },
                ] as const).map((tab) => {
                  const active = historyFilter === tab.key;
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      onClick={() => { setHistoryFilter(tab.key); pagination.setPage(1); }}
                      style={{
                        padding: '4px 10px',
                        borderRadius: 999,
                        border: `1px solid ${active ? '#7c3aed' : '#e2e8f0'}`,
                        background: active ? '#7c3aed' : '#f8fafc',
                        color: active ? '#ffffff' : '#475569',
                        fontSize: 11.5,
                        fontWeight: 600,
                        fontVariantNumeric: 'tabular-nums',
                        cursor: 'pointer',
                      }}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {historyQuery.isLoading ? (
            <div style={{ padding: 18 }}><RouteSkeleton label="Loading announcement history…" variant="table" /></div>
          ) : filteredHistory.length === 0 ? (
            <div className={styles.historyEmpty}>
              <div style={{ width: 42, height: 42, borderRadius: 12, background: '#f1f5f9', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Megaphone size={20} />
              </div>
              <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>
                {history.length === 0 ? 'No announcements yet' : `No ${historyFilter} announcements`}
              </div>
              <p style={{ margin: 0, maxWidth: 380, fontSize: 12.5, color: '#64748b', lineHeight: 1.5 }}>
                {history.length === 0
                  ? 'Broadcasts, saved drafts, and scheduled notices sent from the composer above will appear here.'
                  : 'Try switching status filters to view other announcements.'}
              </p>
            </div>
          ) : (
            <>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase' }}>
                      <th style={{ padding: '10px 16px' }}>Announcement</th>
                      <th style={{ padding: '10px 12px' }}>Audience</th>
                      <th style={{ padding: '10px 12px' }}>Status</th>
                      <th style={{ padding: '10px 12px' }}>Recipients</th>
                      <th style={{ padding: '10px 12px' }}>Date</th>
                      <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pagination.pageItems.map((item) => {
                      const stKey = (item.status || 'sent').toLowerCase();
                      const st = STATUS_PILL[stKey] || STATUS_PILL.sent;
                      const canRetry = stKey === 'failed' || stKey === 'scheduled' || stKey === 'draft';
                      return (
                        <tr key={item.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                          <td style={{ padding: '12px 16px', maxWidth: 360 }}>
                            <div style={{ fontWeight: 600, color: '#0f172a' }}>{item.title}</div>
                            <div style={{ fontSize: 12, color: '#475569', marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {item.body || item.message}
                            </div>
                          </td>
                          <td style={{ padding: '12px 12px', fontSize: 12, color: '#475569', textTransform: 'capitalize' }}>
                            {(item.audience_type || 'institution_admins').replace(/_/g, ' ')}
                          </td>
                          <td style={{ padding: '12px 12px' }}>
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '3px 9px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'capitalize', background: st.bg, color: st.color, border: `1px solid ${st.border}` }}>
                              {stKey === 'sent' ? <CheckCircle2 size={11} /> : stKey === 'failed' ? <AlertTriangle size={11} /> : <Clock size={11} />}
                              {stKey}
                            </span>
                          </td>
                          <td style={{ padding: '12px 12px', color: '#0f172a', fontWeight: 600 }}>
                            {item.recipient_count ?? item.sent_to ?? 0}
                          </td>
                          <td style={{ padding: '12px 12px', fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                            {item.created_at ? new Date(item.created_at).toLocaleString() : '—'}
                          </td>
                          <td style={{ padding: '12px 14px', textAlign: 'right' }}>
                            {canRetry ? (
                              <button
                                type="button"
                                disabled={retryMutation.isPending}
                                onClick={() => retryMutation.mutate(item.id)}
                                style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #cbd5e1', background: '#fff', color: '#7c3aed', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
                              >
                                <RotateCcw size={12} /> Retry Delivery
                              </button>
                            ) : (
                              <span style={{ fontSize: 11.5, color: '#94a3b8' }}>Delivered</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <TablePagination
                page={pagination.page}
                totalItems={pagination.totalItems}
                pageSize={pagination.pageSize}
                onPageChange={pagination.setPage}
                onPageSizeChange={pagination.setPageSize}
                itemLabel="announcements"
              />
            </>
          )}
        </section>
      </div>
    </AdminShell>
  );
}
