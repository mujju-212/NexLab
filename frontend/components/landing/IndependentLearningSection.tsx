'use client';

import { useEffect, useRef, useState } from 'react';
import styles from './landing.module.css';
import type { DemoKind } from './ProductExplorerSection';

interface StepItem {
  num: string;
  label: string;
  sub: string;
  title: string;
  copy: string;
  demo: DemoKind;
  linkText: string;
}

const LEARN_STEPS: StepItem[] = [
  {
    num: '01 /',
    label: 'Discover your path',
    sub: 'Courses, course creation, curated tracks and study plans.',
    title: 'Choose the way you want to learn.',
    copy: 'Build a path around your goals, from course content to structured problem tracks.',
    demo: 'library',
    linkText: 'Open the real practice library',
  },
  {
    num: '02 /',
    label: 'Practice with purpose',
    sub: '2,776 catalog entries in repository data, topic filters, playground and bookmarks.',
    title: 'Put the concept into practice.',
    copy: 'Search and filter problems by topic and difficulty, code in the playground, and revisit saved work.',
    demo: 'library',
    linkText: 'Browse actual problem library',
  },
  {
    num: '03 /',
    label: 'Keep momentum',
    sub: 'Daily challenges, quests, XP, streaks and rankings.',
    title: 'Make progress a habit.',
    copy: 'Daily challenges, study plans, streaks, quests and XP connect small attempts into a continuing journey.',
    demo: 'library',
    linkText: 'See real study-plan and library controls',
  },
  {
    num: '04 /',
    label: 'See your growth',
    sub: 'Progress dashboards, mastery and profile showcase.',
    title: 'Build a record of your growth.',
    copy: 'Personal progress, mastery views and a profile help organize what you have learned.',
    demo: 'playground',
    linkText: 'Explore the workspace',
  },
];

interface IndependentLearningSectionProps {
  onSelectDemo: (kind: DemoKind) => void;
}

