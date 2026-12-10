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

const TRACKED_SECTIONS = [
  'individual',
  'institutions',
  'teaching',
  'intelligence',
  'explorer',
];

export function LandingPage() {
  const [activeSection, setActiveSection] = useState('');
  const [progress, setProgress] = useState(0);
  const [selectedDemo, setSelectedDemo] = useState<DemoKind>('library');
  const heroStageRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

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

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const revealEls = Array.from(root.querySelectorAll<HTMLElement>('[data-reveal]'));

    if (typeof IntersectionObserver === 'undefined') {
      revealEls.forEach((el) => el.classList.add(styles.revealShown));
      return;
    }

    revealEls.forEach((el) => el.classList.add(styles.revealHidden));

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
      { threshold: 0.06 }
    );

    revealEls.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let rafId = 0;
    const onScroll = () => {
      if (rafId) return;
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        const max = document.documentElement.scrollHeight - window.innerHeight;
        setProgress(max > 0 ? Math.max(0, Math.min(1, window.scrollY / max)) : 0);

        let currentId = '';
        for (const id of TRACKED_SECTIONS) {
          const el = document.getElementById(id);
          if (el && el.getBoundingClientRect().top < window.innerHeight * 0.42) {
            currentId = id;
          }
        }
        setActiveSection(currentId);

        const stage = heroStageRef.current;
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (stage && window.innerWidth > 767 && !reduced) {
          const r = stage.getBoundingClientRect();
          const p = Math.max(0, Math.min(1, (r.top - 90) / 300));
          stage.style.transform = `perspective(1800px) rotateX(${p * 1.5}deg) scale(${
            1 - p * 0.008
          })`;
        } else if (stage) {
          stage.style.transform = '';
        }
      });
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    onScroll();
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);

  return (
    <div ref={rootRef} className={styles.root}>
      <a href="#main" className={styles.skip}>
        Skip to content
      </a>

      <LandingHeader activeSection={activeSection} progress={progress} />

      <main id="main">
        <HeroPlatformMap activeSection={activeSection} stageRef={heroStageRef} />
        <IndependentLearningSection onSelectDemo={setSelectedDemo} />
        <InstitutionsSection onSelectDemo={setSelectedDemo} />
        <TeachingLifecycleSection />
        <AiHarnessSection />
        <ProductExplorerSection
          selectedDemo={selectedDemo}
          onSelectDemo={setSelectedDemo}
        />
        <CapabilitiesFaqFooter />
      </main>
    </div>
  );
}
