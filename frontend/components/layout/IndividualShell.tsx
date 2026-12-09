'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import Link from 'next/link';
import PasswordGate from './PasswordGate';
import { useRouter } from 'next/navigation';
import {
  LayoutDashboard, GraduationCap, Terminal, TrendingUp,
  User, LogOut, LogIn, Sparkles,
  ChevronRight, Menu, Library, Zap, Flame, BookMarked,
  PanelLeftClose, PanelLeftOpen, Bot, PenTool, LifeBuoy, ArrowLeft, X
} from 'lucide-react';
import { getAvatarInitials } from '@/lib/name-utils';
import { NexLabLogo } from '@/components/shared/NexLabLogo';
import styles from './IndividualShell.module.css';
import { ShellNotifications, ShellSearchBox, ShellProfileMenu, type SearchHit } from './shell-widgets';
import AgentChatPanel from './AgentChatPanel';
import ImpersonationBanner from '../shared/ImpersonationBanner';
import { AppToaster } from '@/components/ui/toast';
import { practiceExtraService } from '@/services/practice-extra.service';
import { platformUserService } from '@/services/platform-user.service';
import { authService } from '@/services/auth.service';
import { useAuthStore } from '@/store/auth-store';

const NAV_MAIN = [
  { id: 'dashboard',  label: 'Dashboard',   Icon: LayoutDashboard, route: '/practice/dashboard'  },
  { id: 'courses',    label: 'Courses',     Icon: GraduationCap,   route: '/practice'            },
  { id: 'create',     label: 'Create Course', Icon: PenTool,       route: '/practice/create'     },
  { id: 'playground', label: 'Playground',  Icon: Terminal,        route: '/practice/playground' },
  { id: 'progress',   label: 'My Progress', Icon: TrendingUp,      route: '/practice/progress'   },
  { id: 'profile',    label: 'Profile',     Icon: User,            route: '/practice/profile'    },
  { id: 'support',    label: 'Help & Support', Icon: LifeBuoy,     route: '/practice/support'    },
];

const NAV_PRACTICE = [
  { id: 'library',    label: 'Practice Library', Icon: Library,    route: '/practice/library'              },
  { id: 'plans',      label: 'Study Plans',      Icon: BookMarked, route: '/practice/library/study-plans'  },
  { id: 'daily',      label: 'Daily Challenge',  Icon: Flame,      route: '/practice/library/daily'        },
  { id: 'quest',      label: 'Quests',           Icon: Zap,        route: '/practice/library/quest'        },
];

const MOBILE_TABS = [
  { id: 'dashboard',  label: 'Home',       Icon: LayoutDashboard, route: '/practice/dashboard'  },
  { id: 'courses',    label: 'Courses',    Icon: GraduationCap,   route: '/practice'            },
  { id: 'library',    label: 'Library',    Icon: Library,         route: '/practice/library'    },
  { id: 'playground', label: 'Code',       Icon: Terminal,        route: '/practice/playground' },
  { id: 'progress',   label: 'Progress',   Icon: TrendingUp,      route: '/practice/progress'   },
];

const SIDEBAR_MIN = 200;
const SIDEBAR_MAX = 340;
const SIDEBAR_DEFAULT = 248;
const LS_WIDTH_KEY = 'nexlab_ind_sidebar_w';
const LS_COLLAPSED_KEY = 'nexlab_ind_sidebar_collapsed';

const BREADCRUMB_LABELS: Record<string, string> = {
  dashboard: 'Dashboard',
  courses: 'Courses',
  create: 'Create Course',
  library: 'Library',
  daily: 'Daily Challenge',
  quest: 'Quests',
  quests: 'Quests',
  progress: 'My Progress',
  playground: 'Playground',
  profile: 'Profile',
  support: 'Help & Support',
  'study-plans': 'Study Plans',
  plans: 'Study Plans',
};

function formatBreadcrumbLabel(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return '';
  const lower = trimmed.toLowerCase();
  if (BREADCRUMB_LABELS[lower]) return BREADCRUMB_LABELS[lower];
  if (trimmed === lower && (/[-_]/.test(trimmed) || /^[a-z0-9]+$/.test(trimmed))) {
    return trimmed
      .split(/[-_]+/)
      .filter(Boolean)
      .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
      .join(' ');
  }
  return trimmed;
}

