'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import StudentShell from '@/components/layout/StudentShell';
import { studentService } from '@/services/student.service';
import type { ContentPage } from '@/services/student.service';
import type { Experiment, ContentModule } from '@/types';
import { Loader2, CheckCircle2, Clock, Circle, Check, FlaskConical } from 'lucide-react';
import styles from './page.module.css';

interface ExpWithProgress extends Experiment {
  subject_name: string;
  modules: ContentModule[];
}

export default function PreLabListPage() {
  const router = useRouter();
  const [items, setItems] = useState<ExpWithProgress[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    const withTimeout = <T,>(promise: Promise<T>, ms: number, label: string): Promise<T> =>
      new Promise<T>((resolve, reject) => {
        const timer = window.setTimeout(() => reject(new Error(`${label} timed out`)), ms);
        promise.then(
          val => { window.clearTimeout(timer); resolve(val); },
          err => { window.clearTimeout(timer); reject(err); },
        );
      });

    (async () => {
      try {
        const rawSubjects = await withTimeout(studentService.getSubjects(), 12000, 'Loading subjects');
        const subjects = Array.isArray(rawSubjects) ? rawSubjects : [];
        const expLists = await Promise.all(
          subjects.map(async s => {
            const rawExps = await withTimeout(
              studentService.getExperiments(s.subject_id),
              12000,
              'Loading experiments',
            ).catch(() => [] as Experiment[]);
            const exps = Array.isArray(rawExps) ? rawExps : [];
            return exps.map(e => ({ ...e, subject_name: s.subject_name }));
          })
        );
        const all = expLists.flat().filter(e => {
          const ex = e as Experiment & { kind?: string; delivery_mode?: string };
          return ex.kind !== 'exam' && ex.delivery_mode !== 'exam';
        });

        // Load module progress for each experiment (small fan-out for a class)
        const withProgress = await Promise.all(
          all.map(async e => {
            const res = await withTimeout(
              studentService.getPreLabContent(e.id),
              12000,
              'Loading pre-lab content',
            ).catch((err: unknown) => {
              const status = (err as { response?: { status?: number }; status?: number })?.response?.status
                ?? (err as { status?: number })?.status;
              if (status === 404) {
                return { modules: [] as ContentModule[], pages: [] as ContentPage[] };
              }
              return { modules: [] as ContentModule[], pages: [] as ContentPage[] };
            });
            const modules = Array.isArray(res?.modules) ? res.modules : [];
            return { ...e, modules };
          })
        );
        if (!cancelled) setItems(withProgress);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : 'Failed to load pre-labs');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const progressOf = (it: ExpWithProgress) =>
    it.modules.length ? Math.round((it.modules.filter(m => m.completed).length / it.modules.length) * 100) : 0;

  const statusOf = (it: ExpWithProgress) => {
    const pct = progressOf(it);
    if (pct === 100 && it.modules.length > 0) return 'unlocked';
    if (pct > 0) return 'in-progress';
    return 'pending';
  };

  return (
    <StudentShell activePage="Pre-Lab Prep" title="Lab Content" subtitle="Recommended preparation before your live lab — work through theory, media, and checks at your own pace">
      {loading && <div className={styles.loadingBox}><Loader2 size={20} className={styles.spinner} /> Loading content…</div>}
      {error && <div className={styles.errorBox}>⚠️ {error}</div>}
      {!loading && !error && items.length === 0 && (
        <div style={{ padding: "32px 24px", textAlign: "center", borderRadius: 14, border: "1.5px dashed #cbd5e1", background: "#ffffff", color: "#64748b", fontSize: 14, fontWeight: 500 }}>No published experiments found for your enrolled subjects yet.</div>
      )}

      <div className={styles.listGrid}>
        {items.map((it) => {
          const pct = progressOf(it);
          const status = statusOf(it);
          const barColor = status === 'unlocked' ? '#16a34a' : '#7c3aed';
          return (
            <div key={it.id} className={styles.expCard} onClick={() => router.push(`/student/pre-lab/${it.id}`)} style={{ cursor: 'pointer' }}>
              <div className={styles.expCardTop}>
                <div style={{
                  width: 34,
                  height: 34,
                  borderRadius: 10,
                  background: status === 'unlocked' ? '#dcfce7' : '#f5f3ff',
                  color: status === 'unlocked' ? '#15803d' : '#7c3aed',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}>
                  <FlaskConical size={16} />
                </div>
                <span className={`${styles.statusBadge} ${
                  status === 'unlocked' ? styles.badgeGreen :
                  status === 'in-progress' ? styles.badgeBlue : styles.badgeGray}`}>
                  {status === 'unlocked' ? (
                    <><CheckCircle2 size={12} /> Completed</>
                  ) : status === 'in-progress' ? (
                    <><Clock size={12} /> In Progress</>
                  ) : (
                    <><Circle size={12} /> Not Started</>
                  )}
                </span>
              </div>
              <p className={styles.expTitle}>{it.title}</p>
              <p className={styles.expMeta}>{it.subject_name} · Exp #{it.exp_number}</p>
              <div className={styles.progressTrack}>
                <div className={styles.progressFill} style={{ width: `${pct}%`, background: barColor }} />
              </div>
              <p className={styles.progressPct}>{pct}% complete · {it.modules.length} modules</p>

              <div className={styles.stepsRow}>
                {it.modules.slice(0, 8).map((m, i) => (
                  <div key={m.id} className={`${styles.stepDot} ${m.completed ? styles.stepDone : ''}`} title={m.title}>
                    {m.completed ? <Check size={12} strokeWidth={3} /> : i + 1}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </StudentShell>
  );
}
