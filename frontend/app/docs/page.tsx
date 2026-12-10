import Link from 'next/link';
import { ManualMarkdown } from '@/components/docs/ManualMarkdown';
import styles from '@/components/docs/docs.module.css';
import { getManualOverview, getManualTree } from '@/lib/user-manual';

function stripLeadingH1(markdown: string): string {
  return markdown.replace(/^\s*#\s+[^\n]+\n+/, '');
}

export default function DocsIndexPage() {
  const sections = getManualTree();
  const overview = getManualOverview();

  return (
    <div style={{ maxWidth: 960 }}>
      <div className={styles.hubHero}>
        <h1>NexLab User Manual</h1>
        <p>
          Complete, role-by-role operational documentation covering all 137 NexLab routes across
          onboarding, platform governance, institutional management, live lab instruction, student
          workflows, and independent practice.
        </p>
      </div>

      <div className={styles.roleGrid}>
        {sections.map((sec) => {
          const first = sec.chapters[0];
          return (
            <Link key={sec.id} href={`/docs/${first.slug}`} className={styles.roleCard}>
              <div>
                <div className={styles.roleCardTop}>
                  <span>SECTION {sec.order}</span>
                  <span>
                    {sec.chapters.length} {sec.chapters.length === 1 ? 'CHAPTER' : 'CHAPTERS'}
                  </span>
                </div>
                <h2>{sec.title}</h2>
              </div>
              <div className={styles.roleCardMeta}>Portal entry: {sec.portalEntry}</div>
            </Link>
          );
        })}
      </div>

      <ManualMarkdown content={stripLeadingH1(overview.content)} />
    </div>
  );
}
