'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { NexLabLogo } from '@/components/shared/NexLabLogo';
import dynamic from 'next/dynamic';
import {
  LayoutDashboard,
  BarChart3,
  Building2,
  CreditCard,
  UserRoundCog,
  Users,
  BookMarked,
  Award,
  Activity,
  Boxes,
  FileText,
  LifeBuoy,
  Shield,
  ShieldCheck,
  Megaphone,
  Settings,
  User,
  LogOut,
  ChevronRight,
  Menu,
  Search,
  Globe,
  X,
  CornerDownLeft,
  Sparkles,
} from 'lucide-react';
import styles from './AdminShell.module.css';
import { ShellNotifications, ShellProfileMenu } from './shell-widgets';
import { AppToaster } from '@/components/ui/toast';
import { authService } from '@/services/auth.service';
import PasswordGate from './PasswordGate';
import { useAuthStore } from '@/store/auth-store';
import { getAvatarInitials } from '@/lib/name-utils';

const AgentChatPanel = dynamic(() => import('./AgentChatPanel'), { ssr: false });

interface NavItem {
  id: string;
  label: string;
  group: string;
  route: string;
  keywords: string;
  Icon: typeof LayoutDashboard;
}

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: 'Overview',
    items: [
      { id: 'Dashboard', label: 'Dashboard', group: 'Overview', route: '/admin/dashboard', keywords: 'home overview kpi executive summary', Icon: LayoutDashboard },
      { id: 'Platform Analytics', label: 'Platform Analytics', group: 'Overview', route: '/admin/analytics', keywords: 'metrics charts revenue mrr growth benchmark ai telemetry', Icon: BarChart3 },
    ],
  },
  {
    label: 'Tenants & Billing',
    items: [
      { id: 'Institutions', label: 'Institutions', group: 'Tenants & Billing', route: '/admin/institutions', keywords: 'tenants colleges universities organizations suspend onboard', Icon: Building2 },
      { id: 'Billing & Plans', label: 'Billing & Plans', group: 'Tenants & Billing', route: '/admin/billing', keywords: 'subscriptions invoices payments gateways razorpay stripe mrr', Icon: CreditCard },
      { id: 'Access Approvals', label: 'Access Approvals', group: 'Tenants & Billing', route: '/admin/approvals', keywords: 'pending queue requests onboarding role change environment', Icon: UserRoundCog },
    ],
  },
  {
    label: 'Direct Learners & Content',
    items: [
      { id: 'Users', label: 'Users', group: 'Direct Learners & Content', route: '/admin/users', keywords: 'user management directory learners students instructors xp', Icon: Users },
      { id: 'Content Library', label: 'Content Library', group: 'Direct Learners & Content', route: '/admin/content', keywords: 'courses exercises problems study plans quests badges contests', Icon: BookMarked },
      { id: 'Certificates', label: 'Certificates', group: 'Direct Learners & Content', route: '/admin/certificates', keywords: 'credentials templates issue revoke verify', Icon: Award },
    ],
  },
  {
    label: 'Operations & AI',
    items: [
      { id: 'System Monitoring', label: 'Monitoring', group: 'Operations & AI', route: '/admin/monitoring', keywords: 'health latency runner livekit database jobs live sessions', Icon: Activity },
      { id: 'Environment Profiles', label: 'Environment Profiles', group: 'Operations & AI', route: '/admin/environments', keywords: 'docker images sandboxes packages runtime', Icon: Boxes },
      { id: 'Reports & Exports', label: 'Reports & Exports', group: 'Operations & AI', route: '/admin/reports', keywords: 'csv gdpr exports scheduled reports audit download', Icon: FileText },
    ],
  },
  {
    label: 'Governance & Support',
    items: [
      { id: 'Support Desk', label: 'Support Desk', group: 'Governance & Support', route: '/admin/support', keywords: 'tickets help desk replies agents canned', Icon: LifeBuoy },
      { id: 'Security & Audit', label: 'Security & Audit', group: 'Governance & Support', route: '/admin/security', keywords: 'audit logs impersonation integrity compliance gdpr', Icon: Shield },
      { id: 'Announcements', label: 'Announcements', group: 'Governance & Support', route: '/admin/announcements', keywords: 'broadcast notifications platform messages retry', Icon: Megaphone },
    ],
  },
];

const ALL_WORKSPACES: NavItem[] = [
  ...NAV_GROUPS.flatMap((g) => g.items),
  { id: 'Platform Settings', label: 'Platform Settings', group: 'System', route: '/admin/settings', keywords: 'config feature flags maintenance mode ai pricing', Icon: Settings },
  { id: 'Profile', label: 'Profile', group: 'System', route: '/admin/profile', keywords: 'account password preferences admin profile', Icon: User },
];

