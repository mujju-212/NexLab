'use client';

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import styles from './landing.module.css';

export type DemoKind =
  | 'library'
  | 'playground'
  | 'simulation'
  | 'instructor'
  | 'institution'
  | 'governance';

interface DemoMeta {
  key: DemoKind;
  tabLabel: string;
  tabSub: string;
  title: string;
  desc: string;
}

const DEMOS: DemoMeta[] = [
  {
    key: 'library',
    tabLabel: 'Practice library',
    tabSub: 'INDIVIDUAL LEARNING',
    title: 'Practice library',
    desc: 'Search, filter and bookmark a sample of repository problem metadata; inspect study-plan controls. Only metadata and sample progress are available in the preview.',
  },
  {
    key: 'playground',
    tabLabel: 'Code playground',
    tabSub: 'CODE & VISUALIZE',
    title: 'Code playground',
    desc: 'Run the Python sample and open the execution visualizer. The displayed result and trace use deterministic local fixtures without server code execution.',
  },
  {
    key: 'simulation',
    tabLabel: 'Virtual lab',
    tabSub: 'THEORY & SIMULATION',
    title: 'Searching algorithms & hash tables',
    desc: 'Original NexLab simulation: theory, procedure, pre-test, simulation and post-test. Run the interactive browser animation.',
  },
  {
    key: 'instructor',
    tabLabel: 'Instructor studio',
    tabSub: 'EXPERIMENT AUTHORING',
    title: 'Instructor studio',
    desc: 'Explore the four-step authoring form. Try requirements, classifications, options and grading rubrics without saving to the backend.',
  },
  {
    key: 'institution',
    tabLabel: 'Institution dashboard',
    tabSub: 'ACADEMIC OPERATIONS',
    title: 'Institution dashboard',
    desc: 'Explore institutional analytics dashboard components and department filtering with a sample campus and metrics.',
  },
  {
    key: 'governance',
    tabLabel: 'AI & usage',
    tabSub: 'INSTITUTION GOVERNANCE',
    title: 'AI & usage',
    desc: 'Explore the governance overview, role usage, quota and feature settings with sample local records. Switches update only local preview state.',
  },
];

const VALID_DEMOS = new Set<string>(DEMOS.map((d) => d.key));

function getFrameSrc(kind: DemoKind): string {
  if (kind === 'simulation') {
    return '/landing-previews/simulation.html';
  }
  return `/landing-previews/preview.html?kind=${kind}`;
}

interface ProductExplorerSectionProps {
  selectedDemo: DemoKind;
  onSelectDemo: (kind: DemoKind) => void;
}

