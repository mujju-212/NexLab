import fs from 'fs';
import path from 'path';

export interface ManualHeading {
  depth: 2 | 3;
  text: string;
  id: string;
}

export interface ManualChapterMeta {
  slug: string; // e.g. "00_getting_started/01_onboarding_auth_and_account_security"
  sectionId: string;
  sectionTitle: string;
  fileName: string;
  title: string;
  excerpt: string;
  readingMinutes: number;
  wordCount: number;
  headings: ManualHeading[];
}

export interface ManualSection {
  id: string;
  order: string;
  title: string;
  portalEntry: string;
  chapters: ManualChapterMeta[];
}

export interface ManualChapter extends ManualChapterMeta {
  content: string;
  prev: ManualChapterMeta | null;
  next: ManualChapterMeta | null;
}

const SECTION_META: Record<string, { order: string; title: string; portalEntry: string }> = {
  '00_getting_started': {
    order: '00',
    title: 'Getting Started',
    portalEntry: '/, /login, /register',
  },
  '01_platform_admin': {
    order: '01',
    title: 'Platform Admin',
    portalEntry: '/admin/dashboard',
  },
  '02_institution_admin': {
    order: '02',
    title: 'Institution Admin',
    portalEntry: '/institution/dashboard',
  },
  '03_instructor': {
    order: '03',
    title: 'Instructor',
    portalEntry: '/instructor/dashboard',
  },
  '04_student': {
    order: '04',
    title: 'Student',
    portalEntry: '/student/dashboard',
  },
  '05_individual_learner': {
    order: '05',
    title: 'Individual Learner',
    portalEntry: '/practice/dashboard',
  },
};

export function resolveManualRoot(): string {
  const candidates = [
    path.resolve(process.cwd(), '..', 'user_manual'),
    path.resolve(process.cwd(), 'content', 'user_manual'),
    path.resolve(process.cwd(), 'user_manual'),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(dir) && fs.statSync(dir).isDirectory()) {
      return dir;
    }
  }
  return candidates[0];
}

