'use client';

import { useState } from 'react';
import styles from './landing.module.css';

/**
 * ThresholdFocus-inspired open editorial interactive calculator sitting
 * directly over the live atmospheric lavender canvas (zero boxy card clutter).
 */
export function ImpactCalculator() {
  const [problemsPerWeek, setProblemsPerWeek] = useState(5);
  const [labMinutesSaved, setLabMinutesSaved] = useState(35);

  const yearlyProblems = problemsPerWeek * 52;
  const yearlyHoursSaved = Math.round((problemsPerWeek * labMinutesSaved * 52) / 60);
  const weeklyHoursSaved = ((problemsPerWeek * labMinutesSaved) / 60).toFixed(1).replace(/\.0$/, '');

  return (
    <section className={styles.impactSection} id="impact">
      <div className={styles.wrap}>
        <div className={`${styles.impactGrid} ${styles.reveal}`} data-reveal>
          <div className={styles.impactLeft}>
            <div className={styles.eyebrow}>Your momentum</div>
            <h2 className={styles.serifHeading}>
              A little less busywork.
              <br />
              <em>A little more mastery.</em>
            </h2>

            <div className={styles.impactBigStat}>
              <span className={styles.impactNumber}>{yearlyProblems.toLocaleString('en-US')}</span>
              <span className={styles.impactUnit}>problems a year*</span>
            </div>

            <p className={styles.impactSub}>
              * Plus roughly <strong>{yearlyHoursSaved} hours</strong> ({weeklyHoursSaved} hrs/week)
              saved with instant Docker judging, visual traces, and Socratic hints instead of manual setup.
            </p>

            <a href="#individual" className={styles.impactAnchor}>
              Explore how it works <span aria-hidden="true">↓</span>
            </a>
          </div>

          <div className={styles.impactRight}>
            <div className={styles.sliderBlock}>
              <div className={styles.sliderHead}>
                <label htmlFor="nexlab-problems-slider">I want to solve about</label>
                <span className={styles.sliderReadout}>
                  {problemsPerWeek} {problemsPerWeek === 1 ? 'problem' : 'problems'} / wk
                </span>
              </div>
              <input
                id="nexlab-problems-slider"
                type="range"
                min={1}
                max={20}
                step={1}
                value={problemsPerWeek}
                onChange={(e) => setProblemsPerWeek(Number(e.target.value))}
                className={styles.minimalSlider}
              />
            </div>

            <div className={styles.sliderBlock}>
              <div className={styles.sliderHead}>
                <label htmlFor="nexlab-minutes-slider">Minutes saved per lab / problem</label>
                <span className={styles.sliderReadout}>{labMinutesSaved} min</span>
              </div>
              <input
                id="nexlab-minutes-slider"
                type="range"
                min={10}
                max={90}
                step={5}
                value={labMinutesSaved}
                onChange={(e) => setLabMinutesSaved(Number(e.target.value))}
                className={styles.minimalSlider}
              />
            </div>

            <p className={styles.impactDisclaimer}>
              Illustrative estimate based on your selected cadence. Consistency turns daily practice into durable skill.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
