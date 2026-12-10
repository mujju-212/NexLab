'use client';

import { useEffect, useRef, useState } from 'react';
import styles from './landing.module.css';

type PersonaKey = 'learner' | 'student' | 'instructor' | 'admin' | 'platform';

interface PersonaConfig {
  label: string;
  sub: string;
  request: string;
  info: string;
  permission: string;
  outcome: string;
  needsApproval: boolean;
}

const PERSONAS: Record<PersonaKey, PersonaConfig> = {
  learner: {
    label: 'Independent learner',
    sub: 'GUIDANCE & PRACTICE',
    request: '"Help me understand the time complexity of this algorithm."',
    info: 'The independent learner’s tools focus on practice, hints, complexity and study guidance.',
    permission: 'ROLE: platform_user / learning tools',
    outcome:
      'Illustrative outcome: guided explanation of complexity and a next practice step.',
    needsApproval: false,
  },
  student: {
    label: 'Enrolled student',
    sub: 'SOCRATIC TUTORING',
    request: '"Give me a hint for my current lab problem."',
    info: 'The student experience is designed for Socratic guidance rather than a copy-paste solution.',
    permission: 'ROLE: student / lab-aware tutoring tools',
    outcome:
      'Illustrative outcome: ask a guiding question about the failing test, rather than reveal a finished solution.',
    needsApproval: false,
  },
  instructor: {
    label: 'Instructor',
    sub: 'TEACHING ASSISTANCE',
    request: '"Review how my current class is performing on this lab."',
    info: 'The instructor’s tool context is focused on teaching, grading, session and cohort work.',
    permission: 'ROLE: instructor / scoped teaching tools',
    outcome:
      'Illustrative outcome: a cohort summary with observed results and suggested follow-up, rather than fabricated grades.',
    needsApproval: false,
  },
  admin: {
    label: 'Institution admin',
    sub: 'OPERATIONS & CONTROL',
    request: '"Force sign-out of a sample user after a policy change."',
    info: 'High-impact administrative requests may pause for explicit human review before mutation.',
    permission: 'ROLE: institution_admin / tenant-aware administration',
    outcome:
      'Illustrative outcome: approved example would continue through validated tool invocation and result observation. No record was changed.',
    needsApproval: true,
  },
  platform: {
    label: 'Platform admin',
    sub: 'GLOBAL OPERATIONS',
    request: '"Summarize current institution activity and system usage."',
    info: 'The platform admin tool catalog has global operational context and is distinct from institution administration.',
    permission: 'ROLE: platform_admin / global operations',
    outcome:
      'Illustrative outcome: summarize observed platform records within the authorized tool scope. No production system was queried.',
    needsApproval: false,
  },
};

const PERSONA_KEYS: PersonaKey[] = [
  'learner',
  'student',
  'instructor',
  'admin',
  'platform',
];

const PIPE_STAGES = [
  { num: '01', title: 'Bind role & context', sub: 'Identity, scope and current page' },
  { num: '02', title: 'Policy & quota gate', sub: 'Enabled tools and usage budget' },
  {
    num: '03',
    title: 'Plan & select tools',
    sub: 'Validate tool arguments and choose a provider',
  },
  {
    num: '04',
    title: 'Approval when required',
    sub: 'Pause high-impact actions for human review',
  },
  {
    num: '05',
    title: 'Observe & respond',
    sub: 'Tool results, response and activity records',
  },
];

type StageState = 'ready' | 'active' | 'done' | 'pending' | 'blocked';

interface PipeRowState {
  state: StageState;
  status: string;
}

const INITIAL_PIPE: PipeRowState[] = PIPE_STAGES.map(() => ({
  state: 'ready',
  status: 'READY',
}));

const DEFAULT_NOTICE =
  'Select a role, then walk through a sample. This is an illustration; no AI or institutional operation runs.';

