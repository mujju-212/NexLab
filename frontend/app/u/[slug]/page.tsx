'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import Image from 'next/image';
import {
  Award,
  BookOpen,
  Calendar,
  Check,
  CheckCircle2,
  Code2,
  Compass,
  ExternalLink,
  Flame,
  GraduationCap,
  Lock,
  MapPin,
  Printer,
  Share2,
  ShieldCheck,
  User,
  Sparkles,
  Trophy,
  Zap,
} from 'lucide-react';
import { platformUserService, type PublicShowcaseProfile } from '@/services/platform-user.service';
import styles from './profile-showcase.module.css';

interface EnrichedShowcaseProfile extends Omit<PublicShowcaseProfile, 'standing' | 'top_topics' | 'badges' | 'recent_solves'> {
  avatar_url?: string | null;
  bio?: string | null;
  location?: string | null;
  website?: string | null;
  activity_heatmap?: Array<{ date: string; count: number; level?: number }>;
  activity_summary?: {
    active_days?: number;
    total_submissions?: number;
    longest_streak?: number;
  };
  standing: PublicShowcaseProfile['standing'] & {
    global_rank?: number | null;
    cohort_size?: number | null;
    current_level_xp?: number | null;
    next_level_xp?: number | null;
    longest_streak?: number | null;
    courses_completed?: number | null;
  };
  top_topics?: Array<{
    topic: string;
    strength?: number;
    mastery_score?: number;
    accuracy_pct?: number;
    band?: string;
    total_solved?: number;
    total_attempted?: number;
  }>;
  badges?: Array<{
    badge_id?: string;
    name?: string;
    title?: string;
    desc?: string;
  }>;
  recent_solves?: Array<{
    title: string;
    slug?: string | null;
    difficulty?: string | null;
    topic?: string | null;
    time_ms?: number | null;
    language?: string | null;
    solved_at?: string | null;
  }>;
}

function renderBadgeIcon(badgeId?: string) {
  const id = (badgeId || '').toLowerCase();
  if (id.includes('streak')) return <Flame size={16} color="#ea580c" />;
  if (id.includes('speed') || id.includes('fast')) return <Zap size={16} color="#d97706" />;
  if (id.includes('top') || id.includes('rank') || id.includes('contest')) return <Trophy size={16} color="#7c3aed" />;
  if (id.includes('first') || id.includes('solve')) return <CheckCircle2 size={16} color="#16a34a" />;
  return <Award size={16} color="#6d28d9" />;
}

function heatClass(count: number) {
  if (count >= 4) return `${styles.heatCell} ${styles.heatL4}`;
  if (count >= 3) return `${styles.heatCell} ${styles.heatL3}`;
  if (count >= 2) return `${styles.heatCell} ${styles.heatL2}`;
  if (count >= 1) return `${styles.heatCell} ${styles.heatL1}`;
  return styles.heatCell;
}

