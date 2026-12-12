'use client';

import { useState, type RefObject } from 'react';
import styles from './landing.module.css';

type WorldKey = 'overview' | 'individual' | 'institution' | 'ai';

const WORLD_MESSAGES: Record<WorldKey, string> = {
  overview:
    'Two distinct ways to learn and teach, connected by shared product capabilities.',
  individual:
    'Courses, structured practice, code playground, AI learning guidance, progress and personal goals.',
  institution:
    'Multi-tenant academic administration, instructor-led sessions, enrolled learners, evaluation and analytics.',
  ai: 'A shared role-aware agent harness with context, tools, policy gates, approval workflows and usage governance.',
};

const WORLD_TABS: { key: WorldKey; label: string }[] = [
  { key: 'overview', label: 'Full platform' },
  { key: 'individual', label: 'Independent' },
  { key: 'institution', label: 'Institution' },
  { key: 'ai', label: 'AI layer' },
];

interface HeroPlatformMapProps {
  activeSection: string;
  stageRef: RefObject<HTMLDivElement | null>;
}

export function HeroPlatformMap({ activeSection, stageRef }: HeroPlatformMapProps) {
  const [world, setWorld] = useState<WorldKey>('overview');

  return (
    <section className={styles.hero} id="top">
      <div className={styles.wrap}>
        <div className={styles.heroIntro}>
          <div>
            <div className={styles.eyebrow}>
              NexLab / The learning experience platform
            </div>
            <h1>
              <span>
                <b>Learning without</b>
              </span>
              <span>
                <b className={styles.heroAccentWord}>boundaries.</b>
              </span>
            </h1>
          </div>

          <div className={styles.heroCopy}>
            <p>
              One platform for self-directed learners and connected institutions. Build
              skills, conduct live labs, measure learning, and put role-aware AI to work.
            </p>
            <div className={styles.heroActions}>
              <a
                href="#individual"
                className={`${styles.cta} ${styles.ctaShimmer}`}
                data-magnetic
              >
                Explore learning <span className={styles.arr}>↗</span>
              </a>
              <a
                href="#institutions"
                className={`${styles.cta} ${styles.ctaSecondary}`}
                data-magnetic
              >
                For institutions <span className={styles.arr}>↗</span>
              </a>
            </div>
            <p className={styles.heroCopySmall}>
              <a href="#explorer" className={styles.link}>
                Try the actual product interfaces <span className={styles.arr}>↗</span>
              </a>
            </p>
          </div>
        </div>

        <div
          ref={stageRef}
          className={styles.heroStage}
          id="hero-stage"
          data-world={world}
        >
          <span className={styles.beamOverlay} aria-hidden="true" />
          <div className={styles.stageTop}>
            <span className={`${styles.mono} ${styles.stageIndex}`}>
              NEXLAB / PLATFORM MAP
              <span className={styles.liveBeacon} aria-hidden="true" />
            </span>
            <span className={styles.mono}>TWO EXPERIENCES · ONE CORE</span>
          </div>

          <div className={styles.heroMap}>
            <svg
              className={styles.mapLinks}
              viewBox="0 0 1200 365"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path
                className={styles.mapLink}
                d="M295 148V211Q295 240 324 240H565Q600 240 600 272V321"
              />
              <path
                className={styles.mapLink}
                d="M905 148V211Q905 240 876 240H635Q600 240 600 272V321"
              />
              <path
                className={styles.mapEnergy}
                d="M295 148V211Q295 240 324 240H565Q600 240 600 272V321"
              />
              <path
                className={`${styles.mapEnergy} ${styles.mapEnergy2}`}
                d="M905 148V211Q905 240 876 240H635Q600 240 600 272V321"
              />
            </svg>

            <div className={`${styles.mapPanel} ${styles.panelIndividual}`}>
              <h2>
                Individual workspace <span>01 / SELF-SERVE</span>
              </h2>
              <p>Learn, practice, create and progress at your own pace.</p>
              <div className={styles.mapGrid}>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M3 5h18v14H3zM7 9l3 3-3 3m7 0h4" />
                  </svg>
                  Code playground
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M5 4h4v16H5zm5 0h4v16h-4zm6 2 4-1 4 14-4 1z" />
                  </svg>
                  Practice library
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M3 4v16h18M7 15l4-5 4 2 5-7" />
                  </svg>
                  Study plans &amp; mastery
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 2 5 13h6l-1 9 9-13h-7z" />
                  </svg>
                  Daily challenges &amp; XP
                </div>
              </div>
            </div>

            <div className={`${styles.mapPanel} ${styles.panelInstitution}`}>
              <h2>
                Institution network <span>02 / MULTI-TENANT</span>
              </h2>
              <p>
                Coordinate people, teaching, assessments and outcomes across your campus.
              </p>
              <div className={styles.mapGrid}>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M2 10 12 3l10 7M5 10v9m7-9v9m7-9v9M2 21h20" />
                  </svg>
                  Campus administration
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M3 5h18v12H3zm6 16h6m-3-4v4M7 9h10" />
                  </svg>
                  Live conductor
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 4h16v16H4zm3 6 3 3 6-6m-9 9h9" />
                  </svg>
                  Grading &amp; integrity
                </div>
                <div className={styles.mapCap}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 20V11h4v9zm6 0V4h4v16zm6 0v-6h4v6" />
                  </svg>
                  Cohort analytics
                </div>
              </div>
            </div>

            <div className={styles.heroCore}>
              <div className={styles.coreIcon}>
                <svg viewBox="0 0 28 28" aria-hidden="true">
                  <rect x="6" y="6" width="16" height="16" rx="3" />
                  <path d="M10 2v4m8-4v4M2 10h4m-4 8h4m16-8h4m-4 8h4m-16 4v4m8-4v4M10 14h8m-4-4v8" />
                </svg>
              </div>
              <div>
                <strong>Shared platform + AI harness</strong>
                <small>
                  Role context · policy gates · tools · execution · learning evidence
                </small>
              </div>
              <div className={styles.mono}>
                INTELLIGENCE
                <br />+ INFRASTRUCTURE
              </div>
            </div>
          </div>

          <div className={styles.heroFoot}>
            <div className={styles.worldTabs} aria-label="Highlight a platform area">
              {WORLD_TABS.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  aria-pressed={world === tab.key}
                  onClick={() => setWorld(tab.key)}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <p className={styles.worldDescription}>{WORLD_MESSAGES[world]}</p>
          </div>
        </div>

        <div className={styles.caption}>
          <span>01 / INTERACTIVE PRODUCT ARCHITECTURE ILLUSTRATION</span>
          <span>Built from current platform capabilities, not a static mockup</span>
        </div>

        <nav className={styles.chapterNav} aria-label="Platform chapters">
          <a
            href="#individual"
            aria-current={activeSection === 'individual' ? 'location' : undefined}
          >
            <span>01</span> Your learning journey
          </a>
          <a
            href="#institutions"
            aria-current={activeSection === 'institutions' ? 'location' : undefined}
          >
            <span>02</span> Multi-tenant campus
          </a>
          <a
            href="#teaching"
            aria-current={activeSection === 'teaching' ? 'location' : undefined}
          >
            <span>03</span> Teaching &amp; evidence
          </a>
          <a
            href="#intelligence"
            aria-current={activeSection === 'intelligence' ? 'location' : undefined}
          >
            <span>04</span> AI harness
          </a>
        </nav>
      </div>
    </section>
  );
}
