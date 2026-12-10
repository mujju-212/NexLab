'use client';

import { useState, type CSSProperties } from 'react';
import styles from './landing.module.css';
import type { DemoKind } from './ProductExplorerSection';

const TENANTS = [
  {
    name: 'Institution A',
    sub: 'Example tenant / engineering',
    scope: 'TENANT A / ACADEMIC SCOPE',
    dept1: 'Information Science',
    dept2: 'Computer Science',
    sec1: 'ISE · Section A',
    sec2: 'CSE · Section B',
    x: '25%',
  },
  {
    name: 'Institution B',
    sub: 'Example tenant / science',
    scope: 'TENANT B / ACADEMIC SCOPE',
    dept1: 'Applied Physics',
    dept2: 'Mathematics',
    sec1: 'PHY · Section A',
    sec2: 'MAT · Section C',
    x: '75%',
  },
];

type RoleKey = 'institution' | 'platform' | 'instructor' | 'student' | 'learner';

const ROLES: Record<
  RoleKey,
  {
    label: string;
    path: string;
    title: string;
    copy: string;
    bullets: string[];
    demo: DemoKind;
    linkText: string;
  }
> = {
  institution: {
    label: 'Institution admin',
    path: '/institution',
    title: 'Coordinate your campus.',
    copy: 'Manage an institution’s learning environment rather than individual lab sessions alone.',
    bullets: [
      'Academic hierarchy and rosters',
      'Sessions, analytics, announcements',
      'AI quotas, billing, audit and security controls',
    ],
    demo: 'institution',
    linkText: 'See the actual institution dashboard',
  },
  platform: {
    label: 'Platform admin',
    path: '/admin',
    title: 'Operate the platform.',
    copy: 'Manage institutional tenants and global platform operations.',
    bullets: [
      'Tenant lifecycle, users and approvals',
      'Infrastructure and AI monitoring',
      'Billing, support and global analytics',
    ],
    demo: 'institution',
    linkText: 'Explore an institution workspace',
  },
  instructor: {
    label: 'Instructor',
    path: '/instructor',
    title: 'Make every lab purposeful.',
    copy: 'Prepare, guide, supervise and assess students through a dedicated instructor portal.',
    bullets: [
      'Experiment and exam authoring',
      'Live conductor, content, viva and grading',
      'Student and cohort analytics',
    ],
    demo: 'instructor',
    linkText: 'Open the actual authoring studio',
  },
  student: {
    label: 'Enrolled student',
    path: '/student',
    title: 'Learn in your classroom.',
    copy: 'Follow assigned courses and practical work with enrolled learning and assessments.',
    bullets: [
      'Subjects, pre-labs, live sessions and exams',
      'Code execution, hints and submissions',
      'Certificates, analytics and rankings',
    ],
    demo: 'simulation',
    linkText: 'Try an original virtual lab',
  },
  learner: {
    label: 'Independent learner',
    path: '/practice',
    title: 'Own your learning path.',
    copy: 'Use the independent learning workspace without being in an institution cohort.',
    bullets: [
      'Courses and structured practice plans',
      'Daily challenges, quests and code playground',
      'Progress, mastery and profile',
    ],
    demo: 'library',
    linkText: 'Open the actual practice library',
  },
};

const ROLE_KEYS: RoleKey[] = [
  'institution',
  'platform',
  'instructor',
  'student',
  'learner',
];

interface InstitutionsSectionProps {
  onSelectDemo: (kind: DemoKind) => void;
}

export function InstitutionsSection({ onSelectDemo }: InstitutionsSectionProps) {
  const [tenantIdx, setTenantIdx] = useState(0);
  const [roleKey, setRoleKey] = useState<RoleKey>('institution');

  const tenant = TENANTS[tenantIdx];
  const role = ROLES[roleKey];

  return (
    <section
      className={`${styles.section} ${styles.darkSection}`}
      id="institutions"
    >
      <div className={styles.wrap}>
        <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
          <div>
            <div className={styles.eyebrow}>
              02 / Multi-tenant institutional platform
            </div>
            <h2>
              One platform.
              <br />
              Many independent campuses.
            </h2>
          </div>
          <p>
            Bring universities, departments, faculty and enrolled learners together in a
            multi-tenant architecture. Each institution has its own academic structure,
            role-scoped workspaces and operational controls.
          </p>
        </div>

        <div className={`${styles.institutionLayout} ${styles.reveal}`} data-reveal>
          <div className={styles.tenantStage}>
            <div className={styles.tenantHead}>
              <span>ILLUSTRATIVE TENANT TOPOLOGY</span>
              <span>PLATFORM ADMIN / ALL TENANTS</span>
            </div>

            <div className={styles.tenants}>
              {TENANTS.map((t, idx) => (
                <button
                  key={t.name}
                  type="button"
                  className={styles.tenant}
                  aria-pressed={tenantIdx === idx}
                  onClick={() => setTenantIdx(idx)}
                >
                  <strong>{t.name}</strong>
                  <small>{t.sub}</small>
                </button>
              ))}
            </div>

            <div
              className={styles.tenantTopology}
              style={{ '--tenant-x': tenant.x } as CSSProperties}
            >
              <span className={styles.mono}>{tenant.scope}</span>
              <div className={styles.tree} key={tenant.scope}>
                <div className={styles.treeNode}>
                  <strong>{tenant.dept1}</strong>
                  <small>Department</small>
                </div>
                <div className={styles.treeNode}>
                  <strong>{tenant.dept2}</strong>
                  <small>Department</small>
                </div>
                <div className={styles.connector}>
                  Academic year / batch / section
                </div>
                <div className={styles.treeNode}>
                  <strong>{tenant.sec1}</strong>
                  <small>Course &amp; faculty assignment</small>
                </div>
                <div className={styles.treeNode}>
                  <strong>{tenant.sec2}</strong>
                  <small>Course &amp; faculty assignment</small>
                </div>
              </div>
              <p className={styles.tenantNote}>
                Conceptual hierarchy using example tenant names. Enforced in production via
                institution-scoped queries and PostgreSQL row-level security.
              </p>
            </div>
          </div>

          <div className={styles.roleToggle}>
            <div className={styles.roleSwitch} aria-label="Explore the five portals">
              {ROLE_KEYS.map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={roleKey === key}
                  onClick={() => setRoleKey(key)}
                >
                  {ROLES[key].label}
                </button>
              ))}
            </div>

            <div className={styles.roleInfo}>
              <span className={styles.mono}>{role.path}</span>
              <h3>{role.title}</h3>
              <p>{role.copy}</p>
              <ul>
                {role.bullets.map((b) => (
                  <li key={b}>{b}</li>
                ))}
              </ul>
              <a
                href="#explorer"
                className={styles.link}
                onClick={() => onSelectDemo(role.demo)}
              >
                {role.linkText} <span className={styles.arr}>↗</span>
              </a>
            </div>
          </div>
        </div>

        <div className={`${styles.tenantBottom} ${styles.reveal}`} data-reveal>
          <div>
            <strong>Tenant-aware architecture</strong>
            <p>
              Institution context, role-based access and PostgreSQL row-level security
              mechanisms.
            </p>
          </div>
          <div>
            <strong>Academic operations</strong>
            <p>
              Academic years, batches, departments, sections, subjects, enrolments and
              faculty assignment.
            </p>
          </div>
          <div>
            <strong>Platform governance</strong>
            <p>
              Tenant provisioning, plan controls, billing, system monitoring, support and
              approval workflows.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
