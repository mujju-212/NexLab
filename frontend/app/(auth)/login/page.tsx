'use client';

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import Link from 'next/link';
import styles from './page.module.css';
import { authService } from '@/services/auth.service';
import { apiClient } from '@/services/api-client';
import { useAuthStore } from '@/store/auth-store';
import type { BackendRole } from '@/services/auth.service';
import {
  Code2,
  FlaskConical,
  BarChart3,
  Users,
  GraduationCap,
  ArrowRight,
  ShieldCheck,
  Mail,
  Lock,
  Eye,
  EyeOff,
  Building2,
  Loader2,
  AlertCircle,
  KeyRound,
  X,
  CheckCircle2,
} from 'lucide-react';

const ROLE_ROUTES: Record<BackendRole, string> = {
  platform_admin:    '/admin/dashboard',
  institution_admin: '/institution/dashboard',
  instructor:        '/instructor/dashboard',
  student:           '/student/dashboard',
  platform_user:         '/practice/dashboard',
};

export default function LoginPageClient() {
  const router = useRouter();
  const { setUser } = useAuthStore();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mfaRequired, setMfaRequired] = useState(false);
  const [totpCode, setTotpCode] = useState('');

  // Forgot Password modal state (2-step self-service OTP + admin fallback)
  const [forgotOpen, setForgotOpen] = useState(false);
  const [resetStep, setResetStep] = useState<'email' | 'otp' | 'done'>('email');
  const [resetEmail, setResetEmail] = useState('');
  const [resetOtp, setResetOtp] = useState('');
  const [resetNewPw, setResetNewPw] = useState('');
  const [resetConfirmPw, setResetConfirmPw] = useState('');
  const [showResetPw, setShowResetPw] = useState(false);
  const [resetSending, setResetSending] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetSuccess, setResetSuccess] = useState<string | null>(null);

  // Load remembered email on mount
  useEffect(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('nexlab_remembered_email');
      if (saved) setEmail(saved);
    }
  }, []);

  // Route navigation occurs after authenticated role resolution without pre-auth prefetching.

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (loading) return;

    const fd = new FormData(e.currentTarget);
    const em = String(fd.get('email') ?? email).trim();
    const pw = String(fd.get('password') ?? password);

    if (!em || !pw) {
      setError('Please enter both your email and password.');
      return;
    }

    setEmail(em);
    setPassword(pw);
    setError(null);
    setLoading(true);

    if (rememberMe && typeof window !== 'undefined') {
      localStorage.setItem('nexlab_remembered_email', em);
    } else if (typeof window !== 'undefined') {
      localStorage.removeItem('nexlab_remembered_email');
    }

    try {
      const cleanTotp = mfaRequired ? totpCode.replace(/\D/g, '').slice(0, 6) : undefined;
      if (mfaRequired && (!cleanTotp || cleanTotp.length !== 6)) {
        setError('Please enter the 6-digit code from your authenticator app.');
        setLoading(false);
        return;
      }
      const data = await authService.login({
        email: em,
        password: pw,
        ...(cleanTotp ? { totp_code: cleanTotp } : {}),
      });
      if ('mfa_required' in data) {
        setMfaRequired(true);
        setTotpCode('');
        setError(null);
        setLoading(false);
        return;
      }
      setUser(data.user);
      // Return the user to where they were heading (e.g. a course page that
      // required sign-in) instead of always dumping them on the role home.
      const nextParam = new URLSearchParams(window.location.search).get('next');
      let safeNext: string | null = null;
      if (
        nextParam &&
        nextParam.startsWith('/') &&
        !nextParam.startsWith('//') &&
        !nextParam.includes('\\') &&
        !/[\u0000-\u001f\u007f]/.test(nextParam)
      ) {
        try {
          const u = new URL(nextParam, window.location.origin);
          const isAuthLoop =
            u.pathname === '/login' ||
            u.pathname.startsWith('/login/') ||
            u.pathname === '/register' ||
            u.pathname.startsWith('/register/');
          if (u.origin === window.location.origin && !isAuthLoop) {
            safeNext = u.pathname + u.search + u.hash;
          }
        } catch {
          safeNext = null;
        }
      }
      const targetRoute = safeNext ?? (ROLE_ROUTES[data.user.role] ?? '/practice/dashboard');
      router.push(targetRoute);
    } catch (err: unknown) {
      // Distinguish "your password is wrong" from "the server/tunnel is not
      // reachable". A 530/502/503 used to be reported as bad credentials, which
      // sends people hunting for a password problem that does not exist.
      const e = err as {
        response?: { status?: number; data?: { error?: string } };
        code?: string;
        message?: string;
      };
      const status = e?.response?.status;
      const serverMsg = e?.response?.data?.error;
      let msg: string;
      if (status === undefined || e?.code === 'ERR_NETWORK' || e?.code === 'ECONNABORTED') {
        msg =
          'Cannot reach the NexLab server. It may be restarting — wait a few seconds and try again.';
      } else if (status >= 500) {
        msg = `The server is temporarily unavailable (HTTP ${status}). This is not a password problem — please retry shortly.`;
      } else if (status === 429) {
        msg = serverMsg ?? 'Too many login attempts. Please wait a minute and try again.';
      } else if (status === 401 || status === 403) {
        msg = serverMsg ?? 'Login failed. Please verify your credentials and try again.';
      } else {
        msg = serverMsg ?? `Login failed (HTTP ${status}). Please try again.`;
      }
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  // Real platform counters for the hero stats bar (no invented marketing figures).
  const [platformStats, setPlatformStats] = React.useState<{
    active_students: number | null;
    experiments: number | null;
    institutions: number | null;
  } | null>(null);

  React.useEffect(() => {
    let cancelled = false;
    apiClient
      .get('/platform/public-stats')
      .then((r) => {
        if (!cancelled) setPlatformStats(r.data);
      })
      .catch(() => {
        if (!cancelled) setPlatformStats(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const statValue = (n: number | null | undefined) => {
    if (n === null || n === undefined) return '—';
    if (n >= 1000) return `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}K+`;
    return `${n}`;
  };

  return (
    <main className={styles.stage}>
      {/* Background ambient lighting */}
      <div className={styles.blobLayer} aria-hidden="true">
        <div className={`${styles.blob} ${styles.blob1}`} />
        <div className={`${styles.blob} ${styles.blob2}`} />
        <div className={`${styles.blob} ${styles.blob3}`} />
      </div>

      {/* Main Glass/SaaS Window */}
      <div className={styles.loginPanel}>

        {/* ═════════════════════════════════════════════════════════════════════
            LEFT VISUAL & MOTION SHOWCASE
            ═════════════════════════════════════════════════════════════════════ */}
        <div className={styles.visualPane}>
          <div className={styles.dotGrid} />

          {/* 1. Brand Header */}
          <div className={styles.brandHeaderRow}>
            <div className={styles.brandLogoGroup}>
              <div className={styles.logoIconWrap} aria-hidden="true">
                <img src="/logo-mark.png" alt="NexLab Logo" style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
              </div>
              <div className={styles.brandLogoText}>
                <span className={styles.brandName}>NexLab</span>
                <span className={styles.brandTagline}>Learn · Experiment · Grow</span>
              </div>
            </div>

            <div className={styles.audiencePill}>
              <div className={styles.audienceIconBox}>
                <GraduationCap size={13} />
              </div>
              <span>For Students, Educators &amp; Institutions</span>
            </div>
          </div>

          {/* 2. Hero Headings */}
          <div className={styles.heroContent}>
            <h1 className={styles.heroTitle}>
              Practice Today<br />
              <span className={styles.heroTitleGradient}>Build Tomorrow</span>
            </h1>
            <p className={styles.heroSubtitle}>
              A modern virtual lab platform to practice, experiment and master real-world concepts — anytime, anywhere.
            </p>

            {/* 3. 4 Feature Pills Row */}
            <div className={styles.featuresRow}>
              <div className={styles.featureCard}>
                <div className={styles.featureIconBox} style={{ background: '#f5f3ff', color: '#7c3aed' }}>
                  <Code2 size={16} />
                </div>
                <span className={styles.featureTitle}>Interactive<br />Coding Labs</span>
              </div>

              <div className={styles.featureCard}>
                <div className={styles.featureIconBox} style={{ background: '#fdf2f8', color: '#db2777' }}>
                  <FlaskConical size={16} />
                </div>
                <span className={styles.featureTitle}>Hands-on<br />Experiments</span>
              </div>

              <div className={styles.featureCard}>
                <div className={styles.featureIconBox} style={{ background: '#f5f3ff', color: '#7c3aed' }}>
                  <BarChart3 size={16} />
                </div>
                <span className={styles.featureTitle}>Track Your<br />Progress</span>
              </div>

              <div className={styles.featureCard}>
                <div className={styles.featureIconBox} style={{ background: '#f5f3ff', color: '#9333ea' }}>
                  <Users size={16} />
                </div>
                <span className={styles.featureTitle}>Learn<br />Collaboratively</span>
              </div>
            </div>
          </div>

          {/* 4. 3D Stage Section with Overlapping Motion Site Animations */}
          <div className={styles.laptopStage}>
            <div className={styles.stageImageWrap}>
              <Image
                src="/login/laptop_stage.png"
                alt="NexLab 3D Laptop Laboratory Workspace"
                fill
                style={{ objectFit: 'contain' }}
                priority
              />

              {/* Overlapping Motion: Cursive Annotation on Left */}
              <div className={styles.plantAnnotation}>
                <span className={styles.cursiveText}>Code<br />Experiment<br />Improve</span>
                <svg className={styles.cursiveArrow} viewBox="0 0 40 24" fill="none" stroke="currentColor">
                  <path d="M 4 4 C 16 22, 28 20, 36 12" strokeWidth="2.5" strokeLinecap="round" />
                  <polygon points="32,7 38,11 36,18" fill="currentColor" />
                </svg>
              </div>

              {/* Overlapping Motion: Live Lab Active Status Pill */}
              <div className={styles.compilerStatusPill}>
                <span className={styles.pulseDotGreen} />
                <span className={styles.compilerPillText}>Live Lab Session · Active</span>
              </div>

              {/* Overlapping Motion: Floating Glass Badge on Right */}
              <div className={styles.floatingGlassBadge}>
                <div className={styles.badgeSparkleRow}>
                  <span className={styles.badgeSub}>Small</span>
                  <span className={styles.sparkleDot} />
                </div>
                <div className={styles.badgeAccentRow}>
                  <span className={styles.badgeAccent}>Experiments</span>
                </div>
                <div className={styles.badgeFuturesRow}>
                  <span className={styles.badgeFutures}>Big Futures</span>
                  <span className={styles.badgeArrow}>↗</span>
                </div>
              </div>

              {/* Overlapping Motion: XP Score Reward Chip */}
              <div className={styles.xpRewardBadge}>
                <span className={styles.xpCheckIcon}>✓</span>
                <span className={styles.xpText}>Passed 100/100</span>
                <span className={styles.xpBonus}>+40 XP</span>
              </div>
            </div>
          </div>

          {/* 5. Bottom Metrics Stats Bar — show live scale counters once production-scale (>=100 learners), otherwise clean platform capability highlights */}
          <div className={styles.statsRow}>
            {(platformStats?.active_students ?? 0) >= 100 ? (
              <>
                <div className={styles.statItem}>
                  <span className={styles.statValue}>{statValue(platformStats?.active_students)}</span>
                  <span className={styles.statLabel}>Active Students</span>
                </div>
                <div className={styles.statDivider} />
                {(platformStats?.experiments ?? 0) > 0 && (
                  <>
                    <div className={styles.statItem}>
                      <span className={styles.statValue}>{statValue(platformStats?.experiments)}</span>
                      <span className={styles.statLabel}>Experiments</span>
                    </div>
                    <div className={styles.statDivider} />
                  </>
                )}
                {(platformStats?.institutions ?? 0) > 0 && (
                  <>
                    <div className={styles.statItem}>
                      <span className={styles.statValue}>{statValue(platformStats?.institutions)}</span>
                      <span className={styles.statLabel}>Institutions</span>
                    </div>
                    <div className={styles.statDivider} />
                  </>
                )}
              </>
            ) : (
              <>
                <div className={styles.statItem}>
                  <span className={styles.statValue}>13+</span>
                  <span className={styles.statLabel}>Languages &amp; Sandboxes</span>
                </div>
                <div className={styles.statDivider} />
                <div className={styles.statItem}>
                  <span className={styles.statValue}>Live</span>
                  <span className={styles.statLabel}>Proctored Lab Sessions</span>
                </div>
                <div className={styles.statDivider} />
              </>
            )}
            <div className={styles.statItem}>
              <span className={styles.statValue}>AI</span>
              <span className={styles.statLabel}>Guided Code Mastery</span>
            </div>
          </div>
        </div>

        {/* ═════════════════════════════════════════════════════════════════════
            RIGHT AUTHENTICATION FORM PANE
            ═════════════════════════════════════════════════════════════════════ */}
        <div className={styles.formPane}>
          {/* Mobile Brand Header (visible when left visualPane hides <=1080px) */}
          <div className={styles.mobileBrandHeader}>
            <img src="/logo-full.png" alt="NexLab" style={{ height: 32, width: 'auto', display: 'block', objectFit: 'contain' }} />
          </div>
          {/* Form Header */}
          <div className={styles.formHeader}>
            <h2 className={styles.formTitle}>Welcome back</h2>
            <p className={styles.formDesc}>Sign in to continue your learning journey.</p>
          </div>

          {/* Login Form */}
          <form className={styles.loginForm} onSubmit={handleSubmit} method="post" action="/login" noValidate>
            {/* Email Field */}
            <div className={styles.formGroup}>
              <label className={styles.inputLabel} htmlFor="login-email">Email</label>
              <div className={styles.inputWrapper}>
                <span className={styles.inputIcon}>
                  <Mail size={16} />
                </span>
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  className={styles.textInput}
                  placeholder="student@nexlab.demo"
                  autoComplete="username"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
            </div>

            {/* Password Field */}
            <div className={styles.formGroup}>
              <label className={styles.inputLabel} htmlFor="login-password">Password</label>
              <div className={styles.inputWrapper}>
                <span className={styles.inputIcon}>
                  <Lock size={16} />
                </span>
                <input
                  id="login-password"
                  name="password"
                  type={showPw ? 'text' : 'password'}
                  className={styles.textInput}
                  placeholder="••••••••"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className={styles.pwToggleBtn}
                  onClick={() => setShowPw(v => !v)}
                  aria-label={showPw ? 'Hide password' : 'Show password'}
                >
                  {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            {/* Remember Me & Forgot Password */}
            <div className={styles.formMetaRow}>
              <label className={styles.rememberMeLabel}>
                <input
                  type="checkbox"
                  className={styles.rememberCheckbox}
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                />
                <span>Remember me</span>
              </label>

              <button
                type="button"
                onClick={() => {
                  setResetEmail(email.trim());
                  setResetStep('email');
                  setResetOtp('');
                  setResetNewPw('');
                  setResetConfirmPw('');
                  setShowResetPw(false);
                  setResetError(null);
                  setResetSuccess(null);
                  setForgotOpen(true);
                }}
                className={styles.forgotPwLink}
                style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer' }}
              >
                Forgot password?
              </button>
            </div>

            {mfaRequired && (
              <div className={styles.formGroup}>
                <label className={styles.inputLabel} htmlFor="login-totp">
                  Authenticator 6-Digit Code
                </label>
                <div className={styles.inputWrapper}>
                  <span className={styles.inputIcon}>
                    <KeyRound size={16} />
                  </span>
                  <input
                    id="login-totp"
                    name="totp_code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    className={styles.textInput}
                    placeholder="000000"
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    style={{ letterSpacing: '0.25em', fontFamily: 'monospace' }}
                    autoFocus
                    required
                  />
                </div>
                <p style={{ fontSize: 12, color: '#64748b', margin: '6px 0 0' }}>
                  Enter the 6-digit verification code from your authenticator app to finish signing in.
                </p>
              </div>
            )}

            {/* Error Message */}
            {error && (
              <div className={styles.errorAlert}>
                <AlertCircle size={16} />
                <span>{error}</span>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              id="signInBtn"
              className={styles.signInBtn}
              disabled={loading}
            >
              {loading ? (
                <>
                  <Loader2 size={16} className="animate-spin" />
                  <span>Signing in…</span>
                </>
              ) : (
                <>
                  <span>{mfaRequired ? 'Verify & Sign In' : 'Sign In'}</span>
                  <ArrowRight size={16} />
                </>
              )}
            </button>
          </form>

          {/* Sign Up Links */}
          <div className={styles.signupLinksWrap}>
            <p className={styles.signupLinkText}>
              New to NexLab?{' '}
              <Link href="/register" className={styles.signupLinkAccent}>
                Create account →
              </Link>
            </p>
            <p className={styles.signupLinkText}>
              Registering an institution?{' '}
              <Link href="/register?type=institution" className={styles.signupLinkAccent}>
                Register institution →
              </Link>
            </p>
          </div>

          {forgotOpen && (
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="forgot-pw-title"
              style={{
                position: 'fixed',
                inset: 0,
                zIndex: 1000,
                background: 'rgba(30, 22, 51, 0.42)',
                backdropFilter: 'blur(6px)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                padding: 16,
              }}
              onClick={() => setForgotOpen(false)}
            >
              <div
                style={{
                  width: '100%',
                  maxWidth: 440,
                  background: '#ffffff',
                  borderRadius: 20,
                  border: '1px solid #e6e1f2',
                  boxShadow: '0 24px 70px -15px rgba(124, 58, 237, 0.22)',
                  padding: '26px 26px 24px',
                  color: '#1e1633',
                }}
                onClick={(e) => e.stopPropagation()}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ width: 34, height: 34, borderRadius: 10, background: '#f5f3ff', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <KeyRound size={17} />
                    </div>
                    <h3 id="forgot-pw-title" style={{ margin: 0, fontSize: 17, fontWeight: 700, color: '#1e1633' }}>
                      {resetStep === 'done' ? 'Password updated' : resetStep === 'otp' ? 'Enter reset code' : 'Reset your password'}
                    </h3>
                  </div>
                  <button
                    type="button"
                    aria-label="Close"
                    onClick={() => setForgotOpen(false)}
                    style={{ background: 'none', border: 'none', color: '#645d78', cursor: 'pointer', padding: 4 }}
                  >
                    <X size={18} />
                  </button>
                </div>

                {resetStep === 'email' && (
                  <>
                    <p style={{ margin: '0 0 16px', fontSize: 13, color: '#645d78', lineHeight: 1.5 }}>
                      Enter your account email. We&apos;ll send a 6-digit verification code to reset your password (and notify your administrator as backup).
                    </p>
                    <form
                      onSubmit={async (ev) => {
                        ev.preventDefault();
                        const trimmed = resetEmail.trim();
                        if (!trimmed) {
                          setResetError('Please enter your email address.');
                          return;
                        }
                        setResetSending(true);
                        setResetError(null);
                        setResetSuccess(null);
                        try {
                          const res = await authService.requestPasswordReset(trimmed);
                          setResetSuccess(res.message);
                          if (res.otp_sent) {
                            setResetStep('otp');
                          }
                        } catch (err: unknown) {
                          const msg =
                            (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
                            'Could not submit password reset request. Please try again.';
                          setResetError(msg);
                        } finally {
                          setResetSending(false);
                        }
                      }}
                      style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
                    >
                      <div>
                        <label htmlFor="reset-email" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#201b2e', marginBottom: 6 }}>
                          Account email <span style={{ color: '#dc2626' }}>*</span>
                        </label>
                        <input
                          id="reset-email"
                          type="email"
                          value={resetEmail}
                          onChange={(e) => setResetEmail(e.target.value)}
                          placeholder="you@example.com"
                          autoFocus
                          required
                          style={{
                            width: '100%',
                            padding: '10px 13px',
                            borderRadius: 10,
                            border: '1px solid #ddd6ee',
                            background: '#faf9fc',
                            fontSize: 14,
                            boxSizing: 'border-box',
                          }}
                        />
                      </div>

                      {resetError && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px', borderRadius: 10, background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: 12.5 }}>
                          <AlertCircle size={15} />
                          <span>{resetError}</span>
                        </div>
                      )}

                      {resetSuccess && (
                        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8, padding: '10px 12px', borderRadius: 10, background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#047857', fontSize: 12.5, lineHeight: 1.45 }}>
                          <CheckCircle2 size={15} style={{ flexShrink: 0, marginTop: 2 }} />
                          <span>{resetSuccess}</span>
                        </div>
                      )}

                      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                        <button
                          type="button"
                          onClick={() => setForgotOpen(false)}
                          style={{ padding: '9px 14px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#fff', color: '#4c4560', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={resetSending}
                          style={{ padding: '9px 18px', borderRadius: 10, border: 'none', background: 'linear-gradient(135deg, #7c3aed, #9333ea)', color: '#fff', fontSize: 13, fontWeight: 600, cursor: resetSending ? 'not-allowed' : 'pointer', display: 'inline-flex', alignItems: 'center', gap: 6 }}
                        >
                          {resetSending && <Loader2 size={14} className="animate-spin" />}
                          <span>{resetSending ? 'Sending…' : 'Send reset code'}</span>
                        </button>
                      </div>
                    </form>
                  </>
                )}

                {resetStep === 'otp' && (
                  <form
                    onSubmit={async (ev) => {
                      ev.preventDefault();
                      setResetError(null);
                      if (resetOtp.length !== 6) {
                        setResetError('Enter the 6-digit verification code sent to your email.');
                        return;
                      }
                      if (resetNewPw.length < 8 || !/[A-Z]/.test(resetNewPw) || !/[a-z]/.test(resetNewPw) || !/\d/.test(resetNewPw)) {
                        setResetError('Password must be 8+ characters with uppercase, lowercase, and a number.');
                        return;
                      }
                      if (resetNewPw !== resetConfirmPw) {
                        setResetError('Passwords do not match.');
                        return;
                      }
                      setResetSending(true);
                      try {
                        const res = await authService.resetPassword(resetEmail.trim(), resetOtp, resetNewPw);
                        setResetSuccess(res.message);
                        setEmail(resetEmail.trim());
                        setResetStep('done');
                      } catch (err: unknown) {
                        const msg =
                          (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
                          'Could not reset password. Check the code and try again.';
                        setResetError(msg);
                      } finally {
                        setResetSending(false);
                      }
                    }}
                    style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
                  >
                    {resetSuccess && (
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8, padding: '9px 12px', borderRadius: 10, background: '#f5f3ff', border: '1px solid #ddd6fe', color: '#5b21b6', fontSize: 12.5, lineHeight: 1.45 }}>
                        <CheckCircle2 size={15} style={{ flexShrink: 0, marginTop: 2 }} />
                        <span>{resetSuccess}</span>
                      </div>
                    )}

                    <div>
                      <label htmlFor="reset-otp" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#201b2e', marginBottom: 5 }}>
                        6-digit verification code <span style={{ color: '#dc2626' }}>*</span>
                      </label>
                      <input
                        id="reset-otp"
                        inputMode="numeric"
                        maxLength={6}
                        value={resetOtp}
                        onChange={(e) => setResetOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                        placeholder="000000"
                        autoFocus
                        required
                        style={{ width: '100%', padding: '10px 13px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#faf9fc', fontSize: 16, fontWeight: 700, letterSpacing: '0.28em', boxSizing: 'border-box' }}
                      />
                    </div>

                    <div>
                      <label htmlFor="reset-new-pw" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#201b2e', marginBottom: 5 }}>
                        New password <span style={{ color: '#dc2626' }}>*</span>
                      </label>
                      <div style={{ position: 'relative' }}>
                        <input
                          id="reset-new-pw"
                          type={showResetPw ? 'text' : 'password'}
                          value={resetNewPw}
                          onChange={(e) => setResetNewPw(e.target.value)}
                          placeholder="8+ chars, uppercase, lowercase, number"
                          required
                          style={{ width: '100%', padding: '10px 48px 10px 13px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#faf9fc', fontSize: 14, boxSizing: 'border-box' }}
                        />
                        <button
                          type="button"
                          onClick={() => setShowResetPw((s) => !s)}
                          aria-label={showResetPw ? 'Hide password' : 'Show password'}
                          style={{ position: 'absolute', right: 4, top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', color: '#645d78', cursor: 'pointer', minWidth: 44, minHeight: 44, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}
                        >
                          {showResetPw ? <EyeOff size={16} /> : <Eye size={16} />}
                        </button>
                      </div>
                    </div>

                    <div>
                      <label htmlFor="reset-confirm-pw" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#201b2e', marginBottom: 5 }}>
                        Confirm new password <span style={{ color: '#dc2626' }}>*</span>
                      </label>
                      <input
                        id="reset-confirm-pw"
                        type={showResetPw ? 'text' : 'password'}
                        value={resetConfirmPw}
                        onChange={(e) => setResetConfirmPw(e.target.value)}
                        placeholder="Re-enter new password"
                        required
                        style={{ width: '100%', padding: '10px 13px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#faf9fc', fontSize: 14, boxSizing: 'border-box' }}
                      />
                    </div>

                    {resetError && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px', borderRadius: 10, background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: 12.5 }}>
                        <AlertCircle size={15} />
                        <span>{resetError}</span>
                      </div>
                    )}

                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 }}>
                      <button
                        type="button"
                        onClick={() => { setResetStep('email'); setResetError(null); }}
                        style={{ background: 'none', border: 'none', color: '#7c3aed', fontSize: 12.5, fontWeight: 600, cursor: 'pointer', padding: 0 }}
                      >
                        ← Change email
                      </button>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <button
                          type="button"
                          onClick={() => setForgotOpen(false)}
                          style={{ padding: '9px 14px', borderRadius: 10, border: '1px solid #ddd6ee', background: '#fff', color: '#4c4560', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={resetSending || resetOtp.length !== 6 || !resetNewPw || resetNewPw !== resetConfirmPw}
                          style={{ padding: '9px 18px', borderRadius: 10, border: 'none', background: 'linear-gradient(135deg, #7c3aed, #9333ea)', color: '#fff', fontSize: 13, fontWeight: 600, cursor: resetSending ? 'not-allowed' : 'pointer', opacity: (resetSending || resetOtp.length !== 6 || !resetNewPw || resetNewPw !== resetConfirmPw) ? 0.55 : 1, display: 'inline-flex', alignItems: 'center', gap: 6 }}
                        >
                          {resetSending && <Loader2 size={14} className="animate-spin" />}
                          <span>{resetSending ? 'Updating…' : 'Reset password'}</span>
                        </button>
                      </div>
                    </div>
                  </form>
                )}

                {resetStep === 'done' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: '12px 14px', borderRadius: 12, background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#047857', fontSize: 13, lineHeight: 1.5 }}>
                      <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: 1 }} />
                      <span>{resetSuccess || 'Your password has been updated. Sign in with your new password.'}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setForgotOpen(false)}
                      style={{ width: '100%', padding: '10px 16px', borderRadius: 10, border: 'none', background: 'linear-gradient(135deg, #7c3aed, #9333ea)', color: '#fff', fontSize: 13.5, fontWeight: 700, cursor: 'pointer' }}
                    >
                      Back to sign in
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Bottom Security Trust Badge */}
          <div className={styles.trustBadge}>
            <div className={styles.trustIconBox}>
              <ShieldCheck size={18} />
            </div>
            <div>
              <h3 className={styles.trustTitle}>Secure · Reliable · Built for Learners</h3>
              <p className={styles.trustDesc}>Authenticated access with role-scoped permissions and session controls.</p>
            </div>
          </div>
        </div>

      </div>
    </main>
  );
}
