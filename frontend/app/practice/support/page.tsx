'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import Cookies from 'js-cookie';
import IndividualShell from '@/components/layout/IndividualShell';
import { apiClient } from '@/services/api-client';
import { authService } from '@/services/auth.service';
import { useAuthStore } from '@/store/auth-store';
import { toast } from '@/components/ui/toast';
import {
  LifeBuoy,
  Bug,
  Send,
  Plus,
  Search,
  Clock,
  CheckCircle2,
  AlertCircle,
  MessageSquare,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  X,
  RotateCcw,
  ShieldCheck,
  Loader2,
  HelpCircle,
} from 'lucide-react';

interface SupportTicketReply {
  id: string;
  ticket_id: string;
  sender_id: string;
  sender_role: string;
  sender_name: string;
  body: string;
  is_internal?: boolean;
  created_at: string | null;
  formatted_date?: string;
}

interface SupportTicket {
  id: string;
  ticket_number: string;
  subject: string;
  category: string;
  priority: 'low' | 'medium' | 'high' | 'urgent' | string;
  message: string;
  status: 'open' | 'in_progress' | 'resolved' | 'closed' | string;
  sla_first_response_due?: string | null;
  sla_resolution_due?: string | null;
  created_at: string | null;
  updated_at?: string | null;
  formatted_date?: string;
  reply_count?: number;
  replies?: SupportTicketReply[];
}

interface FaqItem {
  id: string;
  question: string;
  answer: string;
  category?: string;
}

const FALLBACK_FAQS: FaqItem[] = [
  {
    id: 'faq-1',
    category: 'Execution',
    question: 'Why did my code submission time out or fail to compile?',
    answer:
      'Submissions run in an isolated sandbox with strict CPU and memory limits. Double-check for infinite loops, excessive recursion, or mismatched language selection, and ensure your output format matches the expected output exactly.',
  },
  {
    id: 'faq-2',
    category: 'Billing',
    question: 'Where can I download my subscription invoice or receipt?',
    answer:
      'Open Practice Profile → Billing tab. In the Invoices & Upgrade Requests table, click the Download button next to any invoice to open a printable HTML receipt.',
  },
  {
    id: 'faq-3',
    category: 'Account',
    question: 'How do I report a bug with diagnostic details?',
    answer:
      'Use the New Ticket / Bug Report form on this page, select the Bug category, and keep "Attach diagnostic context" checked so our team receives your route, browser, and viewport info automatically.',
  },
  {
    id: 'faq-4',
    category: 'Progress',
    question: 'Why did my XP or daily streak not update immediately?',
    answer:
      'XP is awarded once per unique solved problem or completed lesson. Refresh the Dashboard or Progress page to sync the latest stats from the server.',
  },
];

const CATEGORIES = [
  { value: 'bug', label: 'Bug Report' },
  { value: 'technical', label: 'Technical Issue' },
  { value: 'billing', label: 'Billing & Invoices' },
  { value: 'certificates', label: 'Certificates' },
  { value: 'feature_request', label: 'Feature Request' },
  { value: 'account', label: 'Account & Access' },
  { value: 'general', label: 'General Question' },
] as const;

const getCategoryLabel = (value: string) =>
  CATEGORIES.find((c) => c.value === value)?.label ??
  value.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase());

const PRIORITIES = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'urgent', label: 'Urgent' },
] as const;

const STATUS_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
] as const;

const formatDateTime = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
};

const getSlaLabel = (ticket: SupportTicket) => {
  if (ticket.status === 'resolved' || ticket.status === 'closed') return null;
  const dueIso = ticket.sla_resolution_due || ticket.sla_first_response_due;
  if (!dueIso) return null;
  const due = new Date(dueIso);
  if (Number.isNaN(due.getTime())) return null;
  const diffMs = due.getTime() - Date.now();
  if (diffMs < 0) {
    return { text: 'SLA overdue', overdue: true };
  }
  const hours = Math.max(1, Math.round(diffMs / 3_600_000));
  if (hours >= 24) {
    const days = Math.round(hours / 24);
    return { text: `SLA due in ${days}d`, overdue: false };
  }
  return { text: `SLA due in ${hours}h`, overdue: false };
};

