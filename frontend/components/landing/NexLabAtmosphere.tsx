'use client';

import { useEffect, useRef } from 'react';

interface NexLabAtmosphereProps {
  paused: boolean;
}

type RGB = [number, number, number];

interface SkyStop {
  at: number; // 0..1 scroll progress
  top: RGB;
  mid: RGB;
  horizon: RGB;
  ridge1: RGB;
  ridge2: RGB;
  ridge3: RGB;
  orb: RGB;
  orbX: number; // 0..1
  orbY: number; // 0..1
}

// Cohesive NexLab Light Lavender "Dawn -> Clarity -> Iris -> Calm Pearl" scroll arc
const SKY_STOPS: SkyStop[] = [
  {
    at: 0.0,
    top: [250, 248, 255],
    mid: [239, 232, 255],
    horizon: [249, 236, 252],
    ridge1: [224, 212, 249],
    ridge2: [208, 191, 244],
    ridge3: [190, 169, 238],
    orb: [255, 250, 255],
    orbX: 0.24,
    orbY: 0.26,
  },
  {
    at: 0.22,
    top: [244, 246, 255],
    mid: [232, 227, 255],
    horizon: [246, 239, 255],
    ridge1: [219, 213, 248],
    ridge2: [200, 190, 242],
    ridge3: [181, 167, 234],
    orb: [255, 247, 255],
    orbX: 0.14,
    orbY: 0.34,
  },
  {
    at: 0.44,
    top: [237, 233, 255],
    mid: [224, 214, 255],
    horizon: [246, 232, 252],
    ridge1: [211, 196, 246],
    ridge2: [190, 170, 239],
    ridge3: [167, 142, 228],
    orb: [255, 244, 252],
    orbX: 0.56,
    orbY: 0.22,
  },
  {
    at: 0.66,
    top: [250, 245, 255],
    mid: [239, 229, 255],
    horizon: [252, 234, 246],
    ridge1: [224, 206, 246],
    ridge2: [205, 181, 240],
    ridge3: [184, 155, 231],
    orb: [255, 240, 246],
    orbX: 0.82,
    orbY: 0.28,
  },
  {
    at: 0.86,
    top: [242, 236, 255],
    mid: [228, 216, 255],
    horizon: [244, 234, 255],
    ridge1: [213, 198, 246],
    ridge2: [193, 174, 238],
    ridge3: [169, 146, 226],
    orb: [252, 245, 255],
    orbX: 0.68,
    orbY: 0.42,
  },
  {
    at: 1.0,
    top: [236, 228, 252],
    mid: [223, 210, 250],
    horizon: [237, 226, 253],
    ridge1: [206, 189, 242],
    ridge2: [186, 165, 234],
    ridge3: [161, 136, 220],
    orb: [247, 238, 255],
    orbX: 0.5,
    orbY: 0.52,
  },
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function lerpRgb(a: RGB, b: RGB, t: number): RGB {
  return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
}

function rgbStr(c: RGB, alpha = 1): string {
  return `rgba(${Math.round(c[0])}, ${Math.round(c[1])}, ${Math.round(c[2])}, ${alpha})`;
}

function sampleSky(p: number): SkyStop {
  const clamped = Math.max(0, Math.min(1, p));
  let a = SKY_STOPS[0];
  let b = SKY_STOPS[SKY_STOPS.length - 1];
  for (let i = 0; i < SKY_STOPS.length - 1; i++) {
    if (clamped >= SKY_STOPS[i].at && clamped <= SKY_STOPS[i + 1].at) {
      a = SKY_STOPS[i];
      b = SKY_STOPS[i + 1];
      break;
    }
  }
  const span = Math.max(0.0001, b.at - a.at);
  const t = Math.max(0, Math.min(1, (clamped - a.at) / span));
  const eased = t * t * (3 - 2 * t);
  return {
    at: clamped,
    top: lerpRgb(a.top, b.top, eased),
    mid: lerpRgb(a.mid, b.mid, eased),
    horizon: lerpRgb(a.horizon, b.horizon, eased),
    ridge1: lerpRgb(a.ridge1, b.ridge1, eased),
    ridge2: lerpRgb(a.ridge2, b.ridge2, eased),
    ridge3: lerpRgb(a.ridge3, b.ridge3, eased),
    orb: lerpRgb(a.orb, b.orb, eased),
    orbX: lerp(a.orbX, b.orbX, eased),
    orbY: lerp(a.orbY, b.orbY, eased),
  };
}

function drawRidge(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  baseY: number,
  amp: number,
  freq: number,
  phase: number,
  color: string
) {
  ctx.beginPath();
  ctx.moveTo(0, h);
  const steps = 42;
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const x = u * w;
    const wave =
      Math.sin(u * Math.PI * freq + phase) * amp +
      Math.sin(u * Math.PI * (freq * 1.9) + phase * 1.4) * (amp * 0.34);
    ctx.lineTo(x, baseY + wave);
  }
  ctx.lineTo(w, h);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
}

