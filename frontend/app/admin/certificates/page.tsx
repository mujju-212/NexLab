'use client';

import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import AdminShell from '@/components/layout/AdminShell';
import RouteSkeleton from '@/components/layout/RouteSkeleton';
import { TablePagination } from '@/components/ui/TablePagination';
import { toast } from '@/components/ui/toast';
import { confirmDialog } from '@/components/ui/confirm';
import {
  Award, CheckCircle2, ShieldAlert, LayoutTemplate, Plus, Search,
  RefreshCw, Copy, Check, RotateCcw, Ban, Pencil, Trash2, X, Loader2, ExternalLink,
} from 'lucide-react';
import { apiClient } from '@/services/api-client';
import { adminOpsService, type CertificateTemplate } from '@/services/admin.service';
import {
  CERTIFICATE_VARIANT_LIST,
  resolveCertificateVariant,
} from '@/lib/certificate-variants';
import userStyles from '../users/page.module.css';
import certStyles from './page.module.css';

interface IssuedCertRow {
  id: string;
  certificate_code: string;
  user_id: string;
  institution_id: string | null;
  course_slug: string | null;
  course_title: string;
  track_type: string;
  template_id: string | null;
  status: 'active' | 'revoked' | string;
  issued_at: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
  recipient_name: string;
  template?: CertificateTemplate | null;
}

const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return '—';
  const d = new Date(iso.replace(/\+00:00Z$/i, 'Z'));
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

type Tab = 'registry' | 'templates';

