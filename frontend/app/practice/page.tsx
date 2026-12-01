'use client';

import { useState, useEffect, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { useAuthStore } from '@/store/auth-store';
import IndividualShell from '@/components/layout/IndividualShell';
import { platformUserService, type PlatformCourse, type Progress } from '@/services/platform-user.service';
import styles from './practice.content.module.css';
import { CourseIcon } from '@/components/courses/CourseIcon';
import {
  BookOpen, Code2, Trophy, Search, ChevronRight,
  BarChart2, LayoutGrid, Sparkles, ChevronDown, Check,
  Layers, Database, FileText, X
} from 'lucide-react';
import { CoursesCatalogSkeleton } from '@/components/practice/PracticeSkeletons';

/* ── Difficulty styling map ── */
const DIFF_CONFIG = {
  beginner:     { label: 'Beginner',     cls: styles.diffBeginner     },
  intermediate: { label: 'Intermediate', cls: styles.diffIntermediate },
  advanced:     { label: 'Advanced',     cls: styles.diffAdvanced     },
} as const;

/* ── Custom High-Fidelity Course Icons matching mockup ── */

/* ── Custom Mini-Artwork for card right corner ── */
function CardMiniArt({ slug, language }: { slug: string; language: string }) {
  const s = slug.toLowerCase();

  // Python Foundations: Mini laptop with dark screen and Python logo
  if (s.includes('python-foundations') || s.includes('python-basics')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <rect x="12" y="8" width="44" height="28" rx="3" fill="#0f172a" stroke="#334155" strokeWidth="1.5"/>
        <rect x="8" y="36" width="52" height="4" rx="2" fill="#cbd5e1"/>
        <circle cx="34" cy="22" r="7" fill="#3776AB"/>
        <circle cx="37" cy="23" r="6" fill="#FFD43B"/>
        <circle cx="32" cy="19" r="1" fill="#ffffff"/>
        <circle cx="39" cy="26" r="1" fill="#0f172a"/>
      </svg>
    );
  }

  // Algorithm Basics: Blueprint / Document with connected nodes
  if (s.includes('algo')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <rect x="14" y="6" width="40" height="38" rx="4" fill="#ffffff" stroke="#ddd6fe" strokeWidth="1.5"/>
        <circle cx="26" cy="18" r="3.5" fill="#38bdf8"/>
        <circle cx="42" cy="22" r="3.5" fill="#a78bfa"/>
        <circle cx="30" cy="34" r="3.5" fill="#7c3aed"/>
        <line x1="26" y1="18" x2="42" y2="22" stroke="#93c5fd" strokeWidth="2"/>
        <line x1="26" y1="18" x2="30" y2="34" stroke="#93c5fd" strokeWidth="2"/>
        <line x1="42" y1="22" x2="30" y2="34" stroke="#ddd6fe" strokeWidth="2"/>
      </svg>
    );
  }

  // Python Lab: Science beakers and glassware
  if (s.includes('lab') || s.includes('flask')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <rect x="12" y="10" width="44" height="30" rx="6" fill="#fef9c3" stroke="#fef08a" strokeWidth="1"/>
        <path d="M26 14H32V20L38 32C39 34 37.5 36 35 36H23C20.5 36 19 34 20 32L26 20V14Z" fill="#eab308" stroke="#ca8a04" strokeWidth="1.5"/>
        <circle cx="28" cy="30" r="1.5" fill="#ffffff"/>
        <circle cx="32" cy="28" r="1" fill="#ffffff"/>
        <rect x="42" y="20" width="8" height="16" rx="3" fill="#38bdf8" stroke="#0284c7" strokeWidth="1"/>
      </svg>
    );
  }

  // Data Structures: 3D block stacking
  if (s.includes('data-structure')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <polygon points="34,8 48,15 34,22 20,15" fill="#6ee7b7"/>
        <polygon points="20,15 34,22 34,31 20,24" fill="#059669"/>
        <polygon points="34,22 48,15 48,24 34,31" fill="#10b981"/>
        <polygon points="20,26 34,33 34,42 20,35" fill="#3b82f6"/>
        <polygon points="34,33 48,26 48,35 34,42" fill="#60a5fa"/>
      </svg>
    );
  }

  // SQL Foundations: Database disks
  if (s.includes('sql')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <ellipse cx="34" cy="15" rx="18" ry="6" fill="#c4b5fd" stroke="#7c3aed" strokeWidth="1.5"/>
        <path d="M16 15V25C16 28.3 24 31 34 31C44 31 52 28.3 52 25V15" fill="#a78bfa" stroke="#7c3aed" strokeWidth="1.5"/>
        <path d="M16 25V35C16 38.3 24 41 34 41C44 41 52 38.3 52 35V25" fill="#7c3aed" stroke="#7c3aed" strokeWidth="1.5"/>
      </svg>
    );
  }

  // Java Essentials: Steaming cup with beans
  if (s.includes('java')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <rect x="20" y="18" width="24" height="20" rx="5" fill="#0284c7" stroke="#0369a1" strokeWidth="1.5"/>
        <path d="M44 22H48C49.5 22 51 23.5 51 25C51 26.5 49.5 28 48 28H44" stroke="#0369a1" strokeWidth="2"/>
        <path d="M26 12C26 9 28 8 28 5" stroke="#ef4444" strokeWidth="1.5" strokeLinecap="round"/>
        <path d="M34 13C34 10 36 9 36 6" stroke="#f97316" strokeWidth="1.5" strokeLinecap="round"/>
        <ellipse cx="32" cy="40" rx="18" ry="3" fill="#e2e8f0"/>
      </svg>
    );
  }

  // Web Development: Browser window mockup
  if (s.includes('web')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <rect x="10" y="8" width="48" height="34" rx="4" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.5"/>
        <rect x="10" y="8" width="48" height="8" rx="4" fill="#f1f5f9"/>
        <circle cx="16" cy="12" r="1.5" fill="#ef4444"/>
        <circle cx="21" cy="12" r="1.5" fill="#f59e0b"/>
        <circle cx="26" cy="12" r="1.5" fill="#10b981"/>
        <rect x="14" y="20" width="16" height="18" rx="2" fill="#fed7aa"/>
        <rect x="34" y="20" width="20" height="8" rx="2" fill="#bfdbfe"/>
        <rect x="34" y="30" width="20" height="8" rx="2" fill="#fef08a"/>
      </svg>
    );
  }

  // Problem Solving & DSA: Summit mountain flag
  if (s.includes('problem-solving') || s.includes('dsa')) {
    return (
      <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
        <polygon points="34,8 14,40 54,40" fill="#c4b5fd" stroke="#8b5cf6" strokeWidth="1.5"/>
        <polygon points="34,8 26,20 32,23 37,20 34,8" fill="#ffffff"/>
        <line x1="34" y1="8" x2="34" y2="2" stroke="#dc2626" strokeWidth="2" strokeLinecap="round"/>
        <polygon points="34,2 44,5 34,8" fill="#ef4444"/>
      </svg>
    );
  }

  // Fallback: IDE window
  return (
    <svg width="68" height="50" viewBox="0 0 68 50" fill="none">
      <rect x="12" y="8" width="44" height="32" rx="4" fill="#0f172a" stroke="#334155" strokeWidth="1.5"/>
      <rect x="12" y="8" width="44" height="7" rx="3" fill="#334155"/>
      <circle cx="16" cy="11.5" r="1.2" fill="#ef4444"/>
      <circle cx="20" cy="11.5" r="1.2" fill="#f59e0b"/>
      <circle cx="24" cy="11.5" r="1.2" fill="#10b981"/>
      <text x="34" y="27" fill="#a78bfa" fontSize="9" fontWeight="800" textAnchor="middle" fontFamily="monospace">&lt;/&gt;</text>
    </svg>
  );
}

