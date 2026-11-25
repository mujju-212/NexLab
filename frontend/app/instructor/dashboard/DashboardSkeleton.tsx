'use client';

import styles from './page.module.css';

/**
 * Geometry-matched shimmer skeleton for the Instructor Dashboard.
 * Mirrors the exact balanced 2-column desktop + stacked mobile layout to eliminate CLS.
 */
export default function DashboardSkeleton() {
  return (
    <div className={styles.dashboardContainer} aria-busy="true" aria-label="Loading instructor dashboard">
      <div className={styles.mainContent}>
        {/* Compact Header Banner Skeleton */}
        <div className={`${styles.skelBlock} ${styles.skelHero}`} />

        {/* Toolbar Skeleton */}
        <div className={styles.toolbarRow}>
          <div className={styles.toolbarLeft}>
            <div className={styles.skelBlock} style={{ width: 64, height: 14, borderRadius: 6 }} />
            <div className={styles.skelBlock} style={{ width: 210, height: 34, borderRadius: 10 }} />
          </div>
          <div className={styles.skelBlock} style={{ width: 92, height: 34, borderRadius: 10 }} />
        </div>

        {/* 4-Column KPI Strip Skeleton */}
        <div className={styles.statCardsGrid}>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className={styles.statCardSkel}>
              <div className={styles.skelBlock} style={{ width: 36, height: 36, borderRadius: 10, flexShrink: 0 }} />
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className={styles.skelBlock} style={{ width: '62%', height: 12, borderRadius: 6 }} />
                <div className={styles.skelBlock} style={{ width: '40%', height: 22, borderRadius: 7 }} />
                <div className={styles.skelBlock} style={{ width: '75%', height: 11, borderRadius: 6 }} />
              </div>
            </div>
          ))}
        </div>

        {/* Middle 2-Col Panels Skeleton (Upcoming Sessions + Student Performance) */}
        <div className={styles.middleGrid}>
          {[0, 1].map((col) => (
            <div key={col} className={styles.panelCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                <div className={styles.skelBlock} style={{ width: 150, height: 18, borderRadius: 7 }} />
                <div className={styles.skelBlock} style={{ width: 84, height: 26, borderRadius: 8 }} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {[0, 1, 2].map((row) => (
                  <div key={row} style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div className={styles.skelBlock} style={{ width: 42, height: 42, borderRadius: 10, flexShrink: 0 }} />
                    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                      <div className={styles.skelBlock} style={{ width: '72%', height: 13, borderRadius: 6 }} />
                      <div className={styles.skelBlock} style={{ width: '48%', height: 11, borderRadius: 6 }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* Full-Width Recent Submissions Skeleton */}
        <div className={styles.panelCard}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <div className={styles.skelBlock} style={{ width: 160, height: 18, borderRadius: 7 }} />
            <div className={styles.skelBlock} style={{ width: 92, height: 14, borderRadius: 6 }} />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[0, 1, 2, 3].map((row) => (
              <div key={row} className={styles.skelBlock} style={{ width: '100%', height: 46, borderRadius: 12 }} />
            ))}
          </div>
        </div>
      </div>

      {/* Balanced Right Rail Skeleton */}
      <aside className={styles.rightRail}>
        <div className={styles.panelCard}>
          <div className={styles.skelBlock} style={{ width: 120, height: 18, borderRadius: 7, marginBottom: 14 }} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: 6, marginBottom: 14 }}>
            {[0, 1, 2, 3, 4, 5, 6].map((d) => (
              <div key={d} className={styles.skelBlock} style={{ height: 48, borderRadius: 10 }} />
            ))}
          </div>
          <div className={styles.skelBlock} style={{ width: '100%', height: 40, borderRadius: 10 }} />
        </div>
        <div className={styles.panelCard}>
          <div className={styles.skelBlock} style={{ width: 120, height: 18, borderRadius: 7, marginBottom: 14 }} />
          <div className={styles.quickGrid}>
            {[0, 1, 2, 3].map((q) => (
              <div key={q} className={styles.skelBlock} style={{ height: 76, borderRadius: 14 }} />
            ))}
          </div>
        </div>
        <div className={styles.panelCard}>
          <div className={styles.skelBlock} style={{ width: 130, height: 18, borderRadius: 7, marginBottom: 14 }} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {[0, 1, 2].map((r) => (
              <div key={r} className={styles.skelBlock} style={{ width: '100%', height: 22, borderRadius: 8 }} />
            ))}
          </div>
        </div>
      </aside>
    </div>
  );
}
