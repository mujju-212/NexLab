'use client';

import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  LifeBuoy,
  Loader2,
  Lock,
  MessageSquare,
  Plus,
  RefreshCw,
  Search,
  Send,
  Trash2,
  Pencil,
  UserCheck,
  X,
  BookOpen,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import TablePagination from '@/components/ui/TablePagination';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import { apiClient } from '@/services/api-client';
import {
  adminOpsService,
  adminService,
  type AdminSupportCounts,
  type AdminSupportTicket,
  type CannedReply,
  type SupportAgent,
} from '@/services/admin.service';

interface SupportTicketRow extends AdminSupportTicket {
  requester_role?: string;
  assigned_to_name?: string | null;
  assigned_to_email?: string | null;
  sla_breached?: boolean;
  sla_first_response_due?: string | null;
  sla_resolution_due?: string | null;
  first_responded_at?: string | null;
  attachments?: Array<{ name?: string; filename?: string; url?: string; content_type?: string; size?: number } | string>;
  context?: Record<string, unknown>;
}

interface SupportListResponse {
  tickets: SupportTicketRow[];
  counts: AdminSupportCounts & { sla_breached?: number };
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

function safeAttachmentUrl(raw: unknown): string | null {
  if (typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  if (trimmed.startsWith('/') && !trimmed.startsWith('//') && !trimmed.startsWith('/\\')) {
    return trimmed;
  }
  return null;
}

interface CannedReplyRow extends CannedReply {
  shortcut?: string | null;
}

const ROLE_TABS = [
  { id: 'all', label: 'All' },
  { id: 'institution_admin', label: 'Institutions' },
  { id: 'instructor', label: 'Instructors' },
  { id: 'student', label: 'Students' },
  { id: 'platform_user', label: 'Direct Users' },
] as const;

const STATUS_STYLE: Record<string, { bg: string; color: string; border: string }> = {
  open: { bg: '#fffbeb', color: '#b45309', border: '#fde68a' },
  in_progress: { bg: '#f5f3ff', color: '#6d28d9', border: '#ddd6fe' },
  resolved: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' },
  closed: { bg: '#f8fafc', color: '#475569', border: '#cbd5e1' },
};

const PRIORITY_STYLE: Record<string, { bg: string; color: string }> = {
  urgent: { bg: '#fef2f2', color: '#b91c1c' },
  high: { bg: '#fff7ed', color: '#c2410c' },
  medium: { bg: '#f5f3ff', color: '#6d28d9' },
  low: { bg: '#f1f5f9', color: '#475569' },
};

function getSlaStatus(ticket: SupportTicketRow): { label: 'On Track' | 'At Risk' | 'Breached' | 'SLA Met'; bg: string; color: string; border: string } {
  if (ticket.sla_breached) {
    return { label: 'Breached', bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' };
  }
  if (ticket.status === 'resolved' || ticket.status === 'closed') {
    return { label: 'SLA Met', bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' };
  }
  const now = Date.now();
  const dueRaw = !ticket.first_responded_at && ticket.sla_first_response_due
    ? ticket.sla_first_response_due
    : ticket.sla_resolution_due;
  if (dueRaw) {
    const dueMs = new Date(dueRaw).getTime();
    if (!Number.isNaN(dueMs)) {
      if (dueMs < now) {
        return { label: 'Breached', bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' };
      }
      if (dueMs - now < 2 * 60 * 60 * 1000) {
        return { label: 'At Risk', bg: '#fffbeb', color: '#b45309', border: '#fde68a' };
      }
    }
  }
  return { label: 'On Track', bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' };
}

function formatCategory(category?: string | null): string {
  if (!category) return 'General';
  return category
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function normalizePriority(p?: string | null): string {
  const v = (p || 'medium').toLowerCase();
  return v === 'normal' ? 'medium' : v;
}

function roleLabel(role?: string) {
  switch (role) {
    case 'institution_admin': return 'Institution Admin';
    case 'instructor': return 'Instructor';
    case 'student': return 'Student';
    case 'platform_user': return 'Direct User';
    default: return role ? role.replace(/_/g, ' ') : 'User';
  }
}

function SupportDeskContent() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const institutionIdParam = searchParams.get('institution_id') || '';
  const ticketIdParam = searchParams.get('ticket') || '';

  const [roleFilter, setRoleFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [priorityFilter, setPriorityFilter] = useState<string>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [slaFilter, setSlaFilter] = useState<string>('all');
  const [searchInput, setSearchInput] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [page, setPage] = useState<number>(1);
  const [perPage, setPerPage] = useState<number>(20);

  const [selectedId, setSelectedId] = useState<string | null>(ticketIdParam || null);
  useEffect(() => {
    if (ticketIdParam) setSelectedId(ticketIdParam);
  }, [ticketIdParam]);
  const [replyText, setReplyText] = useState('');
  const [isInternal, setIsInternal] = useState(false);

  const [editStatus, setEditStatus] = useState('open');
  const [editPriority, setEditPriority] = useState('medium');
  const [editAssignee, setEditAssignee] = useState('');
  const [resolutionNote, setResolutionNote] = useState('');

  // Manage Canned Replies modal
  const [cannedModalOpen, setCannedModalOpen] = useState(false);
  const [editingReply, setEditingReply] = useState<CannedReplyRow | null>(null);
  const [cannedTitle, setCannedTitle] = useState('');
  const [cannedCategory, setCannedCategory] = useState('general');
  const [cannedBody, setCannedBody] = useState('');

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    if (!cannedModalOpen && !selectedId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (cannedModalOpen) setCannedModalOpen(false);
        else if (selectedId) setSelectedId(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [cannedModalOpen, selectedId]);

  const ticketsQuery = useQuery<SupportListResponse>({
    queryKey: [
      'admin-support-tickets',
      { roleFilter, statusFilter, priorityFilter, categoryFilter, slaFilter, debouncedSearch, institutionIdParam, page, perPage },
    ],
    queryFn: async () => {
      const { data } = await apiClient.get<SupportListResponse>('/admin/support/tickets', {
        params: {
          requester_role: roleFilter !== 'all' ? roleFilter : undefined,
          status: statusFilter !== 'all' ? statusFilter : undefined,
          priority: priorityFilter !== 'all' ? normalizePriority(priorityFilter) : undefined,
          category: categoryFilter !== 'all' ? categoryFilter : undefined,
          sla_breached: slaFilter !== 'all' ? slaFilter : undefined,
          institution_id: institutionIdParam || undefined,
          q: debouncedSearch || undefined,
          page,
          per_page: perPage,
        },
      });
      return data;
    },
  });

  const agentsQuery = useQuery<{ agents: SupportAgent[] }>({
    queryKey: ['admin-support-agents'],
    queryFn: () => adminOpsService.getSupportAgents(),
    staleTime: 60_000,
  });

  const cannedQuery = useQuery<CannedReplyRow[]>({
    queryKey: ['admin-support-canned-replies'],
    queryFn: async () => {
      const { data } = await apiClient.get<{ canned_replies?: CannedReplyRow[]; replies?: CannedReplyRow[] }>(
        '/admin/support/canned-replies',
      );
      return data.canned_replies ?? data.replies ?? [];
    },
    staleTime: 30_000,
  });

  const detailQuery = useQuery<SupportTicketRow>({
    queryKey: ['admin-support-ticket', selectedId],
    queryFn: async () => {
      const res = await adminService.getSupportTicket(selectedId!);
      return res.ticket as SupportTicketRow;
    },
    enabled: Boolean(selectedId),
  });

  useEffect(() => {
    const t = detailQuery.data;
    if (!t) return;
    setEditStatus(t.status);
    setEditPriority(normalizePriority(t.priority));
    setEditAssignee(t.assigned_to_user_id || '');
    setResolutionNote(t.resolution_note || '');
  }, [detailQuery.data]);

  const detailRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!selectedId) return;
    if (typeof window !== 'undefined' && window.innerWidth <= 640) {
      const id = window.setTimeout(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 60);
      return () => window.clearTimeout(id);
    }
  }, [selectedId]);

  const replyMutation = useMutation({
    mutationFn: async () => {
      if (!selectedId || !replyText.trim()) throw new Error('Reply text required');
      return adminService.replySupportTicket(selectedId, replyText.trim(), isInternal);
    },
    onSuccess: (res) => {
      queryClient.setQueryData(['admin-support-ticket', selectedId], res.ticket);
      queryClient.invalidateQueries({ queryKey: ['admin-support-tickets'] });
      setReplyText('');
      toast.success(isInternal ? 'Internal note saved.' : 'Reply sent & requester notified.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not post reply.';
      toast.error(msg);
    },
  });

  const updateMetaMutation = useMutation({
    mutationFn: async () => {
      if (!selectedId) throw new Error('No ticket selected');
      const { data } = await apiClient.patch<{ ticket: SupportTicketRow }>(`/admin/support/tickets/${selectedId}`, {
        status: editStatus,
        priority: editPriority,
        assigned_to_user_id: editAssignee || null,
        resolution_note: resolutionNote,
      });
      return data.ticket;
    },
    onSuccess: (ticket) => {
      queryClient.setQueryData(['admin-support-ticket', selectedId], ticket);
      queryClient.invalidateQueries({ queryKey: ['admin-support-tickets'] });
      toast.success('Ticket updated.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not update ticket.';
      toast.error(msg);
    },
  });

  const saveCannedMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        title: cannedTitle.trim(),
        category: cannedCategory.trim() || 'general',
        body: cannedBody.trim(),
      };
      if (!payload.title || !payload.body) throw new Error('Title and body are required.');
      if (editingReply) {
        const { data } = await apiClient.patch<{ canned_reply: CannedReplyRow }>(
          `/admin/support/canned-replies/${editingReply.id}`,
          payload,
        );
        return data.canned_reply;
      }
      const { data } = await apiClient.post<{ canned_reply: CannedReplyRow }>(
        '/admin/support/canned-replies',
        payload,
      );
      return data.canned_reply;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-support-canned-replies'] });
      setEditingReply(null);
      setCannedTitle('');
      setCannedCategory('general');
      setCannedBody('');
      toast.success(editingReply ? 'Canned reply updated.' : 'Canned reply created.');
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { error?: string } }; message?: string })?.response?.data?.error
        || (err as Error)?.message
        || 'Could not save canned reply.';
      toast.error(msg);
    },
  });

