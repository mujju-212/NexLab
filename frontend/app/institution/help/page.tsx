'use client';

import { createPortal } from 'react-dom';

import React, { useEffect, useMemo, useState, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { toast } from '@/components/ui/toast';
import { SkeletonBlock, SkeletonTable, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';
import { apiClient } from '@/services/api-client';
import {
  institutionService,
  type HelpTopicItem,
  type FAQItem,
  type SupportInfo,
  type HelpfulResourceItem,
  type SupportTicketItem,
  type SupportTicketCounts,
  type HelpOverviewResponse,
  type CreateTicketPayload,
} from '@/services/institution.service';
import {
  Search,
  Rocket,
  Users,
  GraduationCap,
  BarChart3,
  CreditCard,
  ShieldCheck,
  HelpCircle,
  MessageSquare,
  Mail,
  Clock,
  FileText,
  Video,
  Code2,
  Sparkles,
  ChevronDown,
  ChevronUp,
  ChevronRight,
  ThumbsUp,
  ThumbsDown,
  CheckCircle2,
  X,
  Send,
  Loader2,
  Bot,
  RefreshCw,
  AlertCircle,
  ExternalLink,
  Ticket,
  RotateCcw,
} from 'lucide-react';
import styles from './help.module.css';

const getCategoryIcon = (category: string) => {
  switch (category) {
    case 'getting_started':
      return <Rocket size={18} />;
    case 'users':
      return <Users size={18} />;
    case 'academic':
      return <GraduationCap size={18} />;
    case 'analytics':
      return <BarChart3 size={18} />;
    case 'billing':
      return <CreditCard size={18} />;
    case 'security':
      return <ShieldCheck size={18} />;
    default:
      return <HelpCircle size={18} />;
  }
};

const getResourceIcon = (id: string) => {
  switch (id) {
    case 'admin_quickstart':
    case 'user_guide':
      return <FileText size={16} />;
    case 'ai_governance_guide':
      return <ShieldCheck size={16} />;
    case 'video_tutorials':
      return <Video size={16} />;
    case 'security_compliance_guide':
    case 'api_docs':
      return <Code2 size={16} />;
    case 'best_practices':
      return <Sparkles size={16} />;
    default:
      return <FileText size={16} />;
  }
};

const POPULAR_SEARCH_TAGS = [
  'Add students',
  'Schedule session',
  'AI usage',
  'Billing issues',
  'Reset password',
];

interface ChatMessage {
  id: string;
  sender: 'bot' | 'user';
  text: string;
  timestamp: string;
  suggestTicket?: boolean;
  sourceQuestion?: string;
}

const RATED_STORAGE_KEY = 'nexlab_rated_faqs_v1';

export default function HelpFaqPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<'kb' | 'tickets'>('kb');

  // Overview Data
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [topics, setTopics] = useState<HelpTopicItem[]>([]);
  const [popularSearches, setPopularSearches] = useState<string[]>(POPULAR_SEARCH_TAGS);
  const [supportInfo, setSupportInfo] = useState<SupportInfo>({
    live_chat: { available: true, status: 'FAQ Assistant Active' },
    email: 'support@nexlab.io',
    support_hours: 'Mon - Sat 9:00 AM - 6:00 PM (IST)',
    avg_response_time: '< 2 hours',
  });
  const [resources, setResources] = useState<HelpfulResourceItem[]>([]);
  const [faqs, setFaqs] = useState<FAQItem[]>([]);

  // Search & Filter State
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [expandedFaqIds, setExpandedFaqIds] = useState<Set<string>>(new Set());
  const [ratedFaqs, setRatedFaqs] = useState<Record<string, 'helpful' | 'unhelpful'>>({});

  // Ticket creation modal
  const [showTicketModal, setShowTicketModal] = useState(false);
  const [ticketForm, setTicketForm] = useState<CreateTicketPayload>({
    subject: '',
    category: 'general',
    priority: 'medium',
    message: '',
  });
  const [submittingTicket, setSubmittingTicket] = useState(false);

  // Support Tickets Tab & Thread Modal State
  const [ticketsList, setTicketsList] = useState<SupportTicketItem[]>([]);
  const [ticketCounts, setTicketCounts] = useState<SupportTicketCounts>({
    all: 0,
    open: 0,
    in_progress: 0,
    resolved: 0,
    closed: 0,
  });
  const [ticketStatusFilter, setTicketStatusFilter] = useState<string>('all');
  const [ticketSearch, setTicketSearch] = useState('');
  const [loadingTickets, setLoadingTickets] = useState(false);
  const [ticketsError, setTicketsError] = useState<string | null>(null);
  const [activeTicket, setActiveTicket] = useState<SupportTicketItem | null>(null);
  const [loadingTicketDetail, setLoadingTicketDetail] = useState(false);
  const [replyDraft, setReplyDraft] = useState('');
  const [sendingReply, setSendingReply] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const ticketsPagination = usePagination(ticketsList, 6);

  // Live Chat Assistant State
  const [showChatModal, setShowChatModal] = useState(false);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      id: '1',
      sender: 'bot',
      text: 'Hello! I am your NexLab Support Assistant. Ask a question about user onboarding, sessions, AI governance, or billing—or escalate directly to a support ticket.',
      timestamp: 'Just now',
    },
  ]);
  const [chatInput, setChatInput] = useState('');
  const [chatSending, setChatSending] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Resource Detail Modal
  const [activeResource, setActiveResource] = useState<HelpfulResourceItem | null>(null);

  const faqSectionRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const sp = new URLSearchParams(window.location.search);
      if (sp.get('tab') === 'tickets') {
        setActiveTab('tickets');
      }
      try {
        const raw = window.localStorage.getItem(RATED_STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && typeof parsed === 'object') setRatedFaqs(parsed);
        }
      } catch {
        // ignore storage errors
      }
    }
  }, []);

  const fetchOverview = useCallback(async (categoryFilter?: string, query?: string) => {
    try {
      setLoading(true);
      setLoadError(null);
      const cat = categoryFilter && categoryFilter !== 'all' ? categoryFilter : undefined;
      const q = query && query.trim().length > 0 ? query.trim() : undefined;
      const data: HelpOverviewResponse = await queryClient.fetchQuery({
        queryKey: ['institution', 'help-overview', cat ?? '', q ?? ''],
        queryFn: () => institutionService.getHelpOverview({ category: cat, q }),
        staleTime: 5 * 60 * 1000,
      });

      if (data.topics) setTopics(data.topics);
      if (data.popular_searches && data.popular_searches.length > 0) {
        setPopularSearches(data.popular_searches);
      }
      if (data.support_info) setSupportInfo(data.support_info);
      if (data.resources) setResources(data.resources);
      if (data.faqs) {
        setFaqs(data.faqs);
        setExpandedFaqIds(prev => {
          if (prev.size > 0 || data.faqs.length === 0) return prev;
          return new Set([data.faqs[0].id, data.faqs[1]?.id].filter(Boolean));
        });
      }
    } catch (err: any) {
      console.error('Failed to load help overview:', err);
      setLoadError('Could not load help topics and FAQs. Please retry.');
      toast.error('Could not load help topics. Please try refreshing.');
    } finally {
      setLoading(false);
    }
  }, [queryClient]);

  const fetchTickets = useCallback(async (statusArg = ticketStatusFilter, qArg = ticketSearch) => {
    try {
      setLoadingTickets(true);
      setTicketsError(null);
      const res = await institutionService.getSupportTickets({
        status: statusArg !== 'all' ? statusArg : undefined,
        q: qArg.trim() || undefined,
      });
      setTicketsList(res.tickets || []);
      if (res.counts) {
        setTicketCounts(res.counts);
      }
    } catch (err) {
      console.error('Failed to fetch tickets:', err);
      setTicketsError('Could not load support tickets. Please try again.');
      toast.error('Could not load support tickets.');
    } finally {
      setLoadingTickets(false);
    }
  }, [ticketStatusFilter, ticketSearch]);

  useEffect(() => {
    void fetchOverview(selectedCategory, searchQuery);
  }, [selectedCategory, fetchOverview]);

  useEffect(() => {
    void fetchTickets(ticketStatusFilter, ticketSearch);
  }, [ticketStatusFilter, ticketSearch, fetchTickets]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setShowTicketModal(false);
        setShowChatModal(false);
        setActiveTicket(null);
        setActiveResource(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages, chatSending]);

  const openTicketDetail = async (ticketId: string) => {
    setLoadingTicketDetail(true);
    setReplyDraft('');
    try {
      const res = await institutionService.getSupportTicketDetail(ticketId);
      setActiveTicket(res.ticket);
    } catch {
      toast.error('Could not open ticket conversation.');
    } finally {
      setLoadingTicketDetail(false);
    }
  };

  const handlePostReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTicket || !replyDraft.trim()) return;
    setSendingReply(true);
    try {
      const res = await institutionService.replySupportTicket(activeTicket.id, replyDraft.trim());
      setActiveTicket(res.ticket);
      setReplyDraft('');
      toast.success('Reply sent to Platform Support.');
      void fetchTickets(ticketStatusFilter, ticketSearch);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Failed to post reply.');
    } finally {
      setSendingReply(false);
    }
  };

  const handleToggleTicketStatus = async (newStatus: 'open' | 'closed') => {
    if (!activeTicket) return;
    setUpdatingStatus(true);
    try {
      const res = await institutionService.updateSupportTicketStatus(activeTicket.id, newStatus);
      setActiveTicket(res.ticket);
      toast.success(res.message);
      void fetchTickets(ticketStatusFilter, ticketSearch);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Could not update ticket status.');
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void fetchOverview(selectedCategory, searchQuery);
    faqSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handlePopularTagClick = (tag: string) => {
    setSearchQuery(tag);
    void fetchOverview(selectedCategory, tag);
    faqSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleTopicCardClick = (topicId: string) => {
    setSelectedCategory(topicId);
    faqSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleViewAllArticles = () => {
    setSelectedCategory('all');
    setSearchQuery('');
    void fetchOverview('all', '');
  };

  const toggleFaq = (id: string) => {
    setExpandedFaqIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleRateFaq = async (faqId: string, helpful: boolean) => {
    if (ratedFaqs[faqId]) {
      toast.info('You have already submitted feedback for this article.');
      return;
    }

    try {
      const res = await institutionService.rateFAQ(faqId, helpful);
      const nextRated: Record<string, 'helpful' | 'unhelpful'> = {
        ...ratedFaqs,
        [faqId]: helpful ? 'helpful' : 'unhelpful',
      };
      setRatedFaqs(nextRated);
      if (typeof window !== 'undefined') {
        try {
          window.localStorage.setItem(RATED_STORAGE_KEY, JSON.stringify(nextRated));
        } catch {
          // ignore
        }
      }
      setFaqs(prev =>
        prev.map(item =>
          item.id === faqId
            ? { ...item, helpful_count: res.helpful_count, unhelpful_count: res.unhelpful_count }
            : item
        )
      );
      void queryClient.invalidateQueries({ queryKey: ['institution', 'help-overview'] });
      toast.success(helpful ? 'Thank you! Marked as helpful.' : 'Feedback recorded. We will improve this guide.');
    } catch {
      toast.error('Could not record your rating. Please try again.');
    }
  };

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ticketForm.subject.trim() || !ticketForm.message.trim()) {
      toast.error('Please fill in both subject and description.');
      return;
    }

    try {
      setSubmittingTicket(true);
      const res = await institutionService.createSupportTicket(ticketForm);
      toast.success(`Support Ticket #${res.ticket.ticket_number} created! Platform Support has been notified.`);
      setShowTicketModal(false);
      setTicketForm({ subject: '', category: 'general', priority: 'medium', message: '' });
      setActiveTab('tickets');
      setTicketStatusFilter('all');
      await fetchTickets('all', '');
      setActiveTicket(res.ticket);
    } catch (err: any) {
      toast.error(err?.response?.data?.error || 'Failed to submit support ticket.');
    } finally {
      setSubmittingTicket(false);
    }
  };

  const handleSendChatMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatInput.trim()) return;

    const userText = chatInput.trim();
    setChatMessages(prev => [
      ...prev,
      { id: Date.now().toString(), sender: 'user', text: userText, timestamp: 'Just now' },
    ]);
    setChatInput('');
    setChatSending(true);

    try {
      const { data } = await apiClient.post('/institution/help/assistant', { message: userText });
      setChatMessages(prev => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          sender: 'bot',
          text: data.reply || 'Please open a support ticket if you need further assistance.',
          timestamp: 'Just now',
          suggestTicket: Boolean(data.suggest_ticket),
          sourceQuestion: userText,
        },
      ]);
    } catch {
      setChatMessages(prev => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          sender: 'bot',
          text: 'Could not reach the help assistant right now. You can escalate directly to a support ticket below.',
          timestamp: 'Just now',
          suggestTicket: true,
          sourceQuestion: userText,
        },
      ]);
    } finally {
      setChatSending(false);
    }
  };

  const escalateChatToTicket = (question?: string) => {
    setShowChatModal(false);
    setTicketForm({
      subject: question ? question.slice(0, 120) : '',
      category: 'general',
      priority: 'medium',
      message: question ? `Question escalated from FAQ Assistant:\n\n${question}` : '',
    });
    setShowTicketModal(true);
  };

  const openTicketTotal = useMemo(
    () => ticketCounts.open + ticketCounts.in_progress,
    [ticketCounts.open, ticketCounts.in_progress],
  );

  return (
    <InstitutionShell activePage="Help & FAQ">
      <div className={styles.pageContainer}>
        {/* Header Row */}
        <div className={styles.headerRow}>
          <div className={styles.titleGroup}>
            <h1 className={styles.pageTitle}>Help &amp; Support</h1>
            <p className={styles.pageSubtitle}>
              Search the knowledge base, ask the FAQ assistant, or track live support tickets with NexLab Platform Support.
            </p>
          </div>
        </div>

        {/* Clean 2-Tab Bar */}
        <div className={styles.tabsRow} role="tablist" aria-label="Help & Support sections">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'kb'}
            className={`${styles.tabItem} ${activeTab === 'kb' ? styles.tabItemActive : ''}`}
            onClick={() => setActiveTab('kb')}
          >
            <HelpCircle size={15} />
            <span>Knowledge Base &amp; FAQ</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'tickets'}
            className={`${styles.tabItem} ${activeTab === 'tickets' ? styles.tabItemActive : ''}`}
            onClick={() => setActiveTab('tickets')}
          >
            <Ticket size={15} />
            <span>My Support Tickets</span>
            <span
              style={{
                padding: '1px 7px',
                borderRadius: 999,
                fontSize: 11,
                fontWeight: 800,
                background: openTicketTotal > 0 ? '#ede9fe' : '#f1f5f9',
                color: openTicketTotal > 0 ? '#6d28d9' : '#64748b',
              }}
            >
              {ticketCounts.all}
            </span>
          </button>
        </div>

        {loadError && activeTab === 'kb' && (
          <div style={{ marginBottom: 16 }}>
            <ErrorRetryBanner
              message={loadError}
              onRetry={() => void fetchOverview(selectedCategory, searchQuery)}
            />
          </div>
        )}

        <div className={styles.contentGrid}>
          {/* LEFT COLUMN */}
          <div className={styles.leftColumn}>
            {activeTab === 'kb' ? (
              <>
                {/* Search Hero Card */}
                <div className={styles.searchHeroCard}>
                  <div className={styles.searchHeroContent}>
                    <h2 className={styles.searchHeroTitle}>How can we help you?</h2>
                    <p className={styles.searchHeroSubtitle}>
                      Search published guides, browse by topic, or open a ticket with our engineering support team.
                    </p>
                    <form onSubmit={handleSearchSubmit} className={styles.searchBarWrapper}>
                      <Search size={18} className={styles.searchIcon} />
                      <input
                        type="text"
                        className={styles.searchInput}
                        placeholder="Search articles (students, billing, AI quotas…)"
                        value={searchQuery}
                        onChange={e => setSearchQuery(e.target.value)}
                      />
                      <button type="submit" className={styles.searchSubmitBtn}>
                        Search
                      </button>
                    </form>
                    <div className={styles.popularSearchesRow}>
                      <span className={styles.popularLabel}>Popular searches:</span>
                      {popularSearches.map(tag => (
                        <button key={tag} type="button" className={styles.popularTag} onClick={() => handlePopularTagClick(tag)}>
                          {tag}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className={styles.searchIllustrationBox}>
                    <div style={{ width: 90, height: 90, borderRadius: 18, background: 'rgba(255, 255, 255, 0.65)', backdropFilter: 'blur(8px)', border: '2px solid #ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: '0 8px 24px rgba(124, 58, 237, 0.12)' }}>
                      <Sparkles size={46} color="#7c3aed" />
                    </div>
                  </div>
                </div>

                {/* Browse Help Topics */}
                <div className={styles.sectionCard}>
                  <div className={styles.cardHeader}>
                    <div className={styles.cardTitleGroup}>
                      <h3 className={styles.cardTitle}>Browse Help Topics</h3>
                      <p className={styles.cardSubtitle}>Explore guides and FAQs by category.</p>
                    </div>
                    <button type="button" className={styles.viewAllLink} onClick={handleViewAllArticles}>
                      <span>View All Articles</span>
                      <ChevronRight size={13} />
                    </button>
                  </div>
                  <div className={styles.topicsGrid}>
                    {topics.map(topic => (
                      <div
                        key={topic.id}
                        className={`${styles.topicCard} ${selectedCategory === topic.id ? styles.topicCardActive : ''}`}
                        onClick={() => handleTopicCardClick(topic.id)}
                      >
                        <div className={styles.topicIconBox}>{getCategoryIcon(topic.id)}</div>
                        <div className={styles.topicText}>
                          <div className={styles.topicTitle}>{topic.title}</div>
                          <div className={styles.topicDesc}>{topic.description}</div>
                          <div className={styles.topicArticleCount}>
                            {topic.article_count} {topic.article_count === 1 ? 'article' : 'articles'}
                          </div>
                        </div>
                        <ChevronRight size={14} className={styles.topicChevron} />
                      </div>
                    ))}
                  </div>
                </div>

                {/* FAQs */}
                <div ref={faqSectionRef} className={styles.sectionCard}>
                  <div className={styles.faqHeaderRow}>
                    <div className={styles.cardTitleGroup}>
                      <h3 className={styles.cardTitle}>Frequently Asked Questions</h3>
                      <p className={styles.cardSubtitle}>Quick answers to common questions about managing your institution.</p>
                    </div>
                    <select
                      aria-label="Filter FAQ category"
                      className={styles.categorySelectDropdown}
                      value={selectedCategory}
                      onChange={e => setSelectedCategory(e.target.value)}
                    >
                      <option value="all">All Categories</option>
                      {topics.map(t => (
                        <option key={t.id} value={t.id}>
                          {t.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  {loading ? (
                    <div aria-busy="true" aria-label="Loading knowledge base articles" style={{ display: 'grid', gap: 10 }}>
                      <SkeletonBlock width="100%" height="58px" borderRadius="12px" />
                      <SkeletonBlock width="100%" height="58px" borderRadius="12px" />
                      <SkeletonBlock width="100%" height="58px" borderRadius="12px" />
                      <SkeletonBlock width="100%" height="58px" borderRadius="12px" />
                    </div>
                  ) : faqs.length === 0 ? (
                    <div style={{ textAlign: 'center', padding: '40px 20px', color: '#64748b' }}>
                      <AlertCircle size={32} color="#94a3b8" style={{ margin: '0 auto 10px' }} />
                      <p style={{ fontSize: 14, fontWeight: 600, color: '#1e1b4b', margin: '0 0 4px' }}>No matching articles found</p>
                      <p style={{ fontSize: 12.5, margin: '0 0 14px' }}>Try different keywords or open a support ticket with our team.</p>
                      <div style={{ display: 'flex', justifyContent: 'center', gap: 8 }}>
                        <button type="button" className={styles.popularTag} onClick={handleViewAllArticles}>Clear Filter</button>
                        <button type="button" className={styles.saveModalBtn} onClick={() => setShowTicketModal(true)}>Raise a Ticket</button>
                      </div>
                    </div>
                  ) : (
                    <div className={styles.faqList}>
                      {faqs.map(faq => {
                        const isExpanded = expandedFaqIds.has(faq.id);
                        const userRating = ratedFaqs[faq.id];
                        return (
                          <div key={faq.id} className={styles.faqItem}>
                            <div className={styles.faqQuestionRow} onClick={() => toggleFaq(faq.id)}>
                              <div className={styles.faqQuestionLeft}>
                                <div className={styles.faqCategoryIconBox}>{getCategoryIcon(faq.category)}</div>
                                <h4 className={styles.faqQuestionText}>{faq.question}</h4>
                              </div>
                              <div style={{ color: '#94a3b8', flexShrink: 0 }}>
                                {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                              </div>
                            </div>
                            {isExpanded && (
                              <div className={styles.faqAnswerBody}>
                                <p className={styles.faqAnswerText}>{faq.answer}</p>
                                <div className={styles.faqFeedbackRow}>
                                  <span>Was this helpful?</span>
                                  <button
                                    type="button"
                                    className={styles.rateBtn}
                                    style={userRating === 'helpful' ? { borderColor: '#10b981', color: '#10b981', background: '#ecfdf5' } : {}}
                                    onClick={() => void handleRateFaq(faq.id, true)}
                                  >
                                    <ThumbsUp size={12} />
                                    <span>Yes ({faq.helpful_count})</span>
                                  </button>
                                  <button
                                    type="button"
                                    className={styles.rateBtn}
                                    style={userRating === 'unhelpful' ? { borderColor: '#ef4444', color: '#ef4444', background: '#fef2f2' } : {}}
                                    onClick={() => void handleRateFaq(faq.id, false)}
                                  >
                                    <ThumbsDown size={12} />
                                    <span>No ({faq.unhelpful_count})</span>
                                  </button>
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </>
            ) : (
              /* MY SUPPORT TICKETS TAB */
              <div className={styles.sectionCard}>
                <div className={styles.cardHeader} style={{ flexWrap: 'wrap', gap: 12 }}>
                  <div className={styles.cardTitleGroup}>
                    <h3 className={styles.cardTitle}>Institution Support Tickets</h3>
                    <p className={styles.cardSubtitle}>
                      Track open requests, read replies from Platform Support, and follow up directly in-thread.
                    </p>
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      type="button"
                      className={styles.cancelBtn}
                      onClick={() => void fetchTickets(ticketStatusFilter, ticketSearch)}
                      disabled={loadingTickets}
                    >
                      <RefreshCw size={13} className={loadingTickets ? styles.spin : undefined} />
                      <span>Refresh</span>
                    </button>
                    <button type="button" className={styles.saveModalBtn} onClick={() => setShowTicketModal(true)}>
                      <Ticket size={14} />
                      <span>Raise New Ticket</span>
                    </button>
                  </div>
                </div>

                {/* Status Filter Pills + Search */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {([
                      ['all', 'All', ticketCounts.all],
                      ['open', 'Open', ticketCounts.open],
                      ['in_progress', 'In Progress', ticketCounts.in_progress],
                      ['resolved', 'Resolved', ticketCounts.resolved],
                      ['closed', 'Closed', ticketCounts.closed],
                    ] as const).map(([key, label, cnt]) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setTicketStatusFilter(key)}
                        style={{
                          padding: '5px 12px',
                          borderRadius: 999,
                          border: `1px solid ${ticketStatusFilter === key ? '#7c3aed' : '#e2e8f0'}`,
                          background: ticketStatusFilter === key ? '#f5f3ff' : '#fff',
                          color: ticketStatusFilter === key ? '#6d28d9' : '#475569',
                          fontSize: 12,
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {label} ({cnt})
                      </button>
                    ))}
                  </div>
                  <div style={{ position: 'relative', flex: '1 1 200px', maxWidth: 260 }}>
                    <Search size={14} color="#94a3b8" style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)' }} />
                    <input
                      type="text"
                      className={styles.textInput}
                      style={{ paddingLeft: 30, fontSize: 12.5 }}
                      placeholder="Search tickets..."
                      value={ticketSearch}
                      onChange={e => setTicketSearch(e.target.value)}
                    />
                  </div>
                </div>

                {ticketsError && (
                  <div style={{ marginBottom: 14 }}>
                    <ErrorRetryBanner
                      message={ticketsError}
                      onRetry={() => void fetchTickets(ticketStatusFilter, ticketSearch)}
                    />
                  </div>
                )}

                {loadingTickets ? (
                  <SkeletonTable rows={4} cols={4} />
                ) : ticketsList.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '44px 20px', borderRadius: 14, border: '1px dashed #ddd6e8', background: '#faf9fc' }}>
                    <Ticket size={32} color="#94a3b8" style={{ margin: '0 auto 10px' }} />
                    <p style={{ fontSize: 14, fontWeight: 700, color: '#1e1b4b', margin: '0 0 4px' }}>No support tickets found</p>
                    <p style={{ fontSize: 12.5, color: '#64748b', margin: '0 0 14px' }}>
                      {ticketStatusFilter !== 'all' || ticketSearch ? 'Try clearing your filter or search query.' : 'Raise a ticket whenever your campus needs technical, billing, or account assistance.'}
                    </p>
                    <button type="button" className={styles.saveModalBtn} onClick={() => setShowTicketModal(true)}>
                      <Ticket size={14} /> Raise First Ticket
                    </button>
                  </div>
                ) : (
                  <>
                    <div className={styles.ticketsList}>
                      {ticketsPagination.pageItems.map(t => (
                        <div
                          key={t.id}
                          className={styles.ticketItemCard}
                          style={{ cursor: 'pointer' }}
                          onClick={() => void openTicketDetail(t.id)}
                        >
                          <div className={styles.ticketItemHeader}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <span className={styles.ticketItemNumber}>#{t.ticket_number}</span>
                              <span style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', background: '#f1f5f9', padding: '2px 7px', borderRadius: 999 }}>
                                {t.category}
                              </span>
                            </div>
                            <span
                              className={`${styles.ticketBadge} ${
                                t.status === 'resolved' || t.status === 'closed'
                                  ? styles.badgeResolved
                                  : t.status === 'in_progress'
                                  ? styles.badgeProgress
                                  : styles.badgeOpen
                              }`}
                            >
                              {t.status.replace('_', ' ')}
                            </span>
                          </div>
                          <div style={{ fontSize: 14, fontWeight: 700, color: '#1e1b4b' }}>{t.subject}</div>
                          <div style={{ fontSize: 12.5, color: '#64748b', lineHeight: 1.45, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                            {t.message}
                          </div>
                          <div style={{ fontSize: 11.5, color: '#94a3b8', display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 6, flexWrap: 'wrap', gap: 8 }}>
                            <span>
                              Priority: <strong style={{ color: t.priority === 'urgent' ? '#dc2626' : '#475569' }}>{t.priority.toUpperCase()}</strong>
                              {' · '}
                              {t.reply_count ?? 0} {(t.reply_count ?? 0) === 1 ? 'reply' : 'replies'}
                            </span>
                            <span style={{ color: '#7c3aed', fontWeight: 700 }}>Open Conversation &rarr;</span>
                          </div>
                        </div>
                      ))}
                    </div>
                    <div style={{ marginTop: 12 }}>
                      <TablePagination
                        page={ticketsPagination.page}
                        totalItems={ticketsPagination.totalItems}
                        pageSize={ticketsPagination.pageSize}
                        onPageChange={ticketsPagination.setPage}
                        onPageSizeChange={ticketsPagination.setPageSize}
                        pageSizeOptions={[6, 12, 24]}
                        itemLabel="tickets"
                        compact
                        hideIfSinglePage
                      />
                    </div>
                  </>
                )}
              </div>
            )}
          </div>

          {/* RIGHT COLUMN */}
          <div className={styles.rightColumn}>
            {/* Contact Support Card */}
            <div className={styles.sideSectionCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h3 className={styles.cardTitle} style={{ margin: 0 }}>Contact Support</h3>
                <div className={styles.onlineBadge}>
                  <span style={{ fontSize: 8 }}>●</span>
                  <span>{supportInfo.live_chat?.status || 'Online'}</span>
                </div>
              </div>
              <p className={styles.cardSubtitle} style={{ marginTop: 4 }}>
                Direct channels to NexLab Platform Support.
              </p>

              <div className={styles.channelsList}>
                <div className={styles.channelItem}>
                  <div className={styles.channelLeft}>
                    <div className={styles.channelIconBox}><MessageSquare size={17} /></div>
                    <div>
                      <div className={styles.channelTitle}>FAQ Assistant</div>
                      <div className={styles.channelSub}>Instant answers &amp; escalation</div>
                    </div>
                  </div>
                  <button type="button" className={styles.channelBtn} onClick={() => setShowChatModal(true)}>
                    Start Chat
                  </button>
                </div>

                <div className={styles.channelItem}>
                  <div className={styles.channelLeft}>
                    <div className={styles.channelIconBox}><Ticket size={17} /></div>
                    <div>
                      <div className={styles.channelTitle}>Raise a Ticket</div>
                      <div className={styles.channelSub}>Tracked two-way support thread</div>
                    </div>
                  </div>
                  <button type="button" className={styles.channelBtn} onClick={() => setShowTicketModal(true)}>
                    Create Ticket
                  </button>
                </div>

                <div className={styles.channelItem}>
                  <div className={styles.channelLeft}>
                    <div className={styles.channelIconBox}><Mail size={17} /></div>
                    <div>
                      <div className={styles.channelTitle}>Email Support</div>
                      <div className={styles.channelSub}>{supportInfo.email}</div>
                    </div>
                  </div>
                  <a href={`mailto:${supportInfo.email}?subject=NexLab%20Support%20Inquiry`} className={styles.channelBtn} style={{ textDecoration: 'none', display: 'inline-block' }}>
                    Send Email
                  </a>
                </div>
              </div>

              <div className={styles.supportHoursBox}>
                <Clock size={16} className={styles.supportHoursIcon} />
                <div className={styles.supportHoursDetails}>
                  <div className={styles.supportHoursRow}>
                    <span className={styles.supportHoursTimes}>{supportInfo.support_hours}</span>
                  </div>
                  <div className={styles.supportResponseTime}>
                    Average response time: <strong>{supportInfo.avg_response_time}</strong>
                  </div>
                </div>
              </div>

              <div style={{ marginTop: 14, textAlign: 'center' }}>
                <button
                  type="button"
                  onClick={() => setActiveTab('tickets')}
                  style={{ background: 'none', border: 'none', color: '#7c3aed', fontSize: 12.5, fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 5 }}
                >
                  <Ticket size={13} />
                  <span>View My Support Tickets ({ticketCounts.all})</span>
                </button>
              </div>
            </div>

            {/* Helpful Resources Card */}
            <div className={styles.sideSectionCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h3 className={styles.cardTitle} style={{ margin: 0 }}>Helpful Resources</h3>
                <button
                  type="button"
                  className={styles.viewAllLink}
                  onClick={() => { if (resources.length > 0) setActiveResource(resources[0]); }}
                >
                  <span>View All</span>
                  <ChevronRight size={13} />
                </button>
              </div>
              <div className={styles.resourcesList}>
                {resources.map(res => (
                  <div key={res.id} className={styles.resourceItem} onClick={() => setActiveResource(res)}>
                    <div className={styles.resourceIconBox}>{getResourceIcon(res.id)}</div>
                    <div>
                      <div className={styles.resourceTitle}>{res.title}</div>
                      <div className={styles.resourceDesc}>{res.description}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Still Need Help Card */}
            <div className={styles.stillNeedHelpCard}>
              <div className={styles.stillNeedHelpIconCircle}>
                <GraduationCap size={24} color="#ffffff" />
              </div>
              <h3 className={styles.stillNeedHelpTitle}>Still need help?</h3>
              <p className={styles.stillNeedHelpDesc}>
                Open a tracked support ticket and get direct replies from our platform engineers.
              </p>
              <button type="button" className={styles.contactSupportBtn} onClick={() => setShowTicketModal(true)}>
                <span>Contact Support</span>
                <span style={{ marginLeft: 4 }}>&rarr;</span>
              </button>
            </div>
          </div>
        </div>

        {/* MODAL 1: Raise Support Ticket */}
        {showTicketModal && typeof document !== 'undefined' && createPortal(
          <div className={styles.modalOverlay} onClick={() => setShowTicketModal(false)}>
            <div className={styles.modalCard} onClick={e => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <h3 className={styles.modalTitle}>Raise a Support Ticket</h3>
                <button type="button" className={styles.modalCloseBtn} onClick={() => setShowTicketModal(false)}>
                  <X size={18} />
                </button>
              </div>
              <form onSubmit={handleCreateTicket}>
                <div className={styles.modalBody}>
                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Subject *</label>
                    <input
                      type="text"
                      className={styles.textInput}
                      placeholder="Brief summary of your issue or request"
                      value={ticketForm.subject}
                      onChange={e => setTicketForm({ ...ticketForm, subject: e.target.value })}
                      required
                    />
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                    <div className={styles.formField}>
                      <label className={styles.fieldLabel}>Category</label>
                      <select
                        className={styles.textInput}
                        value={ticketForm.category}
                        onChange={e => setTicketForm({ ...ticketForm, category: e.target.value })}
                      >
                        <option value="general">General Support</option>
                        <option value="account">Account &amp; Identity</option>
                        <option value="ai">AI &amp; Quotas</option>
                        <option value="billing">Billing &amp; Invoices</option>
                        <option value="academic">Academic / Sessions</option>
                        <option value="technical">Technical Glitch</option>
                        <option value="bug">Bug Report</option>
                        <option value="security">Security &amp; 2FA</option>
                      </select>
                    </div>
                    <div className={styles.formField}>
                      <label className={styles.fieldLabel}>Priority</label>
                      <select
                        className={styles.textInput}
                        value={ticketForm.priority}
                        onChange={e => setTicketForm({ ...ticketForm, priority: e.target.value })}
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                        <option value="urgent">Urgent</option>
                      </select>
                    </div>
                  </div>
                  <div className={styles.formField}>
                    <label className={styles.fieldLabel}>Description *</label>
                    <textarea
                      className={styles.textInput}
                      rows={5}
                      placeholder="Describe the steps to reproduce or details of what you need assistance with..."
                      value={ticketForm.message}
                      onChange={e => setTicketForm({ ...ticketForm, message: e.target.value })}
                      required
                      style={{ resize: 'vertical', fontFamily: 'inherit' }}
                    />
                  </div>
                </div>
                <div className={styles.modalFooter}>
                  <button type="button" className={styles.cancelBtn} onClick={() => setShowTicketModal(false)}>Cancel</button>
                  <button type="submit" className={styles.saveModalBtn} disabled={submittingTicket}>
                    {submittingTicket ? <><Loader2 size={14} className={styles.spin} /><span>Submitting...</span></> : <><Send size={14} /><span>Submit Ticket</span></>}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body
        )}

        {/* MODAL 2: Interactive FAQ Assistant */}
        {showChatModal && typeof document !== 'undefined' && createPortal(
          <div className={styles.modalOverlay} onClick={() => setShowChatModal(false)}>
            <div className={styles.modalCard} style={{ maxWidth: 480 }} onClick={e => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ width: 32, height: 32, borderRadius: 8, background: '#ede9fe', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <Bot size={18} />
                  </div>
                  <div>
                    <h3 className={styles.modalTitle}>NexLab Assistant</h3>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 11, color: '#059669' }}>
                      <span>●</span>
                      <span>FAQ Knowledge Assistant &bull; Instant Search</span>
                    </div>
                  </div>
                </div>
                <button type="button" className={styles.modalCloseBtn} onClick={() => setShowChatModal(false)}>
                  <X size={18} />
                </button>
              </div>
              <div style={{ padding: 16 }}>
                <div className={styles.chatContainer}>
                  {chatMessages.map(msg => (
                    <div key={msg.id} className={`${styles.chatBubble} ${msg.sender === 'bot' ? styles.botBubble : styles.userBubble}`}>
                      <div style={{ whiteSpace: 'pre-wrap' }}>{msg.text}</div>
                      {msg.sender === 'bot' && (msg.suggestTicket || msg.sourceQuestion) && (
                        <button
                          type="button"
                          onClick={() => escalateChatToTicket(msg.sourceQuestion)}
                          style={{
                            marginTop: 10,
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 6,
                            padding: '6px 11px',
                            borderRadius: 8,
                            border: 'none',
                            background: '#7c3aed',
                            color: '#fff',
                            fontSize: 12,
                            fontWeight: 700,
                            cursor: 'pointer',
                          }}
                        >
                          <Ticket size={13} />
                          <span>Escalate to Support Ticket</span>
                        </button>
                      )}
                    </div>
                  ))}
                  {chatSending && (
                    <div className={`${styles.chatBubble} ${styles.botBubble}`} style={{ opacity: 0.75 }}>
                      Searching knowledge base...
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>
                <form onSubmit={handleSendChatMessage} className={styles.chatInputRow}>
                  <input
                    type="text"
                    className={styles.textInput}
                    style={{ flex: 1 }}
                    placeholder="Type your question..."
                    value={chatInput}
                    onChange={e => setChatInput(e.target.value)}
                  />
                  <button type="submit" className={styles.chatSendBtn} disabled={chatSending}>
                    <Send size={14} />
                  </button>
                </form>
              </div>
            </div>
          </div>,
          document.body
        )}

        {/* MODAL 3: Full Ticket Thread & Two-Way Replies */}
        {(activeTicket || loadingTicketDetail) && typeof document !== 'undefined' && createPortal(
          <div className={styles.modalOverlay} onClick={() => setActiveTicket(null)}>
            <div className={styles.modalCard} style={{ maxWidth: 640 }} onClick={e => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <Ticket size={18} color="#7c3aed" />
                  <h3 className={styles.modalTitle}>
                    {activeTicket ? `#${activeTicket.ticket_number}` : 'Loading ticket...'}
                  </h3>
                  {activeTicket && (
                    <span
                      className={`${styles.ticketBadge} ${
                        activeTicket.status === 'resolved' || activeTicket.status === 'closed'
                          ? styles.badgeResolved
                          : activeTicket.status === 'in_progress'
                          ? styles.badgeProgress
                          : styles.badgeOpen
                      }`}
                    >
                      {activeTicket.status.replace('_', ' ')}
                    </span>
                  )}
                </div>
                <button type="button" className={styles.modalCloseBtn} onClick={() => setActiveTicket(null)}>
                  <X size={18} />
                </button>
              </div>

              {loadingTicketDetail && !activeTicket ? (
                <div aria-busy="true" aria-label="Loading conversation" style={{ padding: '20px', display: 'grid', gap: 12 }}>
                  <SkeletonBlock width="55%" height="20px" />
                  <SkeletonBlock width="38%" height="13px" />
                  <SkeletonBlock width="100%" height="76px" borderRadius="12px" />
                  <SkeletonBlock width="82%" height="56px" borderRadius="12px" />
                </div>
              ) : activeTicket && (
                <>
                  <div className={styles.modalBody} style={{ maxHeight: '62vh', overflowY: 'auto' }}>
                    <div>
                      <h4 style={{ margin: '0 0 6px', fontSize: 15.5, fontWeight: 800, color: '#1e1b4b' }}>
                        {activeTicket.subject}
                      </h4>
                      <div style={{ fontSize: 12, color: '#64748b', marginBottom: 12 }}>
                        Category: <strong>{activeTicket.category}</strong> · Priority: <strong>{activeTicket.priority.toUpperCase()}</strong> · Opened {activeTicket.formatted_date}
                      </div>
                      <div style={{ padding: '12px 14px', borderRadius: 12, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 13, color: '#334155', lineHeight: 1.55, whiteSpace: 'pre-wrap' }}>
                        {activeTicket.message}
                      </div>
                    </div>

                    {activeTicket.resolution_note && (
                      <div style={{ padding: '12px 14px', borderRadius: 12, background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#065f46', fontSize: 13 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 800, marginBottom: 4 }}>
                          <CheckCircle2 size={15} /> Resolution Note
                        </div>
                        <div style={{ whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>{activeTicket.resolution_note}</div>
                      </div>
                    )}

                    {/* Replies Timeline */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 6 }}>
                      <div style={{ fontSize: 12, fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                        Conversation ({activeTicket.replies?.length || 0})
                      </div>
                      {(!activeTicket.replies || activeTicket.replies.length === 0) ? (
                        <p style={{ margin: 0, fontSize: 12.5, color: '#94a3b8' }}>
                          No replies yet. Platform Support will respond here, or you can add more details below.
                        </p>
                      ) : (
                        activeTicket.replies.map(r => {
                          const isPlatform = r.sender_role === 'platform_admin';
                          return (
                            <div
                              key={r.id}
                              style={{
                                padding: '11px 14px',
                                borderRadius: 12,
                                background: isPlatform ? '#f5f3ff' : '#ffffff',
                                border: `1px solid ${isPlatform ? '#ddd6fe' : '#e2e8f0'}`,
                              }}
                            >
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 5, fontSize: 12 }}>
                                <strong style={{ color: isPlatform ? '#6d28d9' : '#1e1b4b' }}>
                                  {r.sender_name} {isPlatform ? '· NexLab Support' : '· Your Team'}
                                </strong>
                                <span style={{ color: '#94a3b8', fontSize: 11 }}>{r.formatted_date}</span>
                              </div>
                              <div style={{ fontSize: 13, color: '#334155', lineHeight: 1.5, whiteSpace: 'pre-wrap' }}>
                                {r.body}
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>

                    {/* Reply Composer */}
                    <form onSubmit={handlePostReply} style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 8 }}>
                      <textarea
                        className={styles.textInput}
                        rows={3}
                        placeholder={
                          activeTicket.status === 'resolved' || activeTicket.status === 'closed'
                            ? 'Post a follow-up message (this will automatically reopen the ticket)...'
                            : 'Write a reply to Platform Support...'
                        }
                        value={replyDraft}
                        onChange={e => setReplyDraft(e.target.value)}
                        style={{ resize: 'vertical', fontFamily: 'inherit' }}
                      />
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        {activeTicket.status !== 'closed' ? (
                          <button
                            type="button"
                            className={styles.cancelBtn}
                            disabled={updatingStatus}
                            onClick={() => void handleToggleTicketStatus('closed')}
                          >
                            Close Ticket
                          </button>
                        ) : (
                          <button
                            type="button"
                            className={styles.cancelBtn}
                            disabled={updatingStatus}
                            onClick={() => void handleToggleTicketStatus('open')}
                          >
                            <RotateCcw size={13} /> Reopen Ticket
                          </button>
                        )}
                        <button type="submit" className={styles.saveModalBtn} disabled={sendingReply || !replyDraft.trim()}>
                          {sendingReply ? <Loader2 size={14} className={styles.spin} /> : <Send size={14} />}
                          <span>Send Reply</span>
                        </button>
                      </div>
                    </form>
                  </div>
                </>
              )}
            </div>
          </div>,
          document.body
        )}

        {/* MODAL 4: Helpful Resource Guide */}
        {activeResource && typeof document !== 'undefined' && createPortal(
          <div className={styles.modalOverlay} onClick={() => setActiveResource(null)}>
            <div className={styles.modalCard} onClick={e => e.stopPropagation()}>
              <div className={styles.modalHeader}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div className={styles.resourceIconBox}>{getResourceIcon(activeResource.id)}</div>
                  <h3 className={styles.modalTitle}>{activeResource.title}</h3>
                </div>
                <button type="button" className={styles.modalCloseBtn} onClick={() => setActiveResource(null)}>
                  <X size={18} />
                </button>
              </div>
              <div className={styles.modalBody}>
                <p style={{ fontSize: 13.5, color: '#475569', lineHeight: 1.6, margin: 0 }}>{activeResource.description}</p>
                {Array.isArray((activeResource as any).content) && (activeResource as any).content.length > 0 && (
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 8, fontSize: 13, color: '#334155', lineHeight: 1.5 }}>
                    {(activeResource as any).content.map((line: string, idx: number) => (
                      <div key={idx}>{line}</div>
                    ))}
                  </div>
                )}
              </div>
              <div className={styles.modalFooter}>
                <button type="button" className={styles.cancelBtn} onClick={() => setActiveResource(null)}>Close</button>
                {activeResource.link?.startsWith('/institution/') && (
                  <button
                    type="button"
                    className={styles.saveModalBtn}
                    onClick={() => {
                      const target = activeResource.link;
                      setActiveResource(null);
                      router.push(target);
                    }}
                  >
                    <ExternalLink size={14} />
                    <span>Open in NexLab</span>
                  </button>
                )}
              </div>
            </div>
          </div>,
          document.body
        )}
      </div>
    </InstitutionShell>
  );
}