const getStatusBadgeStyle = (status: string): React.CSSProperties => {
  switch (status) {
    case 'open':
      return { background: '#f5f3ff', color: '#6d28d9', border: '1px solid #ddd6fe' };
    case 'in_progress':
      return { background: '#fef3c7', color: '#92400e', border: '1px solid #fde68a' };
    case 'resolved':
      return { background: '#dcfce7', color: '#166534', border: '1px solid #bbf7d0' };
    case 'closed':
    default:
      return { background: '#f1f5f9', color: '#475569', border: '1px solid #e2e8f0' };
  }
};

const getPriorityBadgeStyle = (priority: string): React.CSSProperties => {
  switch (priority) {
    case 'urgent':
      return { background: '#fee2e2', color: '#b91c1c', border: '1px solid #fecaca' };
    case 'high':
      return { background: '#ffedd5', color: '#c2410c', border: '1px solid #fed7aa' };
    case 'medium':
      return { background: '#ede9fe', color: '#6d28d9', border: '1px solid #ddd6fe' };
    case 'low':
    default:
      return { background: '#f8fafc', color: '#475569', border: '1px solid #e2e8f0' };
  }
};

export default function PracticeSupportPage() {
  const router = useRouter();
  const { user, isAuthenticated, hasHydrated, setUser } = useAuthStore();
  const [mounted, setMounted] = useState(false);

  // Tickets state
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [ticketsLoading, setTicketsLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');

  // Selected ticket thread detail
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [selectedTicket, setSelectedTicket] = useState<SupportTicket | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [replyText, setReplyText] = useState('');
  const [replySending, setReplySending] = useState(false);
  const [statusUpdating, setStatusUpdating] = useState(false);

  // New Ticket / Bug Report form
  const [subject, setSubject] = useState('');
  const [category, setCategory] = useState<string>('bug');
  const [priority, setPriority] = useState<string>('medium');
  const [message, setMessage] = useState('');
  const [attachContext, setAttachContext] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // FAQs state
  const [faqs, setFaqs] = useState<FaqItem[]>(FALLBACK_FAQS);
  const [openFaqId, setOpenFaqId] = useState<string | null>(FALLBACK_FAQS[0].id);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isReady = mounted && (hasHydrated || typeof window !== 'undefined');

  useEffect(() => {
    if (!isReady) return;
    const token = Boolean(
      Cookies.get('csrf_access_token') ||
      Cookies.get('access_token') ||
      (typeof window !== 'undefined' && localStorage.getItem('access_token')),
    );
    if (!token && !isAuthenticated) {
      router.replace('/login');
      return;
    }
    if (token && !user) {
      authService
        .getMe()
        .then((u) => setUser(u))
        .catch(() => router.replace('/login'));
    }
  }, [isReady, isAuthenticated, user, router, setUser]);

  const fetchTickets = useCallback(async () => {
    setTicketsLoading(true);
    try {
      const { data } = await apiClient.get<{ tickets?: SupportTicket[] }>('/platform-user/support/tickets');
      setTickets(Array.isArray(data?.tickets) ? data.tickets : []);
    } catch {
      toast.error('Could not load your support tickets.');
    } finally {
      setTicketsLoading(false);
    }
  }, []);

  const fetchFaqs = useCallback(async () => {
    try {
      const { data } = await apiClient.get<{ faqs?: FaqItem[] }>('/help/faqs', {
        params: { audience: 'platform_user' },
      });
      if (Array.isArray(data?.faqs) && data.faqs.length > 0) {
        const adminOnlyRe = /bulk\s+(?:upload|add|import)|students?\s+in\s+bulk|user\s+management|institution\s+admin|csv\s+template|manage\s+faculty/i;
        const filtered = data.faqs.filter(
          (f) => !adminOnlyRe.test(`${f.question} ${f.answer} ${f.category || ''}`)
        );
        if (filtered.length > 0) {
          setFaqs(filtered);
          setOpenFaqId(filtered[0].id);
        }
      }
    } catch {
      // keep graceful fallback FAQs
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    void fetchTickets();
    void fetchFaqs();
  }, [user, fetchTickets, fetchFaqs]);

  useEffect(() => {
    if (!selectedTicketId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelectedTicketId(null);
        setSelectedTicket(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedTicketId]);

  const openTicketDetail = useCallback(async (ticketId: string) => {
    setSelectedTicketId(ticketId);
    setDetailLoading(true);
    setReplyText('');
    try {
      const { data } = await apiClient.get<{ ticket: SupportTicket }>(`/platform-user/support/tickets/${ticketId}`);
      if (data?.ticket) {
        setSelectedTicket(data.ticket);
      }
    } catch {
      toast.error('Could not load ticket details.');
      setSelectedTicketId(null);
      setSelectedTicket(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const handleSubmitTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subject.trim() || !message.trim()) {
      toast.error('Please enter both a subject and a message.');
      return;
    }
    setSubmitting(true);
    try {
      const payload: Record<string, unknown> = {
        subject: subject.trim(),
        category,
        priority,
        message: message.trim(),
      };
      if (attachContext && typeof window !== 'undefined') {
        payload.context = {
          route: window.location.pathname + window.location.search,
          user_agent: navigator.userAgent,
          viewport: `${window.innerWidth}x${window.innerHeight}`,
          timestamp: new Date().toISOString(),
        };
      }
      const { data } = await apiClient.post<{ ticket: SupportTicket }>('/platform-user/support/tickets', payload);
      toast.success(`Ticket ${data?.ticket?.ticket_number || ''} submitted.`);
      setSubject('');
      setMessage('');
      setCategory('bug');
      setPriority('medium');
      await fetchTickets();
      if (data?.ticket?.id) {
        setSelectedTicketId(data.ticket.id);
        setSelectedTicket(data.ticket);
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      toast.error(msg || 'Failed to submit support ticket.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTicket || !replyText.trim()) return;
    setReplySending(true);
    try {
      const { data } = await apiClient.post<{ ticket: SupportTicket }>(
        `/platform-user/support/tickets/${selectedTicket.id}/replies`,
        { body: replyText.trim() },
      );
      setReplyText('');
      if (data?.ticket) {
        setSelectedTicket(data.ticket);
        setTickets((prev) => prev.map((t) => (t.id === data.ticket.id ? { ...t, ...data.ticket } : t)));
      }
      toast.success('Reply sent.');
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      toast.error(msg || 'Could not send reply.');
    } finally {
      setReplySending(false);
    }
  };

  const handleUpdateStatus = async (nextStatus: 'open' | 'closed') => {
    if (!selectedTicket) return;
    setStatusUpdating(true);
    try {
      const { data } = await apiClient.patch<{ ticket: SupportTicket }>(
        `/platform-user/support/tickets/${selectedTicket.id}/status`,
        { status: nextStatus },
      );
      if (data?.ticket) {
        setSelectedTicket(data.ticket);
        setTickets((prev) => prev.map((t) => (t.id === data.ticket.id ? { ...t, ...data.ticket } : t)));
      }
      toast.success(nextStatus === 'closed' ? 'Ticket closed.' : 'Ticket reopened.');
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      toast.error(msg || 'Could not update ticket status.');
    } finally {
      setStatusUpdating(false);
    }
  };

  const filteredTickets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return tickets.filter((t) => {
      if (statusFilter !== 'all' && t.status !== statusFilter) return false;
      if (!q) return true;
      return (
        t.subject.toLowerCase().includes(q) ||
        t.ticket_number.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q)
      );
    });
  }, [tickets, statusFilter, searchQuery]);

  if (!isReady || !isAuthenticated || !user) {
    return (
      <IndividualShell activePage="Support">
        <div style={{ padding: 32, display: 'flex', alignItems: 'center', gap: 10, color: '#64748b' }}>
          <Loader2 size={18} className="animate-spin" /> Loading support center…
        </div>
      </IndividualShell>
    );
  }

  return (
    <IndividualShell activePage="Support">
      <div style={{ maxWidth: 1180, margin: '0 auto', padding: '20px 20px 48px', display: 'grid', gap: 20 }}>
        {/* Header */}
        <div
          className="supportHeaderCard"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            flexWrap: 'wrap',
            gap: 14,
            padding: '20px 24px',
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 16,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 12,
                background: '#f5f3ff',
                border: '1px solid #ddd6fe',
                color: '#7c3aed',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <LifeBuoy size={22} />
            </div>
            <div style={{ minWidth: 0 }}>
              <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
                Help, Support &amp; Bug Reporting
              </h1>
              <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
                Get answers quickly, report bugs with diagnostic context, and track your active support tickets.
              </p>
            </div>
          </div>
          <button
            type="button"
            className="supportRefreshBtn"
            onClick={() => void fetchTickets()}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              padding: '8px 14px',
              borderRadius: 10,
              border: '1px solid #e2e8f0',
              background: '#ffffff',
              color: '#0f172a',
              fontSize: 13,
              fontWeight: 600,
              cursor: 'pointer',
              flexShrink: 0,
            }}
          >
            <RefreshCw size={14} /> Refresh
          </button>
        </div>

        {/* Main 2-column layout: Form + Tickets */}
        <div className="supportMainGrid" style={{ display: 'grid', gridTemplateColumns: 'minmax(320px, 420px) minmax(0, 1fr)', gap: 20, alignItems: 'start' }}>
          <style>{`
            @media (max-width: 1023px) {
              .supportMainGrid {
                grid-template-columns: 1fr !important;
              }
            }
            @media (max-width: 640px) {
              .supportHeaderCard {
                flex-direction: column !important;
                align-items: stretch !important;
              }
              .supportRefreshBtn {
                align-self: flex-start !important;
              }
            }
            @media (max-width: 480px) {
              .supportCategoryPriorityGrid {
                grid-template-columns: 1fr !important;
              }
            }
          `}</style>
          {/* New Ticket / Bug Report Card */}
          <section
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 16,
              padding: 20,
              display: 'grid',
              gap: 14,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Bug size={18} color="#7c3aed" />
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
                New Ticket / Bug Report
              </h2>
            </div>

            <form onSubmit={handleSubmitTicket} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label htmlFor="support-subject" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 5 }}>
                  Subject
                </label>
                <input
                  id="support-subject"
                  type="text"
                  required
                  maxLength={255}
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  placeholder="Brief summary of your issue or request"
                  style={{
                    width: '100%',
                    padding: '9px 12px',
                    borderRadius: 10,
                    border: '1px solid #cbd5e1',
                    fontSize: 13.5,
                    color: '#0f172a',
                    background: '#ffffff',
                    boxSizing: 'border-box',
                  }}
                />
              </div>

              <div className="supportCategoryPriorityGrid" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label htmlFor="support-category" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 5 }}>
                    Category
                  </label>
                  <select
                    id="support-category"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    style={{
                      width: '100%',
                      padding: '9px 10px',
                      borderRadius: 10,
                      border: '1px solid #cbd5e1',
                      fontSize: 13,
                      color: '#0f172a',
                      background: '#ffffff',
                      boxSizing: 'border-box',
                    }}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="support-priority" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 5 }}>
                    Priority
                  </label>
                  <select
                    id="support-priority"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    style={{
                      width: '100%',
                      padding: '9px 10px',
                      borderRadius: 10,
                      border: '1px solid #cbd5e1',
                      fontSize: 13,
                      color: '#0f172a',
                      background: '#ffffff',
                      boxSizing: 'border-box',
                    }}
                  >
                    {PRIORITIES.map((p) => (
                      <option key={p.value} value={p.value}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label htmlFor="support-message" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 5 }}>
                  Message
                </label>
                <textarea
                  id="support-message"
                  required
                  rows={5}
                  maxLength={5000}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Describe what happened, steps to reproduce, or how we can help…"
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    borderRadius: 10,
                    border: '1px solid #cbd5e1',
                    fontSize: 13.5,
                    color: '#0f172a',
                    background: '#ffffff',
                    resize: 'vertical',
                    boxSizing: 'border-box',
                    fontFamily: 'inherit',
                    minHeight: 100,
                  }}
                />
              </div>

              <label
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: 8,
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: '#f5f3ff',
                  border: '1px solid #ede9fe',
                  fontSize: 12.5,
                  color: '#4c1d95',
                  cursor: 'pointer',
                  lineHeight: 1.4,
                }}
              >
                <input
                  type="checkbox"
                  checked={attachContext}
                  onChange={(e) => setAttachContext(e.target.checked)}
                  style={{ marginTop: 2, accentColor: '#7c3aed' }}
                />
                <span>Attach diagnostic context (current page, browser, viewport)</span>
              </label>

              <button
                type="submit"
                disabled={submitting}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 7,
                  padding: '10px 16px',
                  borderRadius: 10,
                  border: '1px solid #7c3aed',
                  background: submitting ? '#a78bfa' : '#7c3aed',
                  color: '#ffffff',
                  fontSize: 13.5,
                  fontWeight: 700,
                  cursor: submitting ? 'not-allowed' : 'pointer',
                }}
              >
                {submitting ? <Loader2 size={15} className="animate-spin" /> : <Plus size={15} />}
                {submitting ? 'Submitting…' : 'Submit Ticket'}
              </button>
            </form>
          </section>

          {/* My Tickets List */}
          <section
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 16,
              padding: 20,
              display: 'grid',
              gap: 14,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
                My Tickets ({filteredTickets.length})
              </h2>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, border: '1px solid #e2e8f0', borderRadius: 9, padding: '6px 10px', background: '#f8fafc', flex: '1 1 180px', maxWidth: 260, boxSizing: 'border-box' }}>
                <Search size={14} color="#64748b" style={{ flexShrink: 0 }} />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search tickets…"
                  style={{ border: 'none', background: 'transparent', fontSize: 12.5, color: '#0f172a', outline: 'none', width: '100%', minWidth: 0 }}
                />
              </div>
            </div>

            {/* Status Filter Pills */}
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {STATUS_FILTERS.map((f) => {
                const active = statusFilter === f.value;
                return (
                  <button
                    key={f.value}
                    type="button"
                    onClick={() => setStatusFilter(f.value)}
                    style={{
                      padding: '6px 12px',
                      borderRadius: 999,
                      fontSize: 12,
                      fontWeight: 600,
                      cursor: 'pointer',
                      border: active ? '1px solid #7c3aed' : '1px solid #e2e8f0',
                      background: active ? '#7c3aed' : '#ffffff',
                      color: active ? '#ffffff' : '#475569',
                    }}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>

            {ticketsLoading ? (
              <div style={{ padding: '2rem', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
                Loading your tickets…
              </div>
            ) : filteredTickets.length === 0 ? (
              <div
                style={{
                  padding: '2.5rem 1.5rem',
                  textAlign: 'center',
                  border: '1px dashed #e2e8f0',
                  borderRadius: 12,
                  color: '#64748b',
                  fontSize: 13.5,
                }}
              >
                <ShieldCheck size={24} color="#7c3aed" style={{ margin: '0 auto 8px', display: 'block' }} />
                {statusFilter === 'all' && !searchQuery
                  ? 'No support tickets yet. Submit a ticket or bug report whenever you need help.'
                  : 'No tickets match your current filter.'}
              </div>
            ) : (
              <div style={{ display: 'grid', gap: 10 }}>
                {filteredTickets.map((t) => {
                  const sla = getSlaLabel(t);
                  const isSelected = selectedTicketId === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => void openTicketDetail(t.id)}
                      style={{
                        textAlign: 'left',
                        padding: '14px 16px',
                        borderRadius: 12,
                        border: isSelected ? '1px solid #7c3aed' : '1px solid #e2e8f0',
                        background: isSelected ? '#f5f3ff' : '#ffffff',
                        cursor: 'pointer',
                        display: 'grid',
                        gap: 8,
                        width: '100%',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 11.5, fontWeight: 700, color: '#6d28d9', fontFamily: 'var(--font-mono)' }}>
                            {t.ticket_number}
                          </div>
                          <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a', marginTop: 2 }}>
                            {t.subject}
                          </div>
                        </div>
                        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                          <span
                            style={{
                              ...getStatusBadgeStyle(t.status),
                              padding: '2px 9px',
                              borderRadius: 999,
                              fontSize: 11.5,
                              fontWeight: 700,
                              textTransform: 'capitalize',
                            }}
                          >
                            {t.status.replace('_', ' ')}
                          </span>
                          <span
                            style={{
                              ...getPriorityBadgeStyle(t.priority),
                              padding: '2px 9px',
                              borderRadius: 999,
                              fontSize: 11.5,
                              fontWeight: 600,
                              textTransform: 'capitalize',
                            }}
                          >
                            {t.priority}
                          </span>
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap', fontSize: 12, color: '#64748b' }}>
                        <span>Category: {getCategoryLabel(t.category)}</span>
                        {typeof t.reply_count === 'number' && (
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                            <MessageSquare size={12} /> {t.reply_count}
                          </span>
                        )}
                        {sla && (
                          <span
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 4,
                              color: sla.overdue ? '#b91c1c' : '#6d28d9',
                              fontWeight: 600,
                            }}
                          >
                            {sla.overdue ? <AlertCircle size={12} /> : <Clock size={12} />} {sla.text}
                          </span>
                        )}
                        <span style={{ marginLeft: 'auto' }}>Updated {formatDateTime(t.updated_at || t.created_at)}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </section>
        </div>

        {/* Ticket Thread Detail Drawer / Panel */}
        {selectedTicketId && (
          <div
            role="dialog"
            aria-modal="true"
            onClick={() => {
              setSelectedTicketId(null);
              setSelectedTicket(null);
            }}
            style={{
              position: 'fixed',
              inset: 0,
              background: 'rgba(15, 23, 42, 0.35)',
              display: 'flex',
              justifyContent: 'flex-end',
              zIndex: 120,
            }}
          >
            <div
              onClick={(e) => e.stopPropagation()}
              style={{
                width: 'min(540px, 100vw)',
                height: '100%',
                background: '#ffffff',
                borderLeft: '1px solid #e2e8f0',
                display: 'flex',
                flexDirection: 'column',
                boxShadow: '-8px 0 32px rgba(15, 23, 42, 0.12)',
              }}
            >
              {/* Drawer Header */}
              <div
                style={{
                  padding: '18px 20px',
                  borderBottom: '1px solid #e2e8f0',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  gap: 12,
                }}
              >
                <div style={{ minWidth: 0 }}>
                  {selectedTicket ? (
                    <>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        <span style={{ fontSize: 12, fontWeight: 700, color: '#6d28d9', fontFamily: 'var(--font-mono)' }}>
                          {selectedTicket.ticket_number}
                        </span>
                        <span
                          style={{
                            ...getStatusBadgeStyle(selectedTicket.status),
                            padding: '2px 9px',
                            borderRadius: 999,
                            fontSize: 11,
                            fontWeight: 700,
                            textTransform: 'capitalize',
                          }}
                        >
                          {selectedTicket.status.replace('_', ' ')}
                        </span>
                      </div>
                      <h3 style={{ margin: '6px 0 0', fontSize: 16.5, fontWeight: 800, color: '#0f172a' }}>
                        {selectedTicket.subject}
                      </h3>
                    </>
                  ) : (
                    <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Ticket Details</h3>
                  )}
                </div>
                <button
                  type="button"
                  aria-label="Close ticket details"
                  onClick={() => {
                    setSelectedTicketId(null);
                    setSelectedTicket(null);
                  }}
                  style={{
                    border: '1px solid #e2e8f0',
                    background: '#ffffff',
                    borderRadius: 8,
                    width: 30,
                    height: 30,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                    color: '#475569',
                  }}
                >
                  <X size={15} />
                </button>
              </div>

              {/* Drawer Body */}
              <div style={{ flex: 1, overflowY: 'auto', padding: 20, display: 'grid', gap: 14, alignContent: 'start' }}>
                {detailLoading || !selectedTicket ? (
                  <div style={{ padding: '2rem', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
                    Loading conversation…
                  </div>
                ) : (
                  <>
                    {/* Initial Ticket Message */}
                    <div
                      style={{
                        padding: 14,
                        borderRadius: 12,
                        background: '#f5f3ff',
                        border: '1px solid #ede9fe',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#6d28d9', fontWeight: 700, marginBottom: 6 }}>
                        <span>You ({getCategoryLabel(selectedTicket.category)})</span>
                        <span style={{ fontWeight: 500 }}>{formatDateTime(selectedTicket.created_at)}</span>
                      </div>
                      <div style={{ fontSize: 13.5, color: '#0f172a', whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>
                        {selectedTicket.message}
                      </div>
                    </div>

                    {/* Replies */}
                    {(selectedTicket.replies ?? []).length === 0 ? (
                      <div style={{ fontSize: 12.5, color: '#64748b', textAlign: 'center', padding: '12px 0' }}>
                        No replies yet. Our support team will respond shortly.
                      </div>
                    ) : (
                      (selectedTicket.replies ?? []).map((reply) => {
                        const isSelf = reply.sender_role === 'platform_user';
                        return (
                          <div
                            key={reply.id}
                            style={{
                              padding: 14,
                              borderRadius: 12,
                              background: isSelf ? '#f5f3ff' : '#f8fafc',
                              border: `1px solid ${isSelf ? '#ede9fe' : '#e2e8f0'}`,
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, fontWeight: 700, color: isSelf ? '#6d28d9' : '#0f172a', marginBottom: 5 }}>
                              <span>{isSelf ? 'You' : `${reply.sender_name} (Support)`}</span>
                              <span style={{ fontWeight: 500, color: '#64748b' }}>
                                {reply.formatted_date || formatDateTime(reply.created_at)}
                              </span>
                            </div>
                            <div style={{ fontSize: 13.5, color: '#0f172a', whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>
                              {reply.body}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </>
                )}
              </div>

              {/* Drawer Footer: Reply Composer + Status Toggle */}
              {selectedTicket && (
                <div style={{ padding: '14px 20px', borderTop: '1px solid #e2e8f0', background: '#f8fafc', display: 'grid', gap: 10 }}>
                  <form onSubmit={handleSendReply} style={{ display: 'grid', gap: 8 }}>
                    <textarea
                      rows={3}
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      placeholder="Write a reply to support…"
                      style={{
                        width: '100%',
                        padding: '9px 12px',
                        borderRadius: 10,
                        border: '1px solid #cbd5e1',
                        fontSize: 13.5,
                        color: '#0f172a',
                        background: '#ffffff',
                        resize: 'vertical',
                        boxSizing: 'border-box',
                        fontFamily: 'inherit',
                        minHeight: 72,
                      }}
                    />
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      {selectedTicket.status === 'closed' ? (
                        <button
                          type="button"
                          disabled={statusUpdating}
                          onClick={() => void handleUpdateStatus('open')}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 5,
                            padding: '8px 12px',
                            borderRadius: 9,
                            border: '1px solid #ddd6fe',
                            background: '#f5f3ff',
                            color: '#6d28d9',
                            fontSize: 12.5,
                            fontWeight: 600,
                            cursor: 'pointer',
                          }}
                        >
                          <RotateCcw size={13} /> Reopen Ticket
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={statusUpdating}
                          onClick={() => void handleUpdateStatus('closed')}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 5,
                            padding: '8px 12px',
                            borderRadius: 9,
                            border: '1px solid #e2e8f0',
                            background: '#ffffff',
                            color: '#475569',
                            fontSize: 12.5,
                            fontWeight: 600,
                            cursor: 'pointer',
                          }}
                        >
                          <CheckCircle2 size={13} /> Close Ticket
                        </button>
                      )}
                      <button
                        type="submit"
                        disabled={replySending || !replyText.trim()}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 6,
                          padding: '8px 16px',
                          borderRadius: 9,
                          border: '1px solid #7c3aed',
                          background: replySending || !replyText.trim() ? '#a78bfa' : '#7c3aed',
                          color: '#ffffff',
                          fontSize: 13,
                          fontWeight: 700,
                          cursor: replySending || !replyText.trim() ? 'not-allowed' : 'pointer',
                        }}
                      >
                        {replySending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                        Send Reply
                      </button>
                    </div>
                  </form>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Quick FAQ Section */}
        <section
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 16,
            padding: 20,
            display: 'grid',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <HelpCircle size={18} color="#7c3aed" />
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>Quick FAQ</h2>
          </div>
          <div style={{ display: 'grid', gap: 8 }}>
            {faqs.map((faq) => {
              const isOpen = openFaqId === faq.id;
              return (
                <div
                  key={faq.id}
                  style={{
                    border: `1px solid ${isOpen ? '#ddd6fe' : '#e2e8f0'}`,
                    background: isOpen ? '#f5f3ff' : '#ffffff',
                    borderRadius: 12,
                    overflow: 'hidden',
                  }}
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaqId(isOpen ? null : faq.id)}
                    style={{
                      width: '100%',
                      padding: '12px 16px',
                      border: 'none',
                      background: 'transparent',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 12,
                      textAlign: 'left',
                      cursor: 'pointer',
                    }}
                  >
                    <span style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>{faq.question}</span>
                    {isOpen ? <ChevronUp size={16} color="#6d28d9" /> : <ChevronDown size={16} color="#64748b" />}
                  </button>
                  {isOpen && (
                    <div style={{ padding: '0 16px 14px', fontSize: 13, color: '#475569', lineHeight: 1.55 }}>
                      {faq.answer}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </IndividualShell>
  );
}