  const deleteCannedMutation = useMutation({
    mutationFn: async (id: string) => {
      await apiClient.delete(`/admin/support/canned-replies/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-support-canned-replies'] });
      toast.success('Canned reply deleted.');
    },
    onError: () => toast.error('Could not delete canned reply.'),
  });

  const tickets = useMemo(() => {
    const raw = ticketsQuery.data?.tickets ?? [];
    const rank: Record<string, number> = { urgent: 0, high: 1, medium: 2, low: 3 };
    return [...raw].sort((a, b) => {
      const pa = rank[normalizePriority(a.priority)] ?? 2;
      const pb = rank[normalizePriority(b.priority)] ?? 2;
      if (pa !== pb) return pa - pb;
      const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
      const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
      return tb - ta;
    });
  }, [ticketsQuery.data?.tickets]);
  const totalItems = ticketsQuery.data?.total ?? tickets.length;
  const counts = ticketsQuery.data?.counts ?? {
    total: 0, open: 0, in_progress: 0, resolved: 0, closed: 0, urgent_open: 0, sla_breached: 0,
  };
  const agents = agentsQuery.data?.agents ?? [];
  const cannedReplies = cannedQuery.data ?? [];
  const selected = detailQuery.data ?? null;

  const kpiCards = useMemo(() => [
    { label: 'Open Tickets', value: counts.open, color: '#b45309', bg: '#fffbeb', icon: <Clock size={16} /> },
    { label: 'In Progress', value: counts.in_progress, color: '#7c3aed', bg: '#f5f3ff', icon: <MessageSquare size={16} /> },
    { label: 'SLA Breached', value: counts.sla_breached ?? 0, color: '#dc2626', bg: '#fef2f2', icon: <AlertTriangle size={16} /> },
    { label: 'Resolved / Closed', value: counts.resolved + counts.closed, color: '#059669', bg: '#ecfdf5', icon: <CheckCircle2 size={16} /> },
  ], [counts]);

  const startEditCanned = (r: CannedReplyRow) => {
    setEditingReply(r);
    setCannedTitle(r.title);
    setCannedCategory(r.category || 'general');
    setCannedBody(r.body);
  };

  return (
    <AdminShell activePage="Support Desk">
      <style>{`
        .sup-kpi-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
          gap: 12px;
        }
        .sup-kpi-card {
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 12px;
          padding: 16px 18px;
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 8px;
        }
        .sup-kpi-val {
          font-size: 24px;
          font-weight: 800;
          color: #0f172a;
          margin-top: 2px;
        }
        /* world-class support mobile fade */
        @media (max-width: 640px) { .sup-kpi-grid, .sup-role-tabs { padding-right: 24px !important; -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 24px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 24px), transparent); } }
        .sup-role-tabs {
          display: flex;
          gap: 6px;
          flex-wrap: wrap;
          border-bottom: 1px solid #e2e8f0;
          padding-bottom: 10px;
        }
        .sup-desktop-table {
          display: block;
          overflow-x: auto;
        }
        .sup-mobile-cards {
          display: none;
        }
        @media (max-width: 640px) {
          .sup-kpi-grid {
            display: flex;
            overflow-x: auto;
            gap: 8px;
            padding-bottom: 4px;
            scrollbar-width: none;
            -webkit-overflow-scrolling: touch;
          }
          .sup-kpi-grid::-webkit-scrollbar {
            display: none;
          }
          .sup-kpi-card {
            flex: 0 0 132px;
            padding: 10px 12px;
          }
          .sup-kpi-val {
            font-size: 19px;
          }
          .sup-kpi-card {
            padding: 12px;
          }
          .sup-kpi-val {
            font-size: 20px;
          }
          .sup-role-tabs {
            flex-wrap: nowrap;
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
            scrollbar-width: none;
          }
          .sup-role-tabs::-webkit-scrollbar {
            display: none;
          }
          .sup-role-tabs button {
            white-space: nowrap;
            flex-shrink: 0;
          }
          .sup-split-layout {
            grid-template-columns: 1fr !important;
          }
          .sup-desktop-table {
            display: none;
          }
          .sup-mobile-cards {
            display: flex;
            flex-direction: column;
            gap: 10px;
            padding: 12px;
          }
        }
      `}</style>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, paddingBottom: 104 }}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em' }}>
              Unified Support Desk
            </h1>
            <p style={{ margin: '4px 0 0', fontSize: 13.5, color: '#475569' }}>
              Manage tickets across institutions, instructors, students, and direct users with SLA tracking and canned replies.
              {institutionIdParam ? (
                <span style={{ marginLeft: 8, padding: '2px 8px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9', fontSize: 11.5, fontWeight: 700 }}>
                  Institution Filter: {institutionIdParam.slice(0, 12)}
                </span>
              ) : null}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'nowrap', overflowX: 'auto', paddingBottom: 2 }}>
            <button
              type="button"
              onClick={() => setCannedModalOpen(true)}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 13px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 13, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}
            >
              <BookOpen size={14} /> Manage Canned Replies
            </button>
            <button
              type="button"
              onClick={() => void ticketsQuery.refetch()}
              disabled={ticketsQuery.isFetching}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 13px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: 13, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}
            >
              <RefreshCw size={14} className={ticketsQuery.isFetching ? 'animate-spin' : ''} /> Refresh
            </button>
          </div>
        </div>

        {/* KPI Strip */}
        <div className="sup-kpi-grid">
          {kpiCards.map((card) => (
            <div key={card.label} className="sup-kpi-card">
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 11.5, color: '#475569', fontWeight: 600 }}>{card.label}</div>
                <div className="sup-kpi-val">{card.value}</div>
              </div>
              <div style={{ width: 32, height: 32, flexShrink: 0, borderRadius: 10, background: card.bg, color: card.color, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                {card.icon}
              </div>
            </div>
          ))}
        </div>

        {/* Role Filter Tabs */}
        <div className="sup-role-tabs">
          {ROLE_TABS.map((rt) => {
            const active = roleFilter === rt.id;
            return (
              <button
                key={rt.id}
                type="button"
                onClick={() => { setRoleFilter(rt.id); setPage(1); }}
                style={{
                  padding: '7px 14px',
                  borderRadius: 8,
                  border: `1px solid ${active ? '#7c3aed' : '#e2e8f0'}`,
                  background: active ? '#7c3aed' : '#ffffff',
                  color: active ? '#ffffff' : '#475569',
                  fontSize: 12.5,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {rt.label}
              </button>
            );
          })}
        </div>

        {/* Main Split Layout */}
        <div className="sup-split-layout" style={{ display: 'grid', gridTemplateColumns: selectedId ? 'minmax(0, 1.35fr) minmax(340px, 0.9fr)' : '1fr', gap: 16, alignItems: 'start' }}>
          {/* Queue Table Card */}
          <section style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            {/* Filter bar */}
            <div style={{ padding: '12px 16px', borderBottom: '1px solid #e2e8f0', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between', background: '#f8fafc' }}>
              <div style={{ position: 'relative', flex: '1 1 210px', maxWidth: 300 }}>
                <Search size={14} color="#64748b" style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)' }} />
                <input
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search ticket #, subject, message..."
                  style={{ width: '100%', boxSizing: 'border-box', padding: '7px 10px 7px 32px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', fontSize: 12.5, color: '#0f172a' }}
                />
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <select
                  aria-label="Filter by status"
                  value={statusFilter}
                  onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', fontSize: 12.5, color: '#0f172a' }}
                >
                  <option value="all">All Statuses</option>
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="resolved">Resolved</option>
                  <option value="closed">Closed</option>
                </select>
                <select
                  aria-label="Filter by priority"
                  value={priorityFilter}
                  onChange={(e) => { setPriorityFilter(e.target.value); setPage(1); }}
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', fontSize: 12.5, color: '#0f172a' }}
                >
                  <option value="all">All Priorities</option>
                  <option value="urgent">Urgent</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
                <select
                  aria-label="Filter by category"
                  value={categoryFilter}
                  onChange={(e) => { setCategoryFilter(e.target.value); setPage(1); }}
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', fontSize: 12.5, color: '#0f172a' }}
                >
                  <option value="all">All Categories</option>
                  <option value="technical">Technical</option>
                  <option value="bug">Bug Report</option>
                  <option value="feature_request">Feature Request</option>
                  <option value="billing">Billing</option>
                  <option value="account">Account</option>
                  <option value="general">General</option>
                </select>
                <select
                  aria-label="Filter by SLA"
                  value={slaFilter}
                  onChange={(e) => { setSlaFilter(e.target.value); setPage(1); }}
                  style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#ffffff', fontSize: 12.5, color: '#0f172a' }}
                >
                  <option value="all">All SLA</option>
                  <option value="true">SLA Breached</option>
                  <option value="false">Within SLA</option>
                </select>
              </div>
            </div>

            {ticketsQuery.isLoading ? (
              <div style={{ padding: 20 }}>
                <RouteSkeleton label="Loading tickets…" variant="table" />
              </div>
            ) : ticketsQuery.isError ? (
              <div style={{ padding: 36, textAlign: 'center', color: '#b91c1c', fontSize: 13 }}>
                Failed to load support tickets. Please click Refresh to try again.
              </div>
            ) : tickets.length === 0 ? (
              <div style={{ padding: 48, textAlign: 'center' }}>
                <LifeBuoy size={28} color="#94a3b8" style={{ margin: '0 auto 10px' }} />
                <div style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>No matching support tickets</div>
                <p style={{ fontSize: 12.5, color: '#475569', margin: '4px 0 0' }}>Adjust your role, status, priority, or SLA filters.</p>
              </div>
            ) : (
              <>
                <div className="sup-desktop-table">
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                    <thead>
                      <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569', fontSize: 11.5, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                        <th style={{ padding: '10px 14px', fontWeight: 700 }}>Ticket</th>
                        <th style={{ padding: '10px 12px', fontWeight: 700 }}>Requester</th>
                        <th style={{ padding: '10px 12px', fontWeight: 700 }}>Priority</th>
                        <th style={{ padding: '10px 12px', fontWeight: 700 }}>Status</th>
                        <th style={{ padding: '10px 12px', fontWeight: 700 }}>SLA</th>
                        <th style={{ padding: '10px 12px', fontWeight: 700 }}>Assignee</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tickets.map((t) => {
                        const st = STATUS_STYLE[t.status] || STATUS_STYLE.open;
                        const prKey = normalizePriority(t.priority);
                        const pr = PRIORITY_STYLE[prKey] || PRIORITY_STYLE.medium;
                        const sla = getSlaStatus(t);
                        const isSel = selectedId === t.id;
                        return (
                          <tr
                            key={t.id}
                            onClick={() => setSelectedId(t.id)}
                            style={{
                              borderBottom: '1px solid #f1f5f9',
                              background: isSel ? '#f5f3ff' : '#ffffff',
                              cursor: 'pointer',
                            }}
                          >
                            <td style={{ padding: '12px 14px', minWidth: 220 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
                                <span style={{ fontSize: 11.5, fontWeight: 700, color: '#7c3aed', fontFamily: 'JetBrains Mono, monospace' }}>
                                  #{t.ticket_number}
                                </span>
                                <span style={{ fontSize: 11, color: '#64748b' }}>· {t.reply_count ?? 0} {(t.reply_count ?? 0) === 1 ? 'reply' : 'replies'}</span>
                              </div>
                              <div style={{ fontWeight: 600, color: '#0f172a', lineHeight: 1.3 }}>{t.subject}</div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', fontSize: 11.5, color: '#64748b', marginTop: 4 }}>
                                <span style={{ padding: '1px 7px', borderRadius: 999, background: '#f1f5f9', border: '1px solid #e2e8f0', color: '#475569', fontSize: 10.5, fontWeight: 600 }}>
                                  {formatCategory(t.category)}
                                </span>
                                <span>{t.formatted_date}</span>
                              </div>
                            </td>
                            <td style={{ padding: '12px 12px', minWidth: 150 }}>
                              <div style={{ fontWeight: 600, color: '#0f172a', fontSize: 12.5 }}>{t.requester_name}</div>
                              {roleLabel(t.requester_role).toLowerCase() !== (t.requester_name || '').trim().toLowerCase() && (
                                <div style={{ fontSize: 11.5, color: '#475569' }}>{roleLabel(t.requester_role)}</div>
                              )}
                              {t.institution_name && (
                                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11, color: '#64748b', marginTop: 2 }}>
                                  <Building2 size={11} /> {t.institution_name}
                                </div>
                              )}
                            </td>
                            <td style={{ padding: '12px 12px', whiteSpace: 'nowrap' }}>
                              <span style={{ padding: '3px 8px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'uppercase', background: pr.bg, color: pr.color }}>
                                {prKey}
                              </span>
                            </td>
                            <td style={{ padding: '12px 12px', whiteSpace: 'nowrap' }}>
                              <span style={{ padding: '3px 8px', borderRadius: 999, fontSize: 11, fontWeight: 700, textTransform: 'capitalize', background: st.bg, color: st.color, border: `1px solid ${st.border}` }}>
                                {t.status.replace('_', ' ')}
                              </span>
                            </td>
                            <td style={{ padding: '12px 12px', whiteSpace: 'nowrap' }}>
                              <span style={{ padding: '3px 8px', borderRadius: 999, fontSize: 11, fontWeight: 700, background: sla.bg, color: sla.color, border: `1px solid ${sla.border}` }}>
                                {sla.label}
                              </span>
                            </td>
                            <td style={{ padding: '12px 12px', fontSize: 12, color: '#475569', whiteSpace: 'nowrap' }}>
                              {t.assigned_to_name ? (
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: '#0f172a', fontWeight: 500 }}>
                                  <UserCheck size={13} color="#7c3aed" /> {t.assigned_to_name}
                                </span>
                              ) : (
                                <span style={{ color: '#94a3b8' }}>Unassigned</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="sup-mobile-cards">
                  {tickets.map((t) => {
                    const st = STATUS_STYLE[t.status] || STATUS_STYLE.open;
                    const prKey = normalizePriority(t.priority);
                    const pr = PRIORITY_STYLE[prKey] || PRIORITY_STYLE.medium;
                    const sla = getSlaStatus(t);
                    const isSel = selectedId === t.id;
                    return (
                      <div
                        key={t.id}
                        role="button"
                        tabIndex={0}
                        onClick={() => setSelectedId(t.id)}
                        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedId(t.id); } }}
                        style={{
                          background: isSel ? '#f5f3ff' : '#ffffff',
                          border: `1px solid ${isSel ? '#c4b5fd' : '#e2e8f0'}`,
                          borderRadius: 10,
                          padding: '12px 13px',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 8,
                          cursor: 'pointer',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                          <span style={{ fontSize: 11.5, fontWeight: 700, color: '#7c3aed', fontFamily: 'JetBrains Mono, monospace' }}>
                            #{t.ticket_number}
                          </span>
                          <div style={{ display: 'inline-flex', gap: 5, flexWrap: 'wrap' }}>
                            <span style={{ padding: '2px 7px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', background: pr.bg, color: pr.color }}>
                              {prKey}
                            </span>
                            <span style={{ padding: '2px 7px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, textTransform: 'capitalize', background: st.bg, color: st.color, border: `1px solid ${st.border}` }}>
                              {t.status.replace('_', ' ')}
                            </span>
                          </div>
                        </div>
                        <div style={{ fontWeight: 700, fontSize: 13.5, color: '#0f172a', lineHeight: 1.35 }}>
                          {t.subject}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', fontSize: 11.5, color: '#475569' }}>
                          <span style={{ fontWeight: 600, color: '#0f172a' }}>{t.requester_name}</span>
                          {t.institution_name && (
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3, color: '#64748b' }}>
                              <Building2 size={11} /> {t.institution_name}
                            </span>
                          )}
                          <span style={{ padding: '1px 7px', borderRadius: 999, background: '#f1f5f9', border: '1px solid #e2e8f0', color: '#475569', fontSize: 10.5, fontWeight: 600 }}>
                            {formatCategory(t.category)}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, paddingTop: 6, borderTop: '1px solid #f1f5f9', fontSize: 11, color: '#64748b' }}>
                          <span style={{ padding: '2px 7px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: sla.bg, color: sla.color, border: `1px solid ${sla.border}` }}>
                            {sla.label}
                          </span>
                          <span>
                            {t.formatted_date} · {t.reply_count ?? 0} {(t.reply_count ?? 0) === 1 ? 'reply' : 'replies'}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}

            <TablePagination
              page={page}
              totalItems={totalItems}
              pageSize={perPage}
              onPageChange={setPage}
              onPageSizeChange={(size) => { setPerPage(size); setPage(1); }}
              itemLabel={totalItems === 1 ? 'ticket' : 'tickets'}
            />
          </section>

          {/* Detail Pane */}
          {selectedId && (
            <aside ref={detailRef} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, display: 'flex', flexDirection: 'column', gap: 14, scrollMarginTop: 16 }}>
              {detailQuery.isLoading ? (
                <div style={{ padding: 36, textAlign: 'center', color: '#7c3aed' }}>
                  <Loader2 size={22} className="animate-spin" style={{ margin: '0 auto 8px' }} />
                  <p style={{ fontSize: 12.5, color: '#475569', margin: 0 }}>Loading ticket thread…</p>
                </div>
              ) : !selected ? (
                <div style={{ padding: 24, textAlign: 'center', color: '#b91c1c', fontSize: 13 }}>
                  Could not load ticket details.
                </div>
              ) : (
                <>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                        <span style={{ fontSize: 12, fontWeight: 700, color: '#7c3aed', fontFamily: 'JetBrains Mono, monospace' }}>
                          #{selected.ticket_number}
                        </span>
                        {(() => {
                          const sla = getSlaStatus(selected);
                          return (
                            <span style={{ padding: '2px 8px', borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: sla.bg, color: sla.color, border: `1px solid ${sla.border}` }}>
                              SLA: {sla.label}
                            </span>
                          );
                        })()}
                      </div>
                      <h2 style={{ margin: '0 0 4px', fontSize: 16, fontWeight: 700, color: '#0f172a' }}>{selected.subject}</h2>
                      <div style={{ fontSize: 12, color: '#475569' }}>
                        {selected.requester_name} ({selected.requester_email}) · {roleLabel(selected.requester_role)}
                      </div>
                      {selected.institution_name && (
                        <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 2 }}>
                          {selected.institution_name}{selected.institution_code ? ` (${selected.institution_code})` : ''}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      aria-label="Close ticket detail"
                      onClick={() => setSelectedId(null)}
                      style={{ border: '1px solid #e2e8f0', background: '#f8fafc', borderRadius: 8, padding: 5, cursor: 'pointer', color: '#475569' }}
                    >
                      <X size={15} />
                    </button>
                  </div>

                  {/* Original Message */}
                  <div style={{ padding: '12px 14px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 13, color: '#0f172a', lineHeight: 1.55, whiteSpace: 'pre-wrap' }}>
                    {selected.message}
                  </div>

                  {/* Attachments */}
                  {Array.isArray(selected.attachments) && selected.attachments.length > 0 && (
                    <div style={{ padding: '10px 12px', borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: 6 }}>
                      <div style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                        Attachments ({selected.attachments.length})
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                        {selected.attachments.map((att, idx) => {
                          const isStr = typeof att === 'string';
                          const label = isStr ? att : (att.name || att.filename || att.url || `Attachment ${idx + 1}`);
                          const url = safeAttachmentUrl(isStr ? att : att?.url);
                          return url ? (
                            <a
                              key={idx}
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                              style={{ fontSize: 12.5, color: '#6d28d9', fontWeight: 600, textDecoration: 'underline', wordBreak: 'break-all' }}
                            >
                              {label}
                            </a>
                          ) : (
                            <span key={idx} style={{ fontSize: 12.5, color: '#334155', wordBreak: 'break-all' }}>{label}</span>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Auto-attached Diagnostics Context */}
                  {selected.context && typeof selected.context === 'object' && Object.keys(selected.context).length > 0 && (
                    <div style={{ padding: '10px 12px', borderRadius: 10, background: '#f5f3ff', border: '1px solid #ddd6fe', display: 'flex', flexDirection: 'column', gap: 6 }}>
                      <div style={{ fontSize: 11, fontWeight: 700, color: '#5b21b6', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                        Diagnostics Context
                      </div>
                      <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: '115px minmax(0, 1fr)', gap: '4px 8px', fontSize: 12 }}>
                        {Object.entries(selected.context).map(([k, v]) => {
                          if (v == null || v === '') return null;
                          const displayVal = typeof v === 'object' ? JSON.stringify(v) : String(v);
                          return (
                            <div key={k} style={{ display: 'contents' }}>
                              <dt style={{ color: '#6d28d9', fontWeight: 600, textTransform: 'capitalize' }}>
                                {k.replace(/_/g, ' ')}
                              </dt>
                              <dd style={{ margin: 0, color: '#1e293b', fontFamily: 'JetBrains Mono, monospace', fontSize: 11.5, wordBreak: 'break-word' }}>
                                {displayVal}
                              </dd>
                            </div>
                          );
                        })}
                      </dl>
                    </div>
                  )}

                  {/* Controls */}
                  <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: 10 }}>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                      <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, fontWeight: 600, color: '#475569' }}>
                        Status
                        <select value={editStatus} onChange={(e) => setEditStatus(e.target.value)} style={{ padding: '7px 8px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}>
                          <option value="open">Open</option>
                          <option value="in_progress">In Progress</option>
                          <option value="resolved">Resolved</option>
                          <option value="closed">Closed</option>
                        </select>
                      </label>
                      <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, fontWeight: 600, color: '#475569' }}>
                        Priority
                        <select value={editPriority} onChange={(e) => setEditPriority(e.target.value)} style={{ padding: '7px 8px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}>
                          <option value="low">Low</option>
                          <option value="medium">Medium</option>
                          <option value="high">High</option>
                          <option value="urgent">Urgent</option>
                        </select>
                      </label>
                    </div>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, fontWeight: 600, color: '#475569' }}>
                      Assignee
                      <select value={editAssignee} onChange={(e) => setEditAssignee(e.target.value)} style={{ padding: '7px 8px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}>
                        <option value="">Unassigned</option>
                        {agents.map((a) => (
                          <option key={a.id} value={a.id}>{a.full_name} ({a.email})</option>
                        ))}
                      </select>
                    </label>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, fontWeight: 600, color: '#475569' }}>
                      Resolution Note (visible to requester on resolve/close)
                      <input
                        type="text"
                        value={resolutionNote}
                        onChange={(e) => setResolutionNote(e.target.value)}
                        placeholder="Optional summary of fix..."
                        style={{ padding: '7px 9px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, color: '#0f172a' }}
                      />
                    </label>
                    <button
                      type="button"
                      disabled={updateMetaMutation.isPending}
                      onClick={() => updateMetaMutation.mutate()}
                      style={{ padding: '8px 12px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#ffffff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                    >
                      {updateMetaMutation.isPending ? 'Saving…' : 'Update Ticket'}
                    </button>
                  </div>

                  {/* Thread */}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 240, overflowY: 'auto' }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                      Conversation ({selected.replies?.length || 0})
                    </div>
                    {(!selected.replies || selected.replies.length === 0) ? (
                      <p style={{ margin: 0, fontSize: 12.5, color: '#94a3b8' }}>No replies yet.</p>
                    ) : (
                      selected.replies.map((r) => (
                        <div
                          key={r.id}
                          style={{
                            padding: '10px 12px',
                            borderRadius: 10,
                            background: r.is_internal ? '#fffbeb' : r.sender_role === 'platform_admin' ? '#f5f3ff' : '#f8fafc',
                            border: `1px solid ${r.is_internal ? '#fde68a' : r.sender_role === 'platform_admin' ? '#ddd6fe' : '#e2e8f0'}`,
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, marginBottom: 4 }}>
                            <strong style={{ color: '#0f172a', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                              {r.is_internal && <Lock size={11} color="#b45309" />}
                              {r.sender_name} {r.is_internal ? '(Internal Note)' : ''}
                            </strong>
                            <span style={{ color: '#64748b', fontSize: 10.5 }}>{r.formatted_date}</span>
                          </div>
                          <div style={{ fontSize: 12.5, color: '#334155', whiteSpace: 'pre-wrap' }}>{r.body}</div>
                        </div>
                      ))
                    )}
                  </div>

                  {/* Reply Composer + Canned Reply Picker */}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (replyText.trim()) replyMutation.mutate();
                    }}
                    style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
                  >
                    {cannedReplies.length > 0 && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <select
                          aria-label="Insert canned reply"
                          defaultValue=""
                          onChange={(e) => {
                            const found = cannedReplies.find((c) => c.id === e.target.value);
                            if (found) {
                              setReplyText((prev) => (prev ? `${prev}\n\n${found.body}` : found.body));
                            }
                            e.target.value = '';
                          }}
                          style={{ flex: 1, padding: '6px 9px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#f8fafc', fontSize: 12, color: '#0f172a' }}
                        >
                          <option value="">Insert canned reply…</option>
                          {cannedReplies.map((c) => (
                            <option key={c.id} value={c.id}>[{c.category || 'general'}] {c.title}</option>
                          ))}
                        </select>
                      </div>
                    )}
                    <textarea
                      rows={3}
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      placeholder={isInternal ? 'Write internal note (hidden from requester)…' : 'Reply to requester…'}
                      style={{ width: '100%', boxSizing: 'border-box', padding: '9px 11px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 12.5, color: '#0f172a', resize: 'vertical', fontFamily: 'inherit' }}
                    />
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#475569', cursor: 'pointer' }}>
                        <input type="checkbox" checked={isInternal} onChange={(e) => setIsInternal(e.target.checked)} />
                        Internal note only
                      </label>
                      <button
                        type="submit"
                        disabled={replyMutation.isPending || !replyText.trim()}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 14px', borderRadius: 8, border: 'none', background: isInternal ? '#b45309' : '#7c3aed', color: '#ffffff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                      >
                        {replyMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
                        {isInternal ? 'Save Note' : 'Send Reply'}
                      </button>
                    </div>
                  </form>
                </>
              )}
            </aside>
          )}
        </div>
      </div>

      {/* Manage Canned Replies Modal */}
      {cannedModalOpen && (
        <div
          onClick={() => setCannedModalOpen(false)}
          style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 12, width: '100%', maxWidth: 680, maxHeight: '88vh', overflowY: 'auto', padding: 22, display: 'flex', flexDirection: 'column', gap: 16 }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#0f172a' }}>Manage Canned Replies</h2>
                <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#475569' }}>Reusable response templates for the support team.</p>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setCannedModalOpen(false)}
                style={{ border: '1px solid #e2e8f0', background: '#f8fafc', borderRadius: 8, padding: 6, cursor: 'pointer', color: '#475569' }}
              >
                <X size={16} />
              </button>
            </div>

            {/* Form */}
            <div style={{ padding: 14, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 180px), 1fr))', gap: 8 }}>
                <input
                  type="text"
                  value={cannedTitle}
                  onChange={(e) => setCannedTitle(e.target.value)}
                  placeholder="Template title (e.g. Password Reset Guide)"
                  style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                />
                <input
                  type="text"
                  value={cannedCategory}
                  onChange={(e) => setCannedCategory(e.target.value)}
                  placeholder="Category (general)"
                  style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5 }}
                />
              </div>
              <textarea
                rows={3}
                value={cannedBody}
                onChange={(e) => setCannedBody(e.target.value)}
                placeholder="Template message body…"
                style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', fontSize: 12.5, fontFamily: 'inherit', resize: 'vertical' }}
              />
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                {editingReply && (
                  <button
                    type="button"
                    onClick={() => { setEditingReply(null); setCannedTitle(''); setCannedCategory('general'); setCannedBody(''); }}
                    style={{ padding: '7px 12px', borderRadius: 8, border: '1px solid #cbd5e1', background: '#fff', color: '#475569', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                  >
                    Cancel Edit
                  </button>
                )}
                <button
                  type="button"
                  disabled={saveCannedMutation.isPending || !cannedTitle.trim() || !cannedBody.trim()}
                  onClick={() => saveCannedMutation.mutate()}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 14px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}
                >
                  <Plus size={14} /> {editingReply ? 'Update Template' : 'Add Template'}
                </button>
              </div>
            </div>

            {/* List */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {cannedReplies.length === 0 ? (
                <p style={{ fontSize: 13, color: '#64748b', margin: 0, textAlign: 'center', padding: 20 }}>No canned replies saved yet.</p>
              ) : (
                cannedReplies.map((r) => (
                  <div key={r.id} style={{ padding: 12, borderRadius: 10, border: '1px solid #e2e8f0', background: '#ffffff', display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'flex-start' }}>
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                        <strong style={{ fontSize: 13, color: '#0f172a' }}>{r.title}</strong>
                        <span style={{ fontSize: 11, padding: '1px 7px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9', fontWeight: 600 }}>
                          {r.category || 'general'}
                        </span>
                      </div>
                      <p style={{ margin: 0, fontSize: 12.5, color: '#475569', whiteSpace: 'pre-wrap' }}>{r.body}</p>
                    </div>
                    <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                      <button
                        type="button"
                        aria-label={`Edit ${r.title}`}
                        onClick={() => startEditCanned(r)}
                        style={{ padding: 6, borderRadius: 6, border: '1px solid #cbd5e1', background: '#fff', color: '#475569', cursor: 'pointer' }}
                      >
                        <Pencil size={13} />
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete ${r.title}`}
                        onClick={async () => {
                          const ok = await confirmDialog({
                            title: 'Delete canned reply?',
                            message: `Remove template "${r.title}" permanently?`,
                            confirmLabel: 'Delete',
                            danger: true,
                          });
                          if (ok) deleteCannedMutation.mutate(r.id);
                        }}
                        style={{ padding: 6, borderRadius: 6, border: '1px solid #fecaca', background: '#fef2f2', color: '#b91c1c', cursor: 'pointer' }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </AdminShell>
  );
}

export default function PlatformSupportDeskPage() {
  return (
    <Suspense fallback={<RouteSkeleton label="Loading Support Desk…" variant="table" />}>
      <SupportDeskContent />
    </Suspense>
  );
}
