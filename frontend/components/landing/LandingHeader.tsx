'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import styles from './landing.module.css';

interface LandingHeaderProps {
  activeSection: string;
  progress: number;
}

const NAV_ITEMS = [
  { href: '#individual', id: 'individual', label: 'Individual learning' },
  { href: '#institutions', id: 'institutions', label: 'Institutions' },
  { href: '#teaching', id: 'teaching', label: 'Live teaching' },
  { href: '#intelligence', id: 'intelligence', label: 'AI harness' },
  { href: '#explorer', id: 'explorer', label: 'Product tour' },
];

export function LandingHeader({ activeSection, progress }: LandingHeaderProps) {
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
    <header className={styles.topbar}>
      <div
        className={styles.progress}
        style={{ transform: `scaleX(${Math.max(0, Math.min(1, progress))})` }}
        aria-hidden="true"
      />
      <nav className={`${styles.wrap} ${styles.nav}`} aria-label="Main navigation">
        <a className={styles.logo} href="#top">
          <img
            src="/nexlab-landing-logo.png"
            alt="NexLab"
            width={420}
            height={136}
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
          <Link href="/register" className={`${styles.cta} ${styles.ctaDark}`}>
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