/* ── Hero Desk Illustration matching mockup ── */
function HeroDeskArtwork() {
  return (
    <svg width="290" height="135" viewBox="0 0 290 135" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="learnGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#7c3aed" />
          <stop offset="100%" stopColor="#a855f7" />
        </linearGradient>
      </defs>

      {/* Desk surface line */}
      <line x1="10" y1="120" x2="275" y2="120" stroke="#e2e8f0" strokeWidth="2.5" strokeLinecap="round"/>

      {/* Succulent Potted Plant on left */}
      <path d="M22 104L24 120H38L40 104H22Z" fill="#a855f7" rx="1"/>
      <ellipse cx="31" cy="104" rx="9" ry="2.5" fill="#c084fc"/>
      {/* Plant leaves */}
      <path d="M31 104C28 92 18 86 16 93C15 97 25 102 31 104Z" fill="#10b981"/>
      <path d="M31 104C34 92 44 86 46 93C47 97 37 102 31 104Z" fill="#34d399"/>
      <path d="M31 104C29 88 33 80 31 82C29 84 29 96 31 104Z" fill="#059669"/>
      <circle cx="31" cy="94" r="4.5" fill="#10b981"/>

      {/* Stack of 4 Books */}
      {/* Book 1 (Bottom - Navy) */}
      <rect x="52" y="112" width="56" height="8" rx="2" fill="#0f172a"/>
      <rect x="54" y="114" width="4" height="4" fill="#e2e8f0"/>
      {/* Book 2 (Teal) */}
      <rect x="50" y="104" width="54" height="8" rx="2" fill="#0d9488"/>
      <line x1="56" y1="108" x2="98" y2="108" stroke="#5eead4" strokeWidth="1.5"/>
      {/* Book 3 (Rose/Pink) */}
      <rect x="54" y="96" width="48" height="8" rx="2" fill="#e11d48"/>
      {/* Book 4 (Top - Purple) */}
      <rect x="52" y="88" width="46" height="8" rx="2" fill="#7c3aed"/>
      <line x1="56" y1="92" x2="92" y2="92" stroke="#d8b4fe" strokeWidth="1.5"/>

      {/* Open Laptop */}
      {/* Laptop base */}
      <rect x="105" y="115" width="76" height="5" rx="2" fill="#64748b"/>
      <rect x="134" y="115" width="18" height="2" rx="1" fill="#94a3b8"/>
      {/* Laptop screen body */}
      <rect x="110" y="66" width="66" height="49" rx="4" fill="#0f172a" stroke="#334155" strokeWidth="1.5"/>
      {/* Glowing screen display */}
      <rect x="113" y="69" width="60" height="42" rx="2" fill="#0f172a"/>
      {/* Screen code symbols </> */}
      <text x="143" y="94" fill="#a855f7" fontSize="16" fontWeight="900" textAnchor="middle" fontFamily="monospace">&lt;/&gt;</text>

      {/* Dynamic Purple Arched Arrow pointing up to words */}
      <path d="M192 110 C 205 106, 208 85, 204 70" stroke="#a855f7" strokeWidth="2" strokeDasharray="3 3" fill="none"/>
      <path d="M201 68 L204 70 L207 68" stroke="#a855f7" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>

      {/* Handwritten / Script style text: Learn Practice Build Grow */}
      <g transform="translate(216, 42)">
        <text x="0" y="0" fill="url(#learnGrad)" fontSize="13" fontStyle="italic" fontWeight="700" fontFamily="serif">Learn</text>
        <text x="3" y="15" fill="url(#learnGrad)" fontSize="13" fontStyle="italic" fontWeight="700" fontFamily="serif">Practice</text>
        <text x="6" y="30" fill="url(#learnGrad)" fontSize="13" fontStyle="italic" fontWeight="700" fontFamily="serif">Build</text>
        <text x="8" y="45" fill="url(#learnGrad)" fontSize="13.5" fontStyle="italic" fontWeight="800" fontFamily="serif">Grow</text>
      </g>
    </svg>
  );
}

