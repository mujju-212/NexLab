const HONORIFIC_RE = /^(dr|prof|professor|mr|mrs|ms|mx|eng|er|sir|rev|hon)\.?\s+/i;

/**
 * Strips leading academic or courtesy titles (e.g. "Dr.", "Prof.") from a full name.
 */
export function stripHonorifics(fullName?: string | null): string {
  if (!fullName) return '';
  let cleaned = fullName.trim();
  while (HONORIFIC_RE.test(cleaned)) {
    cleaned = cleaned.replace(HONORIFIC_RE, '').trim();
  }
  return cleaned;
}

/**
 * Returns a natural greeting name: preserves honorific + first name ("Dr. Meera")
 * instead of truncating to just the honorific ("Dr.").
 */
export function getGreetingName(fullName?: string | null, fallback = 'Admin'): string {
  if (!fullName || !fullName.trim()) return fallback;
  const trimmed = fullName.trim();
  const match = trimmed.match(HONORIFIC_RE);
  if (match) {
    const prefix = match[0].trim();
    const rest = stripHonorifics(trimmed);
    const first = rest.split(/\s+/)[0];
    return first ? `${prefix} ${first}` : trimmed;
  }
  return trimmed.split(/\s+/)[0] || fallback;
}

/**
 * Extracts 2-letter avatar initials ignoring honorifics ("Prof. Vikram Rao" -> "VR").
 */
export function getAvatarInitials(fullName?: string | null, fallback = 'AD'): string {
  const cleaned = stripHonorifics(fullName);
  if (!cleaned) return fallback;
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
  }
  return cleaned.slice(0, 2).toUpperCase();
}
