'use client';

import { useEffect, useRef, useState } from 'react';

interface AnimatedCounterProps {
  value: number;
  suffix?: string;
  durationMs?: number;
}

/**
 * Rolls a metric up once when scrolled into view using easeOutExpo (rAF only,
 * respects prefers-reduced-motion, renders final value cleanly for SSR).
 */
export function AnimatedCounter({
  value,
  suffix = '',
  durationMs = 1150,
}: AnimatedCounterProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const [display, setDisplay] = useState<number>(value);
  const startedRef = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof window === 'undefined') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setDisplay(value);
      return;
    }

    const startAnimation = () => {
      if (startedRef.current) return;
      startedRef.current = true;
      const start = performance.now();
      const tick = (now: number) => {
        const t = Math.min(1, (now - start) / durationMs);
        const eased = t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
        setDisplay(Math.round(eased * value));
        if (t < 1) {
          requestAnimationFrame(tick);
        }
      };
      setDisplay(0);
      requestAnimationFrame(tick);
    };

    if (typeof IntersectionObserver === 'undefined') {
      startAnimation();
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          startAnimation();
          observer.disconnect();
        }
      },
      { threshold: 0.35 }
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, [value, durationMs]);

  return (
    <span ref={ref} style={{ fontVariantNumeric: 'tabular-nums' }}>
      {display.toLocaleString('en-US')}
      {suffix}
    </span>
  );
}

/**
 * Attaches gentle desktop-only magnetic cursor pull (up to ±6px) directly via
 * GPU transform on a container selector so CTAs feel tactile with zero React re-renders.
 */
export function useMagneticCtas(rootRef: React.RefObject<HTMLElement | null>, selector: string) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root || typeof window === 'undefined') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (window.matchMedia('(pointer: coarse)').matches) return;

    const cleanups: Array<() => void> = [];
    const els = Array.from(root.querySelectorAll<HTMLElement>(selector));

    els.forEach((el) => {
      let rafId = 0;
      let tx = 0;
      let ty = 0;

      const onMove = (e: PointerEvent) => {
        const rect = el.getBoundingClientRect();
        const relX = (e.clientX - (rect.left + rect.width / 2)) / (rect.width / 2);
        const relY = (e.clientY - (rect.top + rect.height / 2)) / (rect.height / 2);
        tx = Math.max(-1, Math.min(1, relX)) * 5.5;
        ty = Math.max(-1, Math.min(1, relY)) * 4;
        if (!rafId) {
          rafId = requestAnimationFrame(() => {
            rafId = 0;
            el.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0)`;
          });
        }
      };

      const onLeave = () => {
        if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = 0;
        }
        el.style.transform = '';
      };

      el.addEventListener('pointermove', onMove, { passive: true });
      el.addEventListener('pointerleave', onLeave, { passive: true });
      cleanups.push(() => {
        if (rafId) cancelAnimationFrame(rafId);
        el.removeEventListener('pointermove', onMove);
        el.removeEventListener('pointerleave', onLeave);
      });
    });

    return () => {
      cleanups.forEach((fn) => fn());
    };
  }, [rootRef, selector]);
}
