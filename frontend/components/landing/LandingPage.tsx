'use client';

import { useEffect, useRef, useState } from 'react';
import styles from './landing.module.css';
import { LandingHeader } from './LandingHeader';
import { HeroPlatformMap } from './HeroPlatformMap';
import { IndependentLearningSection } from './IndependentLearningSection';
import { InstitutionsSection } from './InstitutionsSection';
import { TeachingLifecycleSection } from './TeachingLifecycleSection';
import { AiHarnessSection } from './AiHarnessSection';
import { ProductExplorerSection, type DemoKind } from './ProductExplorerSection';
import { CapabilitiesFaqFooter } from './CapabilitiesFaqFooter';
import { AnimatedCounter, useMagneticCtas } from './MotionPrimitives';
import { NexLabAtmosphere } from './NexLabAtmosphere';
import { KineticMarquee } from './KineticMarquee';
import { ImpactCalculator } from './ImpactCalculator';

const TRACKED_SECTIONS = [
  'individual',
  'institutions',
  'teaching',
  'intelligence',
  'explorer',
];

const METRICS = [
  {
    value: 2777,
    label: 'Practice Problems',
    detail: 'Curated DSA, SQL & study plans with instant test-case judging',
  },
  {
    value: 48,
    label: 'Lab Simulations',
    detail: 'Interactive HTML/JS visualizers for Python, OOP, DSA, AI & ML',
  },
  {
    value: 5,
    label: 'Role-Scoped Portals',
    detail: 'Learner, Student, Instructor, Institution Admin & Platform Admin',
  },
  {
    value: 137,
    label: 'Connected Routes',
    detail: 'One unified workspace from pre-lab quizzes to graded viva & billing',
  },
];