const MOBILE_BOTTOM_TABS = [
  { id: 'Dashboard', label: 'Dashboard', route: '/admin/dashboard', Icon: LayoutDashboard },
  { id: 'Institutions', label: 'Institutions', route: '/admin/institutions', Icon: Building2 },
  { id: 'Billing & Plans', label: 'Billing', route: '/admin/billing', Icon: CreditCard },
  { id: 'Users', label: 'Users', route: '/admin/users', Icon: Users },
  { id: 'Support Desk', label: 'Support', route: '/admin/support', Icon: LifeBuoy },
];

const ACTIVE_PAGE_ALIASES: Record<string, string> = {
  Analytics: 'Platform Analytics',
  Billing: 'Billing & Plans',
  Approvals: 'Access Approvals',
  'User Management': 'Users',
  Content: 'Content Library',
  Monitoring: 'System Monitoring',
  Environments: 'Environment Profiles',
  Reports: 'Reports & Exports',
  Support: 'Support Desk',
  Security: 'Security & Audit',
  'Platform Announcements': 'Announcements',
  Settings: 'Platform Settings',
};

export interface AdminShellProps {
  activePage: string;
  activeSubPage?: string;
  activeSubPageLabel?: string;
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
}

export default function AdminShell({
  activePage,
  activeSubPage,
  activeSubPageLabel,
  children,
  title,
  subtitle,
}: AdminShellProps) {
  const router = useRouter();
  const { user, clearAuth } = useAuthStore();
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [quickJumpOpen, setQuickJumpOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const quickInputRef = useRef<HTMLInputElement>(null);
  const navScrollRef = useRef<HTMLDivElement>(null);
  const [navHasOverflow, setNavHasOverflow] = useState(false);

  const checkNavOverflow = useCallback(() => {
    const el = navScrollRef.current;
    if (!el) return;
    setNavHasOverflow(el.scrollHeight - el.scrollTop - el.clientHeight > 4);
  }, []);

  useEffect(() => {
    checkNavOverflow();
    window.addEventListener('resize', checkNavOverflow);
    return () => window.removeEventListener('resize', checkNavOverflow);
  }, [checkNavOverflow, collapsed]);

  const normalizedActivePage = ACTIVE_PAGE_ALIASES[activePage] || activePage;
  const activeNavItem = useMemo(
    () => ALL_WORKSPACES.find((item) => item.id === normalizedActivePage),
    [normalizedActivePage],
  );

  const adminInitials = useMemo(
    () => getAvatarInitials(user?.full_name, 'PA'),
    [user?.full_name],
  );

  const filteredWorkspaces = useMemo(() => {
    const q = quickQuery.trim().toLowerCase();
    if (!q) return ALL_WORKSPACES.slice(0, 14);
    return ALL_WORKSPACES.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        item.keywords.toLowerCase().includes(q),
    );
  }, [quickQuery]);

  useEffect(() => {
    setActiveIndex(0);
  }, [quickQuery, quickJumpOpen]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
        e.preventDefault();
        setQuickJumpOpen((prev) => !prev);
      } else if (e.key === 'Escape' && quickJumpOpen) {
        e.preventDefault();
        setQuickJumpOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [quickJumpOpen]);

  useEffect(() => {
    if (quickJumpOpen) {
      setQuickQuery('');
      requestAnimationFrame(() => quickInputRef.current?.focus());
    }
  }, [quickJumpOpen]);

  const go = useCallback(
    async (id: string, route: string) => {
      setDrawerOpen(false);
      setQuickJumpOpen(false);
      if (id === 'Logout') {
        await authService.logout();
        clearAuth();
        router.push('/login');
        return;
      }
      router.push(route);
    },
    [router, clearAuth],
  );

  const navCls = useCallback(
    (id: string, isLogout = false) =>
      [
        styles.navItem,
        id === normalizedActivePage ? styles.navItemActive : '',
        isLogout ? styles.navItemLogout : '',
      ]
        .filter(Boolean)
        .join(' '),
    [normalizedActivePage],
  );

  const handleQuickKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => Math.min(filteredWorkspaces.length - 1, prev + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => Math.max(0, prev - 1));
    } else if (e.key === 'Enter' && filteredWorkspaces[activeIndex]) {
      e.preventDefault();
      const target = filteredWorkspaces[activeIndex];
      go(target.id, target.route);
    }
  };

  // Admin-issued temp password -> block shell until replaced.
  if (user?.must_change_password) {
    return <PasswordGate>{null}</PasswordGate>;
  }

  return (
    <div className={styles.stage}>
      <div className={styles.topHairline} aria-hidden="true" />

      <div className={styles.appPanel}>
        {/* ══ SIDEBAR ══ */}
        <aside
          className={`${styles.sidebar} ${collapsed ? styles.sidebarCollapsed : ''} ${drawerOpen ? styles.sidebarDrawerOpen : ''}`}
          aria-label="Platform Admin navigation"
        >
          <div className={styles.sidebarTop}>
            <button
              type="button"
              aria-label="Go to Platform Admin dashboard"
              className={styles.logo}
              onClick={() => router.push('/admin/dashboard')}
            >
              <NexLabLogo collapsed={collapsed} size="md" />
            </button>
            <button
              type="button"
              className={styles.collapseBtn}
              onClick={() => setCollapsed((p) => !p)}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              <Menu size={16} strokeWidth={2} />
            </button>
            <button
              type="button"
              className={styles.mobileDrawerCloseBtn}
              onClick={() => setDrawerOpen(false)}
              title="Close navigation menu"
              aria-label="Close navigation menu"
            >
              <X size={18} strokeWidth={2} />
            </button>
          </div>

          {!collapsed && (
            <div className={styles.roleBadgeWrap}>
              <span className={styles.platformBadge}>
                <ShieldCheck size={12} strokeWidth={2.3} />
                PLATFORM ADMIN
              </span>
            </div>
          )}

          <div style={{ position: 'relative', flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
            <div
              ref={navScrollRef}
              onScroll={checkNavOverflow}
              className={styles.navScroll}
              style={{ maskImage: 'none', WebkitMaskImage: 'none', paddingBottom: 6 }}
            >
              {NAV_GROUPS.map((group, gi) => (
                <nav key={group.label} className={styles.navGroup} aria-label={group.label} style={{ marginBottom: 0 }}>
                  <span className={styles.navLabel} style={{ marginTop: gi === 0 ? 1 : 4, marginBottom: 1 }}>{group.label}</span>
                  <ul>
                    {group.items.map(({ id, label, route, Icon }) => {
                      const isActive = id === normalizedActivePage;
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            className={navCls(id)}
                            title={label}
                            aria-current={isActive ? 'page' : undefined}
                            onClick={() => go(id, route)}
                            style={collapsed ? undefined : { paddingTop: 3.5, paddingBottom: 3.5, minHeight: 30, lineHeight: 1.2 }}
                          >
                            <Icon size={16} strokeWidth={isActive ? 2.2 : 1.9} className={styles.navIcon} />
                            <span className={styles.label}>{label}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </nav>
              ))}
            </div>

          </div>

          <div className={styles.bottomGroup}>
            <ul>
              <li>
                <button
                  type="button"
                  className={navCls('Platform Settings')}
                  title="Platform Settings"
                  aria-current={normalizedActivePage === 'Platform Settings' ? 'page' : undefined}
                  onClick={() => go('Platform Settings', '/admin/settings')}
                >
                  <Settings size={17} strokeWidth={1.9} className={styles.navIcon} />
                  <span className={styles.label}>Platform Settings</span>
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className={navCls('Profile')}
                  title="Profile"
                  aria-current={normalizedActivePage === 'Profile' ? 'page' : undefined}
                  onClick={() => go('Profile', '/admin/profile')}
                >
                  <User size={17} strokeWidth={1.9} className={styles.navIcon} />
                  <span className={styles.label}>Profile</span>
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className={navCls('Logout', true)}
                  title="Logout"
                  onClick={() => go('Logout', '/login')}
                >
                  <LogOut size={17} strokeWidth={1.9} className={styles.navIcon} />
                  <span className={styles.label}>Logout</span>
                </button>
              </li>
            </ul>
          </div>
        </aside>

        {/* Mobile drawer backdrop */}
        {drawerOpen && (
          <div className={styles.drawerBackdrop} onClick={() => setDrawerOpen(false)} aria-hidden="true" />
        )}

        {/* ══ MAIN CONTENT ══ */}
        <main className={styles.content} data-portal="admin">
          <header className={styles.contentHeader}>
            <div className={styles.headerLeft}>
              <button
                type="button"
                className={styles.mobileMenuBtn}
                onClick={() => setDrawerOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu size={18} strokeWidth={2} />
              </button>

              <nav className={styles.breadcrumb} aria-label="Breadcrumb">
                <button
                  type="button"
                  className={styles.breadRootBtn}
                  onClick={() => router.push('/admin/dashboard')}
                >
                  Admin
                </button>
                <ChevronRight size={14} className={styles.breadSep} />
                {activeSubPageLabel ? (
                  <>
                    <button
                      type="button"
                      className={styles.breadRootBtn}
                      onClick={() => activeNavItem && router.push(activeNavItem.route)}
                    >
                      {normalizedActivePage}
                    </button>
                    <ChevronRight size={14} className={styles.breadSep} />
                    <strong>{activeSubPageLabel}</strong>
                  </>
                ) : (
                  <strong data-subpage={activeSubPage || undefined}>{normalizedActivePage}</strong>
                )}
              </nav>

              <span className={styles.globalScopePill} title="Operating across all tenants and direct learners">
                <Globe size={12} strokeWidth={2} />
                <span>Global Scope · All Tenants</span>
              </span>
            </div>

            <div className={styles.headerRight}>
              <button
                type="button"
                className={styles.searchTrigger}
                onClick={() => setQuickJumpOpen(true)}
              >
                <Search size={14} strokeWidth={2} className={styles.searchIcon} />
                <span className={styles.searchPlaceholder}>Jump to workspace…</span>
                <kbd className={styles.searchKbd}>Ctrl K</kbd>
              </button>

              <button
                type="button"
                className={styles.askAiBtn}
                onClick={() => window.dispatchEvent(new CustomEvent('nexlab:toggle-copilot'))}
                aria-label="Ask AI"
                title="Ask AI"
              >
                <Sparkles size={14} strokeWidth={2.2} />
                <span>Ask AI</span>
              </button>

              <ShellNotifications
                buttonClass={styles.iconBtn}
                dotClass={styles.notifDot}
                role="platform_admin"
              />

              <ShellProfileMenu
                name={user?.full_name ?? 'Platform Admin'}
                email={user?.email}
                initials={adminInitials}
                roleLabel="Platform Admin"
                profileHref="/admin/profile"
                settingsHref="/admin/settings"
                buttonClass={styles.profileChip}
                avatarClass={styles.avatarLg}
                avatarStyle={{ background: 'linear-gradient(135deg, #f5f3ff 0%, #ede9fe 100%)', color: '#5b21b6', border: '1.5px solid #ddd6fe' }}
                onSignOut={() => go('Logout', '/login')}
              />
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

      {/* ══ MOBILE BOTTOM BAR ══ */}
      <nav className={styles.bottomTabBar} aria-label="Primary mobile navigation">
        {MOBILE_BOTTOM_TABS.map(({ id, label, route, Icon }) => {
          const isActive = normalizedActivePage === id;
          return (
            <button
              key={id}
              type="button"
              className={`${styles.bottomTab} ${isActive ? styles.bottomTabActive : ''}`}
              onClick={() => go(id, route)}
            >
              <Icon size={18} strokeWidth={isActive ? 2.2 : 1.9} />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      {/* ══ CTRL+K QUICK JUMP MODAL ══ */}
      {quickJumpOpen && (
        <div
          className={styles.modalBackdrop}
          onClick={() => setQuickJumpOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-label="Quick Jump"
        >
          <div className={styles.quickModal} onClick={(e) => e.stopPropagation()}>
            <div className={styles.quickInputRow}>
              <Search size={16} className={styles.quickSearchIcon} />
              <input
                ref={quickInputRef}
                type="text"
                value={quickQuery}
                onChange={(e) => setQuickQuery(e.target.value)}
                onKeyDown={handleQuickKeyDown}
                placeholder="Jump to any Platform Admin workspace…"
                className={styles.quickInput}
              />
              <button
                type="button"
                className={styles.quickCloseBtn}
                onClick={() => setQuickJumpOpen(false)}
                aria-label="Close quick jump"
              >
                <X size={15} />
              </button>
            </div>

            <div className={styles.quickList}>
              {filteredWorkspaces.length === 0 ? (
                <p className={styles.quickEmpty}>No matching admin workspaces for &ldquo;{quickQuery}&rdquo;.</p>
              ) : (
                filteredWorkspaces.map((item, idx) => {
                  const Icon = item.Icon;
                  const selected = idx === activeIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`${styles.quickItem} ${selected ? styles.quickItemActive : ''}`}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => go(item.id, item.route)}
                    >
                      <span className={styles.quickItemIcon}>
                        <Icon size={15} strokeWidth={2} />
                      </span>
                      <span className={styles.quickItemText}>
                        <span className={styles.quickItemLabel}>{item.label}</span>
                        <span className={styles.quickItemGroup}>{item.group}</span>
                      </span>
                      {selected && <CornerDownLeft size={13} className={styles.quickEnterHint} />}
                    </button>
                  );
                })
              )}
            </div>

            <div className={styles.quickFooter}>
              <span><kbd>↑↓</kbd> Navigate</span>
              <span><kbd>↵</kbd> Open</span>
              <span><kbd>Esc</kbd> Close</span>
            </div>
          </div>
        </div>
      )}

      <AppToaster />
      <AgentChatPanel roleOverride="admin" pageContext={{ page_title: title || normalizedActivePage }} hideLauncher />
    </div>
  );
}