export function slugifyHeading(text: string): string {
  return text
    .toLowerCase()
    .replace(/[`*_~[\]()]/g, '')
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-');
}

function extractTitleAndExcerpt(markdown: string, fallback: string): { title: string; excerpt: string } {
  const lines = markdown.split(/\r?\n/);
  let title = fallback;
  let excerpt = '';
  let inCode = false;

  for (const raw of lines) {
    const line = raw.trim();
    if (line.startsWith('```')) {
      inCode = !inCode;
      continue;
    }
    if (inCode) continue;

    if (title === fallback && line.startsWith('# ')) {
      title = line.replace(/^#\s+/, '').trim();
      continue;
    }
    if (!excerpt && line && !line.startsWith('#') && !line.startsWith('>') && !line.startsWith('|') && !line.startsWith('---')) {
      excerpt = line
        .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
        .replace(/[*_`]/g, '')
        .slice(0, 180);
    }
  }
  return { title, excerpt };
}

function extractHeadings(markdown: string): ManualHeading[] {
  const lines = markdown.split(/\r?\n/);
  const headings: ManualHeading[] = [];
  const seen = new Map<string, number>();
  let inCode = false;

  for (const raw of lines) {
    const line = raw.trim();
    if (line.startsWith('```')) {
      inCode = !inCode;
      continue;
    }
    if (inCode) continue;

    const match = /^(#{2,3})\s+(.+)$/.exec(line);
    if (!match) continue;
    const depth = match[1].length as 2 | 3;
    const text = match[2]
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
      .replace(/[*_`]/g, '')
      .trim();
    const base = slugifyHeading(text) || 'section';
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    const id = count === 0 ? base : `${base}-${count}`;
    headings.push({ depth, text, id });
  }
  return headings;
}

function rewriteRelativeLinks(markdown: string, currentSectionId: string): string {
  return markdown.replace(/\]\(([^)]+)\)/g, (full, target: string) => {
    const trimmed = target.trim();
    if (
      trimmed.startsWith('http://') ||
      trimmed.startsWith('https://') ||
      trimmed.startsWith('mailto:') ||
      trimmed.startsWith('#') ||
      trimmed.startsWith('/')
    ) {
      return full;
    }
    const [filePart, hashPart] = trimmed.split('#');
    if (!filePart.endsWith('.md')) return full;

    const normalized = path.posix
      .normalize(path.posix.join(currentSectionId, filePart))
      .replace(/\.md$/, '');
    if (normalized === 'README' || normalized === './README') {
      return `](/docs${hashPart ? `#${hashPart}` : ''})`;
    }
    const clean = normalized.replace(/^\.\//, '');
    return `](/docs/${clean}${hashPart ? `#${hashPart}` : ''})`;
  });
}

export function getManualTree(): ManualSection[] {
  const root = resolveManualRoot();
  if (!fs.existsSync(root)) return [];

  const entries = fs
    .readdirSync(root, { withFileTypes: true })
    .filter((d) => d.isDirectory() && !d.name.startsWith('.'))
    .sort((a, b) => a.name.localeCompare(b.name));

  const sections: ManualSection[] = [];

  for (const dir of entries) {
    const sectionId = dir.name;
    const meta = SECTION_META[sectionId] ?? {
      order: sectionId.slice(0, 2),
      title: sectionId.replace(/^\d+_/, '').replace(/_/g, ' '),
      portalEntry: '/',
    };
    const secPath = path.join(root, sectionId);
    const files = fs
      .readdirSync(secPath)
      .filter((f) => f.endsWith('.md'))
      .sort((a, b) => a.localeCompare(b));

    const chapters: ManualChapterMeta[] = files.map((fileName) => {
      const baseName = fileName.replace(/\.md$/, '');
      const slug = `${sectionId}/${baseName}`;
      const raw = fs.readFileSync(path.join(secPath, fileName), 'utf-8');
      const { title, excerpt } = extractTitleAndExcerpt(raw, baseName.replace(/_/g, ' '));
      const wordCount = raw.trim().split(/\s+/).filter(Boolean).length;
      const readingMinutes = Math.max(1, Math.round(wordCount / 220));
      const headings = extractHeadings(raw);
      return {
        slug,
        sectionId,
        sectionTitle: meta.title,
        fileName,
        title,
        excerpt,
        readingMinutes,
        wordCount,
        headings,
      };
    });

    if (chapters.length > 0) {
      sections.push({
        id: sectionId,
        order: meta.order,
        title: meta.title,
        portalEntry: meta.portalEntry,
        chapters,
      });
    }
  }

  return sections;
}

export function getAllManualSlugs(): string[][] {
  return getManualTree().flatMap((sec) => sec.chapters.map((ch) => ch.slug.split('/')));
}

export function getManualOverview(): { title: string; content: string } {
  const root = resolveManualRoot();
  const readmePath = path.join(root, 'README.md');
  if (!fs.existsSync(readmePath)) {
    return {
      title: 'NexLab Complete User Manual',
      content: 'Select a chapter from the sidebar to read the NexLab User Manual.',
    };
  }
  const raw = fs.readFileSync(readmePath, 'utf-8');
  const { title } = extractTitleAndExcerpt(raw, 'NexLab Complete User Manual');
  return {
    title,
    content: rewriteRelativeLinks(raw, ''),
  };
}

export function getManualDoc(slugParts: string[]): ManualChapter | null {
  const slug = slugParts.join('/').replace(/\.md$/, '');
  const sections = getManualTree();
  const flat = sections.flatMap((s) => s.chapters);
  const idx = flat.findIndex((ch) => ch.slug === slug);
  if (idx === -1) return null;

  const meta = flat[idx];
  const root = resolveManualRoot();
  const filePath = path.join(root, meta.sectionId, meta.fileName);
  if (!fs.existsSync(filePath)) return null;

  const raw = fs.readFileSync(filePath, 'utf-8');
  return {
    ...meta,
    content: rewriteRelativeLinks(raw, meta.sectionId),
    prev: idx > 0 ? flat[idx - 1] : null,
    next: idx < flat.length - 1 ? flat[idx + 1] : null,
  };
}