export function LandingPage() {
  const [activeSection, setActiveSection] = useState('');
  const [selectedDemo, setSelectedDemo] = useState<DemoKind>('library');
  const [motionPaused, setMotionPaused] = useState(false);

  const rootRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);
  const heroStageRef = useRef<HTMLDivElement>(null);
  const lastActiveRef = useRef('');

  // Tactile magnetic pull on primary CTAs (desktop only, GPU transform)
  useMagneticCtas(rootRef, '[data-magnetic]');

  useEffect(() => {
    const html = document.documentElement;
    const prevBehavior = html.style.scrollBehavior;
    const prevPadding = html.style.scrollPaddingTop;
    html.style.scrollBehavior = 'smooth';
    html.style.scrollPaddingTop = '94px';
    return () => {
      html.style.scrollBehavior = prevBehavior;
      html.style.scrollPaddingTop = prevPadding;
    };
  }, []);

  // Staggered intersection reveals (transform + opacity only, zero layout thrash)
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;

    const revealEls = Array.from(root.querySelectorAll<HTMLElement>('[data-reveal]'));
    const staggerGroups = Array.from(root.querySelectorAll<HTMLElement>('[data-reveal-group]'));
    staggerGroups.forEach((group) => {
      Array.from(group.children).forEach((child, idx) => {
        if (child instanceof HTMLElement) {
          child.style.setProperty('--stagger-i', String(Math.min(idx, 8)));
        }
      });
    });

    if (typeof IntersectionObserver === 'undefined') {
      revealEls.forEach((el) => el.classList.add(styles.revealShown));
      return;
    }

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      revealEls.forEach((el) => el.classList.add(styles.revealShown));
      return;
    }

    revealEls.forEach((el) => {
      const rect = el.getBoundingClientRect();
      // Reveal anything already visible or above the viewport immediately to prevent first-frame flicker
      if (rect.top < window.innerHeight * 0.96) {
        el.classList.add(styles.revealShown);
      } else {
        el.classList.add(styles.revealHidden);
      }
    });

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.remove(styles.revealHidden);
            entry.target.classList.add(styles.revealShown);
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.04, rootMargin: '0px 0px -24px 0px' }
    );

    revealEls.forEach((el) => {
      if (el.classList.contains(styles.revealHidden)) {
        observer.observe(el);
      }
    });
    return () => observer.disconnect();
  }, []);

  // Zero-re-render rAF scroll engine: progress bar, hero flat parallax, header elevation & cached section spy
  useEffect(() => {
    let rafId = 0;
    let maxScroll = 0;
    let sectionTops: { id: string; top: number }[] = [];
    let reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onMq = (e: MediaQueryListEvent) => {
      reduced = e.matches;
    };
    mq.addEventListener?.('change', onMq);

    const measure = () => {
      maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
      sectionTops = TRACKED_SECTIONS.map((id) => {
        const el = document.getElementById(id);
        return { id, top: el ? el.offsetTop : Infinity };
      });
    };

    const update = () => {
      rafId = 0;
      const y = window.scrollY;
      const p = maxScroll > 0 ? Math.max(0, Math.min(1, y / maxScroll)) : 0;

      if (progressRef.current) {
        progressRef.current.style.transform = `scaleX(${p})`;
      }

      if (headerRef.current) {
        headerRef.current.classList.toggle(styles.topbarScrolled, y > 18);
      }

      const threshold = y + window.innerHeight * 0.42;
      let currentId = '';
      for (const s of sectionTops) {
        if (s.top <= threshold) currentId = s.id;
      }
      if (currentId !== lastActiveRef.current) {
        lastActiveRef.current = currentId;
        setActiveSection(currentId);
      }

      const stage = heroStageRef.current;
      if (stage && window.innerWidth > 767 && !reduced) {
        const raw = Math.max(0, Math.min(1, y / 680));
        const scale = 0.994 + raw * 0.01;
        const drift = raw * -20;
        stage.style.transform = `translate3d(0, ${drift.toFixed(1)}px, 0) scale(${scale.toFixed(4)})`;
        stage.style.setProperty('--hero-p', raw.toFixed(4));
      } else if (stage) {
        stage.style.transform = '';
        stage.style.setProperty('--hero-p', '0');
      }
    };

    const onScroll = () => {
      if (!rafId) rafId = requestAnimationFrame(update);
    };

    const onResize = () => {
      measure();
      onScroll();
    };

    measure();
    update();
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => measure()) : null;
    if (ro && rootRef.current) ro.observe(rootRef.current);

    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onResize, { passive: true });
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      ro?.disconnect();
      mq.removeEventListener?.('change', onMq);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onResize);
    };
  }, []);

  // Desktop GPU cursor spotlight on hero stage + bento spotlight cards (pure CSS vars, zero re-renders)
  useEffect(() => {
    const root = rootRef.current;
    const stage = heroStageRef.current;
    if (!root || typeof window === 'undefined') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (window.matchMedia('(pointer: coarse)').matches) return;

    const cleanups: Array<() => void> = [];

    if (stage) {
      let rafId = 0;
      let mx = 50;
      let my = 40;
      const onMove = (e: PointerEvent) => {
        const rect = stage.getBoundingClientRect();
        mx = ((e.clientX - rect.left) / rect.width) * 100;
        my = ((e.clientY - rect.top) / rect.height) * 100;
        if (!rafId) {
          rafId = requestAnimationFrame(() => {
            rafId = 0;
            stage.style.setProperty('--mx', `${mx.toFixed(1)}%`);
            stage.style.setProperty('--my', `${my.toFixed(1)}%`);
          });
        }
      };
      stage.addEventListener('pointermove', onMove, { passive: true });
      cleanups.push(() => {
        if (rafId) cancelAnimationFrame(rafId);
        stage.removeEventListener('pointermove', onMove);
      });
    }

    const spotlightCards = Array.from(
      root.querySelectorAll<HTMLElement>('[data-spotlight]')
    );
    spotlightCards.forEach((card) => {
      let rafId = 0;
      let cx = 50;
      let cy = 50;
      const onMove = (e: PointerEvent) => {
        const rect = card.getBoundingClientRect();
        cx = ((e.clientX - rect.left) / rect.width) * 100;
        cy = ((e.clientY - rect.top) / rect.height) * 100;
        if (!rafId) {
          rafId = requestAnimationFrame(() => {
            rafId = 0;
            card.style.setProperty('--sx', `${cx.toFixed(1)}%`);
            card.style.setProperty('--sy', `${cy.toFixed(1)}%`);
          });
        }
      };
      card.addEventListener('pointermove', onMove, { passive: true });
      cleanups.push(() => {
        if (rafId) cancelAnimationFrame(rafId);
        card.removeEventListener('pointermove', onMove);
      });
    });

    return () => {
      cleanups.forEach((fn) => fn());
    };
  }, []);

  return (
    <div ref={rootRef} className={`${styles.root} ${motionPaused ? styles.motionPaused : ''}`}>
      <NexLabAtmosphere paused={motionPaused} />

      <a href="#main" className={styles.skip}>
        Skip to content
      </a>

      <LandingHeader
        activeSection={activeSection}
        progressRef={progressRef}
        headerRef={headerRef}
      />

      <main id="main" className={styles.pageContent}>
        <HeroPlatformMap activeSection={activeSection} stageRef={heroStageRef} />

        {/* Dual-row opposing kinetic display marquee */}
        <KineticMarquee />

        {/* Live Animated Bento Metrics Strip */}
        <section className={styles.metricsBand} aria-label="Platform scale">
          <div className={styles.wrap}>
            <div className={styles.metricsGrid} data-reveal data-reveal-group>
              {METRICS.map((m) => (
                <div key={m.label} className={styles.metricCard} data-spotlight>
                  <div className={styles.metricValue}>
                    <AnimatedCounter value={m.value} />
                  </div>
                  <div className={styles.metricLabel}>{m.label}</div>
                  <p className={styles.metricDetail}>{m.detail}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Interactive Learning Momentum Calculator (open over living sky canvas) */}
        <ImpactCalculator />

        <IndependentLearningSection onSelectDemo={setSelectedDemo} />
        <InstitutionsSection onSelectDemo={setSelectedDemo} />
        <TeachingLifecycleSection />
        <AiHarnessSection />
        <ProductExplorerSection
          selectedDemo={selectedDemo}
          onSelectDemo={setSelectedDemo}
        />
        <CapabilitiesFaqFooter
          motionPaused={motionPaused}
          onToggleMotion={() => setMotionPaused((prev) => !prev)}
        />
      </main>
    </div>
  );
}
