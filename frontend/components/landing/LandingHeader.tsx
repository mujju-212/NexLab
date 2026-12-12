'use client';

import { useEffect, useRef, useState, type RefObject } from 'react';
import Link from 'next/link';
import styles from './landing.module.css';

interface LandingHeaderProps {
  activeSection: string;
  progressRef: RefObject<HTMLDivElement | null>;
  headerRef: RefObject<HTMLElement | null>;
}

const NAV_ITEMS = [
  { href: '#individual', id: 'individual', label: 'Individual learning' },
  { href: '#institutions', id: 'institutions', label: 'Institutions' },
  { href: '#teaching', id: 'teaching', label: 'Live teaching' },
  { href: '#intelligence', id: 'intelligence', label: 'AI harness' },
  { href: '#explorer', id: 'explorer', label: 'Product tour' },
];

export function LandingHeader({ activeSection, progressRef, headerRef }: LandingHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && menuOpen) {
        setMenuOpen(false);
        menuBtnRef.current?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [menuOpen]);

  return (
    <header ref={headerRef} className={styles.topbar}>
      <div
        ref={progressRef}
        className={styles.progress}
        style={{ transform: 'scaleX(0)' }}
        aria-hidden="true"
      />
      <nav className={`${styles.wrap} ${styles.nav}`} aria-label="Main navigation">
        <a className={styles.logo} href="#top">
          <img
            src="/nexlab-landing-logo.png"
            alt="NexLab"
            width={420}
            height={136}
            decoding="async"
          />
        </a>

        <div
          className={`${styles.navLinks} ${menuOpen ? styles.navLinksOpen : ''}`}
          id="navlinks"
        >
          {NAV_ITEMS.map((item) => (
            <a
              key={item.id}
              href={item.href}
              aria-current={activeSection === item.id ? 'location' : undefined}
              onClick={() => setMenuOpen(false)}
            >
              {item.label}
            </a>
          ))}
          <Link href="/docs" onClick={() => setMenuOpen(false)}>
            User manual
          </Link>
          <div className={styles.mobileDrawerActions}>
            <Link
              href="/register"
              className={`${styles.cta} ${styles.ctaDark}`}
              onClick={() => setMenuOpen(false)}
            >
              Get started <span className={styles.arr}>↗</span>
            </Link>
          </div>
        </div>

        <div className={styles.navRight}>
          <Link href="/login" className={styles.sign}>
            Sign in
          </Link>
          <Link href="/register" className={`${styles.cta} ${styles.ctaDark} ${styles.ctaShimmer}`}>
            Get started
          </Link>
          <button
            ref={menuBtnRef}
            className={styles.hamb}
            type="button"
            aria-controls="navlinks"
            aria-expanded={menuOpen}
            aria-label={menuOpen ? 'Close navigation' : 'Open navigation'}
            onClick={() => setMenuOpen((prev) => !prev)}
          >
            {menuOpen ? '×' : '☰'}
          </button>
        </div>
      </nav>
    </header>
  );
}
