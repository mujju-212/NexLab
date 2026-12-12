'use client';

import { useState } from 'react';
import {
  Activity,
  BarChart3,
  Clock,
  Download,
  FileText,
  Loader2,
  Shield,
  Sparkles,
  Users,
} from 'lucide-react';
import AdminShell from '@/components/layout/AdminShell';
import { toast } from '@/components/ui/toast';
import { adminService, downloadAdminBlob } from '@/services/admin.service';
import styles from './page.module.css';

type ReportId =
  | 'users-csv'
  | 'activity-csv'
  | 'audit-csv'
  | 'cross-institution'
  | 'sessions-trend'
  | 'groq-trend'
  | 'groq-usage'
  | 'overview';

const REPORTS: {
  id: ReportId;
  Icon: typeof FileText;
  title: string;
  desc: string;
  format: 'CSV' | 'JSON';
  mode: 'blob' | 'client-csv';
}[] = [
  {
    id: 'audit-csv',
    Icon: Shield,
    title: 'Audit Log Export (30 days)',
    desc: 'Platform audit trail from the last 30 days for compliance review.',
    format: 'CSV',
    mode: 'blob',
  },
  {
    id: 'users-csv',
    Icon: Users,
    title: 'Platform Users Export',
    desc: 'Full user directory across institutions and direct learner accounts.',
    format: 'CSV',
    mode: 'blob',
  },
  {
    id: 'activity-csv',
    Icon: Activity,
    title: 'Platform Activity Export',
    desc: 'Recent cross-tenant activity summary streamed from the server.',
    format: 'CSV',
    mode: 'blob',
  },
  {
    id: 'cross-institution',
    Icon: Users,
    title: 'Cross-Institution Analytics',
    desc: 'Per-institution users, session counts, and sessions per user.',
    format: 'CSV',
    mode: 'client-csv',
  },
  {
    id: 'sessions-trend',
    Icon: Activity,
    title: 'Sessions Trend (14 days)',
    desc: 'Daily lab session counts platform-wide over the last two weeks.',
    format: 'CSV',
    mode: 'client-csv',
  },
  {
    id: 'groq-trend',
    Icon: Sparkles,
    title: 'AI Usage Trend (7 days)',
    desc: 'Daily AI call volume across all institutions for the past week.',
    format: 'CSV',
    mode: 'client-csv',
  },
  {
    id: 'groq-usage',
    Icon: BarChart3,
    title: 'AI Usage by Institution (Today)',
    desc: "Today's per-institution AI calls, tokens, and estimated INR cost.",
    format: 'CSV',
    mode: 'client-csv',
  },
  {
    id: 'overview',
    Icon: FileText,
    title: 'Platform Overview Summary (30 days)',
    desc: 'Key metrics snapshot of users, sessions, and active institutions.',
    format: 'CSV',
    mode: 'client-csv',
  },
];

const csvEscape = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;

