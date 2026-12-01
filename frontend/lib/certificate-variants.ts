export type CertificateVariantKey =
  | 'executive_parchment'
  | 'obsidian_sovereign'
  | 'academic_royal'
  | 'minimalist_swiss';

export interface CertificateVariantMeta {
  key: CertificateVariantKey;
  label: string;
  tagline: string;
  sheetBg: string;
  outerBorder: string;
  innerBorder: string;
  innerBg: string;
  textPrimary: string;
  textMuted: string;
  accent: string;
  gold: string;
  sealBg: string;
  sealBorder: string;
  sealText: string;
  badgeBg: string;
  badgeText: string;
  badgeBorder: string;
  divider: string;
  isDark: boolean;
}

export const CERTIFICATE_VARIANTS: Record<CertificateVariantKey, CertificateVariantMeta> = {
  executive_parchment: {
    key: 'executive_parchment',
    label: 'Executive Parchment',
    tagline: 'Classic cream parchment with navy & brushed gold seal',
    sheetBg: '#fdfcf8',
    outerBorder: '#0f172a',
    innerBorder: '#c29b40',
    innerBg:
      'radial-gradient(circle at top right, rgba(194,155,64,0.10), transparent 44%), radial-gradient(circle at bottom left, rgba(49,46,129,0.06), transparent 48%), #fdfcf8',
    textPrimary: '#0f172a',
    textMuted: '#475569',
    accent: '#5b21b6',
    gold: '#a16207',
    sealBg: 'linear-gradient(145deg, #fffbeb 0%, #fef3c7 100%)',
    sealBorder: '#c29b40',
    sealText: '#92400e',
    badgeBg: 'rgba(49, 46, 129, 0.08)',
    badgeText: '#5b21b6',
    badgeBorder: 'rgba(49, 46, 129, 0.22)',
    divider: '#e2e8f0',
    isDark: false,
  },
  obsidian_sovereign: {
    key: 'obsidian_sovereign',
    label: 'Obsidian Sovereign',
    tagline: 'Executive dark slate with champagne gold framing',
    sheetBg: '#0f172a',
    outerBorder: '#d4af37',
    innerBorder: 'rgba(212, 175, 55, 0.55)',
    innerBg:
      'radial-gradient(circle at top right, rgba(212,175,55,0.16), transparent 44%), radial-gradient(circle at bottom left, rgba(124, 58, 237,0.14), transparent 48%), #0f172a',
    textPrimary: '#f8fafc',
    textMuted: '#cbd5e1',
    accent: '#f3d87c',
    gold: '#d4af37',
    sealBg: 'linear-gradient(145deg, #1e293b 0%, #0f172a 100%)',
    sealBorder: '#d4af37',
    sealText: '#f3d87c',
    badgeBg: 'rgba(212, 175, 55, 0.14)',
    badgeText: '#f3d87c',
    badgeBorder: 'rgba(212, 175, 55, 0.42)',
    divider: 'rgba(148, 163, 184, 0.25)',
    isDark: true,
  },
  academic_royal: {
    key: 'academic_royal',
    label: 'Academic Royal',
    tagline: 'University-grade ivory & royal cobalt double border',
    sheetBg: '#ffffff',
    outerBorder: '#1e3a8a',
    innerBorder: '#3b82f6',
    innerBg:
      'radial-gradient(circle at top left, rgba(30,58,138,0.08), transparent 42%), radial-gradient(circle at bottom right, rgba(79,70,229,0.06), transparent 45%), #ffffff',
    textPrimary: '#0f172a',
    textMuted: '#475569',
    accent: '#1e3a8a',
    gold: '#2563eb',
    sealBg: 'linear-gradient(145deg, #eff6ff 0%, #dbeafe 100%)',
    sealBorder: '#1d4ed8',
    sealText: '#1e40af',
    badgeBg: '#eff6ff',
    badgeText: '#1e3a8a',
    badgeBorder: '#bfdbfe',
    divider: '#dbeafe',
    isDark: false,
  },
  minimalist_swiss: {
    key: 'minimalist_swiss',
    label: 'Minimalist Swiss',
    tagline: 'Crisp editorial grid with precision indigo hairline',
    sheetBg: '#ffffff',
    outerBorder: '#e2e8f0',
    innerBorder: '#09090b',
    innerBg: '#ffffff',
    textPrimary: '#09090b',
    textMuted: '#52525b',
    accent: '#7c3aed',
    gold: '#7c3aed',
    sealBg: '#f4f4f5',
    sealBorder: '#18181b',
    sealText: '#18181b',
    badgeBg: '#f4f4f5',
    badgeText: '#18181b',
    badgeBorder: '#d4d4d8',
    divider: '#e4e4e7',
    isDark: false,
  },
};

export const CERTIFICATE_VARIANT_LIST: CertificateVariantMeta[] = [
  CERTIFICATE_VARIANTS.executive_parchment,
  CERTIFICATE_VARIANTS.obsidian_sovereign,
  CERTIFICATE_VARIANTS.academic_royal,
  CERTIFICATE_VARIANTS.minimalist_swiss,
];

export function resolveCertificateVariant(raw?: string | null): CertificateVariantMeta {
  const key = (raw || 'executive_parchment').trim().toLowerCase() as CertificateVariantKey;
  return CERTIFICATE_VARIANTS[key] ?? CERTIFICATE_VARIANTS.executive_parchment;
}
