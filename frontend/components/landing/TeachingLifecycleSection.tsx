'use client';

import { useEffect, useRef, useState } from 'react';
import styles from './landing.module.css';

type IconKey =
  | 'book'
  | 'code'
  | 'calendar'
  | 'live'
  | 'people'
  | 'check'
  | 'shield'
  | 'chart'
  | 'target'
  | 'report';

function StageIcon({ name }: { name: IconKey }) {
  switch (name) {
    case 'book':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 5h9v15H3zM12 5h9v15h-9M6 9h3m6 0h3M6 13h3m6 0h3" />
        </svg>
      );
    case 'code':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 4h18v16H3zM8 9l-3 3 3 3m8-6 3 3-3 3m-3-8-2 10" />
        </svg>
      );
    case 'calendar':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M7 3v4m10-4v4M3 10h18m-13 4h2m4 0h2m-8 4h2" />
        </svg>
      );
    case 'live':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3" y="4" width="18" height="14" rx="2" />
          <path d="M9 21h6m-3-3v3M9 8l6 3-6 3z" />
        </svg>
      );
    case 'people':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="9" cy="8" r="3" />
          <circle cx="18" cy="10" r="2" />
          <path d="M3 20v-2a6 6 0 0 1 12 0v2m2-6a4 4 0 0 1 4 4v2" />
        </svg>
      );
    case 'check':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <path d="m7 12 4 4 6-8" />
        </svg>
      );
    case 'shield':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 2 3 6v6c0 5 4 8 9 10 5-2 9-5 9-10V6zM8 12l3 3 5-6" />
        </svg>
      );
    case 'chart':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 4v16h18M7 15l4-5 4 2 5-7" />
        </svg>
      );
    case 'target':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <circle cx="12" cy="12" r="5" />
          <circle cx="12" cy="12" r="1" />
        </svg>
      );
    case 'report':
      return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 3h12l4 4v14H4zM16 3v4h4M8 12h8m-8 4h5" />
        </svg>
      );
  }
}

interface SessionStageItem {
  num: string;
  label: string;
  sub: string;
  title: string;
  copy: string;
  pieces: [IconKey, string][];
}

const SESSIONS: SessionStageItem[] = [
  {
    num: '01',
    label: 'Prepare',
    sub: 'Experiment / content / schedule',
    title: 'Design the lab before the session.',
    copy: 'Configure objectives, starter code, public and hidden tests, pre-lab checks, rubrics and the session schedule.',
    pieces: [
      ['book', 'Content & objectives'],
      ['code', 'Tests & rubrics'],
      ['calendar', 'Schedule session'],
    ],
  },
  {
    num: '02',
    label: 'Conduct',
    sub: 'Live instructor and student workspace',
    title: 'Bring the class into a live workspace.',
    copy: 'Instructors use the conductor room and learners use the lab IDE. Screen sharing, communication, session supervision and execution connect the class.',
    pieces: [
      ['live', 'Instructor conductor'],
      ['people', 'Enrolled learners'],
      ['code', 'Live execution'],
    ],
  },
  {
    num: '03',
    label: 'Evaluate',
    sub: 'Submission / grading / integrity',
    title: 'Review work with evidence.',
    copy: 'Use test outcomes, rubric components, submissions and viva alongside integrity indicators and similarity review. Human judgment remains essential.',
    pieces: [
      ['check', 'Test verdicts'],
      ['shield', 'Integrity signals'],
      ['report', 'Grading & viva'],
    ],
  },
  {
    num: '04',
    label: 'Improve',
    sub: 'Analytics / mastery / follow-up',
    title: 'Use learning signals to guide next steps.',
    copy: 'Review cohort and student outcomes, attendance and engagement, then use mastery or feedback to identify topics for further practice.',
    pieces: [
      ['chart', 'Cohort analytics'],
      ['target', 'Concept mastery'],
      ['book', 'Follow-up practice'],
    ],
  },
];

export function TeachingLifecycleSection() {
  const [current, setCurrent] = useState(0);
  const [playing, setPlaying] = useState(false);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPlay = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    setPlaying(false);
  };

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  const selectStage = (idx: number) => {
    stopPlay();
    setCurrent((idx + 4) % 4);
  };

  const togglePlay = () => {
    if (playing) {
      stopPlay();
      return;
    }
    setCurrent(0);
    setPlaying(true);
    timerRef.current = setInterval(() => {
      setCurrent((prev) => {
        if (prev >= 3) {
          stopPlay();
          return 3;
        }
        return prev + 1;
      });
    }, 2200);
  };

  const active = SESSIONS[current];

  return (
    <section className={`${styles.section} ${styles.light}`} id="teaching">
      <div className={styles.wrap}>
        <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
          <div>
            <div className={styles.eyebrow}>03 / Instructor-led experience</div>
            <h2>
              Teaching doesn&apos;t stop
              <br />
              at giving an assignment.
            </h2>
          </div>
          <p>
            Connect preparation, live instruction, execution, assessment and learning
            analytics. Make the whole practical learning lifecycle visible.
          </p>
        </div>

        <div className={`${styles.sessionStage} ${styles.reveal}`} data-reveal>
          <div className={styles.sessionNav} aria-label="Teaching lifecycle">
            {SESSIONS.map((item, idx) => (
              <button
                key={item.num}
                type="button"
                className={styles.sessButton}
                aria-pressed={current === idx}
                onClick={() => selectStage(idx)}
              >
                <span className={styles.sessNumber}>{item.num}</span>
                <span>
                  <strong>{item.label}</strong>
                  <small>{item.sub}</small>
                </span>
              </button>
            ))}
          </div>

          <div className={styles.timelineCard}>
            <span className={styles.mono}>
              LEARNING LIFECYCLE / {active.num}
            </span>

            <div className={styles.sessionDiagram} key={active.num}>
              {active.pieces.map(([iconKey, label]) => (
                <div key={label} className={styles.sessionPiece}>
                  <StageIcon name={iconKey} />
                  <span>{label}</span>
                </div>
              ))}
            </div>

            <div className={styles.timelineCopy}>
              <h3>{active.title}</h3>
              <p>{active.copy}</p>
            </div>

            <div className={styles.timelineActions}>
              <button type="button" onClick={() => selectStage(current - 1)}>
                ← Previous
              </button>
              <button type="button" onClick={() => selectStage(current + 1)}>
                Next stage →
              </button>
              <button
                type="button"
                aria-pressed={playing}
                onClick={togglePlay}
              >
                {playing ? 'Ⅱ Pause journey' : '▶ Play journey'}
              </button>
            </div>
          </div>
        </div>

        <div className={`${styles.sessionNote} ${styles.reveal}`} data-reveal>
          <div>
            <strong>Live collaboration</strong>
            <p>
              Instructor conductor room, student IDE, screen sharing, communication and
              session activity.
            </p>
          </div>
          <div>
            <strong>Academic evidence</strong>
            <p>
              Submissions, test outcomes, rubric grading, viva, plagiarism similarity and
              integrity indicators for human review.
            </p>
          </div>
          <div>
            <strong>Learning intelligence</strong>
            <p>
              Attendance, engagement, outcomes, mastery, rankings, cohort and individual
              analytics.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