function saveCsv(filename: string, header: string[], rows: (string | number | null | undefined)[][]) {
  const csv = [header, ...rows].map((r) => r.map(csvEscape).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const stamp = () => new Date().toISOString().slice(0, 10);

export default function ReportsPage() {
  const [generating, setGenerating] = useState<ReportId | null>(null);

  const handleGenerate = async (id: ReportId) => {
    setGenerating(id);
    try {
      switch (id) {
        case 'audit-csv':
          await downloadAdminBlob('/admin/governance/audit-logs/export?days=30', `nexlab_audit_30d_${stamp()}.csv`);
          toast.success('Audit log CSV exported.');
          break;
        case 'users-csv':
          await downloadAdminBlob('/admin/analytics/export?report=users', `nexlab_users_${stamp()}.csv`);
          toast.success('Users CSV exported.');
          break;
        case 'activity-csv':
          await downloadAdminBlob('/admin/analytics/export?report=activity', `nexlab_activity_${stamp()}.csv`);
          toast.success('Activity CSV exported.');
          break;
        case 'cross-institution': {
          const rows = await adminService.getCrossInstitutionAnalytics();
          saveCsv(
            `cross_institution_analytics_${stamp()}.csv`,
            ['Institution', 'Plan', 'Users', 'Sessions', 'Sessions Per User'],
            rows.map((r) => [r.name, r.plan, r.users, r.sessions, r.sessions_per_user]),
          );
          toast.success(`Exported ${rows.length} institutions.`);
          break;
        }
        case 'sessions-trend': {
          const trend = await adminService.getSessionsTrend(14);
          saveCsv(`sessions_trend_14d_${stamp()}.csv`, ['Date', 'Sessions'], trend.map((t) => [t.date, t.sessions]));
          toast.success('Sessions trend exported.');
          break;
        }
        case 'groq-trend': {
          const trend = await adminService.getGroqTrend(7);
          saveCsv(`ai_usage_trend_7d_${stamp()}.csv`, ['Date', 'AI Calls'], trend.map((t) => [t.date, t.total]));
          toast.success('AI usage trend exported.');
          break;
        }
        case 'groq-usage': {
          const { usage } = await adminService.getGroqUsage();
          saveCsv(
            `ai_usage_today_${stamp()}.csv`,
            ['Institution ID', 'Institution Name', 'Calls', 'Tokens', 'Cost INR'],
            usage.map((u) => [u.institution_id, u.institution_name ?? '', u.count, u.tokens ?? 0, Math.round((u.cost_usd ?? 0) * 83 * 100) / 100]),
          );
          toast.success('Today AI usage exported.');
          break;
        }
        case 'overview': {
          const ov = await adminService.getAnalyticsOverview(30);
          saveCsv(
            `platform_overview_30d_${stamp()}.csv`,
            ['Metric', 'Value'],
            [
              ['Period (days)', ov.period_days],
              ['Total Users', ov.total_users],
              ['New Users (period)', ov.new_users],
              ['Total Sessions', ov.total_sessions],
              ['Sessions In Period', ov.sessions_in_period],
              ['Active Institutions', ov.active_institutions],
            ],
          );
          toast.success('Platform overview exported.');
          break;
        }
      }
    } catch {
      toast.error('Export failed. Verify backend connectivity and admin access.');
    } finally {
      setGenerating(null);
    }
  };

  return (
    <AdminShell activePage="Reports & Exports">
      <div className={styles.page}>
        <div className={styles.header}>
          <div>
            <h1 className={styles.title}>Reports &amp; Exports</h1>
            <p className={styles.subtitle}>
              Download up-to-date CSV reports from platform analytics, user directories, and audit logs.
            </p>
          </div>
          <span className={styles.metaSummary}>{REPORTS.length} available exports</span>
        </div>

        <div className={styles.sourceLegend} role="note" aria-label="Export source types">
          <span className={styles.sourceLegendItem}>
            <span className={styles.sourceDotServer} aria-hidden="true" />
            <span>
              <strong>Server export</strong> — generated and streamed directly by the backend ({REPORTS.filter((r) => r.mode === 'blob').length} reports)
            </span>
          </span>
          <span className={styles.sourceLegendItem}>
            <span className={styles.sourceDotSnapshot} aria-hidden="true" />
            <span>
              <strong>Live snapshot</strong> — compiled in-browser from live API telemetry ({REPORTS.filter((r) => r.mode === 'client-csv').length} reports)
            </span>
          </span>
        </div>

        <div className={styles.grid}>
          {REPORTS.map((r) => {
            const Icon = r.Icon;
            const busy = generating === r.id;
            const isServer = r.mode === 'blob';
            return (
              <div key={r.id} className={styles.card}>
                <div className={styles.cardTop}>
                  <div className={styles.iconBox}>
                    <Icon size={18} />
                  </div>
                  <div className={styles.cardText}>
                    <h2 className={styles.cardTitle}>{r.title}</h2>
                    <p className={styles.cardDesc}>{r.desc}</p>
                  </div>
                </div>

                <div className={styles.cardFooter}>
                  <span
                    className={styles.metaTag}
                    title={
                      isServer
                        ? 'Generated and streamed directly from the backend export endpoint.'
                        : 'Built in-browser from current live API telemetry at download time.'
                    }
                  >
                    <Clock size={12} /> {isServer ? 'Server export' : 'Live snapshot'} · {r.format}
                  </span>
                  <button
                    type="button"
                    disabled={busy || generating !== null}
                    onClick={() => void handleGenerate(r.id)}
                    className={styles.downloadBtn}
                  >
                    {busy ? <Loader2 size={13} className="spin" /> : <Download size={13} />}
                    {busy ? 'Exporting…' : `Download ${r.format}`}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </AdminShell>
  );
}
