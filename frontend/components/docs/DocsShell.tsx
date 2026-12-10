'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useMemo, useState } from 'react';
import type { ManualSection } from '@/lib/user-manual';
import styles from './docs.module.css';

interface DocsShellProps {
  sections: ManualSection[];
  children: React.ReactNode;
}

export function DocsShell({ sections, children }: DocsShellProps) {
  const pathname = usePathname();
  const [query, setQuery] = useState('');
  const [mobileOpen, setMobileOpen] = useState(false);

  const filteredSections = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sections;
    return sections
      .map((sec) => {
        const chapters = sec.chapters.filter((ch) => {
          if (ch.title.toLowerCase().includes(q)) return true;
          if (ch.sectionTitle.toLowerCase().includes(q)) return true;
          if (ch.excerpt.toLowerCase().includes(q)) return true;
          return ch.headings.some((h) => h.text.toLowerCase().includes(q));
        });
        return { ...sec, chapters };
      })
      .filter((sec) => sec.chapters.length > 0);
  }, [query, sections]);

  const isOverview = pathname === '/docs';

  return (
    <div className={styles.docsRoot}>
      <header className={styles.topBar}>
        <div className={styles.topLeft}>
          <button
            type="button"
            className={styles.mobileMenuBtn}
            aria-expanded={mobileOpen}
            aria-label={mobileOpen ? 'Close manual navigation' : 'Open manual navigation'}
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? '×' : '☰'}
          </button>
          <Link href="/" className={styles.brandLink} aria-label="NexLab home">
            <img
              src="/logo-full.png"
              alt="NexLab"
              className={styles.brandLogo}
              width={116}
              height={28}
            />
          </Link>
          <Link href="/docs" className={styles.docsBadge}>
            USER MANUAL
          </Link>
        </div>

        <div className={styles.topRight}>
          <Link href="/" className={styles.topLink}>
            Home
          </Link>
          <Link href="/login" className={styles.topLink}>
            Sign in
          </Link>
          <Link href="/register" className={styles.topCta}>
            Get started
          </Link>
        </div>
      </header>

      <div className={styles.shellGrid}>
        <aside
          className={`${styles.sidebar} ${mobileOpen ? styles.sidebarMobileOpen : ''}`}
          aria-label="User Manual navigation"
        >
          <div className={styles.searchWrap}>
            <input
              type="search"
              className={styles.searchInput}
              placeholder="Search manual chapters & topics…"
              aria-label="Search user manual"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button
                type="button"
                className={styles.clearBtn}
                aria-label="Clear search"
                onClick={() => setQuery('')}
              >
                ×
              </button>
            )}
          </div>

          <Link
            href="/docs"
            className={`${styles.overviewLink} ${isOverview ? styles.overviewLinkActive : ''}`}
            onClick={() => setMobileOpen(false)}
          >
            <span>Manual Overview</span>
            <span style={{ fontSize: 11, opacity: 0.7 }}>20 chapters</span>
          </Link>

          {filteredSections.length === 0 ? (
            <div className={styles.emptySearch}>No chapters match “{query}”.</div>
          ) : (
            filteredSections.map((sec) => (
              <div key={sec.id} className={styles.sectionGroup}>
                <div className={styles.sectionHeading}>
                  <span className={styles.sectionOrder}>{sec.order}</span>
                  <span>{sec.title}</span>
                </div>
                <ul className={styles.chapterList}>
                  {sec.chapters.map((ch) => {
                    const href = `/docs/${ch.slug}`;
                    const active = pathname === href;
                    return (
                      <li key={ch.slug}>
                        <Link
                          href={href}
                          className={`${styles.chapterLink} ${
                            active ? styles.chapterLinkActive : ''
                          }`}
                          onClick={() => setMobileOpen(false)}
                        >
                          {ch.title}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))
          )}
        </aside>

        <main className={styles.mainArea}>{children}</main>
      </div>
    </div>
  );
}
