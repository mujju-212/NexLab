'use client';

import { useState, useEffect, useMemo, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import {
  platformUserService,
  type PlatformCourse,
  type PlatformExercise,
  type CourseUserProgress,
  type TopicSummaryItem,
  type PlatformCourseLeaderboardItem,
} from '@/services/platform-user.service';
import { apiClient } from '@/services/api-client';
import styles from './CourseDetailPage.module.css';
import { CourseIcon } from './CourseIcon';
import {
  Code2, Zap, Clock, ArrowRight, Bookmark, Search,
  CheckCircle2, PlayCircle, Lock, Trophy, BarChart2,
  Crown, ChevronRight, BookOpen, FileText, MessageSquare,
  BookMarked, HelpCircle, FlaskConical, Sparkles, RefreshCw, Trash2, ThumbsUp, Send, Plus
} from 'lucide-react';

interface CourseDetailPageProps {
  courseId: string;
  basePath?: string; // '/practice' or '/student/courses'
  onCourseLoaded?: (title: string) => void;
}

export default function CourseDetailPage({ courseId, basePath = '/practice', onCourseLoaded }: CourseDetailPageProps) {
  const router = useRouter();

  const [course, setCourse] = useState<(PlatformCourse & { estimated_hours?: string; topic_count?: number }) | null>(null);
  const [exercises, setExercises] = useState<PlatformExercise[]>([]);
  const [userProgress, setUserProgress] = useState<CourseUserProgress | null>(null);
  const [topicsSummary, setTopicsSummary] = useState<TopicSummaryItem[]>([]);
  const [courseLeaderboard, setCourseLeaderboard] = useState<PlatformCourseLeaderboardItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'problems' | 'topics' | 'discussion' | 'editorials' | 'leaderboard' | 'notes'>(() => {
    if (typeof window !== 'undefined') {
      const t = new URLSearchParams(window.location.search).get('tab');
      if (t && ['problems', 'topics', 'discussion', 'editorials', 'leaderboard', 'notes'].includes(t)) {
        return t as 'problems' | 'topics' | 'discussion' | 'editorials' | 'leaderboard' | 'notes';
      }
    }
    return 'problems';
  });

  // Real DB-backed Course Notes, Editorials & Discussions state
  const [notes, setNotes] = useState<Array<{ id: string; title: string; content: string; updated_at?: string }>>([]);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [savingNote, setSavingNote] = useState(false);

  const [editorials, setEditorials] = useState<Array<{ id: string; order_index: number; exercise_id: string; title: string; difficulty: string; summary: string; approach: string; solution_code?: string | null; language: string }>>([]);
  const [expandedEditorial, setExpandedEditorial] = useState<string | null>(null);

  const [threads, setThreads] = useState<Array<{ id: string; title?: string; body: string; tag: string; author_name: string; upvotes: number; created_at?: string; replies?: Array<{ id: string; body: string; author_name: string; upvotes: number; created_at?: string }> }>>([]);
  const [newThreadTitle, setNewThreadTitle] = useState('');
  const [newThreadBody, setNewThreadBody] = useState('');
  const [newThreadTag, setNewThreadTag] = useState('Question');
  const [postingThread, setPostingThread] = useState(false);
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});

  const switchTab = (tab: 'problems' | 'topics' | 'discussion' | 'editorials' | 'leaderboard' | 'notes') => {
    setActiveTab(tab);
    if (typeof window !== 'undefined') {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', tab);
      window.history.replaceState({}, '', url.toString());
    }
  };
  // Filters state
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedTopic, setSelectedTopic] = useState('All Topics');
  const [selectedDifficulty, setSelectedDifficulty] = useState('All Difficulty');
  const [sortOrder, setSortOrder] = useState('default');

  const loadData = useCallback(async () => {
    try {
      const data = await platformUserService.getCourse(courseId);
      setCourse(data.course);
      if (data.course?.title) onCourseLoaded?.(data.course.title);
      setExercises(data.exercises || []);
      if (data.user_progress) setUserProgress(data.user_progress);
      if (data.topics_summary) setTopicsSummary(data.topics_summary);
      setLoading(false);

      const [leaderboardRes, notesRes, edRes, discRes] = await Promise.allSettled([
        platformUserService.getLeaderboard(data.course.id),
        apiClient.get(`/platform-user/courses/${data.course.id}/notes`).then((r) => r.data),
        apiClient.get(`/platform-user/courses/${data.course.id}/editorials`).then((r) => r.data),
        apiClient.get(`/platform-user/courses/${data.course.id}/discussions`).then((r) => r.data),
      ]);
      setCourseLeaderboard(leaderboardRes.status === 'fulfilled' ? leaderboardRes.value.leaderboard || [] : []);
      setNotes(notesRes.status === 'fulfilled' ? notesRes.value.notes || [] : []);
      setEditorials(edRes.status === 'fulfilled' ? edRes.value.editorials || [] : []);
      setThreads(discRes.status === 'fulfilled' ? discRes.value.threads || [] : []);
    } catch (err) {
      console.error('Failed to load course details:', err);
      setLoading(false);
    }
  }, [courseId, onCourseLoaded]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSaveNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!course || !noteTitle.trim() || !noteContent.trim()) return;
    setSavingNote(true);
    try {
      const res = await apiClient.post(`/platform-user/courses/${course.id}/notes`, {
        title: noteTitle.trim(),
        content: noteContent.trim(),
      });
      if (res.data?.note) {
        setNotes((prev) => [res.data.note, ...prev]);
        setNoteTitle('');
        setNoteContent('');
      }
    } catch (err) {
      console.error('Failed to save note:', err);
    } finally {
      setSavingNote(false);
    }
  };

  const handleDeleteNote = async (noteId: string) => {
    if (!course) return;
    try {
      await apiClient.delete(`/platform-user/courses/${course.id}/notes/${noteId}`);
      setNotes((prev) => prev.filter((n) => n.id !== noteId));
    } catch (err) {
      console.error('Failed to delete note:', err);
    }
  };

  const handleCreateThread = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!course || !newThreadTitle.trim() || !newThreadBody.trim()) return;
    setPostingThread(true);
    try {
      const res = await apiClient.post(`/platform-user/courses/${course.id}/discussions`, {
        title: newThreadTitle.trim(),
        body: newThreadBody.trim(),
        tag: newThreadTag,
      });
      if (res.data?.post) {
        setThreads((prev) => [res.data.post, ...prev]);
        setNewThreadTitle('');
        setNewThreadBody('');
      }
    } catch (err) {
      console.error('Failed to create discussion:', err);
    } finally {
      setPostingThread(false);
    }
  };

  const handlePostReply = async (parentId: string) => {
    if (!course) return;
    const body = (replyDrafts[parentId] || '').trim();
    if (!body) return;
    try {
      const res = await apiClient.post(`/platform-user/courses/${course.id}/discussions`, {
        parent_id: parentId,
        body,
      });
      if (res.data?.post) {
        setThreads((prev) =>
          prev.map((t) =>
            t.id === parentId ? { ...t, replies: [...(t.replies || []), res.data.post] } : t
          )
        );
        setReplyDrafts((prev) => ({ ...prev, [parentId]: '' }));
      }
    } catch (err) {
      console.error('Failed to post reply:', err);
    }
  };

  const handleUpvote = async (discId: string) => {
    if (!course) return;
    try {
      const res = await apiClient.post(`/platform-user/courses/${course.id}/discussions/${discId}/upvote`);
      const nextVotes = res.data?.upvotes;
      if (typeof nextVotes === 'number') {
        setThreads((prev) =>
          prev.map((t) =>
            t.id === discId
              ? { ...t, upvotes: nextVotes }
              : {
                  ...t,
                  replies: (t.replies || []).map((r) => (r.id === discId ? { ...r, upvotes: nextVotes } : r)),
                }
          )
        );
      }
    } catch (err) {
      console.error('Failed to upvote:', err);
    }
  };

  // Derived progress values (guaranteed 100% from real API payload)
  const totalExercisesCount = exercises.length;
  const solvedCount = userProgress?.solved_count ?? exercises.filter(e => e.is_solved).length;
  const attemptedCount = userProgress?.attempted_count ?? exercises.filter(e => e.is_attempted).length;
  const unsolvedCount = userProgress?.unsolved_count ?? Math.max(0, totalExercisesCount - solvedCount - attemptedCount);
  const totalXP = userProgress?.total_xp ?? exercises.reduce((acc, e) => acc + (e.xp_reward || 0), 0);
  const earnedXP = userProgress?.earned_xp ?? exercises.filter(e => e.is_solved).reduce((acc, e) => acc + (e.xp_reward || 0), 0);
  const pctSolved = totalExercisesCount ? Math.round((solvedCount / totalExercisesCount) * 100) : 0;
  const pctXP = totalXP ? Math.round((earnedXP / totalXP) * 100) : 0;

  // Next unsolved exercise to continue learning
  const nextExercise = useMemo(() => {
    return exercises.find(e => !e.is_solved) || exercises[0];
  }, [exercises]);

  // Topic filter options
  const topicFilterOptions = useMemo(() => {
    const list = ['All Topics'];
    topicsSummary.forEach(t => {
      if (!list.includes(t.name)) list.push(t.name);
    });
    return list;
  }, [topicsSummary]);

  // Filtered & sorted exercises
  const displayedExercises = useMemo(() => {
    let list = [...exercises];

    // Search query
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter(e =>
        e.title.toLowerCase().includes(q) ||
        (e.tags && e.tags.some(t => t.toLowerCase().includes(q))) ||
        e.difficulty.toLowerCase().includes(q)
      );
    }

    // Topic dropdown
    if (selectedTopic !== 'All Topics') {
      list = list.filter(e => {
        if (!e.tags) return false;
        if (selectedTopic === 'Complexity Analysis') {
          return e.tags.some(t => ['Complexity Analysis', 'Complexity', 'Theory'].includes(t));
        }
        if (selectedTopic === 'Stacks & Queues') {
          return e.tags.some(t => ['Stacks', 'Queues'].includes(t));
        }
        return e.tags.includes(selectedTopic);
      });
    }

    // Difficulty dropdown
    if (selectedDifficulty !== 'All Difficulty') {
      list = list.filter(e => e.difficulty.toLowerCase() === selectedDifficulty.toLowerCase());
    }

    // Sort order
    if (sortOrder === 'xp-high') {
      list.sort((a, b) => b.xp_reward - a.xp_reward);
    } else if (sortOrder === 'acceptance-high') {
      list.sort((a, b) => a.acceptance_rate == null ? (b.acceptance_rate == null ? 0 : 1) : b.acceptance_rate == null ? -1 : b.acceptance_rate - a.acceptance_rate);
    } else if (sortOrder === 'solved-first') {
      list.sort((a, b) => (b.is_solved ? 1 : 0) - (a.is_solved ? 1 : 0));
    } else if (sortOrder === 'unsolved-first') {
      list.sort((a, b) => (a.is_solved ? 1 : 0) - (b.is_solved ? 1 : 0));
    } else {
      list.sort((a, b) => a.order_index - b.order_index);
    }

    return list;
  }, [exercises, searchQuery, selectedTopic, selectedDifficulty, sortOrder]);

  const handleExerciseAction = (ex: PlatformExercise) => {
    if (basePath === '/student/courses') {
      router.push(`/student/courses/${courseId}/${ex.id}`);
    } else {
      router.push(`/practice/${courseId}/${ex.id}`);
    }
  };

  const handleContinue = () => {
    if (nextExercise) {
      handleExerciseAction(nextExercise);
    }
  };

  const handleViewStudyPlan = () => {
    router.push(basePath === '/student/courses' ? '/student/practice?tab=plans' : '/practice/library/study-plans');
  };

  // SVG Circular Donut calculations
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (pctSolved / 100) * circumference;

  useEffect(() => {
    if (course?.title) document.title = `${course.title} | NexLab`;
  }, [course?.title]);

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 400, gap: 12, color: '#64748b' }}>
        <RefreshCw size={24} className="spin" />
        <span style={{ fontSize: 15, fontWeight: 600 }}>Loading course details…</span>
      </div>
    );
  }

  if (!course) {
    return (
      <div className={styles.emptyState}>
        <p>Course not found or currently unavailable.</p>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      {/* ══════════════════════════════════════════════════════════════════════
          HERO GRID
          ══════════════════════════════════════════════════════════════════════ */}
      <div className={styles.heroGrid}>
        {/* Left Hero Card */}
        <div className={styles.heroLeftCard}>
          <div className={styles.heroContent}>
            <span className={styles.difficultyBadge}>{course.difficulty}</span>
            <h1 className={styles.courseTitle}>{course.title}</h1>
            <p className={styles.courseDesc}>{course.description}</p>

            {/* Topic pills */}
            <div className={styles.tagsRow}>
              {(course.tags || []).map(tag => (
                <span
                  key={tag}
                  className={styles.tagPill}
                  onClick={() => {
                    setSelectedTopic(tag);
                    setActiveTab('problems');
                  }}
                  style={{ cursor: 'pointer' }}
                >
                  {tag}
                </span>
              ))}
            </div>

            {/* Metadata row */}
            <div className={styles.metaRow}>
              <span className={styles.metaItem}>
                <Code2 size={16} strokeWidth={2.2} color="#7c3aed" />
                {totalExercisesCount} Exercises
              </span>
              <span className={`${styles.metaItem} ${styles.metaItemXp}`}>
                <Zap size={16} strokeWidth={2.5} color="#d97706" />
                {totalXP} XP Total
              </span>
              {((course.topic_count ?? topicsSummary.length) > 0) && (
                <span className={styles.metaItem}>
                  <BookMarked size={16} strokeWidth={2.2} color="#7c3aed" />
                  {course.topic_count && course.topic_count > 0 ? course.topic_count : topicsSummary.length} Topics
                </span>
              )}
              {course.estimated_hours && (
                <span className={styles.metaItem}>
                  <Clock size={16} strokeWidth={2.2} color="#64748b" />
                  Estimated {course.estimated_hours}
                </span>
              )}
            </div>

            {/* Action buttons */}
            <div className={styles.heroActions}>
              {totalExercisesCount > 0 && solvedCount >= totalExercisesCount ? (
                <button className={styles.primaryBtn} onClick={() => router.push(basePath === '/student/courses' ? '/student/certificates' : '/practice/progress?tab=courses')}>
                  View Certificate <ArrowRight size={16} />
                </button>
              ) : (
                <button className={styles.primaryBtn} onClick={handleContinue}>
                  Continue Learning <ArrowRight size={16} />
                </button>
              )}
              <button className={styles.secondaryBtn} onClick={handleViewStudyPlan}>
                <BookOpen size={16} /> View Study Plan
              </button>
            </div>
          </div>

          {/* Right visual emblem */}
          <div className={styles.heroArtWrap}>
            {course.thumbnail_url ? (
              <Image
                src={course.thumbnail_url}
                alt={course.title}
                width={260}
                height={260}
                className={styles.heroArtImg}
                priority
              />
            ) : (
              <div className={styles.heroEmblem} aria-hidden="true">
                <CourseIcon slug={course.slug || course.title} language={course.language} size={104} />
              </div>
            )}
          </div>
        </div>

        {/* Right Hero Card: Your Progress */}
        <div className={styles.progressCard}>
          <div className={styles.progressCardHead}>Your Progress</div>

          {/* Donut & Legend */}
          <div className={styles.progressDonutRow}>
            <div className={styles.donutWrap}>
              <svg className={styles.donutSvg} viewBox="0 0 100 100">
                <circle
                  className={styles.donutTrack}
                  cx="50"
                  cy="50"
                  r={radius}
                />
                <circle
                  className={styles.donutFill}
                  cx="50"
                  cy="50"
                  r={radius}
                  strokeDasharray={circumference}
                  strokeDashoffset={strokeDashoffset}
                />
              </svg>
              <div className={styles.donutCenter}>
                <span className={styles.donutNumbers}>{solvedCount}/{totalExercisesCount}</span>
                <span className={styles.donutPct}>{pctSolved}%</span>
              </div>
            </div>

            <div className={styles.donutLegend}>
              <div className={styles.legendItem}>
                <span className={styles.legendDotSolved} />
                <span>{solvedCount} Solved</span>
              </div>
              <div className={styles.legendItem}>
                <span className={styles.legendDotAttempted} />
                <span>{attemptedCount} Attempted</span>
              </div>
              <div className={styles.legendItem}>
                <span className={styles.legendDotUnsolved} />
                <span>{unsolvedCount} Unsolved</span>
              </div>
            </div>
          </div>

          {/* XP Progress Bar */}
          <div className={styles.xpProgressRow}>
            <div className={styles.xpLabels}>
              <span className={styles.xpCurrent}>
                <Zap size={14} color="#d97706" /> {earnedXP} / {totalXP} XP
              </span>
              <span className={styles.xpPercent}>{pctXP}%</span>
            </div>
            <div className={styles.xpBarTrack}>
              <div className={styles.xpBarFill} style={{ width: `${pctXP}%` }} />
            </div>
          </div>

          {/* Bottom 3 Stat Chips */}
          <div className={styles.statChipsRow}>
            <div className={styles.statChip}>
              <Trophy size={16} color="#f59e0b" className={styles.statChipIcon} />
              <span className={styles.statChipVal}>{userProgress?.rank_in_course != null ? `#${userProgress.rank_in_course}` : '—'}</span>
              <span className={styles.statChipSub}>In Course</span>
            </div>
            <div className={styles.statChip}>
              <BarChart2 size={16} color="#8b5cf6" className={styles.statChipIcon} />
              <span className={styles.statChipVal}>{userProgress?.global_rank != null ? `#${userProgress.global_rank}` : '—'}</span>
              <span className={styles.statChipSub}>Global Rank</span>
            </div>
            <div className={styles.statChip}>
              <Crown size={16} color="#eab308" className={styles.statChipIcon} />
              <span className={styles.statChipVal}>{userProgress?.top_percentile != null ? `Top ${userProgress.top_percentile}%` : '—'}</span>
              <span className={styles.statChipSub}>Worldwide</span>
            </div>
          </div>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════════════
          TABS ROW
          ══════════════════════════════════════════════════════════════════════ */}
      <div className={styles.tabsBar}>
        <div className={styles.tabGroup} role="tablist" aria-label="Course sections">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'problems'}
            tabIndex={activeTab === 'problems' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'problems' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('problems')}
          >
            <Code2 size={15} /> Problems ({exercises.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'topics'}
            tabIndex={activeTab === 'topics' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'topics' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('topics')}
          >
            <BookMarked size={15} /> Topics
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'notes'}
            tabIndex={activeTab === 'notes' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'notes' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('notes')}
          >
            <BookOpen size={15} /> Notes ({notes.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'editorials'}
            tabIndex={activeTab === 'editorials' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'editorials' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('editorials')}
          >
            <FileText size={15} /> Editorials ({editorials.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'discussion'}
            tabIndex={activeTab === 'discussion' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'discussion' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('discussion')}
          >
            <MessageSquare size={15} /> Discuss ({threads.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'leaderboard'}
            tabIndex={activeTab === 'leaderboard' ? 0 : -1}
            className={`${styles.tabBtn} ${activeTab === 'leaderboard' ? styles.tabBtnActive : ''}`}
            onClick={() => switchTab('leaderboard')}
          >
            <Trophy size={15} /> Leaderboard
          </button>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════════════
          MAIN TWO-COLUMN CONTENT
          ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === 'problems' && (
        <div role="tabpanel" className={styles.mainLayout}>
          {/* Left Column: Problems List */}
          <div className={styles.leftColumn}>
            <div className={styles.sectionBox}>
              <div className={styles.sectionHeader}>
                <div className={styles.sectionHeaderRow}>
                  <div className={styles.sectionIconBadge}>
                    <Code2 size={20} />
                  </div>
                  <div>
                    <h2 className={styles.sectionTitle}>
                      Course Problems ({displayedExercises.length})
                    </h2>
                    <p className={styles.sectionSubtitle}>
                      Solve problems to build your skills and earn XP
                    </p>
                  </div>
                </div>
              </div>

              {/* Filters Bar */}
              <div className={styles.filtersBar}>
                <div className={styles.searchWrap}>
                  <Search size={15} className={styles.searchIcon} />
                  <input
                    type="text"
                    placeholder="Search problems..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className={styles.searchInput}
                  />
                </div>

                <select
                  value={selectedTopic}
                  onChange={(e) => setSelectedTopic(e.target.value)}
                  className={styles.filterSelect}
                >
                  {topicFilterOptions.map(t => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>

                <select
                  value={selectedDifficulty}
                  onChange={(e) => setSelectedDifficulty(e.target.value)}
                  className={styles.filterSelect}
                >
                  <option value="All Difficulty">All Difficulty</option>
                  <option value="Easy">Easy</option>
                  <option value="Medium">Medium</option>
                  <option value="Hard">Hard</option>
                </select>

                <select
                  value={sortOrder}
                  onChange={(e) => setSortOrder(e.target.value)}
                  className={styles.filterSelect}
                >
                  <option value="default">Default Order</option>
                  <option value="xp-high">XP: High to Low</option>
                  <option value="acceptance-high">Acceptance: High to Low</option>
                  <option value="solved-first">Solved First</option>
                  <option value="unsolved-first">Unsolved First</option>
                </select>
              </div>

              {/* Problem Cards */}
              <div className={styles.problemList}>
                {displayedExercises.map((ex, index) => {
                  const isSolved = Boolean(ex.is_solved);
                  const isLocked = Boolean(ex.is_locked);

                  return (
                    <div
                      key={ex.id}
                      className={`${styles.problemCard} ${isSolved ? styles.problemCardSolved : ''}`}
                    >
                      <div className={styles.problemLeft}>
                        <div className={styles.problemIndex}>
                          {ex.order_index || index + 1}
                        </div>
                        <div className={styles.problemMainInfo}>
                          <div className={styles.problemTitleRow}>
                            <span
                              className={styles.problemTitle}
                              onClick={() => handleExerciseAction(ex)}
                            >
                              {ex.title}
                            </span>
                            {(ex.tags || []).slice(0, 2).map(tag => (
                              <span key={tag} className={styles.problemTagChip}>
                                {tag}
                              </span>
                            ))}
                          </div>
                          <div className={styles.problemStatsRow}>
                            {ex.acceptance_rate != null ? (
                              <>
                                <span>{ex.acceptance_rate}% acceptance</span>
                                <span className={styles.problemStatSep}>•</span>
                              </>
                            ) : null}
                            <span>{ex.solves_display ? ex.solves_display.replace(/^1 solves$/, '1 solve') : (ex.solves_count != null ? `${ex.solves_count} ${ex.solves_count === 1 ? 'solve' : 'solves'}` : 'New exercise')}</span>
                          </div>
                        </div>
                      </div>

                      <div className={styles.problemRight}>
                        <span className={styles.xpBadge}>
                          <Zap size={13} fill="#f59e0b" color="#d97706" /> {ex.xp_reward} XP
                        </span>

                        {/* Status Icon */}
                        {isSolved ? (
                          <CheckCircle2 size={20} className={styles.statusIconSolved} />
                        ) : isLocked ? (
                          <Lock size={18} className={styles.statusIconLocked} />
                        ) : (
                          <PlayCircle size={20} className={styles.statusIconOpen} />
                        )}

                        {/* Action Button */}
                        <button
                          className={
                            isSolved
                              ? styles.actionBtnSolveAgain
                              : isLocked
                              ? styles.actionBtnUnlock
                              : styles.actionBtnSolve
                          }
                          onClick={() => handleExerciseAction(ex)}
                        >
                          {ex.action_label || (isSolved ? 'Solve Again' : isLocked ? 'Unlock' : 'Solve')}
                        </button>
                      </div>
                    </div>
                  );
                })}

                {displayedExercises.length === 0 && (
                  <div className={styles.emptyState}>
                    No problems match your current search and filters.
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Right Column: Topics & Resources */}
          <div className={styles.rightColumn}>
            {/* Card 1: Course Topics */}
            {topicsSummary.length > 0 && (
            <div className={styles.sidebarCard}>
              <div className={styles.sidebarCardHead}>
                <div className={styles.sidebarCardTitleRow}>
                  <Code2 size={18} className={styles.sidebarCardIcon} />
                  <span className={styles.sidebarCardTitle}>
                    Course Topics ({course.topic_count ?? topicsSummary.length})
                  </span>
                </div>
                <button
                  className={styles.sidebarViewAllBtn}
                  onClick={() => setSelectedTopic('All Topics')}
                >
                  View All →
                </button>
              </div>

              <div className={styles.topicsList}>
                {topicsSummary.map((topic, i) => {
                  const isActive = selectedTopic === topic.name;
                  return (
                    <div
                      key={topic.name}
                      className={`${styles.topicRow} ${isActive ? styles.topicRowActive : ''}`}
                      onClick={() => setSelectedTopic(isActive ? 'All Topics' : topic.name)}
                    >
                      <div className={styles.topicLeft}>
                        <span className={styles.topicIndex}>{i + 1}</span>
                        <span className={styles.topicName}>{topic.name}</span>
                      </div>
                      <div className={styles.topicRight}>
                        <div className={styles.topicBarTrack}>
                          <div
                            className={styles.topicBarFill}
                            style={{ width: `${topic.pct}%` }}
                          />
                        </div>
                        <span className={styles.topicRatio}>
                          {topic.solved}/{topic.total}
                        </span>
                        <ChevronRight size={14} className={styles.topicArrow} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
            )}

            {/* Card 2: Course Resources */}
            <div className={styles.sidebarCard}>
              <div className={styles.sidebarCardHead}>
                <div className={styles.sidebarCardTitleRow}>
                  <BookOpen size={18} className={styles.sidebarCardIcon} />
                  <span className={styles.sidebarCardTitle}>Course Resources</span>
                </div>
              </div>

              <div className={styles.resourcesList}>
                <div
                  className={styles.resourceItem}
                  onClick={() => setActiveTab('notes')}
                >
                  <div className={styles.resourceLeft}>
                    <div className={styles.resourceIconWrapNotes}>
                      <BookOpen size={18} />
                    </div>
                    <div className={styles.resourceInfo}>
                      <span className={styles.resourceTitle}>Course Notes</span>
                      <span className={styles.resourceDesc}>
                        Handwritten-style notes for quick revision
                      </span>
                    </div>
                  </div>
                  <ChevronRight size={16} className={styles.resourceArrow} />
                </div>

                <div
                  className={styles.resourceItem}
                  onClick={() => setActiveTab('editorials')}
                >
                  <div className={styles.resourceLeft}>
                    <div className={styles.resourceIconWrapEditorials}>
                      <FileText size={18} />
                    </div>
                    <div className={styles.resourceInfo}>
                      <span className={styles.resourceTitle}>Editorials</span>
                      <span className={styles.resourceDesc}>
                        Detailed solutions and explanations
                      </span>
                    </div>
                  </div>
                  <ChevronRight size={16} className={styles.resourceArrow} />
                </div>

                <div
                  className={styles.resourceItem}
                  onClick={() => setActiveTab('discussion')}
                >
                  <div className={styles.resourceLeft}>
                    <div className={styles.resourceIconWrapDiscuss}>
                      <MessageSquare size={18} />
                    </div>
                    <div className={styles.resourceInfo}>
                      <span className={styles.resourceTitle}>Discuss</span>
                      <span className={styles.resourceDesc}>
                        Ask questions and learn with peers
                      </span>
                    </div>
                  </div>
                  <ChevronRight size={16} className={styles.resourceArrow} />
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Alternate Tabs: Topics, Discussion, Editorials, Leaderboard, Notes */}
      {activeTab === 'topics' && (
        <div role="tabpanel" className={styles.sectionBox}>
          <h2 className={styles.sectionTitle}>Course Syllabus &amp; Topics</h2>
          <p className={styles.sectionSubtitle}>
            Full curriculum breakdown across every module.
          </p>
          {topicsSummary.length === 0 ? (
            <div
              style={{
                marginTop: 16,
                padding: '28px 20px',
                borderRadius: 12,
                border: '1px dashed #cbd5e1',
                background: '#f8fafc',
                textAlign: 'center',
                color: '#64748b',
                fontSize: 13.5,
              }}
            >
              <p style={{ margin: '0 0 12px', color: '#475569', fontWeight: 600 }}>
                No structured topics have been added to this course yet.
              </p>
              <button
                type="button"
                className={styles.secondaryBtn}
                onClick={() => setActiveTab('problems')}
              >
                Browse Problems ({totalExercisesCount})
              </button>
            </div>
          ) : (
            <div className={styles.topicsList} style={{ marginTop: 12 }}>
              {topicsSummary.map((topic, i) => (
                <div
                  key={topic.name}
                  className={styles.topicRow}
                  onClick={() => {
                    setSelectedTopic(topic.name);
                    setActiveTab('problems');
                  }}
                >
                  <div className={styles.topicLeft}>
                    <span className={styles.topicIndex}>{i + 1}</span>
                    <span className={styles.topicName} style={{ fontSize: 15, fontWeight: 700 }}>
                      {topic.name}
                    </span>
                  </div>
                  <div className={styles.topicRight}>
                    <div className={styles.topicBarTrack} style={{ width: 120, height: 8 }}>
                      <div className={styles.topicBarFill} style={{ width: `${topic.pct}%` }} />
                    </div>
                    <span className={styles.topicRatio} style={{ fontSize: 13, fontWeight: 700 }}>
                      {topic.solved}/{topic.total} ({topic.pct}%)
                    </span>
                    <ChevronRight size={16} className={styles.topicArrow} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'discussion' && (
        <div role="tabpanel" className={styles.sectionBox}>
          <h2 className={styles.sectionTitle}>Community Discussion</h2>
          <p className={styles.sectionSubtitle}>
            Ask questions, share approaches, and help other learners in {course.title}.
          </p>

          <form onSubmit={handleCreateThread} style={{ marginTop: 16, padding: 16, borderRadius: 12, border: '1px solid #e2e8f0', background: '#f8fafc', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <input
                type="text"
                placeholder="Start a discussion thread (e.g., How to optimize time or space complexity on an exercise?)"
                value={newThreadTitle}
                onChange={(e) => setNewThreadTitle(e.target.value)}
                style={{ flex: 1, minWidth: 220, padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13.5, background: '#fff' }}
              />
              <select
                value={newThreadTag}
                onChange={(e) => setNewThreadTag(e.target.value)}
                aria-label="Discussion tag"
                style={{ padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13, background: '#fff', fontWeight: 600 }}
              >
                <option value="Question">Question</option>
                <option value="Approach">Approach</option>
                <option value="Tip">Study Tip</option>
                <option value="Bug">Feedback</option>
              </select>
            </div>
            <textarea
              rows={3}
              placeholder="Write your question, code idea, or explanation…"
              value={newThreadBody}
              onChange={(e) => setNewThreadBody(e.target.value)}
              style={{ width: '100%', padding: '10px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13.5, resize: 'vertical', fontFamily: 'inherit', background: '#fff' }}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button
                type="submit"
                disabled={postingThread || !newThreadTitle.trim() || !newThreadBody.trim()}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 16px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 700, fontSize: 13, cursor: 'pointer' }}
              >
                <Send size={13} /> {postingThread ? 'Posting…' : 'Post Thread'}
              </button>
            </div>
          </form>

          {threads.length > 0 ? (
            <div style={{ marginTop: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
              {threads.map((t) => (
                <div key={t.id} style={{ padding: 16, borderRadius: 12, border: '1px solid #e2e8f0', background: '#ffffff' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
                    <div>
                      <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 999, background: '#f5f3ff', color: '#6d28d9', marginRight: 8 }}>{t.tag}</span>
                      <strong style={{ fontSize: 15, color: '#0f172a' }}>{t.title}</strong>
                      <div style={{ fontSize: 12, color: '#64748b', marginTop: 3 }}>
                        by {t.author_name} {t.created_at ? `· ${new Date(t.created_at).toLocaleDateString()}` : ''}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleUpvote(t.id)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 10px', borderRadius: 8, border: '1px solid #e2e8f0', background: '#f8fafc', color: '#334155', fontSize: 12, fontWeight: 700, cursor: 'pointer' }}
                    >
                      <ThumbsUp size={12} /> {t.upvotes}
                    </button>
                  </div>
                  <p style={{ margin: '10px 0 12px', fontSize: 13.5, lineHeight: 1.6, color: '#334155', whiteSpace: 'pre-wrap' }}>{t.body}</p>

                  {(t.replies || []).length > 0 && (
                    <div style={{ borderLeft: '2px solid #e2e8f0', paddingLeft: 12, marginBottom: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
                      {(t.replies || []).map((r) => (
                        <div key={r.id} style={{ padding: '8px 12px', borderRadius: 8, background: '#f8fafc', fontSize: 13 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', color: '#64748b', fontSize: 11.5, marginBottom: 3 }}>
                            <strong>{r.author_name}</strong>
                            <button type="button" onClick={() => handleUpvote(r.id)} style={{ border: 'none', background: 'transparent', color: '#7c3aed', cursor: 'pointer', fontSize: 11.5, fontWeight: 700 }}>
                              ▲ {r.upvotes}
                            </button>
                          </div>
                          <div style={{ color: '#334155', whiteSpace: 'pre-wrap' }}>{r.body}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 8 }}>
                    <input
                      type="text"
                      placeholder="Write a reply…"
                      value={replyDrafts[t.id] || ''}
                      onChange={(e) => setReplyDrafts((prev) => ({ ...prev, [t.id]: e.target.value }))}
                      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handlePostReply(t.id); } }}
                      style={{ flex: 1, padding: '7px 11px', borderRadius: 8, border: '1px solid #e2e8f0', fontSize: 13 }}
                    />
                    <button
                      type="button"
                      onClick={() => handlePostReply(t.id)}
                      disabled={!(replyDrafts[t.id] || '').trim()}
                      style={{ padding: '7px 12px', borderRadius: 8, border: '1px solid #ddd6fe', background: '#f5f3ff', color: '#6d28d9', fontWeight: 700, fontSize: 12.5, cursor: 'pointer' }}
                    >
                      Reply
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className={styles.emptyState} style={{ marginTop: 16 }}>
              No discussions yet. Start the first thread above to collaborate with other learners!
            </div>
          )}
        </div>
      )}

      {activeTab === 'editorials' && (
        <div role="tabpanel" className={styles.sectionBox}>
          <h2 className={styles.sectionTitle}>Solution Editorials &amp; Approaches</h2>
          <p className={styles.sectionSubtitle}>
            Step-by-step problem breakdowns, guided hints, and reference solutions for {course.title}.
          </p>
          {editorials.length > 0 ? (
            <div style={{ marginTop: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
              {editorials.map((ed) => {
                const isOpen = expandedEditorial === ed.id;
                return (
                  <div key={ed.id} style={{ border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden', background: '#ffffff' }}>
                    <button
                      type="button"
                      onClick={() => setExpandedEditorial(isOpen ? null : ed.id)}
                      style={{ width: '100%', padding: '14px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', border: 'none', background: isOpen ? '#f8fafc' : '#ffffff', cursor: 'pointer', textAlign: 'left' }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <span style={{ fontSize: 12, fontWeight: 800, color: '#64748b' }}>#{ed.order_index}</span>
                        <strong style={{ fontSize: 14.5, color: '#0f172a' }}>{ed.title}</strong>
                        <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 999, background: ed.difficulty === 'Hard' ? '#fef2f2' : ed.difficulty === 'Medium' ? '#fffbeb' : '#ecfdf5', color: ed.difficulty === 'Hard' ? '#b91c1c' : ed.difficulty === 'Medium' ? '#b45309' : '#047857' }}>
                          {ed.difficulty}
                        </span>
                      </div>
                      <span style={{ fontSize: 12, fontWeight: 700, color: '#7c3aed' }}>{isOpen ? 'Hide Editorial' : 'Read Approach →'}</span>
                    </button>
                    {isOpen && (
                      <div style={{ padding: '14px 16px 16px', borderTop: '1px solid #f1f5f9', display: 'flex', flexDirection: 'column', gap: 12 }}>
                        <div>
                          <div style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#64748b', marginBottom: 4 }}>Problem Overview</div>
                          <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6, color: '#334155' }}>{ed.summary}</p>
                        </div>
                        <div style={{ padding: 12, borderRadius: 10, background: '#f5f3ff', border: '1px solid #ddd6fe' }}>
                          <div style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#6d28d9', marginBottom: 4 }}>Key Approach &amp; Intuition</div>
                          <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6, color: '#0f172a', whiteSpace: 'pre-wrap' }}>{ed.approach}</p>
                        </div>
                        {ed.solution_code && (
                          <div>
                            <div style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: '#64748b', marginBottom: 6 }}>Reference Implementation ({ed.language})</div>
                            <pre style={{ margin: 0, padding: 14, borderRadius: 10, background: '#0f172a', color: '#e2e8f0', fontSize: 12.5, overflowX: 'auto', lineHeight: 1.5 }}>
                              <code>{ed.solution_code}</code>
                            </pre>
                          </div>
                        )}
                        <div>
                          <button
                            type="button"
                            onClick={() => router.push(`${basePath}/${course.slug || course.id}/${ed.exercise_id}`)}
                            style={{ padding: '7px 14px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 700, fontSize: 12.5, cursor: 'pointer' }}
                          >
                            Open in Exercise Workspace →
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className={styles.emptyState} style={{ marginTop: 16 }}>
              No editorials available for this course yet.
            </div>
          )}
        </div>
      )}

      {activeTab === 'leaderboard' && (
        <div role="tabpanel" className={styles.sectionBox}>
          <h2 className={styles.sectionTitle}>Course Leaderboard</h2>
          <p className={styles.sectionSubtitle}>
            Top learners in {course.title} by XP and solved exercises.
          </p>
          {courseLeaderboard.length ? (
            <div style={{ marginTop: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
              {courseLeaderboard.map((entry) => (
                <div key={entry.user_id} style={{ display: 'flex', justifyContent: 'space-between', padding: '12px 16px', background: entry.rank === 1 ? '#f5f3ff' : '#f8fafc', border: entry.rank === 1 ? '1px solid #ddd6fe' : '1px solid #e2e8f0', borderRadius: 10, fontWeight: entry.rank === 1 ? 700 : 500, color: entry.rank === 1 ? '#5b21b6' : '#334155' }}>
                  <span>#{entry.rank} {entry.name}</span>
                  <span>⚡ {entry.xp} XP • {entry.solved} solved</span>
                </div>
              ))}
            </div>
          ) : (
            <div className={styles.emptyState} style={{ marginTop: 16 }}>
              No learners have completed an exercise in this course yet. Solve the first exercise to claim #1!
            </div>
          )}
        </div>
      )}

      {activeTab === 'notes' && (
        <div role="tabpanel" className={styles.sectionBox}>
          <h2 className={styles.sectionTitle}>Course Revision Notes</h2>
          <p className={styles.sectionSubtitle}>
            Save your personal cheat sheets, formulas, and key takeaways for {course.title}.
          </p>

          <form onSubmit={handleSaveNote} style={{ marginTop: 16, padding: 16, borderRadius: 12, border: '1px solid #e2e8f0', background: '#f8fafc', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              type="text"
              placeholder="Note title (e.g., Sliding Window Pattern, SQL Join Cheat Sheet)"
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              style={{ width: '100%', padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13.5, background: '#fff' }}
            />
            <textarea
              rows={4}
              placeholder="Write your revision notes, Big-O complexity reminders, or code snippets…"
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              style={{ width: '100%', padding: '10px 12px', borderRadius: 8, border: '1px solid #cbd5e1', fontSize: 13.5, resize: 'vertical', fontFamily: 'inherit', background: '#fff' }}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button
                type="submit"
                disabled={savingNote || !noteTitle.trim() || !noteContent.trim()}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 16px', borderRadius: 8, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 700, fontSize: 13, cursor: 'pointer' }}
              >
                <Plus size={14} /> {savingNote ? 'Saving…' : 'Save Note'}
              </button>
            </div>
          </form>

          {notes.length > 0 ? (
            <div style={{ marginTop: 18, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 14 }}>
              {notes.map((n) => (
                <div key={n.id} style={{ padding: 16, borderRadius: 12, border: '1px solid #e2e8f0', background: '#ffffff', display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                    <strong style={{ fontSize: 14.5, color: '#0f172a' }}>{n.title}</strong>
                    <button
                      type="button"
                      onClick={() => handleDeleteNote(n.id)}
                      aria-label="Delete note"
                      style={{ border: 'none', background: 'transparent', color: '#94a3b8', cursor: 'pointer', padding: 4 }}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  <p style={{ margin: 0, fontSize: 13, lineHeight: 1.6, color: '#475569', whiteSpace: 'pre-wrap' }}>{n.content}</p>
                  {n.updated_at && (
                    <span style={{ fontSize: 11, color: '#94a3b8', marginTop: 'auto' }}>
                      Saved {new Date(n.updated_at).toLocaleDateString()}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className={styles.emptyState} style={{ marginTop: 16 }}>
              You haven&apos;t saved any revision notes for this course yet. Add your first note above!
            </div>
          )}
        </div>
      )}
    </div>
  );
}