export default function CertificatesPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>('registry');

  // Registry filters
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'revoked'>('all');
  const [trackFilter, setTrackFilter] = useState<'all' | 'course' | 'study_plan' | 'contest' | 'manual'>('all');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);

  // Issue certificate modal
  const [issueOpen, setIssueOpen] = useState(false);
  const [issueForm, setIssueForm] = useState({
    user_id: '',
    course_title: '',
    course_slug: '',
    track_type: 'manual',
    template_id: '',
    recipient_name: '',
    notes: '',
  });

  // Revoke modal
  const [revokeTarget, setRevokeTarget] = useState<IssuedCertRow | null>(null);
  const [revokeReason, setRevokeReason] = useState('');

  // Template modal
  const [tplOpen, setTplOpen] = useState(false);
  const [editingTpl, setEditingTpl] = useState<CertificateTemplate | null>(null);
  const [tplForm, setTplForm] = useState({
    name: '',
    slug: '',
    issuer_name: 'NexLab',
    accent_color: '#7c3aed',
    layout_style: 'executive_parchment' as string,
    description: '',
    signatory_name: '',
    signatory_title: '',
    is_default: false,
    is_active: true,
  });

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data: certRes, isLoading, isFetching, refetch } = useQuery({
    queryKey: ['admin-certificates', { statusFilter, trackFilter, debouncedSearch, page, pageSize }],
    queryFn: async () => {
      const { data } = await apiClient.get('/admin/certificates', {
        params: {
          status: statusFilter === 'all' ? undefined : statusFilter,
          track_type: trackFilter === 'all' ? undefined : trackFilter,
          search: debouncedSearch || undefined,
          page,
          per_page: pageSize,
        },
      });
      return data as {
        total: number;
        page: number;
        per_page: number;
        pages: number;
        certificates: IssuedCertRow[];
        summary?: { total?: number; active?: number; revoked?: number };
      };
    },
    placeholderData: (prev) => prev,
  });

  const { data: templatesRes, isLoading: tplLoading } = useQuery({
    queryKey: ['admin-certificate-templates'],
    queryFn: () => adminOpsService.getCertificateTemplates(),
  });

  const certificates = certRes?.certificates ?? [];
  const total = certRes?.total ?? 0;
  const templates = templatesRes?.templates ?? [];

  const summary = certRes?.summary;
  const activeCount = summary?.active ?? (statusFilter === 'active' ? total : certificates.filter((c) => ['active', 'valid', 'issued'].includes(c.status)).length);
  const revokedCount = summary?.revoked ?? (statusFilter === 'revoked' ? total : certificates.filter((c) => c.status === 'revoked').length);
  const totalIssuedKpi = summary?.total ?? total;

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin-certificates'] });
    void queryClient.invalidateQueries({ queryKey: ['admin-certificate-templates'] });
  };

  const issueMutation = useMutation({
    mutationFn: async () => {
      const payload: Record<string, unknown> = {
        user_id: issueForm.user_id.trim(),
        course_title: issueForm.course_title.trim(),
        track_type: issueForm.track_type,
      };
      if (issueForm.course_slug.trim()) payload.course_slug = issueForm.course_slug.trim();
      if (issueForm.template_id) payload.template_id = issueForm.template_id;
      if (issueForm.recipient_name.trim()) payload.recipient_name = issueForm.recipient_name.trim();
      if (issueForm.notes.trim()) payload.metadata = { notes: issueForm.notes.trim() };
      const { data } = await apiClient.post('/admin/certificates', payload);
      return data;
    },
    onSuccess: () => {
      toast.success('Certificate issued.');
      setIssueOpen(false);
      setIssueForm({ user_id: '', course_title: '', course_slug: '', track_type: 'manual', template_id: '', recipient_name: '', notes: '' });
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not issue certificate.'),
  });

  const reissueMutation = useMutation({
    mutationFn: (certId: string) => adminOpsService.reissueCertificate(certId),
    onSuccess: () => { toast.success('Certificate reissued with a new verification code.'); invalidateAll(); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not reissue certificate.'),
  });

  const revokeMutation = useMutation({
    mutationFn: ({ certId, reason }: { certId: string; reason: string }) => adminOpsService.revokeCertificate(certId, reason),
    onSuccess: () => { toast.success('Certificate revoked.'); setRevokeTarget(null); setRevokeReason(''); invalidateAll(); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not revoke certificate.'),
  });

  const saveTplMutation = useMutation({
    mutationFn: async () => {
      if (editingTpl) {
        return adminOpsService.updateCertificateTemplate(editingTpl.id, {
          name: tplForm.name.trim(),
          issuer_name: tplForm.issuer_name.trim() || 'NexLab',
          accent_color: tplForm.accent_color || '#7c3aed',
          layout_style: tplForm.layout_style || 'executive_parchment',
          description: tplForm.description.trim() || null,
          signatory_name: tplForm.signatory_name.trim() || null,
          signatory_title: tplForm.signatory_title.trim() || null,
          is_default: tplForm.is_default,
          is_active: tplForm.is_active,
        });
      }
      return adminOpsService.createCertificateTemplate({
        name: tplForm.name.trim(),
        slug: tplForm.slug.trim().toLowerCase(),
        issuer_name: tplForm.issuer_name.trim() || 'NexLab',
        accent_color: tplForm.accent_color || '#7c3aed',
        layout_style: tplForm.layout_style || 'executive_parchment',
        description: tplForm.description.trim() || null,
        signatory_name: tplForm.signatory_name.trim() || null,
        signatory_title: tplForm.signatory_title.trim() || null,
        is_default: tplForm.is_default,
        is_active: tplForm.is_active,
      });
    },
    onSuccess: () => {
      toast.success(editingTpl ? 'Template updated.' : 'Template created.');
      setTplOpen(false);
      setEditingTpl(null);
      invalidateAll();
    },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not save template.'),
  });

  const deleteTplMutation = useMutation({
    mutationFn: (id: string) => adminOpsService.deleteCertificateTemplate(id),
    onSuccess: () => { toast.success('Template deleted.'); invalidateAll(); },
    onError: (e: unknown) => toast.error((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not delete template.'),
  });

  const openCreateTemplate = () => {
    setEditingTpl(null);
    setTplForm({
      name: '',
      slug: '',
      issuer_name: 'NexLab',
      accent_color: '#7c3aed',
      layout_style: 'executive_parchment' as string,
      description: '',
      signatory_name: '',
      signatory_title: '',
      is_default: false,
      is_active: true,
    });
    setTplOpen(true);
  };

  const openEditTemplate = (t: CertificateTemplate) => {
    setEditingTpl(t);
    setTplForm({
      name: t.name || '',
      slug: t.slug || '',
      issuer_name: t.issuer_name || 'NexLab',
      accent_color: t.accent_color || '#7c3aed',
      layout_style: t.layout_style || 'executive_parchment',
      description: t.description || '',
      signatory_name: t.signatory_name || '',
      signatory_title: t.signatory_title || '',
      is_default: Boolean(t.is_default),
      is_active: t.is_active !== false,
    });
    setTplOpen(true);
  };

  const copyVerifyLink = (code: string) => {
    const origin = typeof window !== 'undefined' ? window.location.origin : '';
    const url = `${origin}/verify/${encodeURIComponent(code)}`;
    void navigator.clipboard.writeText(url);
    setCopiedCode(code);
    toast.success('Verification link copied.');
    setTimeout(() => setCopiedCode(null), 1800);
  };

  if (isLoading && !certRes) {
    return (
      <AdminShell activePage="Certificates">
        <RouteSkeleton label="Loading certificates…" variant="table" />
      </AdminShell>
    );
  }

  return (
    <AdminShell activePage="Certificates">
      <div className={certStyles.pageWrap}>
      <div className={userStyles.pageHeader}>
        <div>
          <h1 className={userStyles.pageTitle}>Certificates</h1>
          <p className={userStyles.pageSubtitle}>
            Manage issued credentials, public verification codes, and reusable certificate templates.
          </p>
        </div>
        <div className={userStyles.headerActions}>
          <button type="button" className={userStyles.btnSecondary} onClick={() => void refetch()} disabled={isFetching}>
            <RefreshCw size={14} className={isFetching ? 'spin' : undefined} /> Refresh
          </button>
          {tab === 'templates' ? (
            <button type="button" className={userStyles.btnPrimary} onClick={openCreateTemplate}>
              <Plus size={14} /> New Template
            </button>
          ) : (
            <button type="button" className={userStyles.btnPrimary} onClick={() => setIssueOpen(true)}>
              <Plus size={14} /> Issue Certificate
            </button>
          )}
        </div>
      </div>

      {/* KPI Strip */}
      <div className={`${userStyles.summaryGrid4} ${certStyles.kpiGrid}`}>
        <div className={userStyles.summaryCard}>
          <div className={userStyles.summaryIcon} style={{ background: '#f5f3ff', color: '#7c3aed' }}><Award size={18} /></div>
          <div><p className={userStyles.summaryLabel}>Total Issued</p><p className={userStyles.summaryValue}>{totalIssuedKpi.toLocaleString()}</p><span style={{ fontSize: 11.5, color: '#64748b' }}>All credentials</span></div>
        </div>
        <div className={userStyles.summaryCard}>
          <div className={userStyles.summaryIcon} style={{ background: '#ecfdf5', color: '#059669' }}><CheckCircle2 size={18} /></div>
          <div><p className={userStyles.summaryLabel}>Active</p><p className={userStyles.summaryValue}>{activeCount.toLocaleString()}</p><span style={{ fontSize: 11.5, color: '#64748b' }}>Valid &amp; verifiable</span></div>
        </div>
        <div className={userStyles.summaryCard}>
          <div className={userStyles.summaryIcon} style={{ background: '#fef2f2', color: '#dc2626' }}><ShieldAlert size={18} /></div>
          <div><p className={userStyles.summaryLabel}>Revoked</p><p className={userStyles.summaryValue}>{revokedCount.toLocaleString()}</p><span style={{ fontSize: 11.5, color: '#64748b' }}>Invalidated</span></div>
        </div>
        <div className={userStyles.summaryCard}>
          <div className={userStyles.summaryIcon} style={{ background: '#f1f5f9', color: '#334155' }}><LayoutTemplate size={18} /></div>
          <div><p className={userStyles.summaryLabel}>Templates</p><p className={userStyles.summaryValue}>{templates.length}</p><span style={{ fontSize: 11.5, color: '#64748b' }}>Reusable layouts</span></div>
        </div>
      </div>

      {/* Tabs */}
      <div className={userStyles.tabs} style={{ marginBottom: 16 }}>
        <button type="button" className={`${userStyles.tab} ${tab === 'registry' ? userStyles.tabActive : ''}`} onClick={() => setTab('registry')}>
          Issued Registry ({totalIssuedKpi.toLocaleString()})
        </button>
        <button type="button" className={`${userStyles.tab} ${tab === 'templates' ? userStyles.tabActive : ''}`} onClick={() => setTab('templates')}>
          Certificate Templates ({templates.length})
        </button>
      </div>

      {/* TAB 1: Issued Registry */}
      {tab === 'registry' && (
        <>
          <div className={`${userStyles.toolBar} ${certStyles.toolbarBalanced}`}>
            <div className={`${userStyles.searchBox} ${certStyles.searchBoxFlex}`}>
              <Search size={15} color="#64748b" />
              <input
                className={userStyles.searchInput}
                placeholder="Search code, recipient, course…"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <div className={`${userStyles.toolRight} ${certStyles.filterGroup}`}>
              <select
                className={userStyles.select}
                value={trackFilter}
                onChange={(e) => { setTrackFilter(e.target.value as 'all' | 'course' | 'study_plan' | 'contest' | 'manual'); setPage(1); }}
                aria-label="Filter by track type"
              >
                <option value="all">All tracks</option>
                <option value="course">Course</option>
                <option value="study_plan">Study Plan</option>
                <option value="contest">Contest</option>
                <option value="manual">Manual</option>
              </select>
              <select
                className={userStyles.select}
                value={statusFilter}
                onChange={(e) => { setStatusFilter(e.target.value as 'all' | 'active' | 'revoked'); setPage(1); }}
                aria-label="Filter by certificate status"
              >
                <option value="all">All statuses</option>
                <option value="active">Active</option>
                <option value="revoked">Revoked</option>
              </select>
            </div>
          </div>

          <div className={userStyles.tableWrap}>
            {certificates.length === 0 ? (
              (() => {
                const hasActiveFilters = Boolean(debouncedSearch || statusFilter !== 'all' || trackFilter !== 'all');
                if (hasActiveFilters) {
                  return (
                    <div className={certStyles.emptyState}>
                      <div className={certStyles.emptyIcon}><Search size={20} /></div>
                      <p className={certStyles.emptyTitle}>No certificates match these filters.</p>
                      <p className={certStyles.emptySub}>Try adjusting your search query, track, or status filter.</p>
                      <button
                        type="button"
                        className={userStyles.btnSecondary}
                        onClick={() => { setSearchInput(''); setDebouncedSearch(''); setTrackFilter('all'); setStatusFilter('all'); setPage(1); }}
                      >
                        Clear filters
                      </button>
                    </div>
                  );
                }
                return (
                  <div className={certStyles.emptyState}>
                    <div className={certStyles.emptyIcon}><Award size={20} /></div>
                    <p className={certStyles.emptyTitle}>No certificates issued yet.</p>
                    <p className={certStyles.emptySub}>Issue a verified credential manually or wait for learners to complete eligible tracks.</p>
                    <button type="button" className={userStyles.btnPrimary} onClick={() => setIssueOpen(true)}>
                      <Plus size={14} /> Issue Certificate
                    </button>
                  </div>
                );
              })()
            ) : (
              <>
              <div className={certStyles.mobileCertCards}>
                {certificates.map((c) => (
                  <article key={`m-${c.id}`} className={certStyles.mobileCertCard}>
                    <div className={certStyles.mobileCertTop}>
                      <code className={userStyles.code} style={{ whiteSpace: 'nowrap' }}>{c.certificate_code}</code>
                      <span className={`${userStyles.pill} ${['active', 'valid', 'issued'].includes(c.status) ? userStyles.pillGreen : userStyles.pillRed}`}>
                        ● {c.status.charAt(0).toUpperCase() + c.status.slice(1)}
                      </span>
                    </div>
                    <div className={certStyles.mobileCertRecipient}>{c.recipient_name}</div>
                    <div className={certStyles.mobileCertCourse}>{c.course_title}</div>
                    <div className={certStyles.mobileCertMeta}>
                      <span className={`${userStyles.pill} ${userStyles.pillGray}`}>
                        {c.track_type.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}
                      </span>
                      <span>{fmtDate(c.issued_at)}</span>
                    </div>
                    <div className={certStyles.mobileCertActions}>
                      <button type="button" className={userStyles.actionBtn} onClick={() => copyVerifyLink(c.certificate_code)}>
                        {copiedCode === c.certificate_code ? <Check size={13} /> : <Copy size={13} />} Copy Link
                      </button>
                      <a
                        href={`/verify/${encodeURIComponent(c.certificate_code)}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className={userStyles.actionBtn}
                        style={{ textDecoration: 'none' }}
                      >
                        <ExternalLink size={13} /> Verify
                      </a>
                      {['active', 'valid', 'issued'].includes(c.status) && (
                        <button
                          type="button"
                          className={`${userStyles.actionBtn} ${userStyles.actionBtnDanger}`}
                          onClick={() => { setRevokeTarget(c); setRevokeReason(''); }}
                        >
                          <Ban size={13} /> Revoke
                        </button>
                      )}
                    </div>
                  </article>
                ))}
              </div>
              <div className={`${userStyles.tableScroll} ${certStyles.desktopCertTable}`}>
                <table className={userStyles.table}>
                  <thead>
                    <tr>
                      <th>Verification Code</th>
                      <th>Recipient</th>
                      <th>Course / Title</th>
                      <th>Track</th>
                      <th>Issued Date</th>
                      <th>Status</th>
                      <th style={{ textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {certificates.map((c) => (
                      <tr key={c.id}>
                        <td><code className={userStyles.code}>{c.certificate_code}</code></td>
                        <td style={{ fontWeight: 700, color: '#0f172a' }}>{c.recipient_name}</td>
                        <td>{c.course_title}</td>
                        <td>
                          <span className={`${userStyles.pill} ${userStyles.pillGray}`}>
                            {c.track_type.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}
                          </span>
                        </td>
                        <td style={{ whiteSpace: 'nowrap' }}>{fmtDate(c.issued_at)}</td>
                        <td>
                          <span className={`${userStyles.pill} ${['active', 'valid', 'issued'].includes(c.status) ? userStyles.pillGreen : userStyles.pillRed}`}>
                            ● {c.status.charAt(0).toUpperCase() + c.status.slice(1)}
                          </span>
                        </td>
                        <td>
                          <div className={userStyles.actions}>
                            <button type="button" className={userStyles.actionBtn} onClick={() => copyVerifyLink(c.certificate_code)} title="Copy verify link">
                              {copiedCode === c.certificate_code ? <Check size={13} /> : <Copy size={13} />} Copy Link
                            </button>
                            <a
                              href={`/verify/${encodeURIComponent(c.certificate_code)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className={userStyles.actionBtn}
                              style={{ textDecoration: 'none' }}
                              title="Open public verify page"
                            >
                              <ExternalLink size={13} />
                            </a>
                            <button
                              type="button"
                              className={userStyles.actionBtn}
                              disabled={reissueMutation.isPending}
                              onClick={async () => {
                                const ok = await confirmDialog({
                                  title: 'Reissue certificate?',
                                  message: `Issue a new verification code for ${c.recipient_name} (${c.course_title})?`,
                                  confirmLabel: 'Reissue',
                                });
                                if (ok) reissueMutation.mutate(c.id);
                              }}
                              title="Reissue certificate"
                            >
                              <RotateCcw size={13} /> Reissue
                            </button>
                            {['active', 'valid', 'issued'].includes(c.status) && (
                              <button
                                type="button"
                                className={`${userStyles.actionBtn} ${userStyles.actionBtnDanger}`}
                                onClick={() => { setRevokeTarget(c); setRevokeReason(''); }}
                                title="Revoke certificate"
                              >
                                <Ban size={13} /> Revoke
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              </>
            )}
            <TablePagination
              page={page}
              totalItems={total}
              pageSize={pageSize}
              onPageChange={setPage}
              onPageSizeChange={(s) => { setPageSize(s); setPage(1); }}
              pageSizeOptions={[10, 20, 50]}
              itemLabel="certificates"
            />
          </div>
        </>
      )}

      {/* TAB 2: Certificate Templates */}
      {tab === 'templates' && (
        tplLoading ? (
          <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b' }}>Loading templates…</div>
        ) : templates.length === 0 ? (
          <div className={userStyles.card} style={{ textAlign: 'center', padding: '3rem' }}>
            <p style={{ margin: '0 0 12px', color: '#475569' }}>No certificate templates configured yet.</p>
            <button type="button" className={userStyles.btnPrimary} onClick={openCreateTemplate}>
              <Plus size={14} /> Create first template
            </button>
          </div>
        ) : (
          <div className={certStyles.templateGrid}>
            {templates.map((t) => (
              <div key={t.id} className={certStyles.templateCard}>
                <div className={certStyles.templateBanner} style={{ background: t.accent_color || '#7c3aed' }} />
                <div className={certStyles.templateBody}>
                  <div className={certStyles.templateHeader}>
                    <div>
                      <h3 className={certStyles.templateName}>{t.name}</h3>
                      <p className={certStyles.templateSlug}>{t.slug || t.id}</p>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      {t.is_default && <span className={`${userStyles.pill} ${userStyles.pillIndigo}`}>Default</span>}
                      <span className={`${userStyles.pill} ${t.is_active !== false ? userStyles.pillGreen : userStyles.pillGray}`}>
                        {t.is_active !== false ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                  </div>
                  {t.description && <p className={certStyles.templateDesc}>{t.description}</p>}
                  <div className={certStyles.templateMeta}>
                    <div>
                      <span className={certStyles.metaLabel}>Issuer</span>
                      <span className={certStyles.metaValue}>{t.issuer_name || 'NexLab'}</span>
                    </div>
                    <div>
                      <span className={certStyles.metaLabel}>Signatory</span>
                      <span className={certStyles.metaValue}>{t.signatory_name || '—'}</span>
                    </div>
                  </div>
                </div>
                <div className={certStyles.templateFooter}>
                  <span style={{ fontSize: 12, color: '#64748b', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <span>{resolveCertificateVariant(t.layout_style).label}</span>
                    <span>·</span>
                    <code>{t.accent_color || '#7c3aed'}</code>
                  </span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button type="button" className={userStyles.actionBtn} onClick={() => openEditTemplate(t)}>
                      <Pencil size={13} /> Edit
                    </button>
                    <button
                      type="button"
                      className={`${userStyles.actionBtn} ${userStyles.actionBtnDanger}`}
                      onClick={async () => {
                        if (await confirmDialog({ title: 'Delete template?', message: `Delete "${t.name}"? Templates in use cannot be deleted.`, confirmLabel: 'Delete', danger: true })) {
                          deleteTplMutation.mutate(t.id);
                        }
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )
      )}

      {/* Issue Certificate Modal */}
      {issueOpen && (
        <div className={`${userStyles.modalBackdrop} ${certStyles.modalBackdropTop}`} onClick={() => !issueMutation.isPending && setIssueOpen(false)}>
          <div className={`${userStyles.modalCard} ${certStyles.modalCardMobile}`} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={userStyles.modalHeader}>
              <div>
                <h2 className={userStyles.modalTitle}>Issue Certificate</h2>
                <p className={userStyles.modalSubtitle}>Manually award a verifiable certificate to a user.</p>
              </div>
              <button type="button" className={userStyles.actionBtn} onClick={() => setIssueOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); issueMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className={userStyles.fieldLabel} htmlFor="issue-uid">User ID (required)</label>
                <input id="issue-uid" className={userStyles.fieldInput} required value={issueForm.user_id} onChange={(e) => setIssueForm((f) => ({ ...f, user_id: e.target.value }))} placeholder="User UUID" />
              </div>
              <div>
                <label className={userStyles.fieldLabel} htmlFor="issue-title">Course / Credential Title (required)</label>
                <input id="issue-title" className={userStyles.fieldInput} required value={issueForm.course_title} onChange={(e) => setIssueForm((f) => ({ ...f, course_title: e.target.value }))} placeholder="e.g. Data Structures & Algorithms" />
              </div>
              <div className={certStyles.modalFormRow2}>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="issue-track">Track Type</label>
                  <select id="issue-track" className={userStyles.fieldInput} value={issueForm.track_type} onChange={(e) => setIssueForm((f) => ({ ...f, track_type: e.target.value }))}>
                    <option value="manual">Manual</option>
                    <option value="course">Course</option>
                    <option value="study_plan">Study Plan</option>
                    <option value="contest">Contest</option>
                  </select>
                </div>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="issue-tpl">Template</label>
                  <select id="issue-tpl" className={userStyles.fieldInput} value={issueForm.template_id} onChange={(e) => setIssueForm((f) => ({ ...f, template_id: e.target.value }))}>
                    <option value="">Default template</option>
                    {templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                  </select>
                </div>
              </div>
              <div className={certStyles.modalFormRow2}>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="issue-slug">Course Slug (optional)</label>
                  <input id="issue-slug" className={userStyles.fieldInput} value={issueForm.course_slug} onChange={(e) => setIssueForm((f) => ({ ...f, course_slug: e.target.value }))} />
                </div>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="issue-recip">Recipient Name override</label>
                  <input id="issue-recip" className={userStyles.fieldInput} value={issueForm.recipient_name} onChange={(e) => setIssueForm((f) => ({ ...f, recipient_name: e.target.value }))} />
                </div>
              </div>
              <div>
                <label className={userStyles.fieldLabel} htmlFor="issue-notes">Notes (optional metadata)</label>
                <textarea id="issue-notes" className={userStyles.fieldInput} rows={2} value={issueForm.notes} onChange={(e) => setIssueForm((f) => ({ ...f, notes: e.target.value }))} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button type="button" className={userStyles.btnSecondary} onClick={() => setIssueOpen(false)}>Cancel</button>
                <button type="submit" className={userStyles.btnPrimary} disabled={issueMutation.isPending}>
                  {issueMutation.isPending && <Loader2 size={14} className="spin" />} Issue Certificate
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Revoke Modal */}
      {revokeTarget && (
        <div className={`${userStyles.modalBackdrop} ${certStyles.modalBackdropTop}`} onClick={() => !revokeMutation.isPending && setRevokeTarget(null)}>
          <div className={`${userStyles.modalCard} ${certStyles.modalCardMobile}`} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={userStyles.modalHeader}>
              <div>
                <h2 className={userStyles.modalTitle}>Revoke Certificate</h2>
                <p className={userStyles.modalSubtitle}>{revokeTarget.certificate_code} · {revokeTarget.recipient_name}</p>
              </div>
              <button type="button" className={userStyles.actionBtn} onClick={() => setRevokeTarget(null)} aria-label="Close"><X size={14} /></button>
            </div>
            <label className={userStyles.fieldLabel} htmlFor="revoke-reason">Revocation Reason (required, shown publicly on verify page)</label>
            <textarea id="revoke-reason" className={userStyles.fieldInput} rows={3} value={revokeReason} onChange={(e) => setRevokeReason(e.target.value)} placeholder="Why is this certificate being revoked?" />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 18 }}>
              <button type="button" className={userStyles.btnSecondary} onClick={() => setRevokeTarget(null)}>Cancel</button>
              <button
                type="button"
                className={userStyles.btnDanger}
                disabled={revokeMutation.isPending || !revokeReason.trim()}
                onClick={() => revokeMutation.mutate({ certId: revokeTarget.id, reason: revokeReason.trim() })}
              >
                {revokeMutation.isPending && <Loader2 size={14} className="spin" />} Revoke Certificate
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Create/Edit Template Modal */}
      {tplOpen && (
        <div className={`${userStyles.modalBackdrop} ${certStyles.modalBackdropTop}`} onClick={() => !saveTplMutation.isPending && setTplOpen(false)}>
          <div className={`${userStyles.modalCard} ${certStyles.modalCardMobile}`} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className={userStyles.modalHeader}>
              <div>
                <h2 className={userStyles.modalTitle}>{editingTpl ? 'Edit Template' : 'New Certificate Template'}</h2>
                <p className={userStyles.modalSubtitle}>Configure branding and signatory details for issued credentials.</p>
              </div>
              <button type="button" className={userStyles.actionBtn} onClick={() => setTplOpen(false)} aria-label="Close"><X size={14} /></button>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); saveTplMutation.mutate(); }} style={{ display: 'grid', gap: 12 }}>
              <div className={certStyles.modalFormRow2}>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-name">Template Name</label>
                  <input id="tpl-name" className={userStyles.fieldInput} required value={tplForm.name} onChange={(e) => setTplForm((f) => ({ ...f, name: e.target.value }))} placeholder="NexLab Gold" />
                </div>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-slug">Slug</label>
                  <input id="tpl-slug" className={userStyles.fieldInput} required disabled={Boolean(editingTpl)} value={tplForm.slug} onChange={(e) => setTplForm((f) => ({ ...f, slug: e.target.value }))} placeholder="nexlab-gold" />
                </div>
              </div>
              <div className={certStyles.modalFormRowSplit}>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-issuer">Issuer Name</label>
                  <input id="tpl-issuer" className={userStyles.fieldInput} value={tplForm.issuer_name} onChange={(e) => setTplForm((f) => ({ ...f, issuer_name: e.target.value }))} />
                </div>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-accent">Accent Color</label>
                  <input id="tpl-accent" type="color" className={userStyles.fieldInput} style={{ height: 39, padding: 4 }} value={tplForm.accent_color} onChange={(e) => setTplForm((f) => ({ ...f, accent_color: e.target.value }))} />
                </div>
              </div>
              <div>
                <label className={userStyles.fieldLabel}>Executive Layout Style</label>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
                  {CERTIFICATE_VARIANT_LIST.map((v) => {
                    const selected = (tplForm.layout_style || 'executive_parchment') === v.key;
                    return (
                      <button
                        key={v.key}
                        type="button"
                        onClick={() => setTplForm((f) => ({ ...f, layout_style: v.key, accent_color: v.accent }))}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 8,
                          padding: '8px 10px',
                          borderRadius: 10,
                          textAlign: 'left',
                          cursor: 'pointer',
                          border: selected ? '1.5px solid #7c3aed' : '1px solid #e2e8f0',
                          background: selected ? '#f5f3ff' : '#ffffff',
                        }}
                      >
                        <span
                          style={{
                            width: 18,
                            height: 18,
                            borderRadius: 6,
                            background: `linear-gradient(135deg, ${v.sheetBg} 50%, ${v.accent} 50%)`,
                            border: '1px solid rgba(15,23,42,0.15)',
                            flexShrink: 0,
                          }}
                        />
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 12, fontWeight: 700, color: '#0f172a' }}>{v.label}</div>
                          <div style={{ fontSize: 10.5, color: '#64748b', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{v.tagline}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <label className={userStyles.fieldLabel} htmlFor="tpl-desc">Subtitle / Body Description</label>
                <textarea id="tpl-desc" className={userStyles.fieldInput} rows={2} value={tplForm.description} onChange={(e) => setTplForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div className={certStyles.modalFormRow2}>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-sig-name">Signatory Name</label>
                  <input id="tpl-sig-name" className={userStyles.fieldInput} value={tplForm.signatory_name} onChange={(e) => setTplForm((f) => ({ ...f, signatory_name: e.target.value }))} />
                </div>
                <div>
                  <label className={userStyles.fieldLabel} htmlFor="tpl-sig-title">Signatory Title</label>
                  <input id="tpl-sig-title" className={userStyles.fieldInput} value={tplForm.signatory_title} onChange={(e) => setTplForm((f) => ({ ...f, signatory_title: e.target.value }))} />
                </div>
              </div>
              <div style={{ display: 'flex', gap: 18 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 500, color: '#334155' }}>
                  <input type="checkbox" checked={tplForm.is_default} onChange={(e) => setTplForm((f) => ({ ...f, is_default: e.target.checked }))} /> Default template
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 500, color: '#334155' }}>
                  <input type="checkbox" checked={tplForm.is_active} onChange={(e) => setTplForm((f) => ({ ...f, is_active: e.target.checked }))} /> Active
                </label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button type="button" className={userStyles.btnSecondary} onClick={() => setTplOpen(false)}>Cancel</button>
                <button type="submit" className={userStyles.btnPrimary} disabled={saveTplMutation.isPending}>
                  {saveTplMutation.isPending && <Loader2 size={14} className="spin" />}
                  {editingTpl ? 'Save changes' : 'Create template'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
