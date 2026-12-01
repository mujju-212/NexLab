'use client';

import React from 'react';

export interface NexLabLogoProps {
  /** When true, renders only the ribbon icon mark (/logo-mark.png). */
  collapsed?: boolean;
  /** Controls logo height scale. */
  size?: 'sm' | 'md' | 'lg';
  /** When false, renders the ribbon icon mark without the wordmark. */
  showWordmark?: boolean;
  /** Light variant for dark surfaces. */
  variant?: 'default' | 'light';
  className?: string;
}

const SIZE_MAP = {
  sm: { fullHeight: 26, markHeight: 26 },
  md: { fullHeight: 30, markHeight: 30 },
  lg: { fullHeight: 36, markHeight: 36 },
} as const;

/**
 * Canonical NexLab brand logo using the tightly-cropped, transparent
 * /logo-full.png (ribbon + NexLab wordmark) and /logo-mark.png (ribbon mark)
 * derived directly from the original /logo.png asset.
 */
export function NexLabLogo({
  collapsed = false,
  size = 'md',
  showWordmark,
  variant = 'default',
  className,
}: NexLabLogoProps) {
  const dims = SIZE_MAP[size];
  const useMarkOnly = collapsed || showWordmark === false;

  return (
    <span
      className={className}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        lineHeight: 1,
        userSelect: 'none',
        flexShrink: 0,
      }}
    >
      <img
        src={useMarkOnly ? '/logo-mark.png' : '/logo-full.png'}
        alt="NexLab"
        style={{
          height: useMarkOnly ? dims.markHeight : dims.fullHeight,
          width: 'auto',
          objectFit: 'contain',
          display: 'block',
          filter: variant === 'light' && !useMarkOnly ? 'brightness(0) invert(1)' : undefined,
        }}
      />
    </span>
  );
}

export default NexLabLogo;