export function IndependentLearningSection({
  onSelectDemo,
}: IndependentLearningSectionProps) {
  const [step, setStep] = useState(0);
  const layoutRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const buttonRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const manualUntilRef = useRef(0);

  useEffect(() => {
    let rafId = 0;
    const onScroll = () => {
      if (rafId) return;
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        if (window.innerWidth <= 767 || performance.now() < manualUntilRef.current) {
          return;
        }
        const layout = layoutRef.current;
        if (!layout) return;
        const rect = layout.getBoundingClientRect();
        if (rect.top > window.innerHeight * 0.7 || rect.bottom < 100) return;

        let best = 0;
        let min = Infinity;
        buttonRefs.current.forEach((btn, idx) => {
          if (!btn) return;
          const r = btn.getBoundingClientRect();
          const dist = Math.abs((r.top + r.bottom) / 2 - window.innerHeight * 0.49);
          if (dist < min) {
            best = idx;
            min = dist;
          }
        });
        setStep(best);
      });
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);

  const handleSelectStep = (idx: number) => {
    manualUntilRef.current = performance.now() + 1400;
    setStep(idx);
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (window.innerWidth > 767) {
      buttonRefs.current[idx]?.scrollIntoView({
        block: 'center',
        behavior: reduced ? 'instant' : 'smooth',
      });
    } else {
      stageRef.current?.scrollIntoView({
        block: 'nearest',
        behavior: reduced ? 'instant' : 'smooth',
      });
    }
  };

  const current = LEARN_STEPS[step];

  return (
    <section className={`${styles.section} ${styles.light}`} id="individual">
      <div className={styles.wrap}>
        <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
          <div>
            <div className={styles.eyebrow}>01 / Independent learning</div>
            <h2>
              From curiosity
              <br />
              to capability.
            </h2>
          </div>
          <p>
            NexLab isn&apos;t limited to classroom assignments. An independent learner has a
            full workspace for courses, practice, code execution, progress, and a public
            profile.
          </p>
        </div>

        <div
          ref={layoutRef}
          className={`${styles.learningLayout} ${styles.reveal}`}
          data-reveal
        >
          <div
            className={styles.learningSteps}
            aria-label="Choose an independent learning experience"
          >
            {LEARN_STEPS.map((item, idx) => (
              <button
                key={item.num}
                ref={(el) => {
                  buttonRefs.current[idx] = el;
                }}
                type="button"
                className={styles.learningStep}
                aria-pressed={step === idx}
                onClick={() => handleSelectStep(idx)}
              >
                <span className={styles.stepNum}>{item.num}</span>
                <span>
                  <strong>{item.label}</strong>
                  <small>{item.sub}</small>
                </span>
              </button>
            ))}
          </div>

          <div ref={stageRef} className={styles.learningStage} data-step={step}>
            <div className={styles.learnTop}>
              <span>THE SELF-DIRECTED LEARNING JOURNEY</span>
              <span>0{step + 1} / 04</span>
            </div>

            <svg
              className={styles.learnArt}
              viewBox="0 0 630 330"
              aria-label="Conceptual journey from courses through practice, momentum, and mastery"
              role="img"
            >
              <defs>
                <linearGradient id="tile-top" x1="0" y1="0" x2="1" y2="1">
                  <stop stopColor="#fff" />
                  <stop offset="1" stopColor="#ebe2fc" />
                </linearGradient>
                <linearGradient id="tile-side" x2="1" y2="1">
                  <stop stopColor="#9c78da" />
                  <stop offset="1" stopColor="#6743a8" />
                </linearGradient>
                <filter id="tile-shadow" x="-30%" y="-30%" width="160%" height="180%">
                  <feDropShadow
                    dx="0"
                    dy="12"
                    stdDeviation="12"
                    floodColor="#3a2464"
                    floodOpacity=".20"
                  />
                </filter>
              </defs>

              <path
                d="M40 252 287 315 586 231M40 226 287 289 586 205M40 200 287 263 586 179M40 174 287 237 586 153M40 148 287 211 586 127"
                stroke="#d8caec"
                fill="none"
                strokeWidth="1"
              />

              <g className={`${styles.scene} ${step === 0 ? styles.sceneActive : ''}`}>
                <g filter="url(#tile-shadow)">
                  <path
                    d="M65 199 179 234 294 199 294 211 179 246 65 211Z"
                    fill="url(#tile-side)"
                  />
                  <path
                    d="M65 199 179 164 294 199 179 234Z"
                    fill="url(#tile-top)"
                    stroke="#a991d6"
                  />
                </g>
                <path d="m131 198 48-16 49 16-49 16z" fill="#bfa8eb" />
                <path d="m134 194 45-14 46 14-46 14z" fill="#fff" stroke="#9776cc" />
                <path d="m134 186 45-14 46 14-46 14z" fill="#7c3aed" />
                <text x="65" y="155" fill="#6845a3" fontSize="13" fontFamily="DM Mono">
                  01 / PATH
                </text>
              </g>

              <g className={`${styles.scene} ${step === 1 ? styles.sceneActive : ''}`}>
                <g filter="url(#tile-shadow)">
                  <path
                    d="M219 152 333 187 448 152 448 164 333 199 219 164Z"
                    fill="url(#tile-side)"
                  />
                  <path
                    d="M219 152 333 117 448 152 333 187Z"
                    fill="url(#tile-top)"
                    stroke="#a991d6"
                  />
                </g>
                <path d="m278 150 56-17 55 17-55 17z" fill="#6d28d9" />
                <path
                  d="m299 150 10-3-10-3m16 11 20-6m9-6 10 3-10 3"
                  stroke="white"
                  strokeWidth="2.2"
                  fill="none"
                  strokeLinecap="round"
                />
                <text x="219" y="108" fill="#6845a3" fontSize="13" fontFamily="DM Mono">
                  02 / PRACTICE
                </text>
              </g>

              <g className={`${styles.scene} ${step === 2 ? styles.sceneActive : ''}`}>
                <g filter="url(#tile-shadow)">
                  <path
                    d="M65 99 179 134 294 99 294 111 179 146 65 111Z"
                    fill="url(#tile-side)"
                  />
                  <path
                    d="M65 99 179 64 294 99 179 134Z"
                    fill="url(#tile-top)"
                    stroke="#a991d6"
                  />
                </g>
                <path d="m179 73-26 25 23 4-8 20 35-32-23-3z" fill="#7c3aed" />
                <text x="65" y="55" fill="#6845a3" fontSize="13" fontFamily="DM Mono">
                  03 / MOMENTUM
                </text>
              </g>

              <g className={`${styles.scene} ${step === 3 ? styles.sceneActive : ''}`}>
                <g filter="url(#tile-shadow)">
                  <path
                    d="M373 105 487 140 602 105 602 117 487 152 373 117Z"
                    fill="url(#tile-side)"
                  />
                  <path
                    d="M373 105 487 70 602 105 487 140Z"
                    fill="url(#tile-top)"
                    stroke="#a991d6"
                  />
                </g>
                <path d="m439 113 24-8v-22l-24 8z" fill="#ceb7f3" />
                <path d="m468 111 24-8V72l-24 8z" fill="#aa87e6" />
                <path d="m497 109 24-8V59l-24 8z" fill="#7c3aed" />
                <text x="373" y="61" fill="#6845a3" fontSize="13" fontFamily="DM Mono">
                  04 / PROGRESS
                </text>
              </g>
            </svg>

            <div className={styles.learnLabel}>
              <strong>{current.title}</strong>
              <p>{current.copy}</p>
              <a
                className={styles.link}
                href="#explorer"
                onClick={() => onSelectDemo(current.demo)}
              >
                {current.linkText} <span className={styles.arr}>↗</span>
              </a>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
