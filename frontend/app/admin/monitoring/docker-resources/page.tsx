'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle, CheckCircle2, Clock, Container, Layers, RefreshCw,
  Server, XCircle, Zap,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import AdminMonitoringTabs from '@/components/layout/AdminMonitoringTabs';
import { adminService } from '@/services/admin.service';
import { executionService, type EngineHealth } from '@/services/execution.service';
import styles from './engine.module.css';

function friendlyDaemonError(raw?: string | null): string {
  if (!raw) {
    return 'Check daemon connectivity, the runtime execution switch, and the configured image list below.';
  }
  const lower = raw.toLowerCase();
  if (lower.includes('no such file or directory') && lower.includes('docker')) {
    return 'The Docker CLI binary is not installed or not in PATH on the execution host. Install Docker or run with browser-only preview languages.';
  }
  if (lower.includes('permission denied')) {
    return 'The execution service does not have permission to access the Docker socket. Verify socket group ownership and permissions.';
  }
  if (lower.includes('connection refused') || lower.includes('cannot connect to the docker daemon')) {
    return 'The Docker daemon is unreachable. Confirm the Docker service is running and the socket is mounted.';
  }
  return 'The execution daemon reported a connectivity or configuration error. Review the technical details below.';
}

function StatusPill({ ok, goodLabel, badLabel }: { ok: boolean; goodLabel: string; badLabel: string }) {
  return (
    <span className={`${styles.pill} ${ok ? styles.good : styles.bad}`}>
      {ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
      {ok ? goodLabel : badLabel}
    </span>
  );
}

export default function DockerResourcesPage() {
  const [health, setHealth] = useState<EngineHealth | null>(null);
  const [governanceFlag, setGovernanceFlag] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const fetchHealth = useCallback(async () => {
    setLoading(true);
    try {
      const [data, flagsRes] = await Promise.all([
        executionService.getEngineHealth(),
        adminService.getFeatureFlags().catch(() => null),
      ]);
      setHealth(data);
      if (flagsRes?.features && typeof flagsRes.features.code_execution_enabled === 'boolean') {
        setGovernanceFlag(flagsRes.features.code_execution_enabled);
      }
      setLastUpdated(new Date());
      setError('');
    } catch (e: unknown) {
      const err = e as { response?: { data?: { error?: string } }; message?: string };
      setError(err?.response?.data?.error ?? err?.message ?? 'Could not load execution-engine health.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchHealth();
    const timer = window.setInterval(() => void fetchHealth(), 30_000);
    return () => window.clearInterval(timer);
  }, [fetchHealth]);

  const grouped = (health?.routing ?? []).reduce<Record<string, EngineHealth['routing']>>((acc, item) => {
    (acc[item.group] ??= []).push(item);
    return acc;
  }, {});
  const imageEntries = Object.entries(health?.images ?? {});
  const flagMismatch = health !== null && governanceFlag !== null && governanceFlag !== health.enabled;

  return (
    <AdminShell
      activePage="System Monitoring"
      title="Execution Resources"
      subtitle="Execution daemon status, container load, language routing, and configured images."
    >
      <AdminMonitoringTabs active="execution" />
      <div className={styles.page}>
        <div className={styles.toolbar}>
          {lastUpdated && (
            <span className={styles.updated}>
              <Clock size={13} /> Updated {lastUpdated.toLocaleTimeString()}
            </span>
          )}
          <button type="button" className={styles.refresh} onClick={() => void fetchHealth()} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh status
          </button>
        </div>

        {error && (
          <div className={styles.error} role="alert">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {loading && !health && (
          <div className={styles.loading} aria-label="Loading execution health">
            <div className={styles.skeleton} />
            <div className={styles.skeleton} />
          </div>
        )}

        {health && (
          <>
            {!health.ready && (
              <div className={styles.warning} role="status">
                <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                <div className={styles.warningBody}>
                  <span>
                    <strong>The execution service is not ready.</strong> {friendlyDaemonError(health.daemon_error)}
                  </span>
                  {health.daemon_error && (
                    <details className={styles.detailsDisclosure}>
                      <summary>Technical details</summary>
                      <code className={styles.detailsCode}>{health.daemon_error}</code>
                    </details>
                  )}
                </div>
              </div>
            )}

            <div className={styles.stats}>
              <article className={styles.card}>
                <p className={styles.cardLabel}><Server size={14} /> Daemon</p>
                <StatusPill ok={health.daemon_ok} goodLabel={`Online · ${health.daemon_version || 'version unavailable'}`} badLabel="Unavailable" />
              </article>
              <article className={styles.card}>
                <p className={styles.cardLabel}><Zap size={14} /> Execution switch</p>
                <StatusPill ok={health.enabled} goodLabel="Runtime: Enabled" badLabel="Runtime: Disabled" />
                {governanceFlag !== null && (
                  <p className={`${styles.cardDetail} ${flagMismatch ? styles.flagSyncWarn : ''}`}>
                    Governance flag: <strong>{governanceFlag ? 'Enabled' : 'Disabled'}</strong>
                    {flagMismatch ? ' (runtime env overrides flag)' : ''}
                  </p>
                )}
              </article>
              <article className={styles.card}>
                <p className={styles.cardLabel}><Container size={14} /> Containers</p>
                <p className={styles.cardValue}>{health.active_containers}</p>
                <p className={styles.cardDetail}>{health.orphan_containers} orphan container{health.orphan_containers === 1 ? '' : 's'}</p>
              </article>
              <article className={styles.card}>
                <p className={styles.cardLabel}><Layers size={14} /> Docker-routed languages</p>
                <p className={styles.cardValue}>{health.docker_languages}</p>
                <p className={styles.cardDetail}>From configured compiler routing</p>
              </article>
            </div>

            <div className={styles.grid}>
              <section className={styles.panel}>
                <header className={styles.panelHeader}>
                  <div>
                    <h2 className={styles.panelTitle}>Language routing</h2>
                    <p className={styles.panelSub}>Engine and version reported for each configured language.</p>
                  </div>
                  {health.overrides && <span className={styles.pill + ' ' + styles.neutral}>Overrides active</span>}
                </header>
                {health.overrides && <p className={styles.action}>Routing overrides: <code>{health.overrides}</code></p>}
                {Object.keys(grouped).length === 0 ? (
                  <div className={styles.empty}>No language routing data was returned.</div>
                ) : (
                  <>
                    <div className={styles.tableWrap}>
                      <table className={styles.table}>
                        <thead><tr><th>Language group</th><th>Language</th><th>Version</th><th>Engine</th></tr></thead>
                        <tbody>
                          {Object.entries(grouped).flatMap(([group, languages]) => languages.map((language) => (
                            <tr key={language.id}>
                              <td><span className={styles.groupTag}>{group}</span></td>
                              <td>{language.label}</td>
                              <td className={styles.mono}>{language.version || '—'}</td>
                              <td><span className={`${styles.pill} ${language.engine === 'docker' ? styles.neutral : styles.good}`}>{language.engine}</span></td>
                            </tr>
                          )))}
                        </tbody>
                      </table>
                    </div>
                    <div className={styles.routingCards}>
                      {Object.entries(grouped).flatMap(([group, languages]) => languages.map((language) => (
                        <article key={language.id} className={styles.routingCard}>
                          <div className={styles.routingCardTop}>
                            <span className={styles.routingCardTitle}>{language.label}</span>
                            <span className={`${styles.pill} ${language.engine === 'docker' ? styles.neutral : styles.good}`}>{language.engine}</span>
                          </div>
                          <div className={styles.routingCardBottom}>
                            <span className={styles.groupTag}>{group}</span>
                            <span className={styles.mono}>{language.version || '—'}</span>
                          </div>
                        </article>
                      )))}
                    </div>
                  </>
                )}
              </section>

              <section className={styles.panel}>
                <header className={styles.panelHeader}>
                  <div>
                    <h2 className={styles.panelTitle}>Configured images</h2>
                    <p className={styles.panelSub}>Presence checks returned by the execution service.</p>
                  </div>
                  <span className={`${styles.pill} ${(health.missing_images ?? []).length ? styles.bad : styles.good}`}>
                    {(health.missing_images ?? []).length ? `${health.missing_images.length} missing` : 'All present'}
                  </span>
                </header>
                {imageEntries.length === 0 ? (
                  <div className={styles.empty}>No image status data was returned.</div>
                ) : (
                  <div className={styles.imageList}>
                    {imageEntries.map(([image, present]) => (
                      <div className={styles.imageRow} key={image}>
                        {present ? <CheckCircle2 size={15} color="#059669" /> : <XCircle size={15} color="#dc2626" />}
                        <span className={styles.imageName}>{image}</span>
                      </div>
                    ))}
                  </div>
                )}
                {health.action && <p className={styles.action}><strong>Suggested action:</strong> <code>{health.action}</code></p>}
              </section>
            </div>
          </>
        )}
      </div>
    </AdminShell>
  );
}