export function NexLabAtmosphere({ paused }: NexLabAtmosphereProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const pausedRef = useRef(paused);

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d', { alpha: false });
    if (!ctx) return;

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let w = 0;
    let h = 0;
    let dpr = 1;
    let rafId = 0;
    let targetP = 0;
    let smoothP = 0;
    let maxScroll = 1;
    let clock = 0;
    let lastTs = performance.now();

    // Deterministic gentle violet dust motes
    const motes = Array.from({ length: 22 }, (_, i) => ({
      x: ((i * 73) % 100) / 100,
      y: ((i * 41 + 17) % 100) / 100,
      r: 1.2 + (i % 4) * 0.65,
      spd: 0.008 + (i % 5) * 0.004,
      phase: i * 1.3,
    }));

    const measureScroll = () => {
      maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      targetP = Math.max(0, Math.min(1, window.scrollY / maxScroll));
    };

    const measureSize = (force = false) => {
      const nextDpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const nextW = window.innerWidth;
      const nextH = window.innerHeight;
      measureScroll();

      // Reassigning canvas.width/height clears the buffer immediately; only do it on real viewport changes
      // and redraw synchronously right after so the canvas is never blank for even one frame.
      if (
        !force &&
        Math.abs(nextW - w) <= 1 &&
        Math.abs(nextH - h) <= 1 &&
        Math.abs(nextDpr - dpr) < 0.01
      ) {
        return;
      }

      dpr = nextDpr;
      w = nextW;
      h = nextH;
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      renderFrame(smoothP, clock);
    };

    const renderFrame = (p: number, timeSec: number) => {
      if (w <= 0 || h <= 0) return;
      const s = sampleSky(p);

      // 1. Painterly sky gradient
      const sky = ctx.createLinearGradient(0, 0, 0, h);
      sky.addColorStop(0, rgbStr(s.top));
      sky.addColorStop(0.56, rgbStr(s.mid));
      sky.addColorStop(1, rgbStr(s.horizon));
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, w, h);

      // 2. Arcing luminous celestial halo (lavender pearl motif)
      const ox = s.orbX * w;
      const oy = s.orbY * h;
      const haloR = Math.max(220, Math.min(w, h) * 0.42);
      const halo = ctx.createRadialGradient(ox, oy, 8, ox, oy, haloR);
      halo.addColorStop(0, rgbStr(s.orb, 0.95));
      halo.addColorStop(0.18, 'rgba(233, 213, 255, 0.52)');
      halo.addColorStop(0.45, 'rgba(196, 181, 253, 0.16)');
      halo.addColorStop(1, 'rgba(196, 181, 253, 0)');
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, w, h);

      // Crisp inner pearl disc
      ctx.beginPath();
      ctx.arc(ox, oy, Math.max(30, Math.min(w, h) * 0.055), 0, Math.PI * 2);
      ctx.fillStyle = rgbStr(s.orb, 0.72);
      ctx.fill();

      // 3. Wispy horizontal mist ribbons drifting smoothly with scroll & time
      ctx.fillStyle = 'rgba(255, 255, 255, 0.4)';
      for (let i = 0; i < 3; i++) {
        const bandY = h * (0.28 + i * 0.16) + Math.sin(timeSec * 0.25 + i * 2) * 8;
        const bandW = w * (0.34 + (i % 2) * 0.14);
        const shift = ((timeSec * (8 + i * 3) + p * 220 * (i % 2 === 0 ? 1 : -1)) % (w + bandW)) - bandW * 0.5;
        ctx.beginPath();
        ctx.ellipse(shift + w * 0.2, bandY, bandW * 0.5, 5 + i * 2, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // 4. Three layered parallax wave-ridge silhouettes
      const drift = p * 2.4 + timeSec * 0.035;
      drawRidge(ctx, w, h, h * 0.77 - p * 24, 34, 1.35, drift * 0.55, rgbStr(s.ridge1, 0.42));
      drawRidge(ctx, w, h, h * 0.84 - p * 12, 28, 1.65, drift * 0.9 + 1.4, rgbStr(s.ridge2, 0.36));
      drawRidge(ctx, w, h, h * 0.91, 22, 2.0, drift * 1.25 + 2.8, rgbStr(s.ridge3, 0.26));

      // 5. Quiet drifting atmospheric violet motes
      for (let i = 0; i < motes.length; i++) {
        const m = motes[i];
        const mx = ((m.x + Math.sin(timeSec * m.spd * 22 + m.phase) * 0.02 + 1) % 1) * w;
        const my = ((m.y - timeSec * m.spd * 0.6 - p * 0.12 + 2) % 1) * h;
        const alpha = 0.14 + 0.16 * Math.sin(timeSec * 1.4 + m.phase);
        ctx.beginPath();
        ctx.arc(mx, my, m.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(124, 58, 237, ${alpha.toFixed(3)})`;
        ctx.fill();
      }
    };

    const onScroll = () => {
      targetP = Math.max(0, Math.min(1, window.scrollY / maxScroll));
      if (reduced || pausedRef.current) {
        smoothP = targetP;
        renderFrame(smoothP, clock);
      }
    };

    const onResize = () => {
      measureSize(false);
    };

    const loop = (now: number) => {
      const dt = Math.min(0.05, Math.max(0, (now - lastTs) / 1000));
      lastTs = now;
      const isVisible = document.visibilityState === 'visible';
      const isPaused = pausedRef.current || reduced;

      if (!isPaused && isVisible) {
        clock += dt;
      }

      const prevP = smoothP;
      smoothP += (targetP - smoothP) * (reduced ? 1 : 0.12);
      const scrollMoved = Math.abs(smoothP - prevP) > 0.00015 || Math.abs(targetP - smoothP) > 0.00015;

      // Avoid redundant full-canvas repaints while paused and idle
      if (isVisible && (!isPaused || scrollMoved)) {
        renderFrame(smoothP, clock);
      }
      if (!reduced) {
        rafId = requestAnimationFrame(loop);
      }
    };

    measureScroll();
    smoothP = targetP;
    measureSize(true);

    // ResizeObserver updates scroll range ONLY — never touches canvas dimensions
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measureScroll) : null;
    ro?.observe(document.documentElement);

    window.addEventListener('resize', onResize, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });

    if (!reduced) {
      rafId = requestAnimationFrame(loop);
    }

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      ro?.disconnect();
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll);
    };
  }, []);

  return (
    <div
      aria-hidden="true"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 0,
        pointerEvents: 'none',
        overflow: 'hidden',
        backgroundColor: '#f5eeff',
        transform: 'translateZ(0)',
        backfaceVisibility: 'hidden',
      }}
    >
      <canvas
        ref={canvasRef}
        style={{
          display: 'block',
          width: '100%',
          height: '100%',
          transform: 'translateZ(0)',
          backfaceVisibility: 'hidden',
        }}
      />
    </div>
  );
}
