'use client';

import { useEffect, useRef, useState } from 'react';

/**
 * Format a millisecond duration as mm:ss (or hh:mm:ss when >= 1 hour).
 * Never returns negative — clamps to 00:00.
 */
export function formatHMS(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '00:00';
  const totalSec = Math.floor(ms / 1000);
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export interface Countdown {
  remainingMs: number;
  label: string;       // mm:ss or hh:mm:ss
  /** True only once a valid target exists AND the time (plus optional grace window) is up. */
  expired: boolean;
  warn: boolean;       // 0 < remaining < 5 min
  /** True when the main timer hit 00:00 and the attempt is currently in its grace window. */
  inGrace: boolean;
  graceRemainingMs: number;
  graceLabel: string;
  /** A usable target has been supplied. */
  ready: boolean;
}

/**
 * Live countdown to `targetIso` (an ISO-8601 string, e.g. a server `expires_at`),
 * with optional `graceSeconds` after `targetIso` before `expired` flips true.
 */
export function useServerCountdown(
  targetIso: string | null | undefined,
  serverNowIso?: string | null,
  graceSeconds = 0,
): Countdown {
  const computeOffset = (iso?: string | null): number => {
    if (!iso) return 0;
    const serverMs = new Date(iso).getTime();
    return Number.isNaN(serverMs) ? 0 : serverMs - Date.now();
  };

  const offsetRef = useRef<number>(computeOffset(serverNowIso));
  const graceMs = Math.max(0, Math.floor((graceSeconds || 0) * 1000));

  useEffect(() => {
    if (serverNowIso) {
      const serverMs = new Date(serverNowIso).getTime();
      if (!Number.isNaN(serverMs)) offsetRef.current = serverMs - Date.now();
    }
  }, [serverNowIso, targetIso]);

  const compute = (): number => {
    if (!targetIso) return 0;
    const target = new Date(targetIso).getTime();
    if (Number.isNaN(target)) return 0;
    return target - (Date.now() + offsetRef.current);
  };

  const [remainingMs, setRemainingMs] = useState<number>(() => compute());
  const [armedFor, setArmedFor] = useState<string | null>(null);

  useEffect(() => {
    if (serverNowIso) {
      offsetRef.current = computeOffset(serverNowIso);
    }
    setRemainingMs(compute());
    setArmedFor(targetIso ?? null);
    if (!targetIso) return;
    const timer = setInterval(() => {
      const r = compute();
      setRemainingMs(r);
      if (r <= -graceMs) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetIso, serverNowIso, graceMs]);

  const ready = !!targetIso
    && armedFor === targetIso
    && !Number.isNaN(new Date(targetIso).getTime());

  const inGrace = ready && graceMs > 0 && remainingMs <= 0 && remainingMs > -graceMs;
  const graceRemainingMs = inGrace ? Math.max(0, graceMs + remainingMs) : 0;

  return {
    remainingMs: Math.max(0, remainingMs),
    label: formatHMS(remainingMs),
    expired: ready && remainingMs <= -graceMs,
    warn: remainingMs > 0 && remainingMs < 5 * 60 * 1000,
    inGrace,
    graceRemainingMs,
    graceLabel: formatHMS(graceRemainingMs),
    ready,
  };
}
