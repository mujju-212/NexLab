'use client';

import { useEffect, useState, useMemo, useRef, useCallback } from 'react';
import Link from 'next/link';
import { useQueryClient } from '@tanstack/react-query';
import InstitutionShell from '@/components/layout/InstitutionShell';
import AttachmentPreview, {
  ACCEPTED_ANNOUNCEMENT_FILES,
  MAX_ANNOUNCEMENT_FILE_MB,
} from '@/components/announcements/AttachmentPreview';
import { confirmDialog } from '@/components/ui/confirm';
import { toast } from '@/components/ui/toast';
import { institutionService } from '@/services/institution.service';
import { useAuthStore } from '@/store/auth-store';
import { getAvatarInitials } from '@/lib/name-utils';
import { SkeletonKpiRow, SkeletonTable, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';
import {
  Megaphone, Send, Clock, Eye, Users, FileText, CheckCircle2,
  Calendar, Paperclip, X, Search,
  BarChart3, Settings, ThumbsUp, Check, Bold,
  Italic, Underline, List, ListOrdered, Link as LinkIcon, Image as ImageIcon,
  Maximize2, Minimize2, Sparkles, Loader2, RefreshCw, Trash2,
  Pin, Pencil, XCircle, Radio, ShieldCheck, ExternalLink
} from 'lucide-react';
import styles from './announcements.module.css';

interface StatData {
  total_announcements: number;
  new_this_month: number;
  students_reached: number;
  delivery_rate_pct: number | null;
  total_views: number;
  open_rate_pct: number;
  scheduled_count: number;
  drafts_count: number;
}

interface AnnouncementItem {
  id: string;
  title: string;
  message: string;
  priority: 'normal' | 'important' | 'urgent';
  category: 'general' | 'cancellation' | 'schedule' | 'exam' | 'event';
  target: 'all' | 'students' | 'instructors' | 'custom';
  department_id?: string | null;
  academic_year?: number | null;
  batch_id?: string | null;
  section_id?: string | null;
  attachment_name?: string | null;
  attachment_url?: string | null;
  attachment_size?: string | null;
  is_pinned?: boolean;
  status: 'sent' | 'scheduled' | 'draft';
  send_at?: string | null;
  sent_at?: string | null;
  created_at: string;
  reach_count: number;
  views_count: number;
  likes_count: number;
  open_rate_pct: number;
  audience_label?: string;
  readers?: Array<{
    user_id: string;
    user_name: string;
    user_role: string;
    read_at: string | null;
    liked: boolean;
  }>;
}

function toDatetimeLocalValue(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function AnnouncementsPage() {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();

  // Stats
  const [statsLoading, setStatsLoading] = useState(true);
  const [stats, setStats] = useState<StatData>({
    total_announcements: 0,
    new_this_month: 0,
    students_reached: 0,
    delivery_rate_pct: null,
    total_views: 0,
    open_rate_pct: 0,
    scheduled_count: 0,
    drafts_count: 0,
  });

  // Active Tab: 'create' | 'scheduled' | 'sent' | 'drafts' | 'templates'
  const [activeTab, setActiveTab] = useState<'create' | 'scheduled' | 'sent' | 'drafts' | 'templates'>('create');

  // Edit State
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingStatus, setEditingStatus] = useState<'sent' | 'scheduled' | 'draft' | null>(null);

  // Form State
  const [title, setTitle] = useState('');
  const [message, setMessage] = useState('');
  const [target, setTarget] = useState<'all' | 'students' | 'instructors' | 'custom'>('students');
  const [priority, setPriority] = useState<'normal' | 'important' | 'urgent'>('normal');
  const [category, setCategory] = useState<'general' | 'cancellation' | 'schedule' | 'exam' | 'event'>('general');
  const [isPinned, setIsPinned] = useState(false);
  const [expandedEditor, setExpandedEditor] = useState(false);

  // Targeting Cascades
  const [departments, setDepartments] = useState<any[]>([]);
  const [years, setYears] = useState<any[]>([]);
  const [batches, setBatches] = useState<any[]>([]);
  const [sections, setSections] = useState<any[]>([]);

  const [selectedDept, setSelectedDept] = useState('');
  const [selectedYear, setSelectedYear] = useState('');
  const [selectedBatch, setSelectedBatch] = useState('');
  const [selectedSection, setSelectedSection] = useState('');

  const changeTarget = (next: 'all' | 'students' | 'instructors' | 'custom') => {
    setTarget(next);
    if (next !== 'custom') {
      setSelectedDept('');
      setSelectedYear('');
      setSelectedBatch('');
      setSelectedSection('');
    }
  };

  // Attachment
  const [attachment, setAttachment] = useState<{ name: string; url: string; size: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const composerRef = useRef<HTMLDivElement>(null);

  // Scheduling
  const [isScheduled, setIsScheduled] = useState(false);
  const [sendAtLocal, setSendAtLocal] = useState('');

  // Table & List State
  const [announcements, setAnnouncements] = useState<AnnouncementItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'sent' | 'scheduled' | 'draft'>('all');
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [rowBusyId, setRowBusyId] = useState<string | null>(null);

  // Preview Role Toggle
  const [previewRole, setPreviewRole] = useState<'student' | 'instructor'>('student');

  // Modals
  const [detailModalItem, setDetailModalItem] = useState<AnnouncementItem | null>(null);
  const [showAnalyticsModal, setShowAnalyticsModal] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);

  const showToast = (msg: string) => toast.info(msg);

  // Escape closes any open modal
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (detailModalItem) setDetailModalItem(null);
      else if (showAnalyticsModal) setShowAnalyticsModal(false);
      else if (showSettingsModal) setShowSettingsModal(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [detailModalItem, showAnalyticsModal, showSettingsModal]);

  // Debounce search
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchQuery.trim()), 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const loadStats = useCallback(async (fresh = false) => {
    try {
      if (fresh) queryClient.removeQueries({ queryKey: ['institution', 'announcements', 'stats'] });
      const data = await queryClient.fetchQuery({
        queryKey: ['institution', 'announcements', 'stats'],
        queryFn: () => institutionService.getAnnouncementStats(),
        staleTime: 30 * 1000,
      });
      setStats(data);
    } catch {
      // keep existing stats
    } finally {
      setStatsLoading(false);
    }
  }, [queryClient]);

  const loadAnnouncements = useCallback(async (statusOverride?: string, fresh = false, searchOverride?: string) => {
    setLoading(true);
    setListError(null);
    try {
      const currentStatus = statusOverride ?? (
        activeTab === 'drafts' ? 'draft' :
        activeTab === 'scheduled' ? 'scheduled' :
        activeTab === 'sent' ? 'sent' : 'all'
      );
      const effectiveSearch = searchOverride !== undefined ? searchOverride : debouncedSearch;
      if (fresh) {
        queryClient.removeQueries({ queryKey: ['institution', 'announcements', 'list'] });
      }
      const res = await queryClient.fetchQuery({
        queryKey: ['institution', 'announcements', 'list', currentStatus, effectiveSearch],
        queryFn: () => institutionService.listAnnouncements({
          status: currentStatus,
          search: effectiveSearch || undefined,
        }),
        staleTime: 15 * 1000,
      });
      setAnnouncements(res.announcements);
    } catch {
      setListError('Failed to load announcements. Please try again.');
    } finally {
      setLoading(false);
    }
  }, [activeTab, debouncedSearch, queryClient]);

  // Initial mount: load stats, announcements, departments, years, and default active-year batches (without pre-selecting selectedYear)
  useEffect(() => {
    void loadStats();
    queryClient.fetchQuery({
      queryKey: ['institution', 'departments'],
      queryFn: () => institutionService.listDepartments(),
      staleTime: 5 * 60 * 1000,
    }).then(setDepartments).catch(() => {});

    queryClient.fetchQuery({
      queryKey: ['institution', 'academic-years'],
      queryFn: () => institutionService.getAcademicYears(),
      staleTime: 5 * 60 * 1000,
    }).then(ys => {
      setYears(ys);
      const active = ys.find((y: any) => y.is_active) || ys[0];
      if (active) {
        institutionService.getBatches(active.id).then(setBatches).catch(() => {});
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    void loadAnnouncements();
  }, [loadAnnouncements]);

  // Filter batches by selected department when department metadata is present
  const visibleBatches = useMemo(() => {
    if (!selectedDept) return batches;
    return batches.filter((b: any) => !b.department_id || b.department_id === selectedDept);
  }, [batches, selectedDept]);

  const onDeptChange = (deptId: string) => {
    setSelectedDept(deptId);
    if (selectedBatch) {
      const stillValid = batches.some(
        (b: any) => b.id === selectedBatch && (!deptId || !b.department_id || b.department_id === deptId)
      );
      if (!stillValid) {
        setSelectedBatch('');
        setSelectedSection('');
        setSections([]);
      }
    }
  };

  const onYearChange = async (yearLabel: string) => {
    setSelectedYear(yearLabel);
    setSelectedBatch('');
    setSelectedSection('');
    setSections([]);
    if (!yearLabel) {
      const active = years.find((y: any) => y.is_active) || years[0];
      setBatches(active ? await institutionService.getBatches(active.id).catch(() => []) : []);
      return;
    }
    const year = years.find((y: any) => String(y.year_label).slice(0, 4) === yearLabel);
    setBatches(year ? await institutionService.getBatches(year.id).catch(() => []) : []);
  };

  const onBatchChange = async (batchId: string) => {
    setSelectedBatch(batchId);
    setSelectedSection('');
    setSections(batchId ? await institutionService.getSections(batchId).catch(() => []) : []);
  };

  // Handle Tab Switch — keep statusFilter synced
  const handleTabClick = (tab: typeof activeTab) => {
    setActiveTab(tab);
    if (tab === 'scheduled') setStatusFilter('scheduled');
    else if (tab === 'sent') setStatusFilter('sent');
    else if (tab === 'drafts') setStatusFilter('draft');
    else setStatusFilter('all');
  };

  const resetForm = () => {
    setEditingId(null);
    setEditingStatus(null);
    setTitle('');
    setMessage('');
    setPriority('normal');
    setCategory('general');
    setIsPinned(false);
    setTarget('students');
    setSelectedDept('');
    setSelectedYear('');
    setSelectedBatch('');
    setSelectedSection('');
    setAttachment(null);
    setIsScheduled(false);
    setSendAtLocal('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  // Rich-text toolbar insertion helper
  const applyFormat = (kind: 'bold' | 'italic' | 'underline' | 'bullet' | 'numbered' | 'link') => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart ?? message.length;
    const end = el.selectionEnd ?? message.length;
    const selected = message.slice(start, end);
    let replacement = selected;
    let cursorOffset = 0;

    if (kind === 'bold') {
      replacement = `**${selected || 'bold text'}**`;
      cursorOffset = selected ? replacement.length : 2;
    } else if (kind === 'italic') {
      replacement = `*${selected || 'italic text'}*`;
      cursorOffset = selected ? replacement.length : 1;
    } else if (kind === 'underline') {
      replacement = `__${selected || 'underlined text'}__`;
      cursorOffset = selected ? replacement.length : 2;
    } else if (kind === 'bullet') {
      const prefix = start > 0 && message[start - 1] !== '\n' ? '\n- ' : '- ';
      replacement = selected
        ? selected.split('\n').map(l => `- ${l}`).join('\n')
        : `${prefix}List item`;
      cursorOffset = replacement.length;
    } else if (kind === 'numbered') {
      const prefix = start > 0 && message[start - 1] !== '\n' ? '\n1. ' : '1. ';
      replacement = selected
        ? selected.split('\n').map((l, i) => `${i + 1}. ${l}`).join('\n')
        : `${prefix}First step`;
      cursorOffset = replacement.length;
    } else if (kind === 'link') {
      replacement = `[${selected || 'Resource link'}](https://)`;
      cursorOffset = replacement.length - 1;
    }

    const next = (message.slice(0, start) + replacement + message.slice(end)).slice(0, 2000);
    setMessage(next);
    requestAnimationFrame(() => {
      el.focus();
      const pos = Math.min(start + cursorOffset, next.length);
      el.setSelectionRange(pos, pos);
    });
  };

  // Quick Template Selection
  const applyTemplate = (type: 'cancellation' | 'schedule' | 'exam' | 'general') => {
    setEditingId(null);
    setEditingStatus(null);
    if (type === 'cancellation') {
      setTitle('Lab Cancelled Tomorrow');
      setMessage("Tomorrow's Data Structures lab (Section A) has been cancelled due to maintenance. The revised schedule will be shared soon. Apologies for the inconvenience.");
      setCategory('cancellation');
      setPriority('important');
      setAttachment(null);
      showToast('Loaded "Lab Cancellation" template.');
    } else if (type === 'schedule') {
      setTitle('Schedule Update: Revised Lab Timings');
      setMessage('Please note that all practical laboratory sessions will start 15 minutes earlier starting next week. Verify your updated slot allocations on the portal.');
      setCategory('schedule');
      setPriority('normal');
      setAttachment(null);
      showToast('Loaded "Schedule Update" template.');
    } else if (type === 'exam') {
      setTitle('Mid-Sem Practical Examination Guidelines');
      setMessage('Please review the examination rubric, test-case requirements, and assigned workstation numbers. The anti-collusion proctoring system will be active.');
      setCategory('exam');
      setPriority('important');
      setAttachment(null);
      showToast('Loaded "Exam Notice" template.');
    } else {
      setTitle('General Notice: Compiler Cloud Environment Upgrade');
      setMessage('All compiler runner sandboxes have been upgraded with latest language runtimes and updated package repositories. Contact the lab technician for any questions.');
      setCategory('general');
      setPriority('normal');
      setAttachment(null);
      showToast('Loaded "General Notice" template.');
    }
    if (activeTab !== 'create') setActiveTab('create');
  };

  // File Upload — real backend upload only, no fake blob: fallback
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > MAX_ANNOUNCEMENT_FILE_MB * 1024 * 1024) {
      toast.error(`File exceeds the ${MAX_ANNOUNCEMENT_FILE_MB} MB limit.`);
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    setUploading(true);
    try {
      const res = await institutionService.uploadAnnouncementFile(file);
      setAttachment({ name: res.filename, url: res.url, size: res.size });
      toast.success(`Uploaded ${res.filename}`);
    } catch (err: unknown) {
      const ex = err as { response?: { data?: { error?: string } }; message?: string };
      toast.error(ex?.response?.data?.error || ex?.message || 'File upload failed. Please check the file type and size.');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  // Start Editing an existing announcement
  const startEdit = async (ann: AnnouncementItem) => {
    setEditingId(ann.id);
    setEditingStatus(ann.status);
    setTitle(ann.title);
    setMessage(ann.message || '');
    setPriority(ann.priority || 'normal');
    setCategory(ann.category || 'general');
    setIsPinned(Boolean(ann.is_pinned));
    setTarget(ann.target || 'all');

    if (ann.target === 'custom') {
      setSelectedDept(ann.department_id || '');
      const yearStr = ann.academic_year ? String(ann.academic_year) : '';
      setSelectedYear(yearStr);
      if (yearStr) {
        const yearObj = years.find((y: any) => String(y.year_label).slice(0, 4) === yearStr);
        if (yearObj) {
          const loadedBatches = await institutionService.getBatches(yearObj.id).catch(() => []);
          setBatches(loadedBatches);
        }
      }
      setSelectedBatch(ann.batch_id || '');
      if (ann.batch_id) {
        const loadedSections = await institutionService.getSections(ann.batch_id).catch(() => []);
        setSections(loadedSections);
      } else {
        setSections([]);
      }
      setSelectedSection(ann.section_id || '');
    } else {
      setSelectedDept('');
      setSelectedYear('');
      setSelectedBatch('');
      setSelectedSection('');
    }

    if (ann.attachment_name && ann.attachment_url) {
      setAttachment({
        name: ann.attachment_name,
        url: ann.attachment_url,
        size: ann.attachment_size || 'File',
      });
    } else {
      setAttachment(null);
    }

    if (ann.status === 'scheduled' && ann.send_at) {
      setIsScheduled(true);
      setSendAtLocal(toDatetimeLocalValue(ann.send_at));
    } else {
      setIsScheduled(false);
      setSendAtLocal('');
    }

    setActiveTab('create');
    requestAnimationFrame(() => {
      composerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  };

  // Submit / Send / Update Announcement
  const handleSend = async (saveAsDraft = false) => {
    if (!title.trim()) {
      toast.error('Please enter an announcement title.');
      return;
    }
    if (!message.trim() && !saveAsDraft) {
      toast.error('Please enter the announcement message.');
      return;
    }
    if (!saveAsDraft && target === 'custom' && !selectedDept && !selectedYear && !selectedBatch && !selectedSection) {
      toast.error('Choose at least one department, academic year, batch, or section for a custom audience.');
      return;
    }

    setSending(true);
    try {
      const statusValue: 'sent' | 'scheduled' | 'draft' = editingId && editingStatus === 'sent'
        ? 'sent'
        : saveAsDraft
          ? 'draft'
          : isScheduled
            ? 'scheduled'
            : 'sent';

      let sendAtIso: string | undefined = undefined;
      if (statusValue === 'scheduled') {
        if (!sendAtLocal) {
          toast.error('Please choose a delivery date and time.');
          setSending(false);
          return;
        }
        const when = new Date(sendAtLocal);
        if (Number.isNaN(when.getTime()) || when.getTime() <= Date.now()) {
          toast.error('Scheduled delivery must be in the future.');
          setSending(false);
          return;
        }
        sendAtIso = when.toISOString();
      }

      const payload = {
        title: title.trim(),
        message: message.trim(),
        priority,
        category,
        target,
        is_pinned: isPinned,
        department_id: target === 'custom' ? (selectedDept || undefined) : undefined,
        academic_year: target === 'custom' && selectedYear ? Number(selectedYear) : undefined,
        batch_id: target === 'custom' ? (selectedBatch || undefined) : undefined,
        section_id: target === 'custom' ? (selectedSection || undefined) : undefined,
        attachment_name: attachment?.name ?? null,
        attachment_url: attachment?.url ?? null,
        attachment_size: attachment?.size ?? null,
        status: statusValue,
        send_at: sendAtIso,
      };

      if (editingId) {
        await institutionService.updateAnnouncement(editingId, payload);
        toast.success(
          statusValue === 'sent' && editingStatus !== 'sent'
            ? 'Announcement published.'
            : 'Announcement updated.'
        );
      } else {
        const res = await institutionService.createAnnouncement({
          ...payload,
          attachment_name: attachment?.name,
          attachment_url: attachment?.url,
          attachment_size: attachment?.size,
        });
        if (saveAsDraft) {
          toast.success('Announcement saved to Drafts.');
        } else if (statusValue === 'scheduled') {
          toast.success('Announcement scheduled successfully.');
        } else {
          toast.success(`Announcement sent to ${res.sent_to || 0} recipient${res.sent_to === 1 ? '' : 's'}.`);
        }
      }

      resetForm();
      await Promise.all([loadStats(true), loadAnnouncements(undefined, true)]);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast.error(e?.response?.data?.error || 'Failed to save announcement. Please try again.');
    } finally {
      setSending(false);
    }
  };

  // Pin / Unpin toggle
  const handleTogglePin = async (ann: AnnouncementItem) => {
    setRowBusyId(ann.id);
    try {
      const nextPinned = !ann.is_pinned;
      await institutionService.updateAnnouncement(ann.id, { is_pinned: nextPinned });
      toast.success(nextPinned ? `Pinned "${ann.title}".` : `Unpinned "${ann.title}".`);
      await loadAnnouncements(undefined, true);
    } catch {
      toast.error('Could not update pin status.');
    } finally {
      setRowBusyId(null);
    }
  };

  // Resend notification (sent rows only)
  const handleResend = async (ann: AnnouncementItem) => {
    if (!(await confirmDialog({
      title: 'Resend announcement alert?',
      message: `This will send a fresh notification alert for "${ann.title}" to all targeted recipients.`,
      confirmLabel: 'Resend',
    }))) return;
    setRowBusyId(ann.id);
    try {
      const res = await institutionService.resendAnnouncement(ann.id);
      toast.success(`Resent alert to ${res.reach_count} recipient${res.reach_count === 1 ? '' : 's'}.`);
      await Promise.all([loadStats(true), loadAnnouncements(undefined, true)]);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast.error(e?.response?.data?.error || 'Could not resend announcement.');
    } finally {
      setRowBusyId(null);
    }
  };

  // Cancel Scheduled Announcement
  const handleCancelScheduled = async (ann: AnnouncementItem) => {
    if (!(await confirmDialog({
      title: 'Cancel scheduled announcement?',
      message: `"${ann.title}" will be removed from the delivery queue.`,
      confirmLabel: 'Cancel Schedule',
      danger: true,
    }))) return;
    setRowBusyId(ann.id);
    try {
      await institutionService.cancelScheduledAnnouncement(ann.id);
      toast.success('Scheduled announcement cancelled.');
      if (editingId === ann.id) resetForm();
      await Promise.all([loadStats(true), loadAnnouncements(undefined, true)]);
    } catch {
      toast.error('Could not cancel scheduled announcement.');
    } finally {
      setRowBusyId(null);
    }
  };

  // Delete Announcement
  const handleDelete = async (id: string, name: string) => {
    if (!(await confirmDialog({ title: 'Delete announcement?', message: `"${name}" will be removed for all recipients. This cannot be undone.`, confirmLabel: 'Delete', danger: true }))) return;
    setRowBusyId(id);
    try {
      await institutionService.deleteAnnouncement(id);
      toast.success('Announcement deleted.');
      if (editingId === id) resetForm();
      await Promise.all([loadStats(true), loadAnnouncements(undefined, true)]);
    } catch {
      toast.error('Could not delete announcement.');
    } finally {
      setRowBusyId(null);
    }
  };

  // View Details Modal
  const openDetails = async (item: AnnouncementItem) => {
    try {
      const data = await queryClient.fetchQuery({
        queryKey: ['institution', 'announcements', 'details', item.id],
        queryFn: () => institutionService.getAnnouncementDetails(item.id),
        staleTime: 30 * 1000,
      });
      setDetailModalItem(data.announcement);
    } catch {
      setDetailModalItem(item);
    }
  };

  // Filtered Table Items
  const filteredAnnouncements = useMemo(() => {
    return announcements.filter(item => {
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matches =
          item.title.toLowerCase().includes(q) ||
          (item.message || '').toLowerCase().includes(q) ||
          (item.audience_label || '').toLowerCase().includes(q);
        if (!matches) return false;
      }
      if (statusFilter !== 'all' && item.status !== statusFilter) {
        return false;
      }
      return true;
    });
  }, [announcements, searchQuery, statusFilter]);

  const announcementsPagination = usePagination(filteredAnnouncements, 10);

  const previewAudienceLabel = useMemo(() => {
    if (target === 'all') return 'Everyone';
    if (target === 'students') return 'Students Only';
    if (target === 'instructors') return 'Instructors Only';
    const parts: string[] = [];
    const d = departments.find((x: any) => x.id === selectedDept);
    if (d) parts.push(d.name);
    if (selectedYear) parts.push(`Year ${selectedYear}`);
    const b = batches.find((x: any) => x.id === selectedBatch);
    if (b) parts.push(b.name);
    const s = sections.find((x: any) => x.id === selectedSection);
    if (s) parts.push(s.name);
    return parts.length ? parts.join(' • ') : 'Custom Audience';
  }, [target, departments, selectedDept, selectedYear, batches, selectedBatch, sections, selectedSection]);

  return (
    <InstitutionShell activePage="Announcements">
      <div className={styles.pageContainer}>
        {/* ── Top Header Banner ── */}
        <div className={styles.topHeader}>
          <div className={styles.titleGroup}>
            <h1 className={styles.pageTitle}>Announcements</h1>
            <p className={styles.pageSubtitle}>
              Keep your students and instructors informed with important updates, schedules, and alerts.
            </p>
          </div>

          <div className={styles.heroBanner}>
            <div className={styles.heroIconWrap}>
              <Megaphone size={22} strokeWidth={2.2} />
            </div>
            <div className={styles.heroContent}>
              <p className={styles.heroHeadline}>Communicate. Engage. Keep Everyone Updated.</p>
              <p className={styles.heroDescription}>
                Send targeted announcements to specific departments, years, batches, sections, or everyone.
              </p>
            </div>
          </div>
        </div>

        {/* ── Metric Stat Cards Bar ── */}
        {statsLoading ? (
          <SkeletonKpiRow count={5} />
        ) : (
        <div className={styles.statsRow}>
          <div className={styles.statCard}>
            <div className={styles.statIconWrap} style={{ background: '#faf5ff', color: '#9333ea' }}>
              <Send size={20} />
            </div>
            <div className={styles.statInfo}>
              <div className={styles.statValueRow}>
                <span className={styles.statValue}>{stats.total_announcements}</span>
              </div>
              <p className={styles.statLabel}>Total Announcements</p>
              <div>
                <span className={`${styles.statBadge} ${styles.badgeSuccess}`}>
                  ↑ +{stats.new_this_month} this month
                </span>
              </div>
            </div>
          </div>

          <div className={styles.statCard}>
            <div className={styles.statIconWrap} style={{ background: '#f0fdf4', color: '#16a34a' }}>
              <Users size={20} />
            </div>
            <div className={styles.statInfo}>
              <div className={styles.statValueRow}>
                <span className={styles.statValue}>{stats.students_reached.toLocaleString()}</span>
              </div>
              <p className={styles.statLabel}>Recipient Deliveries</p>
              <div>
                <span className={`${styles.statBadge} ${styles.badgeNeutral}`} title="Total targeted recipients across sent announcements">
                  Across sent notices
                </span>
              </div>
            </div>
          </div>

          <div className={styles.statCard}>
            <div className={styles.statIconWrap} style={{ background: '#eff6ff', color: '#2563eb' }}>
              <Eye size={20} />
            </div>
            <div className={styles.statInfo}>
              <div className={styles.statValueRow}>
                <span className={styles.statValue}>{stats.total_views.toLocaleString()}</span>
              </div>
              <p className={styles.statLabel}>Total Views</p>
              <div>
                {stats.open_rate_pct === 0 || stats.students_reached === 0 ? (
                  <span className={`${styles.statBadge} ${styles.badgeNeutral}`}>
                    {stats.open_rate_pct}% open rate
                  </span>
                ) : (
                  <span className={`${styles.statBadge} ${styles.badgeSuccess}`}>
                    ↑ {stats.open_rate_pct}% open rate
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className={styles.statCard}>
            <div className={styles.statIconWrap} style={{ background: '#fffbeb', color: '#d97706' }}>
              <Clock size={20} />
            </div>
            <div className={styles.statInfo}>
              <div className={styles.statValueRow}>
                <span className={styles.statValue}>{stats.scheduled_count}</span>
              </div>
              <p className={styles.statLabel}>Scheduled</p>
              <div>
                <span className={`${styles.statBadge} ${styles.badgeWarning}`}>
                  ● Upcoming queue
                </span>
              </div>
            </div>
          </div>

          <button type="button" className={styles.statActionBtn} onClick={() => setShowAnalyticsModal(true)}>
            <BarChart3 size={20} />
            <span>View Analytics</span>
          </button>
        </div>
        )}

        {/* ── Tab Navigation ── */}
        <div className={styles.tabNavRow}>
          <div className={styles.tabPills}>
            <button
              type="button"
              className={`${styles.tabBtn} ${activeTab === 'create' ? styles.tabBtnActive : ''}`}
              onClick={() => handleTabClick('create')}
            >
              <Send size={14} /> {editingId ? 'Edit Announcement' : 'Create Announcement'}
            </button>
            <button
              type="button"
              className={`${styles.tabBtn} ${activeTab === 'scheduled' ? styles.tabBtnActive : ''}`}
              onClick={() => handleTabClick('scheduled')}
            >
              <Clock size={14} /> Scheduled ({stats.scheduled_count})
            </button>
            <button
              type="button"
              className={`${styles.tabBtn} ${activeTab === 'sent' ? styles.tabBtnActive : ''}`}
              onClick={() => handleTabClick('sent')}
            >
              <CheckCircle2 size={14} /> Sent ({stats.total_announcements})
            </button>
            <button
              type="button"
              className={`${styles.tabBtn} ${activeTab === 'drafts' ? styles.tabBtnActive : ''}`}
              onClick={() => handleTabClick('drafts')}
            >
              <FileText size={14} /> Drafts ({stats.drafts_count})
            </button>
            <button
              type="button"
              className={`${styles.tabBtn} ${activeTab === 'templates' ? styles.tabBtnActive : ''}`}
              onClick={() => handleTabClick('templates')}
            >
              <Sparkles size={14} /> Templates
            </button>
          </div>

          <button type="button" className={styles.settingsBtn} onClick={() => setShowSettingsModal(true)}>
            <Settings size={14} /> Delivery Channels
          </button>
        </div>

        {/* ── Main 2-Column Compose & Live Preview Grid ── */}
        {(activeTab === 'create' || activeTab === 'templates') && (
          <div className={styles.composeGrid} ref={composerRef}>
            {/* Left Column: Compose Announcement */}
            <div className={styles.composeCard}>
              <div className={styles.cardHeader} style={{ justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <div className={styles.cardHeaderIcon}>
                    <Megaphone size={19} />
                  </div>
                  <div>
                    <h2 className={styles.cardHeaderTitle}>
                      {editingId ? 'Edit Announcement' : 'Compose Announcement'}
                    </h2>
                    <p className={styles.cardHeaderSubtitle}>
                      {editingId
                        ? `Updating existing ${editingStatus || ''} announcement.`
                        : 'Create and send announcements to keep your community informed.'}
                    </p>
                  </div>
                </div>
                {editingId && (
                  <button type="button" className={styles.draftBtn} onClick={resetForm} style={{ padding: '6px 12px', fontSize: 12 }}>
                    Cancel Edit
                  </button>
                )}
              </div>

              {/* Send To Selector (4 Cards) */}
              <div>
                <label className={styles.sectionLabel}>Send To</label>
                <div className={styles.targetGrid}>
                  <div
                    className={`${styles.targetCard} ${target === 'all' ? styles.targetCardActive : ''}`}
                    onClick={() => changeTarget('all')}
                  >
                    <input type="radio" checked={target === 'all'} onChange={() => changeTarget('all')} className={styles.targetRadio} />
                    <div>
                      <p className={styles.targetCardTitle}>
                        <Users size={13} color="#7c3aed" /> Everyone
                      </p>
                      <p className={styles.targetCardSub}>All students + instructors</p>
                    </div>
                  </div>

                  <div
                    className={`${styles.targetCard} ${target === 'students' ? styles.targetCardActive : ''}`}
                    onClick={() => changeTarget('students')}
                  >
                    <input type="radio" checked={target === 'students'} onChange={() => changeTarget('students')} className={styles.targetRadio} />
                    <div>
                      <p className={styles.targetCardTitle}>Students Only</p>
                      <p className={styles.targetCardSub}>Only students</p>
                    </div>
                  </div>

                  <div
                    className={`${styles.targetCard} ${target === 'instructors' ? styles.targetCardActive : ''}`}
                    onClick={() => changeTarget('instructors')}
                  >
                    <input type="radio" checked={target === 'instructors'} onChange={() => changeTarget('instructors')} className={styles.targetRadio} />
                    <div>
                      <p className={styles.targetCardTitle}>Instructors Only</p>
                      <p className={styles.targetCardSub}>Only instructors</p>
                    </div>
                  </div>

                  <div
                    className={`${styles.targetCard} ${target === 'custom' ? styles.targetCardActive : ''}`}
                    onClick={() => changeTarget('custom')}
                  >
                    <input type="radio" checked={target === 'custom'} onChange={() => changeTarget('custom')} className={styles.targetRadio} />
                    <div>
                      <p className={styles.targetCardTitle}>Custom</p>
                      <p className={styles.targetCardSub}>Dept, year, batch, section</p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Scope filters shown only when custom audience is selected */}
              {target === 'custom' && (
                <>
                  <p className={styles.formLabel} style={{ margin: '0 0 -4px' }}>
                    Select one or more groups to define this custom audience.
                  </p>
                  <div className={styles.scopeGrid}>
                    <div className={styles.formField}>
                      <label className={styles.formLabel}>
                        Department <span className={styles.formLabelOptional}>(optional)</span>
                      </label>
                      <select
                        className={styles.selectInput}
                        value={selectedDept}
                        onChange={e => onDeptChange(e.target.value)}
                      >
                        <option value="">All departments</option>
                        {departments.map(d => (
                          <option key={d.id} value={d.id}>{d.name}</option>
                        ))}
                      </select>
                    </div>

                    <div className={styles.formField}>
                      <label className={styles.formLabel}>
                        Academic Year <span className={styles.formLabelOptional}>(optional)</span>
                      </label>
                      <select
                        className={styles.selectInput}
                        value={selectedYear}
                        onChange={e => void onYearChange(e.target.value)}
                      >
                        <option value="">All years</option>
                        {years.map(y => (
                          <option key={y.id} value={String(y.year_label).slice(0, 4)}>{y.year_label}</option>
                        ))}
                      </select>
                    </div>

                    <div className={styles.formField}>
                      <label className={styles.formLabel}>
                        Batch <span className={styles.formLabelOptional}>(optional)</span>
                      </label>
                      <select
                        className={styles.selectInput}
                        value={selectedBatch}
                        disabled={!visibleBatches.length}
                        onChange={e => void onBatchChange(e.target.value)}
                      >
                        <option value="">All batches</option>
                        {visibleBatches.map(b => (
                          <option key={b.id} value={b.id}>{b.name}</option>
                        ))}
                      </select>
                    </div>

                    <div className={styles.formField}>
                      <label className={styles.formLabel}>
                        Section <span className={styles.formLabelOptional}>(optional)</span>
                      </label>
                      <select
                        className={styles.selectInput}
                        value={selectedSection}
                        disabled={!sections.length}
                        onChange={e => setSelectedSection(e.target.value)}
                      >
                        <option value="">All sections</option>
                        {sections.map(s => (
                          <option key={s.id} value={s.id}>{s.name}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                </>
              )}

              {/* Priority & Category Tag Selector */}
              <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap' }}>
                <div>
                  <label className={styles.formLabel} style={{ marginBottom: 6, display: 'block' }}>Priority</label>
                  <div className={styles.chipsRow}>
                    {(['normal', 'important', 'urgent'] as const).map(p => (
                      <button
                        key={p}
                        type="button"
                        className={`${styles.chipBtn} ${priority === p ? (p === 'urgent' ? styles.chipUrgent : p === 'important' ? styles.chipImportant : styles.chipBtnSelected) : ''}`}
                        onClick={() => setPriority(p)}
                      >
                        {p === 'urgent' ? '🔥 Urgent' : p === 'important' ? '! Important' : 'Normal'}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className={styles.formLabel} style={{ marginBottom: 6, display: 'block' }}>Category</label>
                  <div className={styles.chipsRow}>
                    {([
                      { id: 'general', label: 'General' },
                      { id: 'cancellation', label: 'Cancellation' },
                      { id: 'schedule', label: 'Schedule' },
                      { id: 'exam', label: 'Exam' },
                      { id: 'event', label: 'Event' },
                    ] as const).map(c => (
                      <button
                        key={c.id}
                        type="button"
                        className={`${styles.chipBtn} ${category === c.id ? styles.chipBtnSelected : ''}`}
                        onClick={() => setCategory(c.id)}
                      >
                        {c.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Title Input */}
              <div className={styles.formField}>
                <label className={styles.formLabel} htmlFor="admin-ann-title">Title *</label>
                <input
                  id="admin-ann-title"
                  type="text"
                  className={styles.textInput}
                  placeholder="e.g. Lab cancelled tomorrow"
                  value={title}
                  maxLength={255}
                  onChange={e => setTitle(e.target.value)}
                  required
                />
              </div>

              {/* Message Rich Textarea */}
              <div className={styles.formField}>
                <label className={styles.formLabel} htmlFor="admin-ann-message">Message *</label>
                <div className={styles.richContainer}>
                  <div className={styles.richToolbar}>
                    <button type="button" className={styles.toolbarBtn} title="Bold" onClick={() => applyFormat('bold')}><Bold size={13} /></button>
                    <button type="button" className={styles.toolbarBtn} title="Italic" onClick={() => applyFormat('italic')}><Italic size={13} /></button>
                    <button type="button" className={styles.toolbarBtn} title="Underline" onClick={() => applyFormat('underline')}><Underline size={13} /></button>
                    <div style={{ width: 1, height: 16, background: '#e5e7eb', margin: '0 4px' }} />
                    <button type="button" className={styles.toolbarBtn} title="Bullet List" onClick={() => applyFormat('bullet')}><List size={13} /></button>
                    <button type="button" className={styles.toolbarBtn} title="Numbered List" onClick={() => applyFormat('numbered')}><ListOrdered size={13} /></button>
                    <button type="button" className={styles.toolbarBtn} title="Insert Link" onClick={() => applyFormat('link')}><LinkIcon size={13} /></button>
                    <button type="button" className={styles.toolbarBtn} title="Attach Media or File" onClick={() => fileInputRef.current?.click()}><ImageIcon size={13} /></button>
                    <button
                      type="button"
                      className={styles.toolbarBtn}
                      title={expandedEditor ? 'Collapse Editor' : 'Expand Editor'}
                      style={{ marginLeft: 'auto' }}
                      onClick={() => setExpandedEditor(v => !v)}
                    >
                      {expandedEditor ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
                    </button>
                  </div>
                  <textarea
                    id="admin-ann-message"
                    ref={textareaRef}
                    className={styles.richTextarea}
                    style={expandedEditor ? { minHeight: 260 } : undefined}
                    placeholder="Write your announcement here..."
                    value={message}
                    maxLength={2000}
                    onChange={e => setMessage(e.target.value)}
                    required
                  />
                  <div className={styles.charCounter}>{message.length}/2000</div>
                </div>
              </div>

              {/* Attach Files & Media */}
              <div className={styles.attachBox}>
                <div className={styles.attachInfo}>
                  <div className={styles.attachIconWrap}>
                    <Paperclip size={18} />
                  </div>
                  <div>
                    <p className={styles.attachTextTitle}>Attach File or Media (optional)</p>
                    <p className={styles.attachTextSub}>
                      PDF, images, video, audio, Office docs, CSV, or ZIP (Max {MAX_ANNOUNCEMENT_FILE_MB} MB)
                    </p>
                  </div>
                </div>

                <input
                  type="file"
                  ref={fileInputRef}
                  style={{ display: 'none' }}
                  onChange={e => void handleFileUpload(e)}
                  accept={ACCEPTED_ANNOUNCEMENT_FILES}
                />

                {attachment ? (
                  <div className={styles.attachmentPill}>
                    <Paperclip size={13} />
                    <span>{attachment.name} ({attachment.size})</span>
                    <button
                      type="button"
                      className={styles.removeAttachmentBtn}
                      onClick={() => {
                        setAttachment(null);
                        if (fileInputRef.current) fileInputRef.current.value = '';
                      }}
                      title="Remove attachment"
                    >
                      <X size={13} />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    className={styles.uploadBtn}
                    disabled={uploading}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    {uploading ? (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <Loader2 size={13} className="animate-spin" /> Uploading…
                      </span>
                    ) : (
                      'Upload File'
                    )}
                  </button>
                )}
              </div>

              {/* Pin & Schedule Switches */}
              <div className={styles.scheduleRow}>
                <div className={styles.scheduleLabelWrap}>
                  <p className={styles.scheduleTitle}>Pin to top of feed</p>
                  <p className={styles.scheduleSub}>Keep this announcement highlighted at the top for recipients</p>
                </div>
                <input
                  type="checkbox"
                  checked={isPinned}
                  onChange={e => setIsPinned(e.target.checked)}
                  aria-label="Pin to top of feed"
                  style={{ width: 18, height: 18, accentColor: '#7c3aed', cursor: 'pointer' }}
                />
              </div>

              {(!editingId || editingStatus !== 'sent') && (
                <div className={styles.scheduleRow}>
                  <div className={styles.scheduleLabelWrap}>
                    <p className={styles.scheduleTitle}>Schedule for later</p>
                    <p className={styles.scheduleSub}>Choose date and time to send automatically</p>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                    <input
                      type="checkbox"
                      checked={isScheduled}
                      onChange={e => setIsScheduled(e.target.checked)}
                      aria-label="Schedule for later"
                      style={{ width: 18, height: 18, accentColor: '#7c3aed', cursor: 'pointer' }}
                    />
                    {isScheduled && (
                      <input
                        type="datetime-local"
                        className={styles.textInput}
                        style={{ width: 220, padding: '6px 10px', fontSize: 12.5 }}
                        value={sendAtLocal}
                        onChange={e => setSendAtLocal(e.target.value)}
                      />
                    )}
                  </div>
                </div>
              )}

              {/* Bottom Actions */}
              <div className={styles.formActionRow}>
                {(!editingId || editingStatus !== 'sent') && (
                  <button
                    type="button"
                    className={styles.draftBtn}
                    disabled={sending || uploading || !title.trim()}
                    onClick={() => void handleSend(true)}
                  >
                    {editingId ? 'Save Draft' : 'Save as Draft'}
                  </button>
                )}
                <button
                  type="button"
                  className={styles.sendBtn}
                  disabled={sending || uploading || !title.trim() || !message.trim()}
                  onClick={() => void handleSend(false)}
                >
                  {sending ? (
                    <><Loader2 size={16} className="animate-spin" /> Processing...</>
                  ) : editingId && editingStatus === 'sent' ? (
                    <><Check size={16} /> Save Changes</>
                  ) : isScheduled ? (
                    <><Clock size={16} /> {editingId ? 'Update Schedule' : 'Schedule Announcement'}</>
                  ) : (
                    <><Send size={16} /> {editingId ? 'Publish Now' : 'Send Announcement'}</>
                  )}
                </button>
              </div>
            </div>

            {/* Right Column: Live Preview & Quick Templates */}
            <div className={styles.previewSidebar}>
              <div className={styles.previewBox}>
                <div className={styles.previewHeader}>
                  <div className={styles.previewHeaderLeft}>
                    <div className={styles.previewEyeIcon}>
                      <Eye size={16} />
                    </div>
                    <div>
                      <h3 className={styles.previewTitle}>Preview</h3>
                      <p className={styles.previewSub}>
                        {previewRole === 'student' ? 'Student Portal card view' : 'Instructor Portal feed view'}
                      </p>
                    </div>
                  </div>

                  <div className={styles.roleToggle}>
                    <button
                      type="button"
                      className={`${styles.roleToggleBtn} ${previewRole === 'student' ? styles.roleToggleActive : ''}`}
                      onClick={() => setPreviewRole('student')}
                    >
                      Student View
                    </button>
                    <button
                      type="button"
                      className={`${styles.roleToggleBtn} ${previewRole === 'instructor' ? styles.roleToggleActive : ''}`}
                      onClick={() => setPreviewRole('instructor')}
                    >
                      Instructor View
                    </button>
                  </div>
                </div>

                <div
                  className={styles.mockCard}
                  style={previewRole === 'instructor' ? {
                    borderLeft: `3px solid ${priority === 'urgent' ? '#dc2626' : priority === 'important' ? '#f59e0b' : '#8b5cf6'}`,
                    background: '#fcfaff',
                  } : undefined}
                >
                  <div className={styles.mockCardAuthorRow} style={{ justifyContent: 'space-between' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <div className={styles.mockAvatar}>{getAvatarInitials(user?.full_name || user?.institution_name, 'IA')}</div>
                      <div className={styles.mockAuthorMeta}>
                        <span>{user?.full_name || user?.institution_name || 'Institution Admin'}</span>
                        <span className={styles.mockTime}>• {isScheduled && sendAtLocal ? 'Scheduled' : 'Just now'}</span>
                      </div>
                    </div>
                    <span className={styles.audienceBadge} style={{ fontSize: 10.5, padding: '2px 7px' }}>
                      {previewAudienceLabel}
                    </span>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                    {isPinned && (
                      <span className={styles.mockPriorityPill} style={{ background: '#f3e8ff', color: '#6d28d9', border: '1px solid #d8b4fe' }}>
                        <Pin size={10} /> Pinned
                      </span>
                    )}
                    {priority !== 'normal' && (
                      <span
                        className={styles.mockPriorityPill}
                        style={{
                          background: priority === 'urgent' ? '#fee2e2' : '#fef2f2',
                          color: priority === 'urgent' ? '#b91c1c' : '#dc2626',
                          border: priority === 'urgent' ? '1px solid #fca5a5' : '1px solid #fecaca',
                        }}
                      >
                        {priority === 'urgent' ? '🔥 Urgent' : '! Important'}
                      </span>
                    )}
                    <span className={styles.mockPriorityPill} style={{ background: '#f3f4f6', color: '#4b5563' }}>
                      {category.charAt(0).toUpperCase() + category.slice(1)}
                    </span>
                  </div>

                  <h4 className={styles.mockTitle} style={!title.trim() ? { color: '#94a3b8', fontStyle: 'italic' } : undefined}>
                    {title.trim() || 'Your announcement title will appear here'}
                  </h4>

                  <p className={styles.mockBody} style={!message.trim() ? { color: '#94a3b8', fontStyle: 'italic' } : undefined}>
                    {message.trim() || 'Start typing your announcement to preview it here.'}
                  </p>

                  {attachment && (
                    <AttachmentPreview name={attachment.name} url={attachment.url} size={attachment.size} compact />
                  )}

                  <div className={styles.mockActionsRow}>
                    <span className={styles.mockActionBtn} style={{ cursor: 'default' }}>
                      <ThumbsUp size={13} /> Like
                    </span>
                    <span className={styles.mockActionBtn} style={{ cursor: 'default' }}>
                      <Check size={13} /> {previewRole === 'student' ? 'Mark as Read' : 'Mark Read'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Card 2: Quick Templates */}
              <div className={styles.templatesBox}>
                <div className={styles.templatesHeader}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div className={styles.templateIconWrap}>
                      <Sparkles size={16} />
                    </div>
                    <div>
                      <h3 className={styles.previewTitle}>Quick Templates</h3>
                      <p className={styles.previewSub}>Use predefined templates for common announcements.</p>
                    </div>
                  </div>
                </div>

                <div className={styles.templatesGrid}>
                  <button type="button" className={styles.templateCard} onClick={() => applyTemplate('cancellation')}>
                    <span style={{ color: '#ef4444', fontSize: 14 }}>✕</span>
                    <span>Lab Cancellation</span>
                  </button>
                  <button type="button" className={styles.templateCard} onClick={() => applyTemplate('schedule')}>
                    <Calendar size={14} color="#7c3aed" />
                    <span>Schedule Update</span>
                  </button>
                  <button type="button" className={styles.templateCard} onClick={() => applyTemplate('exam')}>
                    <FileText size={14} color="#2563eb" />
                    <span>Exam Notice</span>
                  </button>
                  <button type="button" className={styles.templateCard} onClick={() => applyTemplate('general')}>
                    <Megaphone size={14} color="#d97706" />
                    <span>General Notice</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ── Bottom Section: Recent Announcements Table ── */}
        <div className={styles.tableCard}>
          <div className={styles.tableHeaderRow}>
            <div className={styles.tableHeaderLeft}>
              <div className={styles.cardHeaderIcon} style={{ background: '#f5f0ff' }}>
                <FileText size={18} color="#7c3aed" />
              </div>
              <div>
                <h3 className={styles.cardHeaderTitle}>
                  {activeTab === 'drafts' ? 'Draft Announcements' : activeTab === 'scheduled' ? 'Scheduled Announcements' : 'Recent Announcements'}
                </h3>
                <p className={styles.cardHeaderSubtitle}>
                  {activeTab === 'drafts'
                    ? 'Review, edit, publish, or delete saved draft announcements.'
                    : activeTab === 'scheduled'
                      ? 'Upcoming announcements queued for automated delivery.'
                      : 'View, pin, edit, resend, or manage announcements.'}
                </p>
              </div>
            </div>

            <div className={styles.tableHeaderControls}>
              <div className={styles.searchBox}>
                <Search size={15} color="#9ca3af" />
                <input
                  type="text"
                  placeholder="Search announcements..."
                  className={styles.searchInput}
                  value={searchQuery}
                  onChange={e => setSearchQuery(e.target.value)}
                />
              </div>

              <select
                className={styles.selectInput}
                style={{ width: 'auto', padding: '7px 12px', fontSize: 12.5 }}
                value={statusFilter}
                onChange={e => setStatusFilter(e.target.value as any)}
                aria-label="Filter announcements by status"
              >
                <option value="all">All Status</option>
                <option value="sent">Sent</option>
                <option value="scheduled">Scheduled</option>
                <option value="draft">Draft</option>
              </select>
            </div>
          </div>

          {listError && (
            <div style={{ padding: '12px 16px' }}>
              <ErrorRetryBanner
                message={listError}
                onRetry={() => void loadAnnouncements(undefined, true)}
              />
            </div>
          )}

          {loading && announcements.length === 0 ? (
            <div style={{ padding: '16px' }}>
              <SkeletonTable rows={6} cols={7} />
            </div>
          ) : (
          <>
          <div className={styles.tableResponsive} tabIndex={0}>
            <table className={styles.announcementsTable}>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Target Audience</th>
                  <th>Sent / Scheduled</th>
                  <th>Reach</th>
                  <th>Views</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {announcementsPagination.totalItems === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ textAlign: 'center', padding: '40px 20px', color: '#6b7280' }}>
                      No announcements found.
                    </td>
                  </tr>
                ) : (
                  announcementsPagination.pageItems.map(ann => {
                    const sentDate = ann.sent_at || ann.created_at;
                    const dateFormatted = sentDate
                      ? new Date(sentDate).toLocaleDateString('en-IN', {
                          day: 'numeric', month: 'short', year: 'numeric',
                          hour: '2-digit', minute: '2-digit',
                        })
                      : '—';
                    const busy = rowBusyId === ann.id;

                    return (
                      <tr key={ann.id} className={styles.tableRow}>
                        <td>
                          <div className={styles.rowTitle}>
                            {ann.is_pinned && <Pin size={13} color="#7c3aed" />}
                            {ann.priority === 'urgent' && <span style={{ color: '#dc2626' }}>🔥</span>}
                            <span>{ann.title}</span>
                            {ann.attachment_name && <Paperclip size={12} color="#6b7280" />}
                          </div>
                          <p className={styles.rowSubtitle}>{ann.message}</p>
                        </td>

                        <td>
                          <span className={styles.audienceBadge}>
                            <Users size={12} color="#7c3aed" />
                            {ann.audience_label || (ann.target === 'all' ? 'Everyone' : ann.target)}
                          </span>
                        </td>

                        <td style={{ whiteSpace: 'nowrap', fontSize: 12.5, color: '#4b5563' }}>
                          {ann.status === 'scheduled' && ann.send_at
                            ? `Scheduled: ${new Date(ann.send_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
                            : dateFormatted}
                        </td>

                        <td style={{ fontWeight: 700, color: '#111827' }}>
                          {ann.status === 'sent' ? ann.reach_count.toLocaleString() : '—'}
                        </td>

                        <td>
                          {ann.status === 'sent' ? (
                            <span style={{ fontWeight: 600, color: '#111827' }}>
                              {ann.views_count.toLocaleString()}{' '}
                              <span style={{ fontSize: 11.5, color: '#6b7280' }}>
                                ({ann.open_rate_pct || (ann.reach_count ? Math.round((ann.views_count / ann.reach_count) * 100) : 0)}%)
                              </span>
                            </span>
                          ) : (
                            <span style={{ color: '#9ca3af' }}>—</span>
                          )}
                        </td>

                        <td>
                          <span className={`${styles.statusPill} ${
                            ann.status === 'sent'
                              ? styles.statusSent
                              : ann.status === 'scheduled'
                              ? styles.statusScheduled
                              : styles.statusDraft
                          }`}>
                            ● {ann.status.charAt(0).toUpperCase() + ann.status.slice(1)}
                          </span>
                        </td>

                        <td style={{ whiteSpace: 'nowrap' }}>
                          {ann.status === 'draft' && (
                            <button
                              type="button"
                              className={styles.actionIconBtn}
                              disabled={busy}
                              onClick={async () => {
                                setRowBusyId(ann.id);
                                try {
                                  await institutionService.updateAnnouncement(ann.id, { status: 'sent' });
                                  toast.success(`Published "${ann.title}" to recipients.`);
                                  await Promise.all([loadStats(true), loadAnnouncements(undefined, true)]);
                                } catch {
                                  toast.error('Failed to publish draft.');
                                } finally {
                                  setRowBusyId(null);
                                }
                              }}
                              title="Publish Draft Now"
                              style={{ color: '#7c3aed', fontWeight: 700, fontSize: 11, padding: '4px 8px', width: 'auto' }}
                            >
                              Publish
                            </button>
                          )}
                          <button
                            type="button"
                            className={styles.actionIconBtn}
                            disabled={busy}
                            onClick={() => void handleTogglePin(ann)}
                            title={ann.is_pinned ? 'Unpin Announcement' : 'Pin to Top'}
                            style={ann.is_pinned ? { background: '#f3e8ff', borderColor: '#c4b5fd', color: '#7c3aed' } : undefined}
                          >
                            <Pin size={14} />
                          </button>
                          <button
                            type="button"
                            className={styles.actionIconBtn}
                            disabled={busy}
                            onClick={() => void startEdit(ann)}
                            title="Edit Announcement"
                          >
                            <Pencil size={14} />
                          </button>
                          {ann.status === 'sent' && (
                            <button
                              type="button"
                              className={styles.actionIconBtn}
                              disabled={busy}
                              onClick={() => void handleResend(ann)}
                              title="Resend Notification Alert"
                            >
                              <RefreshCw size={14} />
                            </button>
                          )}
                          {ann.status === 'scheduled' && (
                            <button
                              type="button"
                              className={styles.actionIconBtn}
                              disabled={busy}
                              onClick={() => void handleCancelScheduled(ann)}
                              title="Cancel Scheduled Delivery"
                            >
                              <XCircle size={14} color="#d97706" />
                            </button>
                          )}
                          <button
                            type="button"
                            className={styles.actionIconBtn}
                            onClick={() => void openDetails(ann)}
                            title="View Details & Analytics"
                          >
                            <Eye size={14} />
                          </button>
                          <button
                            type="button"
                            className={styles.actionIconBtn}
                            disabled={busy}
                            onClick={() => void handleDelete(ann.id, ann.title)}
                            title="Delete Announcement"
                          >
                            <Trash2 size={14} color="#dc2626" />
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
          <TablePagination
            page={announcementsPagination.page}
            totalItems={announcementsPagination.totalItems}
            pageSize={announcementsPagination.pageSize}
            onPageChange={announcementsPagination.setPage}
            onPageSizeChange={announcementsPagination.setPageSize}
            itemLabel="announcements"
          />
          </>
          )}
        </div>
      </div>

      {/* ── Modal: Announcement Details & Reader List ── */}
      {detailModalItem && (
        <div className={styles.modalBackdrop} onClick={() => setDetailModalItem(null)} role="dialog" aria-modal="true" aria-label="Announcement details">
          <div className={styles.modalCard} onClick={e => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div className={styles.statIconWrap} style={{ background: '#faf5ff', color: '#7c3aed', width: 36, height: 36 }}>
                  <Megaphone size={18} />
                </div>
                <div>
                  <h3 className={styles.modalTitle}>{detailModalItem.title}</h3>
                  <span className={styles.audienceBadge} style={{ marginTop: 4 }}>
                    <Users size={12} /> {detailModalItem.audience_label || detailModalItem.target}
                  </span>
                </div>
              </div>
              <button type="button" className={styles.closeModalBtn} onClick={() => setDetailModalItem(null)} aria-label="Close modal">
                <X size={18} />
              </button>
            </div>

            <div className={styles.modalMetricsGrid}>
              <div style={{ background: '#f9fafb', padding: '12px', borderRadius: 10, textAlign: 'center' }}>
                <p style={{ margin: 0, fontSize: 11, color: '#6b7280' }}>Reach</p>
                <p style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#111827' }}>{detailModalItem.reach_count}</p>
              </div>
              <div style={{ background: '#f9fafb', padding: '12px', borderRadius: 10, textAlign: 'center' }}>
                <p style={{ margin: 0, fontSize: 11, color: '#6b7280' }}>Total Views</p>
                <p style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#2563eb' }}>{detailModalItem.views_count}</p>
              </div>
              <div style={{ background: '#f9fafb', padding: '12px', borderRadius: 10, textAlign: 'center' }}>
                <p style={{ margin: 0, fontSize: 11, color: '#6b7280' }}>Open Rate</p>
                <p style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#059669' }}>
                  {detailModalItem.open_rate_pct || (detailModalItem.reach_count ? Math.round((detailModalItem.views_count / detailModalItem.reach_count) * 100) : 0)}%
                </p>
              </div>
              <div style={{ background: '#f9fafb', padding: '12px', borderRadius: 10, textAlign: 'center' }}>
                <p style={{ margin: 0, fontSize: 11, color: '#6b7280' }}>Likes</p>
                <p style={{ margin: 0, fontSize: 18, fontWeight: 700, color: '#d97706' }}>{detailModalItem.likes_count}</p>
              </div>
            </div>

            <div>
              <p style={{ fontSize: 12.5, fontWeight: 700, color: '#374151', margin: '0 0 6px' }}>Announcement Body</p>
              <div style={{ background: '#fafafa', border: '1px solid #e5e7eb', borderRadius: 10, padding: 14, fontSize: 13.5, lineHeight: 1.55, color: '#1f2937', whiteSpace: 'pre-wrap' }}>
                {detailModalItem.message}
              </div>
            </div>

            {detailModalItem.attachment_name && detailModalItem.attachment_url && (
              <div>
                <p style={{ fontSize: 12.5, fontWeight: 700, color: '#374151', margin: '0 0 8px' }}>Attachment</p>
                <AttachmentPreview
                  name={detailModalItem.attachment_name}
                  url={detailModalItem.attachment_url}
                  size={detailModalItem.attachment_size}
                />
              </div>
            )}

            {detailModalItem.readers && detailModalItem.readers.length > 0 && (
              <div>
                <p style={{ fontSize: 12.5, fontWeight: 700, color: '#374151', margin: '0 0 8px' }}>
                  Recipient Interactions ({detailModalItem.readers.length})
                </p>
                <div className={styles.readersList}>
                  {detailModalItem.readers.map((r, i) => (
                    <div key={i} className={styles.readerItem}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span className={styles.readerName}>{r.user_name}</span>
                        <span style={{ fontSize: 11, color: '#6b7280', textTransform: 'capitalize' }}>({r.user_role})</span>
                        {r.liked && <ThumbsUp size={12} color="#7c3aed" fill="#7c3aed" />}
                      </div>
                      <span className={styles.readerTime}>
                        {r.read_at ? `Read on ${new Date(r.read_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}` : 'Unread'}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Modal: View Analytics Overview ── */}
      {showAnalyticsModal && (
        <div className={styles.modalBackdrop} onClick={() => setShowAnalyticsModal(false)} role="dialog" aria-modal="true" aria-label="Announcements analytics">
          <div className={styles.modalCard} onClick={e => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <BarChart3 size={20} color="#7c3aed" />
                <h3 className={styles.modalTitle}>Announcements Performance & Reach Analytics</h3>
              </div>
              <button type="button" className={styles.closeModalBtn} onClick={() => setShowAnalyticsModal(false)} aria-label="Close modal">
                <X size={18} />
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 14 }}>
                <div style={{ border: '1px solid #ede8f5', borderRadius: 12, padding: 16, background: '#faf8ff' }}>
                  <p style={{ margin: 0, fontSize: 12, color: '#6b7280', fontWeight: 600 }}>Recipient Deliveries</p>
                  <p style={{ margin: '4px 0', fontSize: 24, fontWeight: 700, color: '#7c3aed' }}>{stats.students_reached.toLocaleString()}</p>
                  <p style={{ margin: 0, fontSize: 11.5, color: '#6b7280' }}>Targeted user deliveries recorded across sent announcements.</p>
                </div>
                <div style={{ border: '1px solid #ede8f5', borderRadius: 12, padding: 16, background: '#f0fdf4' }}>
                  <p style={{ margin: 0, fontSize: 12, color: '#6b7280', fontWeight: 600 }}>Average Open Rate</p>
                  <p style={{ margin: '4px 0', fontSize: 24, fontWeight: 700, color: '#059669' }}>{stats.open_rate_pct}%</p>
                  <p style={{ margin: 0, fontSize: 11.5, color: '#059669' }}>Based on recorded reads divided by recipient deliveries.</p>
                </div>
              </div>

              <div style={{ border: '1px solid #e5e7eb', borderRadius: 12, padding: 16 }}>
                <h4 style={{ margin: '0 0 10px', fontSize: 14, fontWeight: 700, color: '#111827' }}>Top Viewed Announcements</h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {announcements.filter(a => a.status === 'sent').length === 0 ? (
                    <p style={{ margin: 0, color: '#7b7488', fontSize: 12 }}>No sent announcements to measure yet.</p>
                  ) : (
                    [...announcements]
                      .filter(a => a.status === 'sent')
                      .sort((a, b) => b.views_count - a.views_count)
                      .slice(0, 5)
                      .map(a => (
                        <div key={a.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 13, gap: 12 }}>
                          <span style={{ fontWeight: 600, color: '#1f2937' }}>{a.title}</span>
                          <span style={{ fontWeight: 700, color: '#7c3aed', whiteSpace: 'nowrap' }}>
                            {a.views_count.toLocaleString()} reads ({a.open_rate_pct}%)
                          </span>
                        </div>
                      ))
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal: Delivery Channels Info (truthful, no fake local checkboxes) ── */}
      {showSettingsModal && (
        <div className={styles.modalBackdrop} onClick={() => setShowSettingsModal(false)} role="dialog" aria-modal="true" aria-label="Delivery channels">
          <div className={styles.modalCard} onClick={e => e.stopPropagation()} style={{ maxWidth: 520 }}>
            <div className={styles.modalHeader}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <Settings size={20} color="#7c3aed" />
                <h3 className={styles.modalTitle}>Delivery Channels & Security</h3>
              </div>
              <button type="button" className={styles.closeModalBtn} onClick={() => setShowSettingsModal(false)} aria-label="Close modal">
                <X size={18} />
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', gap: 12, padding: 14, borderRadius: 12, background: '#faf8ff', border: '1px solid #ede8f5' }}>
                <Radio size={18} color="#7c3aed" style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <p style={{ margin: 0, fontSize: 13.5, fontWeight: 700, color: '#1a1528' }}>Scoped Real-Time Alerts (Active)</p>
                  <p style={{ margin: '3px 0 0', fontSize: 12.5, color: '#6b7280', lineHeight: 1.45 }}>
                    Published announcements emit live Socket.IO alerts only to matched recipients in the selected department, year, batch, or section.
                  </p>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 12, padding: 14, borderRadius: 12, background: '#f0fdf4', border: '1px solid #dcfce7' }}>
                <ShieldCheck size={18} color="#16a34a" style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <p style={{ margin: 0, fontSize: 13.5, fontWeight: 700, color: '#1a1528' }}>Authenticated Media & File Delivery (Active)</p>
                  <p style={{ margin: '3px 0 0', fontSize: 12.5, color: '#6b7280', lineHeight: 1.45 }}>
                    Attachments up to {MAX_ANNOUNCEMENT_FILE_MB} MB (PDF, images, video, audio, Office docs, ZIP) are tenant-isolated and served only to authorized recipients.
                  </p>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 12, padding: 14, borderRadius: 12, background: '#fffbeb', border: '1px solid #fde68a' }}>
                <Clock size={18} color="#d97706" style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <p style={{ margin: 0, fontSize: 13.5, fontWeight: 700, color: '#1a1528' }}>Automated Scheduled Dispatch (Active)</p>
                  <p style={{ margin: '3px 0 0', fontSize: 12.5, color: '#6b7280', lineHeight: 1.45 }}>
                    Scheduled notices are dispatched automatically in UTC when their delivery timestamp arrives.
                  </p>
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
                <Link
                  href="/institution/settings"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: '#7c3aed', textDecoration: 'none' }}
                >
                  Open Institution Settings <ExternalLink size={13} />
                </Link>
                <button type="button" className={styles.draftBtn} onClick={() => setShowSettingsModal(false)}>
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </InstitutionShell>
  );
}