export function AiHarnessSection() {
  const [role, setRole] = useState<PersonaKey>('learner');
  const [pipe, setPipe] = useState<PipeRowState[]>(INITIAL_PIPE);
  const [running, setRunning] = useState(false);
  const [awaitingApproval, setAwaitingApproval] = useState(false);
  const [notice, setNotice] = useState(DEFAULT_NOTICE);

  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const genRef = useRef(0);

  const clearTimers = () => {
    genRef.current += 1;
    timersRef.current.forEach(clearTimeout);
    timersRef.current = [];
  };

  useEffect(() => clearTimers, []);

  const schedule = (fn: () => void, ms: number, gen: number) => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const id = setTimeout(() => {
      if (gen === genRef.current) fn();
    }, reduced ? 0 : ms);
    timersRef.current.push(id);
  };

  const updateRow = (idx: number, state: StageState, status: string) => {
    setPipe((prev) =>
      prev.map((row, i) => (i === idx ? { state, status } : row))
    );
  };

  const handleRoleChange = (nextRole: PersonaKey) => {
    clearTimers();
    setRole(nextRole);
    setPipe(INITIAL_PIPE);
    setRunning(false);
    setAwaitingApproval(false);
    setNotice(DEFAULT_NOTICE);
  };

  const finishRun = (targetRole: PersonaKey, gen: number) => {
    updateRow(4, 'active', 'OBSERVING');
    setNotice('Read the illustrative tool result before composing the response.');
    schedule(() => {
      updateRow(4, 'done', 'COMPLETE');
      setNotice(PERSONAS[targetRole].outcome);
      setRunning(false);
    }, 650, gen);
  };

  const walkStep = (idx: number, targetRole: PersonaKey, gen: number) => {
    const stepNotices = [
      'Bind request to the selected role and context.',
      'Check enabled features, tool policies and quota.',
      'Choose role-specific tools and validate tool arguments.',
    ];
    updateRow(idx, 'active', idx === 2 ? 'PLANNING' : 'CHECKING');
    setNotice(stepNotices[idx]);

    schedule(() => {
      updateRow(idx, 'done', 'PASSED');
      if (idx < 2) {
        walkStep(idx + 1, targetRole, gen);
        return;
      }
      if (PERSONAS[targetRole].needsApproval) {
        updateRow(3, 'pending', 'WAITING');
        setNotice(
          'Illustrative confirmation required. Review the sample administrative action before continuing.'
        );
        setAwaitingApproval(true);
      } else {
        updateRow(3, 'done', 'NOT NEEDED');
        finishRun(targetRole, gen);
      }
    }, 520, gen);
  };

  const handleRun = () => {
    clearTimers();
    const gen = genRef.current;
    setPipe(INITIAL_PIPE);
    setAwaitingApproval(false);
    setRunning(true);
    walkStep(0, role, gen);
  };

  const handleApprove = () => {
    setAwaitingApproval(false);
    updateRow(3, 'done', 'APPROVED');
    finishRun(role, genRef.current);
  };

  const handleReject = () => {
    setAwaitingApproval(false);
    updateRow(3, 'blocked', 'STOPPED');
    setNotice(
      'Illustrative action rejected. No tool execution or record changes occur.'
    );
    setRunning(false);
  };

  const persona = PERSONAS[role];

  return (
    <section
      className={`${styles.section} ${styles.darkSection}`}
      id="intelligence"
    >
      <div className={styles.wrap}>
        <div className={`${styles.sectionHeader} ${styles.reveal}`} data-reveal>
          <div>
            <div className={styles.eyebrow}>04 / The AI harness</div>
            <h2>
              Not another chatbot.
              <br />
              AI with context and controls.
            </h2>
          </div>
          <p>
            NexLab’s shared harness supports different roles with tool selection,
            planning, institutional context, usage policies and approval workflows.
            Explore how a request is designed to move through the system.
          </p>
        </div>

        <div className={`${styles.aiStage} ${styles.reveal}`} data-reveal>
          <div className={styles.aiRoles} aria-label="Illustrative AI persona">
            {PERSONA_KEYS.map((key) => (
              <button
                key={key}
                type="button"
                aria-pressed={role === key}
                onClick={() => handleRoleChange(key)}
              >
                {PERSONAS[key].label}
                <small>{PERSONAS[key].sub}</small>
              </button>
            ))}
          </div>

          <div className={styles.aiGrid}>
            <div className={styles.aiRequest}>
              <span className={styles.mono}>ILLUSTRATIVE REQUEST</span>
              <div className={styles.requestText}>{persona.request}</div>
              <p className={styles.requestInfo}>{persona.info}</p>
              <div className={styles.permissionSummary}>{persona.permission}</div>
              <button
                className={styles.cta}
                type="button"
                disabled={running}
                onClick={handleRun}
              >
                Walk through the harness <span className={styles.arr}>→</span>
              </button>
            </div>

            <div className={styles.aiPipeline}>
              {PIPE_STAGES.map((stage, idx) => {
                const row = pipe[idx];
                const stateClass =
                  row.state === 'active'
                    ? styles.pipeActive
                    : row.state === 'done'
                      ? styles.pipeDone
                      : row.state === 'pending'
                        ? `${styles.pipePending} ${styles.pipeActive}`
                        : row.state === 'blocked'
                          ? styles.pipeBlocked
                          : '';
                return (
                  <div
                    key={stage.num}
                    className={`${styles.pipeStage} ${stateClass}`}
                  >
                    <div className={styles.stepbox}>{stage.num}</div>
                    <div>
                      <strong>{stage.title}</strong>
                      <small>{stage.sub}</small>
                    </div>
                    <span className={styles.pipeStatus}>{row.status}</span>
                  </div>
                );
              })}

              <div className={styles.pipeResult} aria-live="polite">
                {notice}
              </div>

              {awaitingApproval && (
                <div className={styles.aiControls}>
                  <button type="button" onClick={handleApprove}>
                    Approve illustrative action
                  </button>
                  <button
                    type="button"
                    className={styles.rejectBtn}
                    onClick={handleReject}
                  >
                    Reject illustrative action
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className={`${styles.aiGovernanceStrip} ${styles.reveal}`} data-reveal>
          <div>
            <span className={styles.mono}>RUNTIME</span>
            <strong>Multi-turn harness</strong>
            <p>Planning, validated tool arguments and streaming events.</p>
          </div>
          <div>
            <span className={styles.mono}>CONTEXT</span>
            <strong>Role &amp; institution</strong>
            <p>Role-specific tools and institutional document retrieval.</p>
          </div>
          <div>
            <span className={styles.mono}>POLICY</span>
            <strong>Human approval</strong>
            <p>High-impact actions can require review and confirmation.</p>
          </div>
          <div>
            <span className={styles.mono}>CONTROL</span>
            <strong>Usage &amp; providers</strong>
            <p>AI feature controls, quotas, provider routing and logs.</p>
          </div>
        </div>
      </div>
    </section>
  );
}