export function ProductExplorerSection({
  selectedDemo,
  onSelectDemo,
}: ProductExplorerSectionProps) {
  const [mounted, setMounted] = useState(false);
  const [expandedOpen, setExpandedOpen] = useState(false);

  const sectionRef = useRef<HTMLElement>(null);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const expandBtnRef = useRef<HTMLButtonElement>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  // Sync initial ?preview=<kind> deep-link on mount
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const initial = params.get('preview');
    if (initial && VALID_DEMOS.has(initial)) {
      onSelectDemo(initial as DemoKind);
      setMounted(true);
    }
  }, [onSelectDemo]);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setMounted(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setMounted(true);
          observer.disconnect();
        }
      },
      { rootMargin: '180px' }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const selectAndSync = (kind: DemoKind) => {
    setMounted(true);
    onSelectDemo(kind);
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('preview', kind);
      window.history.replaceState(null, '', url.toString());
    } catch {
      // Ignore history errors in restricted frames
    }
  };

  const currentDemo = DEMOS.find((d) => d.key === selectedDemo) ?? DEMOS[0];

  const postToFrame = (type: string) => {
    frameRef.current?.contentWindow?.postMessage({ type }, window.location.origin);
  };

  const handleTabKeyDown = (e: KeyboardEvent<HTMLButtonElement>, idx: number) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    const nextIdx =
      e.key === 'Home'
        ? 0
        : e.key === 'End'
          ? DEMOS.length - 1
          : e.key === 'ArrowLeft'
            ? (idx + DEMOS.length - 1) % DEMOS.length
            : (idx + 1) % DEMOS.length;
    selectAndSync(DEMOS[nextIdx].key);
    tabRefs.current[nextIdx]?.focus();
  };

  const openExpanded = () => {
    setMounted(true);
    setExpandedOpen(true);
    dialogRef.current?.showModal();
  };

  const closeExpanded = () => {
    dialogRef.current?.close();
    setExpandedOpen(false);
    expandBtnRef.current?.focus();
  };

  const showRun = selectedDemo === 'playground' || selectedDemo === 'simulation';
  const showTrace = selectedDemo === 'playground';

  return (
    <section
      ref={sectionRef}
      className={`${styles.section} ${styles.explorer}`}
      id="explorer"
    >
      <div className={styles.wrap}>
        <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
          <div>
            <div className={styles.eyebrow}>05 / See the real product</div>
            <h2>Go inside NexLab.</h2>
          </div>
          <p>
            Interact with actual NexLab source components. Every preview below uses
            platform UI and CSS, with local sample records in place of live server
            services.
          </p>
        </div>

        <div
          className={styles.demoTabs}
          role="tablist"
          aria-label="Real NexLab product previews"
        >
          {DEMOS.map((demo, idx) => {
            const isSelected = selectedDemo === demo.key;
            return (
              <button
                key={demo.key}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                role="tab"
                className={styles.demoTab}
                aria-selected={isSelected}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => selectAndSync(demo.key)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
              >
                <strong>{demo.tabLabel}</strong>
                <small>{demo.tabSub}</small>
              </button>
            );
          })}
        </div>

        <div className={styles.productShell}>
          <div className={styles.demoBar}>
            <span className={styles.demoName}>NexLab / {currentDemo.title}</span>
            <div className={styles.demoActions}>
              {showRun && (
                <button
                  type="button"
                  className={`${styles.frameBtn} ${styles.frameBtnRun}`}
                  onClick={() => postToFrame('nexlab-preview-run')}
                >
                  {selectedDemo === 'simulation' ? 'Run animation' : 'Run sample'}
                </button>
              )}
              {showTrace && (
                <button
                  type="button"
                  className={styles.frameBtn}
                  onClick={() => postToFrame('nexlab-preview-trace')}
                >
                  Play trace
                </button>
              )}
              <button
                ref={expandBtnRef}
                type="button"
                className={styles.frameBtn}
                onClick={openExpanded}
              >
                Expand
              </button>
            </div>
          </div>

          <iframe
            ref={frameRef}
            className={styles.demoFrame}
            src={mounted ? getFrameSrc(selectedDemo) : undefined}
            title={`Actual NexLab ${currentDemo.title} preview`}
            sandbox="allow-scripts allow-same-origin allow-downloads"
            loading="lazy"
          />
        </div>

        <div className={styles.demoFoot}>
          <span>Actual React components / CSS and interactive virtual lab simulation</span>
          <span>Interactive preview · sample records · sign in for live workspaces</span>
        </div>

        <p className={styles.demoDesc}>{currentDemo.desc}</p>
      </div>

      <dialog
        ref={dialogRef}
        className={styles.expandDialog}
        aria-label="Expanded product preview"
        onClose={() => {
          setExpandedOpen(false);
          expandBtnRef.current?.focus();
        }}
      >
        <div className={styles.demoBar}>
          <strong>NexLab / {currentDemo.title}</strong>
          <button type="button" className={styles.frameBtn} onClick={closeExpanded}>
            Close preview
          </button>
        </div>
        {expandedOpen && (
          <iframe
            className={styles.demoFrame}
            src={getFrameSrc(selectedDemo)}
            title={`Expanded NexLab ${currentDemo.title} preview`}
            sandbox="allow-scripts allow-same-origin allow-downloads"
          />
        )}
      </dialog>
    </section>
  );
}
