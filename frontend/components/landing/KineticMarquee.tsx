'use client';

import { useEffect, useRef } from 'react';
import styles from './landing.module.css';

const ROW_ONE: Array<{ text: string; accent?: boolean }> = [
  { text: 'Learn.' },
  { text: 'Practice.', accent: true },
  { text: 'Simulate.' },
  { text: 'Teach.', accent: true },
  { text: 'Assess.' },
  { text: 'Master.', accent: true },
];

const ROW_TWO: Array<{ text: string; accent?: boolean }> = [
  { text: 'Explore.', accent: true },
  { text: 'Execute.' },
  { text: 'Reason.', accent: true },
  { text: 'Measure.' },
  { text: 'Certify.', accent: true },
  { text: 'Grow.' },
];

/**
 * Dual-row opposing kinetic marquee in NexLab's Space Grotesk display face.
 * Translates smoothly left/right in response to scroll position via rAF
 * (zero React re-renders during scroll, GPU translate3d only).
 */
export function KineticMarquee() {
  const bandRef = useRef<HTMLDivElement>(null);
  const row1Ref = useRef<HTMLDivElement>(null);
  const row2Ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const band = bandRef.current;
    if (!band || typeof window === 'undefined') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    let rafId = 0;

    const update = () => {
      rafId = 0;
      const rect = band.getBoundingClientRect();
      const vh = window.innerHeight || 800;
      const progress = Math.max(-0.5, Math.min(1.5, (vh - rect.top) / (vh + rect.height)));
      const shift1 = -60 - progress * 220;
      const shift2 = -220 + progress * 220;
      if (row1Ref.current) {
        row1Ref.current.style.transform = `translate3d(${shift1.toFixed(1)}px, 0, 0)`;
      }
      if (row2Ref.current) {
        row2Ref.current.style.transform = `translate3d(${shift2.toFixed(1)}px, 0, 0)`;
      }
    };

    const onScroll = () => {
      if (!rafId) rafId = requestAnimationFrame(update);
    };

    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);

  const repeatedOne = [...ROW_ONE, ...ROW_ONE, ...ROW_ONE];
  const repeatedTwo = [...ROW_TWO, ...ROW_TWO, ...ROW_TWO];

  return (
    <div ref={bandRef} className={styles.kineticMarquee} aria-hidden="true">
      <div ref={row1Ref} className={styles.kineticRow}>
        {repeatedOne.map((item, idx) => (
          <span
            key={`r1-${idx}`}
            className={`${styles.kineticWord} ${item.accent ? styles.kineticItalic : ''}`}
          >
            {item.text}
          </span>
        ))}
      </div>
      <div ref={row2Ref} className={`${styles.kineticRow} ${styles.kineticRowMuted}`}>
        {repeatedTwo.map((item, idx) => (
          <span
            key={`r2-${idx}`}
            className={`${styles.kineticWord} ${item.accent ? styles.kineticItalic : ''}`}
          >
            {item.text}
          </span>
        ))}
      </div>
    </div>
  );
}
