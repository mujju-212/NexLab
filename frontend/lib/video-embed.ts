/**
 * video-embed.ts — Shared video URL normalizer for Content Studio editor,
 * Student View preview, and Student Pre-Lab viewer.
 *
 * Converts standard YouTube / Vimeo watch URLs into embeddable iframe URLs,
 * detects direct HTML5 video URLs (.mp4, .webm, .ogg, uploaded media),
 * and rejects unsafe schemes (javascript:, data:, etc.).
 */

export type VideoEmbedKind = 'iframe' | 'video' | 'invalid';
export type VideoProvider = 'youtube' | 'vimeo' | 'direct' | 'embed';

export interface ParsedVideoUrl {
  kind: VideoEmbedKind;
  src: string;
  provider?: VideoProvider;
  error?: string;
}

const DIRECT_VIDEO_EXT_RE = /\.(mp4|webm|ogg)(\?.*|#.*)?$/i;

export function isSafeMediaUrl(value: string): string {
  const url = (value || '').trim();
  if (!url) return '';
  // Reject control characters (ASCII 0x00-0x1F and 0x7F)
  if (/[\u0000-\u001f\u007f]/.test(url)) return '';
  // Reject backslash or percent-encoded traversal/backslash sequences
  const lower = url.toLowerCase();
  if (url.includes('\\') || lower.includes('%2e%2e') || lower.includes('%5c')) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.startsWith('/\\') && !url.split('/').includes('..')) {
    return url;
  }
  return /^https?:\/\//i.test(url) ? url : '';
}

export function parseVideoUrl(rawUrl: string): ParsedVideoUrl {
  const cleaned = isSafeMediaUrl(rawUrl);
  if (!cleaned) {
    return {
      kind: 'invalid',
      src: '',
      error: rawUrl?.trim() ? 'Enter a valid http(s) URL or upload a video file.' : undefined,
    };
  }

  // Relative uploaded video (e.g. /api/instructor/experiments/<id>/content/media/<file>.mp4)
  if (cleaned.startsWith('/')) {
    if (DIRECT_VIDEO_EXT_RE.test(cleaned)) {
      return { kind: 'video', src: cleaned, provider: 'direct' };
    }
    return { kind: 'iframe', src: cleaned, provider: 'embed' };
  }

  let parsed: URL;
  try {
    parsed = new URL(cleaned);
  } catch {
    return { kind: 'invalid', src: '', error: 'Malformed video URL.' };
  }

  const host = parsed.hostname.toLowerCase().replace(/^www\./, '');
  const pathParts = parsed.pathname.split('/').filter(Boolean);

  // Direct HTML5 video files
  if (DIRECT_VIDEO_EXT_RE.test(parsed.pathname)) {
    return { kind: 'video', src: cleaned, provider: 'direct' };
  }

  // YouTube: youtube.com/watch?v=ID, youtu.be/ID, youtube.com/shorts/ID, youtube.com/embed/ID
  if (host === 'youtu.be' && pathParts[0]) {
    const id = pathParts[0].replace(/[^a-zA-Z0-9_-]/g, '');
    if (id) {
      return {
        kind: 'iframe',
        src: `https://www.youtube.com/embed/${id}`,
        provider: 'youtube',
      };
    }
  }

  if (host === 'youtube.com' || host === 'm.youtube.com' || host === 'youtube-nocookie.com') {
    let videoId = '';
    if (pathParts[0] === 'watch') {
      videoId = (parsed.searchParams.get('v') || '').replace(/[^a-zA-Z0-9_-]/g, '');
    } else if ((pathParts[0] === 'embed' || pathParts[0] === 'shorts' || pathParts[0] === 'live') && pathParts[1]) {
      videoId = pathParts[1].replace(/[^a-zA-Z0-9_-]/g, '');
    }
    if (videoId) {
      return {
        kind: 'iframe',
        src: `https://www.youtube.com/embed/${videoId}`,
        provider: 'youtube',
      };
    }
  }

  // Vimeo: vimeo.com/<id> or player.vimeo.com/video/<id>
  if (host === 'vimeo.com' && pathParts[0] && /^\d+$/.test(pathParts[0])) {
    return {
      kind: 'iframe',
      src: `https://player.vimeo.com/video/${pathParts[0]}`,
      provider: 'vimeo',
    };
  }
  if (host === 'player.vimeo.com' && pathParts[0] === 'video' && pathParts[1] && /^\d+$/.test(pathParts[1])) {
    return {
      kind: 'iframe',
      src: `https://player.vimeo.com/video/${pathParts[1]}`,
      provider: 'vimeo',
    };
  }

  // Generic safe http(s) embed URL (e.g. Loom, Panopto, Drive preview)
  return { kind: 'iframe', src: cleaned, provider: 'embed' };
}