interface IndividualShellProps {
  activePage: string;
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
  breadcrumbs?: Array<{ label: string; href?: string }>;
  compactContent?: boolean;
}

export default function IndividualShell({
  activePage,
  children,
  title,
  subtitle,
  breadcrumbs,
  compactContent = false,
}: IndividualShellProps) {
  const router = useRouter();
  const { user, clearAuth } = useAuthStore();
  const [collapsed, setCollapsed] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(SIDEBAR_DEFAULT);
  const [isResizing, setIsResizing] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const mainRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const pageMap: Record<string, string> = {
      dashboard: 'Dashboard',
      courses: 'Courses',
  create: 'Create Course',
      playground: 'Playground',
      progress: 'My Progress',
      profile: 'Profile & Billing',
      support: 'Help & Support',
      library: 'Practice Library',
      plans: 'Study Plans',
      'study-plans': 'Study Plans',
      daily: 'Daily Challenge',
      quest: 'Quests & XP',
      quests: 'Quests & XP',
    };
    const key = (activePage || '').toLowerCase();
    const resolvedTitle = title || pageMap[key] || formatBreadcrumbLabel(activePage) || 'Practice';
    document.title = `${resolvedTitle} | NexLab`;
  }, [activePage, title]);

  useEffect(() => {
    setMounted(true);
    try {
      const savedW = Number(localStorage.getItem(LS_WIDTH_KEY));
      if (savedW >= SIDEBAR_MIN && savedW <= SIDEBAR_MAX) {
        setSidebarWidth(savedW);
      }
      if (localStorage.getItem(LS_COLLAPSED_KEY) === '1') {
        setCollapsed(true);
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  const toggleCollapsed = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try { localStorage.setItem(LS_COLLAPSED_KEY, next ? '1' : '0'); } catch {}
      return next;
    });
  }, []);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setDrawerOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [drawerOpen]);

  const startResize = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    if (collapsed) return;
    setIsResizing(true);
    const startX = e.clientX;
    const startWidth = sidebarWidth;

    const onMove = (ev: MouseEvent) => {
      const next = Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, startWidth + (ev.clientX - startX)));
      setSidebarWidth(next);
    };
    const onUp = (ev: MouseEvent) => {
      setIsResizing(false);
      const finalW = Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, startWidth + (ev.clientX - startX)));
      try { localStorage.setItem(LS_WIDTH_KEY, String(Math.round(finalW))); } catch {}
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  }, [collapsed, sidebarWidth]);

  const resetWidth = useCallback(() => {
    setSidebarWidth(SIDEBAR_DEFAULT);
    try { localStorage.setItem(LS_WIDTH_KEY, String(SIDEBAR_DEFAULT)); } catch {}
  }, []);

  const handleLogout = async () => {
    setDrawerOpen(false);
    await authService.logout();
    clearAuth();
    router.push('/login');
  };

  const toggleAiCoach = () => {
    if (typeof window !== 'undefined' && window.innerWidth < 1600 && !collapsed) {
      setCollapsed(true);
    }
    window.dispatchEvent(new CustomEvent('nexlab:toggle-copilot'));
  };

  const initials = mounted ? getAvatarInitials(user?.full_name, 'ME') : 'ME';
  const displayName = (mounted && user?.full_name) ? user.full_name : 'Learner';
  const displayEmail = (mounted && user?.email) ? user.email : undefined;
  const roleLabel = (mounted && user?.role === 'student') ? 'Student · Platform' : 'Learner';

  const isActive = (id: string) => id.toLowerCase() === activePage.toLowerCase();

  const navCls = (id: string, isLogout = false) =>
    [styles.navItem, isActive(id) ? styles.navItemActive : '', isLogout ? styles.navItemLogout : '']
      .filter(Boolean).join(' ');

  if (mounted && user?.must_change_password) {
    return <PasswordGate>{null}</PasswordGate>;
  }

  return (
    <div className={styles.stage}>
      <ImpersonationBanner />

      <div className={styles.appPanel}>
        {/* ══ RESIZABLE SIDEBAR ══ */}
        <aside
          className={`${styles.sidebar} ${collapsed ? styles.sidebarCollapsed : ''} ${drawerOpen ? styles.sidebarDrawerOpen : ''} ${isResizing ? styles.sidebarResizing : ''}`}
          style={!collapsed ? { width: `${sidebarWidth}px` } : undefined}
        >
          <div className={styles.sidebarTop}>
            <Link href={user ? '/practice/dashboard' : '/practice'} className={styles.logo} aria-label="NexLab Home">
              <NexLabLogo collapsed={collapsed} size="md" />
            </Link>
            <button
              type="button"
              className={styles.collapseBtn}
              onClick={toggleCollapsed}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {collapsed ? <PanelLeftOpen size={16} strokeWidth={2} /> : <PanelLeftClose size={16} strokeWidth={2} />}
            </button>
            {drawerOpen && (
              <button
                type="button"
                className={styles.drawerCloseBtn}
                onClick={() => setDrawerOpen(false)}
                aria-label="Close menu"
              >
                <X size={18} strokeWidth={2} />
              </button>
            )}
          </div>

          <div className={styles.navScroll}>
            {mounted && user?.role === 'student' && (
              <nav className={styles.navGroup} aria-label="Student Portal return navigation">
                <ul>
                  <li>
                    <Link
                      href="/student/dashboard"
                      prefetch={true}
                      className={styles.navItem}
                      title={collapsed ? 'Back to Student Portal' : undefined}
                      onClick={() => setDrawerOpen(false)}
                      style={{
                        color: '#6d28d9',
                        background: '#f5f3ff',
                        border: '1px solid #ddd6fe',
                        marginBottom: '6px',
                      }}
                    >
                      <ArrowLeft size={17} strokeWidth={2.1} className={styles.navIcon} />
                      <span className={styles.label}>Back to Student Portal</span>
                    </Link>
                  </li>
                </ul>
              </nav>
            )}

            <nav className={styles.navGroup} aria-label="Workspace navigation">
              <span className={styles.navLabel}>Workspace</span>
              <ul>
                {NAV_MAIN.map(({ id, label, Icon, route }) => (
                  <li key={id}>
                    <Link
                      href={route}
                      prefetch={true}
                      className={navCls(id)}
                      title={collapsed ? label : undefined}
                      aria-current={isActive(id) ? 'page' : undefined}
                      onClick={() => setDrawerOpen(false)}
                    >
                      <Icon size={17} strokeWidth={1.9} className={styles.navIcon} />
                      <span className={styles.label}>{label}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>

            <nav className={styles.navGroup} aria-label="Practice navigation">
              <span className={styles.navLabel}>Practice</span>
              <ul>
                {NAV_PRACTICE.map(({ id, label, Icon, route }) => (
                  <li key={id}>
                    <Link
                      href={route}
                      prefetch={true}
                      className={navCls(id)}
                      title={collapsed ? label : undefined}
                      aria-current={isActive(id) ? 'page' : undefined}
                      onClick={() => setDrawerOpen(false)}
                    >
                      <Icon size={17} strokeWidth={1.9} className={styles.navIcon} />
                      <span className={styles.label}>{label}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>

          <div className={styles.sidebarFooter}>
            <Link href="/practice/library/study-plans" className={styles.promoBanner} onClick={() => setDrawerOpen(false)}>
              <div className={styles.promoIcon}><Sparkles size={15} strokeWidth={2} /></div>
              <div className={styles.promoText}>
                <p className={styles.promoTitle}>Structured Tracks</p>
                <span className={styles.promoLink}>Plans &amp; certificates</span>
              </div>
              <ChevronRight size={14} className={styles.promoArrow} />
            </Link>
            <ul className={styles.footerList} suppressHydrationWarning style={{ marginTop: 8 }}>
              {!mounted ? (
                <li>
                  <div
                    className={styles.navItem}
                    aria-hidden="true"
                    style={{ opacity: 0.55, pointerEvents: 'none' }}
                  >
                    <span
                      style={{
                        width: 17,
                        height: 17,
                        borderRadius: 6,
                        background: '#e2e8f0',
                        flexShrink: 0,
                      }}
                    />
                    <span
                      className={styles.label}
                      style={{
                        height: 12,
                        width: 68,
                        borderRadius: 6,
                        background: '#e2e8f0',
                      }}
                    />
                  </div>
                </li>
              ) : user ? (
                <li>
                  <button
                    type="button"
                    className={navCls('Logout', true)}
                    title={collapsed ? 'Sign Out' : undefined}
                    onClick={handleLogout}
                  >
                    <LogOut size={17} strokeWidth={1.9} className={styles.navIcon} />
                    <span className={styles.label}>Sign Out</span>
                  </button>
                </li>
              ) : (
                <li>
                  <Link href="/login" className={navCls('Logout', true)} title={collapsed ? 'Sign In' : undefined}>
                    <LogIn size={17} strokeWidth={1.9} className={styles.navIcon} />
                    <span className={styles.label}>Sign In</span>
                  </Link>
                </li>
              )}
            </ul>
          </div>

          {/* Drag-to-resize handle (desktop only, when expanded) */}
          {!collapsed && (
            <div
              className={styles.resizeHandle}
              onMouseDown={startResize}
              onDoubleClick={resetWidth}
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize sidebar (double-click to reset)"
              title="Drag to resize sidebar (double-click to reset)"
            />
          )}
        </aside>

        {drawerOpen && <div className={styles.drawerBackdrop} onClick={() => setDrawerOpen(false)} />}

        {/* ══ MAIN WORKSPACE ══ */}
        <main
          ref={mainRef}
          className={`${styles.content} ${compactContent ? styles.contentCompact : ''}`}
        >
          <header className={styles.contentHeader}>
            <button
              type="button"
              className={styles.mobileMenuBtn}
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={17} strokeWidth={2} />
            </button>

            <nav className={styles.breadcrumb} aria-label="Breadcrumb">
              {breadcrumbs && breadcrumbs.length > 0 ? (
                breadcrumbs.map((b, idx) => (
                  <span key={`${b.label}-${idx}`} className={styles.breadItem}>
                    {idx > 0 && <ChevronRight size={14} className={styles.breadSep} />}
                    {b.href ? (
                      <Link href={b.href} className={styles.breadLink}>
                        {formatBreadcrumbLabel(b.label)}
                      </Link>
                    ) : (
                      <strong>{formatBreadcrumbLabel(b.label)}</strong>
                    )}
                  </span>
                ))
              ) : (
                <>
                  <Link href="/practice/dashboard" className={styles.breadLink}>NexLab</Link>
                  <ChevronRight size={14} className={styles.breadSep} />
                  <strong>{formatBreadcrumbLabel(activePage)}</strong>
                </>
              )}
            </nav>

            <div className={styles.headerRight}>
              <ShellSearchBox
                className={styles.searchBar}
                placeholder="Search…"
               
                fetcher={async (q) => {
                  const needle = q.trim().toLowerCase();
                  const quickPages: SearchHit[] = [
                    { id: 'nav-dashboard', type: 'page', label: 'Dashboard', sub_label: 'Workspace overview', link: '/practice/dashboard' },
                    { id: 'nav-courses', type: 'page', label: 'Courses Catalog', sub_label: 'Interactive coding courses', link: '/practice' },
                    { id: 'nav-playground', type: 'page', label: 'Code Playground', sub_label: 'Multi-language Python, JS & C++ IDE & visualizer', link: '/practice/playground' },
                    { id: 'nav-progress', type: 'page', label: 'My Progress & Certificates', sub_label: 'Analytics, ladder & credentials', link: '/practice/progress' },
                    { id: 'nav-library', type: 'page', label: 'Practice Library', sub_label: 'Algorithm & DSA problem sets', link: '/practice/library' },
                    { id: 'nav-plans', type: 'page', label: 'Study Plans', sub_label: 'Curated interview roadmaps', link: '/practice/library/study-plans' },
                    { id: 'nav-daily', type: 'page', label: 'Daily Challenge', sub_label: 'Today\'s coding challenge', link: '/practice/library/daily' },
                    { id: 'nav-quest', type: 'page', label: 'Quests & XP', sub_label: 'Daily and weekly coding quests', link: '/practice/library/quest' },
                    { id: 'nav-billing', type: 'page', label: 'Subscription & Billing', sub_label: 'Manage NexLab Basic / Pro / Ultimate', link: '/practice/profile?tab=billing' },
                  ].filter((p) => !needle || p.label.toLowerCase().includes(needle) || (p.sub_label || '').toLowerCase().includes(needle));

                  const [probRes, courseRes] = await Promise.allSettled([
                    practiceExtraService.searchProblems(q),
                    platformUserService.listCourses(),
                  ]);
                  const hits: SearchHit[] = [];
                  if (courseRes.status === 'fulfilled' && Array.isArray(courseRes.value)) {
                    for (const c of courseRes.value) {
                      const hay = `${c.title || ''} ${c.description || ''} ${c.language || ''} ${(c.tags || []).join(' ')}`.toLowerCase();
                      if (!needle || hay.includes(needle)) {
                        hits.push({
                          id: `course-${c.slug || c.id}`,
                          type: 'course',
                          label: c.title,
                          sub_label: `Course · ${c.difficulty || 'Interactive'}`,
                          link: `/practice/${c.slug || c.id}`,
                        });
                      }
                    }
                  }
                  if (probRes.status === 'fulfilled' && Array.isArray(probRes.value)) {
                    hits.push(...probRes.value);
                  }
                  return [...hits, ...quickPages].slice(0, 10);
                }}
                onSelect={(hit: SearchHit) => router.push(hit.link ?? '/practice/library')}
              />
              <button
                type="button"
                className={styles.askAiBtn}
                onClick={toggleAiCoach}
                title="Open NexLab AI Coding Coach"
                aria-label="AI Coach — open NexLab AI Coding Coach"
              >
                <Bot size={15} strokeWidth={2.2} />
                <span>AI Coach</span>
              </button>
              <ShellNotifications buttonClass={styles.iconBtn} dotClass={styles.notifDot} role="platform_user" />
              {!mounted ? (
                <div
                  className={styles.profileChip}
                  aria-hidden="true"
                  style={{ opacity: 0.65, pointerEvents: 'none', gap: 8 }}
                >
                  <span
                    className={styles.avatarLg}
                    style={{ background: '#e2e8f0' }}
                  />
                  <span
                    style={{
                      display: 'inline-block',
                      width: 84,
                      height: 12,
                      borderRadius: 6,
                      background: '#e2e8f0',
                    }}
                  />
                </div>
              ) : (
                <ShellProfileMenu
                  name={displayName}
                  email={displayEmail}
                  initials={initials}
                  roleLabel={roleLabel}
                  profileHref="/practice/profile"
                  settingsHref="/practice/profile?tab=preferences"
                  buttonClass={styles.profileChip}
                  avatarClass={styles.avatarLg}
                  avatarStyle={{ background: 'linear-gradient(135deg, #f5f3ff 0%, #ede9fe 100%)', color: '#5b21b6', border: '1.5px solid #ddd6fe' }}
                  onSignOut={handleLogout}
                />
              )}
            </div>
          </header>

          {title && (
            <div className={styles.pageHero}>
              <h1 className={styles.pageTitle}>{title}</h1>
              {subtitle && <p className={styles.pageSubtitle}>{subtitle}</p>}
            </div>
          )}

          {children}
        </main>
      </div>

      {/* Mobile bottom tab bar */}
      <nav className={styles.mobileTabBar} aria-label="Mobile navigation">
        {MOBILE_TABS.map(({ id, label, Icon, route }) => (
          <Link
            key={id}
            href={route}
            className={`${styles.mobileTab} ${isActive(id) ? styles.mobileTabActive : ''}`}
            aria-current={isActive(id) ? 'page' : undefined}
          >
            <Icon size={18} strokeWidth={2} />
            <span>{label}</span>
          </Link>
        ))}
      </nav>

      {/* UNIFIED AI ASSISTANT — identical launcher, dock/hover, Socratic coach across ALL /practice/* pages including Playground */}
      <AgentChatPanel roleOverride="platform_user" hideLauncher pageContext={{ page_title: title || activePage }} />
      <AppToaster />
    </div>
  );
}
