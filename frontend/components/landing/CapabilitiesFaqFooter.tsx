import Link from 'next/link';
import styles from './landing.module.css';

const CAPABILITIES = [
  {
    tag: 'SELF-DIRECTED',
    title: 'Independent learning',
    items: [
      'Courses and course creation',
      'Practice library (2,777 coding problems), study plans, daily challenges and quests',
      'Playground, code visualization, files and progress',
    ],
  },
  {
    tag: 'ENROLLED',
    title: 'Student workspace',
    items: [
      'Assigned subjects, labs, courses and pre-lab quizzes',
      'Live lab and exams, submissions, Socratic hints',
      'Analytics, rankings and certificates',
    ],
  },
  {
    tag: 'TEACHING',
    title: 'Instructor operations',
    items: [
      'Experiment, exam and content authoring',
      'Schedule, live conductor, viva and grading hub',
      'Feedback, attendance, mastery and cohort analytics',
    ],
  },
  {
    tag: 'TENANT',
    title: 'Institution admin',
    items: [
      'Academic structure, people and enrolments',
      'Sessions, announcements, outcomes and risk views',
      'Billing, AI quotas, environments, security and audit',
    ],
  },
  {
    tag: 'GLOBAL',
    title: 'Platform administration',
    items: [
      'Institution lifecycle and user management',
      'Approvals, support, system and runner monitoring',
      'Global billing, AI usage and academic administration',
    ],
  },
  {
    tag: 'SHARED',
    title: 'AI & execution layer',
    items: [
      'Role-scoped agent harness, RAG and provider routing',
      'Permission, approval, quotas and usage governance',
      'Sandboxed execution architecture, grading and evidence',
    ],
  },
];

const FAQS = [
  {
    q: 'Is NexLab just a virtual lab?',
    a: 'No. It includes independent learning, practice, courses, enrolled student workflows, instructor-led labs and campus administration. The virtual lab is one part of the platform.',
  },
  {
    q: 'How do institutions fit into NexLab?',
    a: 'The product is designed as a multi-tenant platform with institution-scoped academic structures, users, role-based portals and administrative controls backed by PostgreSQL row-level security.',
  },
  {
    q: 'What makes the AI harness different?',
    a: 'NexLab includes role-aware tool catalogs, context-aware routing, planning, policy and quota checks, human approval workflows, usage logs and institution-level AI controls.',
  },
  {
    q: 'Are the previews real product screens?',
    a: 'Yes. The six interactive previews render actual NexLab React components and virtual lab simulations using local sample fixtures so you can explore every workspace before signing in.',
  },
];

interface CapabilitiesFaqFooterProps {
  motionPaused: boolean;
  onToggleMotion: () => void;
}

export function CapabilitiesFaqFooter({
  motionPaused,
  onToggleMotion,
}: CapabilitiesFaqFooterProps) {
  return (
    <>
      <section className={`${styles.section} ${styles.inventory}`} id="capabilities">
        <div className={styles.wrap}>
          <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
            <div>
              <div className={styles.eyebrow}>06 / Capability overview</div>
              <h2>An entire learning ecosystem.</h2>
            </div>
            <p>
              Five role-tailored portals, connected academic workflows, execution,
              analytics and AI governance in one architecture.
            </p>
          </div>

          <div className={styles.inventoryGrid} data-reveal data-reveal-group>
            {CAPABILITIES.map((cap) => (
              <article key={cap.tag} className={styles.inventoryItem} data-spotlight>
                <span className={styles.mono}>{cap.tag}</span>
                <h3>{cap.title}</h3>
                <ul>
                  {cap.items.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className={styles.faq}>
        <div className={`${styles.wrap} ${styles.faqGrid}`}>
          <div>
            <div className={styles.eyebrow}>Questions</div>
            <h2>
              Before you
              <br />
              get started.
            </h2>
          </div>
          <div>
            {FAQS.map((faq) => (
              <details key={faq.q}>
                <summary>{faq.q}</summary>
                <p>{faq.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className={styles.close}>
        <div className={`${styles.wrap} ${styles.closeWrap}`}>
          <div>
            <div className={styles.eyebrow}>Your next step</div>
            <h2>
              Learn independently.
              <br />
              <span>Teach together.</span>
            </h2>
          </div>
          <div>
            <p>
              Explore what NexLab can bring to your own practice, your classroom, or an
              entire institution.
            </p>
            <div className={styles.heroActions}>
              <a className={`${styles.cta} ${styles.ctaShimmer}`} href="#explorer" data-magnetic>
                Explore NexLab <span className={styles.arr}>↗</span>
              </a>
              <Link
                href="/register"
                className={`${styles.cta} ${styles.ctaSecondary}`}
                data-magnetic
              >
                Get started
              </Link>
            </div>
          </div>
        </div>
      </section>

      <footer className={styles.footer}>
        <div className={styles.wrap}>
          <div className={styles.footerTop}>
            <a className={styles.logo} href="#top">
              <img
                src="/nexlab-landing-logo.png"
                alt="NexLab"
                width={420}
                height={136}
              />
            </a>
            <nav aria-label="Footer navigation">
              <a href="#individual">Independent</a>
              <a href="#institutions">Institutions</a>
              <a href="#intelligence">AI harness</a>
              <a href="#capabilities">Capabilities</a>
              <Link href="/docs">User manual</Link>
              <a
                href="https://github.com/mujju-212/NexLab"
                target="_blank"
                rel="noopener noreferrer"
              >
                GitHub ↗
              </a>
            </nav>
            <span className={styles.mono}>Learning without boundaries.</span>
          </div>
          <div className={styles.footerBottom}>
            <span>
              NexLab · Connected learning platform for independent learners and
              institutions
            </span>
            <div className={styles.footerBottomActions}>
              <button
                type="button"
                className={styles.motionToggleBtn}
                onClick={onToggleMotion}
                aria-pressed={motionPaused}
              >
                {motionPaused ? '▶ Resume motion' : 'Ⅱ Pause motion'}
              </button>
              <a href="#top">Back to top ↑</a>
            </div>
          </div>
        </div>
      </footer>
    </>
  );
}
