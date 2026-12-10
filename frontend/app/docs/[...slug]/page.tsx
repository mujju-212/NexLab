import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { ManualMarkdown } from '@/components/docs/ManualMarkdown';
import styles from '@/components/docs/docs.module.css';
import { getAllManualSlugs, getManualDoc } from '@/lib/user-manual';

interface DocPageProps {
  params: Promise<{ slug: string[] }>;
}

export async function generateStaticParams() {
  return getAllManualSlugs().map((slug) => ({ slug }));
}

export async function generateMetadata({ params }: DocPageProps): Promise<Metadata> {
  const { slug } = await params;
  const doc = getManualDoc(slug);
  if (!doc) return { title: 'Chapter Not Found' };
  return {
    title: doc.title,
    description: doc.excerpt || `${doc.sectionTitle} — NexLab User Manual`,
  };
}

export default async function DocChapterPage({ params }: DocPageProps) {
  const { slug } = await params;
  const doc = getManualDoc(slug);
  if (!doc) notFound();

  return (
    <div className={styles.articleLayout}>
      <article>
        <nav className={styles.breadcrumbs} aria-label="Breadcrumb">
          <Link href="/docs">User Manual</Link>
          <span aria-hidden="true">/</span>
          <span>{doc.sectionTitle}</span>
        </nav>

        <div className={styles.metaRow}>
          <span className={styles.metaPill}>{doc.sectionTitle}</span>
          <span className={styles.metaPill}>{doc.readingMinutes} min read</span>
          <span className={styles.metaPill}>{doc.wordCount.toLocaleString()} words</span>
        </div>

        <ManualMarkdown content={doc.content} />

        <nav className={styles.pager} aria-label="Chapter pagination">
          <div>
            {doc.prev && (
              <Link href={`/docs/${doc.prev.slug}`} className={styles.pagerCard}>
                <span className={styles.pagerLabel}>← PREVIOUS CHAPTER</span>
                <span className={styles.pagerTitle}>{doc.prev.title}</span>
              </Link>
            )}
          </div>
          <div>
            {doc.next && (
              <Link
                href={`/docs/${doc.next.slug}`}
                className={`${styles.pagerCard} ${styles.pagerNext}`}
              >
                <span className={styles.pagerLabel}>NEXT CHAPTER →</span>
                <span className={styles.pagerTitle}>{doc.next.title}</span>
              </Link>
            )}
          </div>
        </nav>
      </article>

      {doc.headings.length > 0 && (
        <aside className={styles.tocAside} aria-label="On this page">
          <div className={styles.tocTitle}>On this page</div>
          <ul className={styles.tocList}>
            {doc.headings.map((h) => (
              <li key={h.id} className={h.depth === 3 ? styles.tocSub : undefined}>
                <a href={`#${h.id}`}>{h.text}</a>
              </li>
            ))}
          </ul>
        </aside>
      )}
    </div>
  );
}