export default function PracticePage() {
  const router = useRouter();
  const { user } = useAuthStore();

  const [courses, setCourses] = useState<PlatformCourse[]>([]);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [diffFilter, setDiffFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'in_progress' | 'completed' | 'not_started'>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [langFilter, setLangFilter] = useState<string>('all');
  const [sortBy, setSortBy] = useState<string>('popular');

  useEffect(() => {
    Promise.all([
      platformUserService.listCourses(),
      platformUserService.getProgress().catch(() => null),
    ])
      .then(([coursesData, progressData]) => {
        setCourses(Array.isArray(coursesData) ? coursesData : []);
        setProgress(progressData);
      })
      .catch(() => {
        setCourses([]);
      })
      .finally(() => setLoading(false));
  }, []);

  // Filter & Sort Logic
  const filteredCourses = useMemo(() => {
    return courses
      .filter(c => {
        // Search query
        if (search.trim()) {
          const q = search.toLowerCase();
          const matchTitle = c.title.toLowerCase().includes(q);
          const matchDesc = (c.description || '').toLowerCase().includes(q);
          const matchTags = (c.tags || []).some(t => t.toLowerCase().includes(q));
          const matchLang = (c.language || '').toLowerCase().includes(q);
          if (!matchTitle && !matchDesc && !matchTags && !matchLang) return false;
        }

        // Level
        if (diffFilter !== 'all' && (c.difficulty || '').toLowerCase() !== diffFilter) {
          return false;
        }

        // Progress status
        if (statusFilter !== 'all') {
          const cp = progress?.by_course?.[c.id];
          const solved = cp?.solved ?? 0;
          const total = c.exercise_count || 0;
          const isCompleted = total > 0 && solved >= total;
          const isInProgress = solved > 0 && !isCompleted;
          if (statusFilter === 'completed' && !isCompleted) return false;
          if (statusFilter === 'in_progress' && !isInProgress) return false;
          if (statusFilter === 'not_started' && solved > 0) return false;
        }

        // Category
        if (categoryFilter !== 'all') {
          const cat = categoryFilter.toLowerCase();
          const tags = (c.tags || []).map(t => t.toLowerCase());
          const slug = (c.slug || '').toLowerCase();
          const lang = (c.language || '').toLowerCase();

          if (cat === 'languages') {
            if (!['python', 'java', 'cpp'].includes(lang) && !tags.includes('programming') && !tags.includes('basics')) {
              return false;
            }
          } else if (cat === 'dsa') {
            const isDsa = tags.some(t => ['dsa', 'algorithms', 'trees', 'graphs', 'arrays'].includes(t)) ||
                          slug.includes('algo') || slug.includes('data-structure') || slug.includes('problem-solving');
            if (!isDsa) return false;
          } else if (cat === 'web') {
            const isWeb = tags.some(t => ['web', 'html', 'css', 'javascript'].includes(t)) || slug.includes('web');
            if (!isWeb) return false;
          } else if (cat === 'databases') {
            const isDb = tags.some(t => ['database', 'sql', 'data analysis'].includes(t)) || slug.includes('sql');
            if (!isDb) return false;
          } else if (cat === 'ai') {
            const isAi = tags.some(t => ['ai', 'machine learning', 'simulation', 'virtual lab'].includes(t)) ||
                         slug.includes('intelligence') || slug.includes('machine-learning') || slug.includes('lab');
            if (!isAi) return false;
          }
        }

        // Language
        if (langFilter !== 'all') {
          const target = langFilter.toLowerCase();
          const cLang = (c.language || '').toLowerCase();
          const tags = (c.tags || []).map(t => t.toLowerCase());
          const slug = (c.slug || '').toLowerCase();

          if (target === 'python' && (cLang === 'python' || slug.includes('python'))) return true;
          if (target === 'java' && (cLang === 'java' || slug.includes('java'))) return true;
          if (target === 'cpp' && (cLang === 'cpp' || slug.includes('cpp'))) return true;
          if (target === 'javascript' && (cLang === 'javascript' || slug.includes('web') || tags.includes('javascript'))) return true;
          if (target === 'sql' && (cLang === 'sql' || slug.includes('sql'))) return true;
          return false;
        }

        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'title') {
          return a.title.localeCompare(b.title);
        }
        if (sortBy === 'exercises') {
          return (b.exercise_count || 0) - (a.exercise_count || 0);
        }
        if (sortBy === 'xp') {
          const xpA = a.total_xp || (a.exercise_count ? a.exercise_count * 20 : 200);
          const xpB = b.total_xp || (b.exercise_count ? b.exercise_count * 20 : 200);
          return xpB - xpA;
        }
        // default: popular (order_index)
        return (a.order_index || 0) - (b.order_index || 0);
      });
  }, [courses, search, diffFilter, statusFilter, categoryFilter, langFilter, sortBy, progress]);

  const totalExercises = courses.reduce((a, c) => a + (c.exercise_count || 0), 0);

  const resetAllFilters = () => {
    setSearch('');
    setDiffFilter('all');
    setStatusFilter('all');
    setCategoryFilter('all');
    setLangFilter('all');
    setSortBy('popular');
  };

  const hasActiveFilters = search || diffFilter !== 'all' || statusFilter !== 'all' || categoryFilter !== 'all' || langFilter !== 'all' || sortBy !== 'popular';

  if (loading) {
    return (
      <IndividualShell activePage="Courses">
        <CoursesCatalogSkeleton />
      </IndividualShell>
    );
  }

  return (
    <IndividualShell activePage="Courses">
      <div className={styles.pageWrapper}>
        
        {/* ══ 1. HERO BANNER ══ */}
        <div className={styles.heroCard}>
          <div className={styles.heroContent}>
            <h1 className={styles.heroTitle}>Explore courses</h1>
            <p className={styles.heroSubtitle}>
              Build real skills through guided lessons, coding challenges, and interactive labs.
            </p>

            <div className={styles.pillRow}>
              <div className={styles.pillChip}>
                <BookOpen size={16} className={styles.pillIconPurple} />
                <span><strong>{courses.length}</strong> Courses</span>
              </div>
              <div className={styles.pillChip}>
                <Code2 size={16} className={styles.pillIconPurple} />
                <span><strong>{totalExercises < 10 ? totalExercises : `${totalExercises}+`}</strong> Exercises</span>
              </div>
              <div className={styles.pillChip}>
                <Trophy size={16} className={styles.pillIconPurple} />
                <span><strong>XP</strong> Rewards</span>
              </div>
              <div className={styles.pillChip}>
                <BarChart2 size={16} className={styles.pillIconPurple} />
                <span>Learn at your own pace</span>
              </div>
            </div>
          </div>

          <div className={styles.heroIllustrationWrapper}>
            <HeroDeskArtwork />
          </div>
        </div>

        {/* ══ 2. SEARCH & FILTER CONTROLS ══ */}
        <div className={styles.filterSection}>
          
          {/* Top Row: Search Box + Level Pill Toggles */}
          <div className={styles.filterRowTop}>
            <div className={styles.searchBox}>
              <Search size={17} className={styles.searchIcon} />
              <input
                className={styles.searchInput}
                placeholder="Search courses or topics…"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
              {search && (
                <button
                  onClick={() => setSearch('')}
                  style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', display: 'flex', alignItems: 'center', padding: '0 4px' }}
                  aria-label="Clear search"
                >
                  <X size={13} />
                </button>
              )}
            </div>

            <div className={styles.levelFilterGroup}>
              {(['all', 'beginner', 'intermediate', 'advanced'] as const).map(lvl => (
                <button
                  key={lvl}
                  className={`${styles.levelBtn} ${diffFilter === lvl ? styles.levelBtnActive : ''}`}
                  onClick={() => setDiffFilter(lvl)}
                >
                  {lvl === 'all' ? 'All Levels' : DIFF_CONFIG[lvl]?.label ?? lvl}
                </button>
              ))}
            </div>
          </div>

          {/* Bottom Row: Dropdown Filters */}
          <div className={styles.filterRowBottom}>

            {/* Status Dropdown */}
            <div className={styles.dropdownWrapper}>
              <div className={`${styles.selectBox} ${statusFilter !== 'all' ? styles.selectBoxActive : ''}`}>
                <Check size={15} className={styles.selectIcon} />
                <span className={styles.selectLabel}>
                  {statusFilter === 'all' && 'All Status'}
                  {statusFilter === 'in_progress' && 'In Progress'}
                  {statusFilter === 'completed' && 'Completed'}
                  {statusFilter === 'not_started' && 'Not Started'}
                </span>
                <ChevronDown size={14} className={styles.selectChevron} />
                <select
                  className={styles.nativeSelect}
                  value={statusFilter}
                  onChange={e => setStatusFilter(e.target.value as 'all' | 'in_progress' | 'completed' | 'not_started')}
                  aria-label="Filter by Status"
                >
                  <option value="all">All Status</option>
                  <option value="in_progress">In Progress</option>
                  <option value="completed">Completed</option>
                  <option value="not_started">Not Started</option>
                </select>
              </div>
            </div>
            
            {/* Category Dropdown */}
            <div className={styles.dropdownWrapper}>
              <div className={`${styles.selectBox} ${categoryFilter !== 'all' ? styles.selectBoxActive : ''}`}>
                <LayoutGrid size={15} className={styles.selectIcon} />
                <span className={styles.selectLabel}>
                  {categoryFilter === 'all' && 'All Categories'}
                  {categoryFilter === 'languages' && 'Programming Languages'}
                  {categoryFilter === 'dsa' && 'Data Structures & Algorithms'}
                  {categoryFilter === 'web' && 'Web Development'}
                  {categoryFilter === 'databases' && 'Databases'}
                  {categoryFilter === 'ai' && 'AI & Virtual Labs'}
                </span>
                <ChevronDown size={14} className={styles.selectChevron} />
                <select
                  className={styles.nativeSelect}
                  value={categoryFilter}
                  onChange={e => setCategoryFilter(e.target.value)}
                  aria-label="Filter by Category"
                >
                  <option value="all">All Categories</option>
                  <option value="languages">Programming Languages</option>
                  <option value="dsa">Data Structures &amp; Algorithms</option>
                  <option value="web">Web Development</option>
                  <option value="databases">Databases</option>
                  <option value="ai">AI &amp; Virtual Labs</option>
                </select>
              </div>
            </div>

            {/* Language Dropdown */}
            <div className={styles.dropdownWrapper}>
              <div className={`${styles.selectBox} ${langFilter !== 'all' ? styles.selectBoxActive : ''}`}>
                <Code2 size={15} className={styles.selectIcon} />
                <span className={styles.selectLabel}>
                  {langFilter === 'all' && 'All Languages'}
                  {langFilter === 'python' && 'Python'}
                  {langFilter === 'java' && 'Java'}
                  {langFilter === 'cpp' && 'C++'}
                  {langFilter === 'javascript' && 'JavaScript'}
                  {langFilter === 'sql' && 'SQL'}
                </span>
                <ChevronDown size={14} className={styles.selectChevron} />
                <select
                  className={styles.nativeSelect}
                  value={langFilter}
                  onChange={e => setLangFilter(e.target.value)}
                  aria-label="Filter by Language"
                >
                  <option value="all">All Languages</option>
                  <option value="python">Python</option>
                  <option value="java">Java</option>
                  <option value="cpp">C++</option>
                  <option value="javascript">JavaScript</option>
                  <option value="sql">SQL</option>
                </select>
              </div>
            </div>

            {/* Sort Dropdown */}
            <div className={styles.dropdownWrapper}>
              <div className={`${styles.selectBox} ${sortBy !== 'popular' ? styles.selectBoxActive : ''}`}>
                <Sparkles size={15} className={styles.selectIcon} />
                <span className={styles.selectLabel}>
                  {sortBy === 'popular' && 'Most Popular'}
                  {sortBy === 'title' && 'Title (A - Z)'}
                  {sortBy === 'exercises' && 'Most Exercises'}
                  {sortBy === 'xp' && 'Highest XP'}
                </span>
                <ChevronDown size={14} className={styles.selectChevron} />
                <select
                  className={styles.nativeSelect}
                  value={sortBy}
                  onChange={e => setSortBy(e.target.value)}
                  aria-label="Sort courses"
                >
                  <option value="popular">Most Popular</option>
                  <option value="title">Title (A - Z)</option>
                  <option value="exercises">Most Exercises</option>
                  <option value="xp">Highest XP</option>
                </select>
              </div>
            </div>

            {/* Filter Count & Reset */}
            <div className={styles.filterStatus}>
              Showing {filteredCourses.length} of {courses.length} courses
              {hasActiveFilters && (
                <button className={styles.resetBtn} onClick={resetAllFilters}>
                  Reset filters
                </button>
              )}
            </div>

          </div>

        </div>

        {/* ══ 3. COURSE CARDS GRID ══ */}
        {filteredCourses.length === 0 ? (
          <div className={styles.emptyContainer}>
            <p className={styles.emptyTitle}>No courses match your search or filter</p>
            <p className={styles.emptySubtitle}>
              Try adjusting your query, selecting different tags, or clearing the level filter.
            </p>
            <button className={styles.clearFilterBtn} onClick={resetAllFilters}>
              Clear all filters
            </button>
          </div>
        ) : (
          <div className={styles.coursesGrid}>
            {filteredCourses.map(course => {
              const diffKey = (course.difficulty || '').toLowerCase() as keyof typeof DIFF_CONFIG;
              const diffConfig = DIFF_CONFIG[diffKey] ?? DIFF_CONFIG.beginner;
              const courseProgress = progress?.by_course?.[course.id];
              const solvedCount = courseProgress?.solved ?? 0;
              const totalCount = course.exercise_count || 1;
              const percent = Math.min(100, Math.round((solvedCount / totalCount) * 100));
              const displayXp = course.total_xp ?? 0;

              return (
                <div
                  key={course.id}
                  role="link"
                  tabIndex={0}
                  aria-label={`Open course ${course.title}`}
                  className={styles.courseCard}
                  onClick={() => router.push(user ? `/practice/${course.slug || course.id}` : `/login?next=${encodeURIComponent(`/practice/${course.slug || course.id}`)}`)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      router.push(user ? `/practice/${course.slug || course.id}` : `/login?next=${encodeURIComponent(`/practice/${course.slug || course.id}`)}`);
                    }
                  }}
                >
                  {/* Top Header Row */}
                  <div className={styles.cardTopRow}>
                    <div className={styles.cardLeftHeader}>
                      <div className={styles.badgeAndIcon}>
                        <div className={styles.courseLogoBox}>
                          <CourseIcon slug={course.slug || course.title} language={course.language} />
                        </div>
                        <span className={`${styles.diffBadge} ${diffConfig.cls}`}>
                          {diffConfig.label}
                        </span>
                      </div>
                      <h2 className={styles.cardTitle}>{course.title}</h2>
                    </div>

                    <div className={styles.miniArtBox}>
                      <CardMiniArt slug={course.slug || course.title} language={course.language} />
                    </div>
                  </div>

                  {/* Description */}
                  <p className={styles.cardDesc}>{course.description}</p>

                  {/* Topic Tags */}
                  <div className={styles.tagsRow}>
                    {(course.tags || []).slice(0, 3).map(t => (
                      <span key={t} className={styles.tagPill}>{t}</span>
                    ))}
                    {(course.tags || []).length > 3 && (
                      <span className={styles.tagPill} style={{ opacity: 0.78 }}>
                        +{(course.tags || []).length - 3}
                      </span>
                    )}
                  </div>

                  {/* Footer Stats & View course link */}
                  <div className={styles.cardFooter}>
                    <div className={styles.footerStats}>
                      <div className={styles.statItem}>
                        <FileText size={14} className={styles.statIconDoc} />
                        <span>{course.exercise_count} {course.exercise_count === 1 ? 'exercise' : 'exercises'}</span>
                      </div>
                      <div className={styles.statItem}>
                        <Trophy size={14} className={styles.statIconTrophy} />
                        <span>{displayXp} XP</span>
                      </div>
                    </div>

                    <button
                      className={styles.viewCourseLink}
                      onClick={(e) => {
                        e.stopPropagation();
                        router.push(user ? `/practice/${course.slug || course.id}` : `/login?next=${encodeURIComponent(`/practice/${course.slug || course.id}`)}`);
                      }}
                    >
                      View course <ChevronRight size={14} />
                    </button>
                  </div>

                  {/* Progress Status Bar */}
                  <div className={styles.progressRow}>
                    {solvedCount > 0 ? (
                      <>
                        <div className={styles.progressTrack} role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label={`${course.title} progress`}>
                          <div
                            className={styles.progressFill}
                            style={{ width: `${percent}%` }}
                          />
                        </div>
                        <span className={styles.progressText}>{percent}% complete</span>
                      </>
                    ) : (
                      <>
                        <div className={styles.progressTrackMuted} role="progressbar" aria-valuenow={0} aria-valuemin={0} aria-valuemax={100} aria-label={`${course.title} progress`}>
                          <div className={styles.progressFillMuted} style={{ width: '0%' }} />
                        </div>
                        <span className={styles.notStartedText}>0% · Not started</span>
                      </>
                    )}
                  </div>

                </div>
              );
            })}
            {filteredCourses.length % 3 === 1 && (
              <div
                role="link"
                tabIndex={0}
                className={`${styles.courseCard} ${styles.createCourseCta}`}
                onClick={() => router.push('/practice/create')}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    router.push('/practice/create');
                  }
                }}
              >
                <div
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 12,
                    background: 'rgba(124, 58, 237, 0.1)',
                    color: '#7c3aed',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Sparkles size={18} />
                </div>
                <h2 className={styles.cardTitle} style={{ margin: 0 }}>
                  Create your own course
                </h2>
                <p className={styles.cardDesc} style={{ maxWidth: 360, margin: 0 }}>
                  Turn your syllabus, notes, or practice set into an interactive coding track with live labs.
                </p>
                <span className={styles.viewCourseLink} style={{ marginTop: 4 }}>
                  Open Course Builder <ChevronRight size={14} />
                </span>
              </div>
            )}
          </div>
        )}

      </div>
    </IndividualShell>
  );
}
