/**
 * Sanitizes image/link URLs for safe use in <img src> and <a href>.
 * Allows relative paths (/...), http(s) URLs, and safe raster data:image/* URIs.
 * Blocks javascript:, vbscript:, data:text/html, and SVG data URIs.
 */
export function safeUrl(raw?: string | null): string {
  if (!raw) return '';
  const trimmed = raw.trim();
  if (!trimmed) return '';
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) return trimmed;
  if (/^data:image\/(png|jpe?g|gif|webp|avif);base64,/i.test(trimmed)) return trimmed;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.toString();
    }
  } catch {
    return '';
  }
  return '';
}