export default function PublicProfileShowcasePage() {
  const params = useParams();
  const slug = typeof params?.slug === 'string' ? params.slug : '';

  const [profile, setProfile] = useState<EnrichedShowcaseProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<'none' | 'not_found' | 'private' | 'error'>('none');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!slug) return;
    let active = true;
    setLoading(true);
    setErrorStatus('none');

    platformUserService
      .getPublicShowcase(slug)
      .then((data) => {
        if (!active) return;
        setProfile(data as EnrichedShowcaseProfile);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        const status = err?.response?.status;
        if (status === 403) setErrorStatus('private');
        else if (status === 404) setErrorStatus('not_found');
        else setErrorStatus('error');
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [slug]);

  // Build 16-week (112-day) column grid for the activity heatmap
  const heatmapWeeks = useMemo(() => {
    const raw = profile?.activity_heatmap || [];
    const byDate = new Map<string, number>();
    raw.forEach((entry) => {
      if (entry?.date) byDate.set(entry.date, Number(entry.count || 0));
    });
    const today = new Date();
    const cells: Array<{ date: string; count: number }> = [];
    for (let i = 111; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(today.getDate() - i);
      const iso = d.toISOString().slice(0, 10);
      cells.push({ date: iso, count: byDate.get(iso) || 0 });
    }
    const weeks: Array<Array<{ date: string; count: number }>> = [];
    for (let w = 0; w < 16; w++) {
      weeks.push(cells.slice(w * 7, w * 7 + 7));
    }
    return weeks;
  }, [profile]);

  const handleCopy = () => {
    if (typeof window === 'undefined') return;
    navigator.clipboard?.writeText(window.location.href).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  const handlePrint = () => {
    if (typeof window !== 'undefined') window.print();
  };

  if (loading) {
    return (
      <div className={styles.pageShell}>
        <header className={styles.topBar}>
          <div className={styles.topBarInner}>
            <Link href="/" className={styles.brandLink}>
              <svg className={styles.brandLogo} viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="nlBrandGrad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#6366f1" />
                  <stop offset="1" stopColor="#7c3aed" />
                </linearGradient>
              </defs>
              <rect width="32" height="32" rx="8" fill="url(#nlBrandGrad)" />
              <path d="M9 22V10h2.8l7.4 8.6V10H22v12h-2.8l-7.4-8.6V22H9z" fill="#ffffff" />
            </svg>
              <span>NexLab</span>
              <span className={styles.brandBadge}>Verified Portfolio</span>
            </Link>
          </div>
        </header>
        <div className={styles.stateWrap}>
          <div style={{ fontSize: 15, fontWeight: 700, color: '#0f172a', marginBottom: 6 }}>
            Loading verified developer profile…
          </div>
          <div style={{ fontSize: 13, color: '#64748b' }}>Fetching standing, activity, and credentials</div>
        </div>
      </div>
    );
  }

  if (errorStatus !== 'none' || !profile) {
    return (
      <div className={styles.pageShell}>
        <header className={styles.topBar}>
          <div className={styles.topBarInner}>
            <Link href="/" className={styles.brandLink}>
              <svg className={styles.brandLogo} viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="nlBrandGrad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#6366f1" />
                  <stop offset="1" stopColor="#7c3aed" />
                </linearGradient>
              </defs>
              <rect width="32" height="32" rx="8" fill="url(#nlBrandGrad)" />
              <path d="M9 22V10h2.8l7.4 8.6V10H22v12h-2.8l-7.4-8.6V22H9z" fill="#ffffff" />
            </svg>
              <span>NexLab</span>
            </Link>
            <Link href="/register" className={styles.ctaBtn}>
              Join NexLab Free
            </Link>
          </div>
        </header>
        <div className={styles.stateWrap}>
          <div
            style={{
              width: 52,
              height: 52,
              borderRadius: 14,
              background: errorStatus === 'private' ? '#fef2f2' : '#f5f3ff',
              color: errorStatus === 'private' ? '#dc2626' : '#7c3aed',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              marginBottom: 14,
            }}
          >
            {errorStatus === 'private' ? <Lock size={24} /> : <Compass size={24} />}
          </div>
          <h1 style={{ fontSize: 20, fontWeight: 800, margin: '0 0 8px' }}>
            {errorStatus === 'private' ? 'Private Profile' : 'Profile Not Found'}
          </h1>
          <p style={{ fontSize: 13.5, color: '#64748b', lineHeight: 1.55, margin: '0 0 20px' }}>
            {errorStatus === 'private'
              ? 'This learner has set their showcase profile to private.'
              : `No public NexLab developer profile matches "/u/${slug}".`}
          </p>
          <Link href="/register" className={styles.ctaBtn}>
            Explore NexLab
          </Link>
        </div>
      </div>
    );
  }

  const standing = profile.standing;
  const initials = (profile.display_name || 'NL')
    .trim()
    .split(/\s+/)
    .map((w: string) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const totalSolved = Math.max(
    standing.problems_solved || 0,
    (standing.easy_solved || 0) + (standing.medium_solved || 0) + (standing.hard_solved || 0)
  );
  const easyPct = totalSolved > 0 ? Math.round(((standing.easy_solved || 0) / totalSolved) * 100) : 0;
  const medPct = totalSolved > 0 ? Math.round(((standing.medium_solved || 0) / totalSolved) * 100) : 0;
  const hardPct = totalSolved > 0 ? Math.max(0, 100 - easyPct - medPct) : 0;

  const cohortSize = standing.cohort_size ?? 0;
  const rankLabel =
    standing.global_percentile != null && cohortSize >= 20
      ? `Top ${Math.max(1, 100 - Math.round(standing.global_percentile))}% Globally`
      : standing.global_rank
        ? `Rank #${standing.global_rank}${cohortSize > 0 ? ` of ${cohortSize}` : ''}`
        : 'Verified Coder';

  const curBandStart = standing.current_level_xp ?? 0;
  const nextBandEnd = standing.next_level_xp ?? Math.max(curBandStart + 100, (standing.total_xp || 0) + 100);
  const xpInBand = Math.max(0, (standing.total_xp || 0) - curBandStart);
  const xpBandSpan = Math.max(1, nextBandEnd - curBandStart);
  const xpPct = Math.min(100, Math.max(4, Math.round((xpInBand / xpBandSpan) * 100)));
  const xpRemaining = Math.max(0, nextBandEnd - (standing.total_xp || 0));

  const topics = profile.top_topics || [];
  const certs = profile.certificates || [];
  const badges = profile.badges || [];
  const recentSolves = profile.recent_solves || [];
  const activeDays = profile.activity_summary?.active_days ?? heatmapWeeks.flat().filter((c) => c.count > 0).length;
  const longestStreak = standing.longest_streak ?? profile.activity_summary?.longest_streak ?? standing.streak_days ?? 0;

  return (
    <div className={styles.pageShell}>
      {/* Sticky Glass Header */}
      <header className={styles.topBar}>
        <div className={styles.topBarInner}>
          <Link href="/" className={styles.brandLink}>
            <Image
              src="/logo.png"
              alt="NexLab"
              width={92}
              height={32}
              className={styles.brandLogoImg}
              priority
            />
            <span className={styles.brandBadge}>Verified Portfolio</span>
          </Link>
          <div className={styles.topActions}>
            <button type="button" onClick={handleCopy} className={styles.ghostBtn}>
              {copied ? <Check size={14} color="#16a34a" /> : <Share2 size={14} />}
              <span>{copied ? 'Copied' : 'Copy Link'}</span>
            </button>
            <button type="button" onClick={handlePrint} className={styles.ghostBtn} aria-label="Export PDF" title="Export PDF">
              <Printer size={14} />
              <span className={styles.hideMobileText}>Export PDF</span>
            </button>
            <Link href="/register" className={styles.ctaBtn}>
              <Code2 size={14} />
              <span>Join Free</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Bento Grid 2.0 Developer Portfolio */}
      <main className={styles.mainContainer}>
        {/* 1. Full-Width Hero Identity Bento */}
        <section className={styles.heroCard}>
          <div className={styles.heroAccentBar} />
          <div className={styles.heroInner}>
            <div className={styles.identityLeft}>
              <div className={styles.avatarRing}>
                {profile.avatar_url ? (
                  <img
                    src={profile.avatar_url}
                    alt={profile.display_name}
                    className={styles.avatarImg}
                  />
                ) : (
                  <div className={styles.avatarIconWrap} aria-hidden="true">
                    <User size={28} strokeWidth={2.1} />
                    <span className={styles.avatarInitialsSub}>{initials}</span>
                  </div>
                )}
                <span className={styles.verifiedDot} title="Verified NexLab Learner">
                  <Check size={12} strokeWidth={3} />
                </span>
              </div>
              <div className={styles.identityText}>
                <div className={styles.nameRow}>
                  <h1 className={styles.displayName}>{profile.display_name}</h1>
                  <span className={styles.verifiedTag}>
                    <ShieldCheck size={13} />
                    Verified Developer
                  </span>
                </div>
                <div className={styles.handleMeta}>
                  <span className={styles.handleMono}>@{profile.slug}</span>
                  <span>·</span>
                  <span>
                    {standing.level_name || 'Learner'} · Level {standing.level || 1}
                  </span>
                  {profile.location && (
                    <>
                      <span>·</span>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <MapPin size={12} />
                        {profile.location}
                      </span>
                    </>
                  )}
                </div>
                {profile.bio && <p className={styles.bioText}>{profile.bio}</p>}
                <div className={styles.pillStrip}>
                  <span className={styles.rankBadge}>
                    <Trophy size={12} />
                    {rankLabel}
                  </span>
                  {(standing.streak_days || 0) > 0 && (
                    <span className={styles.streakBadge}>
                      <Flame size={12} />
                      {standing.streak_days}d streak {longestStreak > (standing.streak_days || 0) ? `(Best ${longestStreak}d)` : ''}
                    </span>
                  )}
                  {(standing.courses_completed || 0) > 0 && (
                    <span className={styles.courseBadge}>
                      <GraduationCap size={13} />
                      {standing.courses_completed} Course{standing.courses_completed === 1 ? '' : 's'} Completed
                    </span>
                  )}
                </div>
              </div>
            </div>

            <div className={styles.heroMetrics}>
              <div className={styles.kpiTrio}>
                <div className={styles.kpiTile}>
                  <div className={styles.kpiLabel}>Rating</div>
                  <div className={styles.kpiValue}>{Math.round(standing.rating || 0)}</div>
                  <div className={styles.kpiSub}>Platform Score</div>
                </div>
                <div className={styles.kpiTile}>
                  <div className={styles.kpiLabel}>Total XP</div>
                  <div className={styles.kpiValue}>{(standing.total_xp || 0).toLocaleString()}</div>
                  <div className={styles.kpiSub}>Level {standing.level || 1}</div>
                </div>
                <div className={styles.kpiTile}>
                  <div className={styles.kpiLabel}>Solved</div>
                  <div className={styles.kpiValue}>{totalSolved}</div>
                  <div className={styles.kpiSub}>Verified</div>
                </div>
              </div>

              <div className={styles.xpCard}>
                <div className={styles.xpRow}>
                  <span>
                    Level {standing.level || 1} Progress ({xpPct}%)
                  </span>
                  <span style={{ color: '#64748b' }}>
                    {xpInBand.toLocaleString()} / {xpBandSpan.toLocaleString()} XP in Lv.{standing.level || 1} · {xpRemaining.toLocaleString()} XP to Lv.{(standing.level || 1) + 1}
                  </span>
                </div>
                <div className={styles.xpTrack}>
                  <div className={styles.xpFill} style={{ width: `${xpPct}%` }} />
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 2. Full-Width 16-Week Coding Activity Heatmap */}
        <section className={styles.bentoCard}>
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>
              <Calendar size={16} color="#7c3aed" />
              Coding Activity
            </h2>
            <span className={styles.cardMeta}>
              {activeDays} active {activeDays === 1 ? 'day' : 'days'} in the last 16 weeks · Best streak {longestStreak}d
            </span>
          </div>
          <div className={styles.heatmapWrap}>
            <div className={styles.heatmapLayout}>
              <div className={styles.heatmapGrid} role="img" aria-label="16-week coding activity heatmap">
                {heatmapWeeks.map((week, wIdx) => (
                  <div key={wIdx} className={styles.heatmapWeek}>
                    {week.map((cell) => (
                      <div
                        key={cell.date}
                        className={heatClass(cell.count)}
                        title={`${cell.date}: ${cell.count} submission${cell.count === 1 ? '' : 's'}`}
                      />
                    ))}
                  </div>
                ))}
              </div>
              <div className={styles.heatmapStatsRail}>
                <div className={styles.heatmapStatBox}>
                  <span className={styles.heatmapStatVal}>{activeDays}</span>
                  <span className={styles.heatmapStatLbl}>Active Days</span>
                </div>
                <div className={styles.heatmapStatBox}>
                  <span className={styles.heatmapStatVal}>{longestStreak}d</span>
                  <span className={styles.heatmapStatLbl}>Best Streak</span>
                </div>
                <div className={styles.heatmapStatBox}>
                  <span className={styles.heatmapStatVal}>{profile.activity_summary?.total_submissions ?? totalSolved}</span>
                  <span className={styles.heatmapStatLbl}>Submissions</span>
                </div>
                <div className={styles.heatmapStatBox}>
                  <span className={styles.heatmapStatVal}>{standing.courses_completed ?? certs.length}</span>
                  <span className={styles.heatmapStatLbl}>{(standing.courses_completed ?? certs.length) === 1 ? 'Course Done' : 'Courses Done'}</span>
                </div>
              </div>
            </div>
            <div className={styles.heatmapFooter}>
              <span>Last 16 weeks of verified NexLab submissions</span>
              <span className={styles.legendRow}>
                <span>Less</span>
                <span className={styles.legendSwatch} style={{ background: '#f1f5f9' }} />
                <span className={styles.legendSwatch} style={{ background: '#ddd6fe' }} />
                <span className={styles.legendSwatch} style={{ background: '#a78bfa' }} />
                <span className={styles.legendSwatch} style={{ background: '#7c3aed' }} />
                <span className={styles.legendSwatch} style={{ background: '#4c1d95' }} />
                <span>More</span>
              </span>
            </div>
          </div>
        </section>

        {/* 3. Asymmetric Middle Bento: Problem Breakdown + Topic Proficiencies */}
        <div className={styles.twoColBento}>
          <section className={styles.bentoCard}>
            <div className={styles.cardHeader}>
              <h2 className={styles.cardTitle}>
                <Sparkles size={16} color="#7c3aed" />
                Problem Solving
              </h2>
              <span className={styles.cardMeta}>{totalSolved} verified</span>
            </div>
            <div className={styles.diffStrip}>
              <div className={`${styles.diffTile} ${styles.diffEasy}`}>
                <span className={styles.diffNum}>{standing.easy_solved || 0}</span>
                <span className={styles.diffLbl}>Easy</span>
              </div>
              <div className={`${styles.diffTile} ${styles.diffMedium}`}>
                <span className={styles.diffNum}>{standing.medium_solved || 0}</span>
                <span className={styles.diffLbl}>Medium</span>
              </div>
              <div className={`${styles.diffTile} ${styles.diffHard}`}>
                <span className={styles.diffNum}>{standing.hard_solved || 0}</span>
                <span className={styles.diffLbl}>Hard</span>
              </div>
            </div>
            <div className={styles.stackedBar}>
              {easyPct > 0 && <div style={{ width: `${easyPct}%`, background: '#22c55e' }} />}
              {medPct > 0 && <div style={{ width: `${medPct}%`, background: '#f59e0b' }} />}
              {hardPct > 0 && <div style={{ width: `${hardPct}%`, background: '#ef4444' }} />}
            </div>
            <div className={styles.breakdownMeta}>
              <span>Easy {easyPct}%</span>
              <span>Medium {medPct}%</span>
              <span>Hard {hardPct}%</span>
            </div>
            <div className={styles.psSummaryRow}>
              <div className={styles.psSummaryItem}>
                <span className={styles.psSummaryLbl}>Courses</span>
                <span className={styles.psSummaryVal}>{standing.courses_completed ?? certs.length}</span>
              </div>
              <div className={styles.psSummaryItem}>
                <span className={styles.psSummaryLbl}>Badges Earned</span>
                <span className={styles.psSummaryVal}>{badges.length}</span>
              </div>
              <div className={styles.psSummaryItem}>
                <span className={styles.psSummaryLbl}>Avg / Day</span>
                <span className={styles.psSummaryVal}>
                  {activeDays > 0 ? (totalSolved / activeDays).toFixed(1) : '0.0'}
                </span>
              </div>
            </div>
          </section>

          <section className={styles.bentoCard}>
            <div className={styles.cardHeader}>
              <h2 className={styles.cardTitle}>
                <Compass size={16} color="#7c3aed" />
                Verified Topic Proficiencies
              </h2>
              <span className={styles.cardMeta}>{topics.length} core topics</span>
            </div>
            {topics.length > 0 ? (
              <div className={styles.topicsGrid}>
                {topics.map((t, i) => {
                  const pct = Math.round(t.mastery_score ?? t.strength ?? 0);
                  const isOddLast = topics.length % 2 === 1 && i === topics.length - 1;
                  return (
                    <div
                      key={`${t.topic}-${i}`}
                      className={`${styles.topicCard} ${isOddLast ? styles.topicFullSpan : ''}`}
                    >
                      <div className={styles.topicTop}>
                        <span className={styles.topicName}>{t.topic}</span>
                        <span className={styles.topicBand}>{t.band || `${pct}%`}</span>
                      </div>
                      <div className={styles.topicTrack}>
                        <div className={styles.topicFill} style={{ width: `${Math.min(100, Math.max(6, pct))}%` }} />
                      </div>
                      <div className={styles.topicSub}>
                        <span>{pct}% mastery</span>
                        <span>
                          {t.accuracy_pct != null ? `${Math.round(t.accuracy_pct)}% accuracy` : `${t.total_solved ?? 0} solved`}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>Topic mastery unlocks after solving practice problems.</p>
            )}
          </section>
        </div>

        {/* 4. Verified Credentials (Full-Width Obsidian-Violet Executive Card when 1 cert) */}
        {certs.length > 0 && (
          <section className={styles.bentoCard}>
            <div className={styles.cardHeader}>
              <h2 className={styles.cardTitle}>
                <Award size={16} color="#7c3aed" />
                Verified Credentials
              </h2>
              <span className={styles.cardMeta}>
                {certs.length} authentic certificate{certs.length === 1 ? '' : 's'}
              </span>
            </div>
            <div className={`${styles.certGrid} ${certs.length === 1 ? styles.certGridSingle : ''}`}>
              {certs.map((cert, i) => (
                <div key={`${cert.certificate_code}-${i}`} className={styles.certCard}>
                  <div className={styles.certLeft}>
                    <div className={styles.certSeal}>
                      <ShieldCheck size={22} />
                    </div>
                    <div>
                      <div className={styles.certEyebrow}>NexLab Academy · Verified Credential</div>
                      <div className={styles.certTitle}>{cert.course_title}</div>
                      <div className={styles.certCode}>{cert.certificate_code}</div>
                    </div>
                  </div>
                  <div className={styles.certRight}>
                    {cert.issued_at && (
                      <span className={styles.certDate}>
                        Issued{' '}
                        {new Date(cert.issued_at).toLocaleDateString('en-US', {
                          month: 'short',
                          day: 'numeric',
                          year: 'numeric',
                        })}
                      </span>
                    )}
                    <Link href={cert.verify_url || `/verify/${cert.certificate_code}`} className={styles.certVerifyBtn}>
                      <span>Verify Credential</span>
                      <ExternalLink size={12} />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* 5. Bottom Bento: Earned Achievements + Recent Verified Solves */}
        <div className={styles.bottomBento}>
          <section className={styles.bentoCard}>
            <div className={styles.cardHeader}>
              <h2 className={styles.cardTitle}>
                <Trophy size={16} color="#d97706" />
                Earned Achievements
              </h2>
              <span className={styles.cardMeta}>{badges.length} unlocked</span>
            </div>
            {badges.length > 0 ? (
              <div className={styles.badgeList}>
                {badges.map((b, i) => (
                  <div key={`${b.badge_id || b.name}-${i}`} className={styles.badgeRow}>
                    <div className={styles.badgeIconBox}>{renderBadgeIcon(b.badge_id || b.name)}</div>
                    <div>
                      <div className={styles.badgeName}>{b.title || b.name || b.badge_id}</div>
                      {b.desc && <div className={styles.badgeDesc}>{b.desc}</div>}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>No badges earned yet.</p>
            )}
          </section>

          <section className={styles.bentoCard}>
            <div className={styles.cardHeader}>
              <h2 className={styles.cardTitle}>
                <BookOpen size={16} color="#7c3aed" />
                Recent Verified Solves
              </h2>
              <span className={styles.cardMeta}>Latest accepted submissions</span>
            </div>
            {recentSolves.length > 0 ? (
              <div className={styles.solveList}>
                {recentSolves.map((s, i) => {
                  const d = (s.difficulty || 'Easy').toLowerCase();
                  const pillCls = d === 'hard' ? styles.pillHard : d === 'medium' ? styles.pillMedium : styles.pillEasy;
                  return (
                    <div key={`${s.title}-${i}`} className={styles.solveRow}>
                      <div className={styles.solveLeft}>
                        <CheckCircle2 size={15} color="#16a34a" style={{ flexShrink: 0 }} />
                        <span className={styles.solveTitle}>{s.title}</span>
                        {s.topic && <span className={styles.solveTopic}>{s.topic}</span>}
                      </div>
                      <div className={styles.solveRight}>
                        {s.time_ms != null && <span className={styles.solveTime}>{s.time_ms}ms</span>}
                        <span className={`${styles.diffPill} ${pillCls}`}>{s.difficulty || 'Easy'}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>No recent public submissions yet.</p>
            )}
          </section>
        </div>
      </main>

      <footer className={styles.footer}>
        <span>Verified by NexLab · All problem solves and credentials are cryptographically recorded.</span>
        <Link href="/register" className={styles.footerLink}>
          Create your own verified developer portfolio →
        </Link>
      </footer>
    </div>
  );
}
