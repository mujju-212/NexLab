'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ShieldCheck, AlertTriangle, Users, CheckCircle2, Lock,
  Download, TrendingUp, ChevronRight, RefreshCw, X, Save,
} from 'lucide-react';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts';
import InstitutionShell from '@/components/layout/InstitutionShell';
import styles from '../ai-usage/ai-usage.module.css';
import { institutionService } from '@/services/institution.service';
import { SkeletonBlock, SkeletonKpiRow, SkeletonTable, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';

const RETENTION_OPTIONS = ['30 Days', '90 Days', '180 Days', '1 Year', '2 Years', '3 Years', '5 Years', '7 Years'];

export default function SecurityCompliancePage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [toast, setToast] = useState<string | null>(null);
  const [retentionModalOpen, setRetentionModalOpen] = useState(false);
  const [retentionDraft, setRetentionDraft] = useState<Record<string, string>>({});
  const [savingRetention, setSavingRetention] = useState(false);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3200);
  };

  const {
    data: securityData,
    isLoading,
    isError,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ['institution', 'ai-security'],
    queryFn: () => institutionService.getAISecurity(),
    staleTime: 30 * 1000,
  });

  const recentEvents = securityData?.recent_events ?? [];
  const eventsPagination = usePagination(recentEvents, 10);

  const handleExportLogs = async () => {
    try {
      showToast('Exporting institution security & audit logs...');
      await institutionService.exportAuditLog();
      showToast('Audit log CSV downloaded!');
    } catch {
      showToast('Failed to export audit logs');
    }
  };

  const openRetentionModal = () => {
    const current = securityData?.data_retention || {};
    const draft: Record<string, string> = {};
    Object.entries(current).forEach(([k, v]) => {
      if (k !== 'enabled') draft[k] = String(v);
    });
    if (Object.keys(draft).length === 0) {
      draft.code_submissions = '1 Year';
      draft.ai_prompt_logs = '90 Days';
      draft.audit_logs = '2 Years';
    }
    setRetentionDraft(draft);
    setRetentionModalOpen(true);
  };

  const handleSaveRetention = async () => {
    setSavingRetention(true);
    try {
      await institutionService.updateSecurityRetention(retentionDraft);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'ai-security'] });
      setRetentionModalOpen(false);
      showToast('Data retention policy updated!');
    } catch {
      showToast('Could not update data retention settings');
    } finally {
      setSavingRetention(false);
    }
  };

  return (
    <InstitutionShell activePage="Security & Compliance">
      {toast && (
        <div className={styles.toast}>
          <ShieldCheck size={16} /> {toast}
        </div>
      )}

      <div className={styles.container}>
        {/* ══ HEADER ══ */}
        <div className={styles.headerRow}>
          <div className={styles.titleArea}>
            <div className={styles.pageIconBadge}>
              <ShieldCheck size={26} strokeWidth={2.2} />
            </div>
            <div>
              <h1 className={styles.pageTitle}>Security &amp; Compliance</h1>
              <p className={styles.pageSubtitle}>Keep your institution secure, compliant, and in control.</p>
            </div>
          </div>

          <div className={styles.headerActions}>
            <button
              className={styles.timeframeSelector}
              onClick={() => refetch()}
              disabled={isFetching}
            >
              <RefreshCw size={14} className={isFetching ? 'animate-spin' : ''} />
              <span>Refresh</span>
            </button>
            <button className={styles.timeframeSelector} onClick={handleExportLogs}>
              <Download size={14} />
              <span>Export Audit CSV</span>
            </button>
          </div>
        </div>

        {/* ══ ERROR STATE ══ */}
        {isError && (
          <div style={{ marginBottom: 18 }}>
            <ErrorRetryBanner
              message="Failed to load Security & Compliance overview."
              onRetry={() => refetch()}
            />
          </div>
        )}

        {/* ══ LOADING SKELETON ══ */}
        {isLoading && !securityData && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <SkeletonKpiRow count={4} />
            <div className={styles.dashboardMainRow}>
              {[0, 1, 2].map(i => (
                <div key={i} className={styles.card} style={{ minHeight: 220, display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <SkeletonBlock width="45%" height="15px" />
                  <SkeletonBlock width="100%" height="140px" borderRadius="12px" />
                </div>
              ))}
            </div>
            <SkeletonTable rows={6} cols={7} />
          </div>
        )}

        {/* ══ 4 SECURITY KPIS ══ */}
        {securityData && (
          <>
            <div className={styles.kpiGrid}>
              <div className={styles.kpiCard}>
                <div className={styles.kpiHeader}>
                  <span className={styles.kpiLabel}>Security Score</span>
                  <div className={styles.kpiIconBadge} style={{ background: '#ede9fe', color: '#7c3aed' }}>
                    <ShieldCheck size={18} />
                  </div>
                </div>
                <div className={styles.kpiValue}>{securityData.kpis.security_score.value}</div>
                <div className={`${styles.kpiBadge} ${styles.kpiBadgeUp}`}>
                  <TrendingUp size={12} /> {securityData.kpis.security_score.change}
                </div>
              </div>

              <div className={styles.kpiCard}>
                <div className={styles.kpiHeader}>
                  <span className={styles.kpiLabel}>Active Users</span>
                  <div className={styles.kpiIconBadge} style={{ background: '#dcfce7', color: '#16a34a' }}>
                    <Users size={18} />
                  </div>
                </div>
                <div className={styles.kpiValue}>{securityData.kpis.active_users.value}</div>
                <div className={styles.kpiBadgeSubtitle}>{securityData.kpis.active_users.sub}</div>
              </div>

              <div className={styles.kpiCard}>
                <div className={styles.kpiHeader}>
                  <span className={styles.kpiLabel}>Security Alerts (30d)</span>
                  {Number(securityData.kpis.security_alerts.value) > 0 ? (
                    <div className={styles.kpiIconBadge} style={{ background: '#fee2e2', color: '#dc2626' }}>
                      <AlertTriangle size={18} />
                    </div>
                  ) : (
                    <div className={styles.kpiIconBadge} style={{ background: '#ecfdf5', color: '#059669' }}>
                      <ShieldCheck size={18} />
                    </div>
                  )}
                </div>
                <div className={styles.kpiValue}>{securityData.kpis.security_alerts.value}</div>
                <div className={Number(securityData.kpis.security_alerts.value) > 0 ? `${styles.kpiBadge} ${styles.kpiBadgeDanger}` : styles.kpiBadgeSubtitle}>
                  {securityData.kpis.security_alerts.sub}
                </div>
              </div>

              <div className={styles.kpiCard}>
                <div className={styles.kpiHeader}>
                  <span className={styles.kpiLabel}>Compliance Status</span>
                  <div className={styles.kpiIconBadge} style={{ background: '#f5f3ff', color: '#7c3aed' }}>
                    <CheckCircle2 size={18} />
                  </div>
                </div>
                <div className={styles.kpiValue}>{securityData.kpis.compliance_status.value}</div>
                <div className={styles.kpiBadgeSubtitle}>{securityData.kpis.compliance_status.sub}</div>
              </div>
            </div>

            {/* ══ ROW 2: SECURITY EVENTS TREND, LOGIN LOCATIONS, QUICK ACTIONS ══ */}
            <div className={styles.dashboardMainRow}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Security Events</h2>
                    <span className={styles.cardSubtitle}>Login attempts, policy violations, and system events (last 30 days)</span>
                  </div>
                  <div className={styles.chartLegend}>
                    <span><span className={styles.legendDot} style={{ background: '#7c3aed' }} />Successful logins</span>
                    <span><span className={styles.legendDot} style={{ background: '#ef4444' }} />Failed logins</span>
                    <span><span className={styles.legendDot} style={{ background: '#f59e0b' }} />Policy violations</span>
                  </div>
                </div>

                <div className={styles.chartContainer}>
                  {securityData.trend && securityData.trend.some(d => (d.successful_logins || 0) + (d.failed_logins || 0) + (d.policy_violations || 0) > 0) ? (
                    <SecurityEventsChart data={securityData.trend} />
                  ) : (
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', minHeight: 160, color: '#94a3b8', fontSize: 13 }}>
                      No security events recorded in the last 30 days.
                    </div>
                  )}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Login Locations</h2>
                    <span className={styles.cardSubtitle}>Active user locations (last 30 days)</span>
                  </div>
                </div>

                <div className={styles.securityWorldMapBox}>
                  {(securityData.locations ?? []).length === 0 ? (
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 160, color: '#94a3b8', fontSize: 13, textAlign: 'center', padding: '0 12px' }}>
                      No login location data recorded in the last 30 days.
                    </div>
                  ) : securityData.locations.map((loc, i) => (
                    <div key={i} className={styles.deptItem}>
                      <div className={styles.locationBarItem}>
                        <span style={{ fontWeight: 600 }}>{loc.country}</span>
                        <span>{loc.percent}% ({loc.users} users)</span>
                      </div>
                      <div className={styles.progressBarBg}>
                        <div
                          className={styles.progressBarFill}
                          style={{
                            width: `${loc.percent}%`,
                            background: loc.color || '#7c3aed'
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <h2 className={styles.cardTitle}>Quick Actions</h2>
                </div>

                <div className={styles.quickActionsList}>
                  <div className={styles.quickActionItem} style={{ gap: 12 }} onClick={() => router.push('/institution/profile')}>
                    <div className={styles.quickActionLeft} style={{ minWidth: 0, flex: 1 }}>
                      <div className={styles.quickActionIcon} style={{ flexShrink: 0 }}><Lock size={16} /></div>
                      <div style={{ minWidth: 0 }}>
                        <div className={styles.quickActionTitle} style={{ lineHeight: 1.35, paddingRight: 4 }}>Two-Factor Authentication</div>
                        <div className={styles.quickActionSubtitle}>Manage MFA on your admin account</div>
                      </div>
                    </div>
                    <ChevronRight size={14} color="#94a3b8" style={{ flexShrink: 0 }} />
                  </div>

                  <div className={styles.quickActionItem} style={{ gap: 12 }} onClick={() => router.push('/institution/users')}>
                    <div className={styles.quickActionLeft} style={{ minWidth: 0, flex: 1 }}>
                      <div className={styles.quickActionIcon} style={{ flexShrink: 0 }}><Users size={16} /></div>
                      <div style={{ minWidth: 0 }}>
                        <div className={styles.quickActionTitle} style={{ lineHeight: 1.35, paddingRight: 4 }}>Manage User Access</div>
                        <div className={styles.quickActionSubtitle}>Elevate or restrict privileges</div>
                      </div>
                    </div>
                    <ChevronRight size={14} color="#94a3b8" style={{ flexShrink: 0 }} />
                  </div>

                  <div className={styles.quickActionItem} style={{ gap: 12 }} onClick={handleExportLogs}>
                    <div className={styles.quickActionLeft} style={{ minWidth: 0, flex: 1 }}>
                      <div className={styles.quickActionIcon} style={{ flexShrink: 0 }}><Download size={16} /></div>
                      <div style={{ minWidth: 0 }}>
                        <div className={styles.quickActionTitle} style={{ lineHeight: 1.35, paddingRight: 4 }}>Export Audit Logs</div>
                        <div className={styles.quickActionSubtitle}>Download institution security CSV</div>
                      </div>
                    </div>
                    <ChevronRight size={14} color="#94a3b8" style={{ flexShrink: 0 }} />
                  </div>
                </div>
              </div>
            </div>

            {/* ══ ROW 3: RECENT SECURITY EVENTS & COMPLIANCE FRAMEWORKS ══ */}
            <div className={styles.twoColGrid}>
              <div className={styles.card}>
                <div className={styles.cardHeader}>
                  <div>
                    <h2 className={styles.cardTitle}>Recent Security Events</h2>
                    <span className={styles.cardSubtitle}>Latest security-related activities in your institution</span>
                  </div>
                  <button className={styles.cardAction} onClick={() => router.push('/institution/audit-log')}>
                    View All Logs <ChevronRight size={12} />
                  </button>
                </div>

                <div className={styles.tableWrapper} tabIndex={0}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Event</th>
                        <th>User</th>
                        <th>IP Address</th>
                        <th>Location</th>
                        <th>Severity</th>
                        <th>Time</th>
                      </tr>
                    </thead>
                    <tbody>
                      {eventsPagination.totalItems === 0 ? (
                        <tr>
                          <td colSpan={7} style={{ textAlign: 'center', padding: '32px 16px', color: '#64748b' }}>
                            No security incidents or policy violations recorded in this period.
                          </td>
                        </tr>
                      ) : eventsPagination.pageItems.map((ev, i) => (
                        <tr key={ev.id}>
                          <td>{(eventsPagination.page - 1) * eventsPagination.pageSize + i + 1}</td>
                          <td style={{ fontWeight: 600 }}>{ev.title}</td>
                          <td>{ev.user_name}</td>
                          <td style={{ fontFamily: 'monospace', fontSize: 12 }}>{ev.ip_address}</td>
                          <td>{ev.location}</td>
                          <td>
                            <span className={`${styles.statusBadge} ${
                              ev.severity === 'critical' || ev.severity === 'high'
                                ? styles.statusDanger
                                : ev.severity === 'medium'
                                  ? styles.statusWarning
                                  : styles.statusActive
                            }`}>
                              {ev.severity}
                            </span>
                          </td>
                          <td>{ev.formatted_time}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <TablePagination
                  page={eventsPagination.page}
                  totalItems={eventsPagination.totalItems}
                  pageSize={eventsPagination.pageSize}
                  onPageChange={eventsPagination.setPage}
                  onPageSizeChange={eventsPagination.setPageSize}
                  itemLabel="events"
                />
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
                <div className={styles.card}>
                  <div className={styles.cardHeader}>
                    <h2 className={styles.cardTitle}>Compliance Frameworks</h2>
                    <button className={styles.cardAction} onClick={() => router.push('/institution/ai-usage?tab=safety')}>
                      AI Governance
                    </button>
                  </div>

                  <div className={styles.frameworkList}>
                    {(securityData.compliance_frameworks ?? []).map((cf, i) => {
                      const isCompliant = /compliant|active|verified/i.test(cf.status || '');
                      return (
                        <div key={i} className={styles.frameworkItem}>
                          <div className={styles.frameworkLeft}>
                            {isCompliant ? (
                              <CheckCircle2 size={18} color="#16a34a" />
                            ) : (
                              <AlertTriangle size={18} color="#d97706" />
                            )}
                            <div>
                              <div className={styles.frameworkName}>{cf.name}</div>
                              <div className={styles.frameworkDesc}>{cf.title}</div>
                            </div>
                          </div>
                          <span className={`${styles.statusBadge} ${isCompliant ? styles.statusActive : styles.statusWarning}`}>
                            {cf.status}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className={styles.card}>
                  <div className={styles.cardHeader}>
                    <h2 className={styles.cardTitle}>Data Retention</h2>
                    <button className={styles.cardAction} onClick={openRetentionModal}>
                      Configure
                    </button>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {Object.entries(securityData.data_retention ?? {})
                      .filter(([k]) => k !== 'enabled')
                      .map(([k, v]) => (
                        <div key={k} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                          <span style={{ color: '#475569', textTransform: 'capitalize' }}>{k.replace(/_/g, ' ')}</span>
                          <span style={{ fontWeight: 700, color: '#0f172a' }}>{String(v)}</span>
                        </div>
                      ))}
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </div>

      {/* ══ DATA RETENTION MODAL ══ */}
      {retentionModalOpen && (
        <div
          className={styles.modalOverlay}
          onClick={() => setRetentionModalOpen(false)}
        >
          <div
            className={styles.modalContent}
            style={{ maxWidth: 460 }}
            onClick={e => e.stopPropagation()}
          >
            <div className={styles.modalHeader}>
              <h3>Configure Data Retention</h3>
              <button className={styles.modalCloseBtn} onClick={() => setRetentionModalOpen(false)} aria-label="Close">
                <X size={16} />
              </button>
            </div>
            <div className={styles.modalBody} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <p style={{ margin: 0, fontSize: 13, color: '#64748b' }}>
                Set how long your institution retains operational, AI interaction, and security audit records.
              </p>
              {Object.entries(retentionDraft).map(([key, val]) => (
                <label key={key} style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 13, fontWeight: 600, color: '#0f172a' }}>
                  <span style={{ textTransform: 'capitalize' }}>{key.replace(/_/g, ' ')}</span>
                  <select
                    value={val}
                    onChange={e => setRetentionDraft(prev => ({ ...prev, [key]: e.target.value }))}
                    style={{ padding: '9px 12px', borderRadius: 10, border: '1px solid #d8d2ea', fontSize: 13, background: '#fff' }}
                  >
                    {!RETENTION_OPTIONS.includes(val) && <option value={val}>{val}</option>}
                    {RETENTION_OPTIONS.map(opt => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <div className={styles.modalFooter}>
              <button className={styles.btnSecondary} onClick={() => setRetentionModalOpen(false)}>
                Cancel
              </button>
              <button className={styles.btnPrimary} disabled={savingRetention} onClick={handleSaveRetention}>
                <Save size={14} /> {savingRetention ? 'Saving...' : 'Save Policy'}
              </button>
            </div>
          </div>
        </div>
      )}
    </InstitutionShell>
  );
}

// ── Recharts Security Events Chart ───────────────────────────────────────────
function SecurityEventsChart({ data }: { data: { label: string; successful_logins: number; failed_logins: number; policy_violations: number }[] }) {
  return (
    <div style={{ width: '100%', height: 220 }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 12, right: 16, left: -12, bottom: 4 }}>
          <defs>
            <linearGradient id="secSuccessGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#7c3aed" stopOpacity={0.2} />
              <stop offset="95%" stopColor="#7c3aed" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="secFailedGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#ef4444" stopOpacity={0.18} />
              <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="secViolationGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.18} />
              <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: '#475569', fontSize: 11 }}
            axisLine={{ stroke: '#e2e8f0' }}
            tickLine={false}
            interval="preserveStartEnd"
            minTickGap={24}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: '#475569', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '10px',
              boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
              fontSize: '12px',
              color: '#0f172a',
            }}
            labelStyle={{ fontWeight: 700, color: '#0f172a', marginBottom: 4 }}
          />
          <Area
            type="monotone"
            dataKey="successful_logins"
            name="Successful logins"
            stroke="#7c3aed"
            strokeWidth={2}
            fill="url(#secSuccessGrad)"
            activeDot={{ r: 4 }}
          />
          <Area
            type="monotone"
            dataKey="failed_logins"
            name="Failed logins"
            stroke="#ef4444"
            strokeWidth={2}
            fill="url(#secFailedGrad)"
            activeDot={{ r: 4 }}
          />
          <Area
            type="monotone"
            dataKey="policy_violations"
            name="Policy violations"
            stroke="#f59e0b"
            strokeWidth={2}
            fill="url(#secViolationGrad)"
            activeDot={{ r: 4 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
