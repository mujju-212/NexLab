'use client';

import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Loader2, PackagePlus, RefreshCw, Send, MessageSquare } from 'lucide-react';
import InstitutionShell from '@/components/layout/InstitutionShell';
import { institutionService } from '@/services/institution.service';
import { confirmDialog } from '@/components/ui/confirm';
import { SkeletonBlock, SkeletonTable, ErrorRetryBanner } from '@/components/ui/Skeleton';
import { TablePagination, usePagination } from '@/components/ui/TablePagination';

type EnvironmentProfile = {
  id: string;
  name: string;
  display_name: string;
  docker_image: string;
  build_status: string;
  is_platform_default: boolean;
  institution_id: string | null;
  pip_packages: string[];
  apt_packages: string[];
  review_note?: string;
  decided_at?: string | null;
  created_at?: string | null;
};

function statusBadgeStyle(status: string): React.CSSProperties {
  const s = (status || '').toLowerCase();
  if (s === 'active' || s === 'approved') {
    return { color: '#166534', background: '#dcfce7', border: '1px solid #bbf7d0' };
  }
  if (s === 'rejected' || s === 'failed') {
    return { color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca' };
  }
  return { color: '#92400e', background: '#fef3c7', border: '1px solid #fde68a' };
}

export default function InstitutionEnvironmentRequestsPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [image, setImage] = useState('');
  const [pipPackages, setPipPackages] = useState('');
  const [aptPackages, setAptPackages] = useState('');
  const [saving, setSaving] = useState(false);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const {
    data: profiles = [],
    isLoading: loading,
    isFetching,
    error: queryError,
    refetch,
  } = useQuery({
    queryKey: ['institution', 'environments'],
    queryFn: async () => {
      const result = await institutionService.getEnvironments();
      return (result.environments || []) as EnvironmentProfile[];
    },
    staleTime: 60 * 1000,
  });

  const pagination = usePagination(profiles, 8);
  const loadErrorMessage = queryError
    ? ((queryError as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not load environment requests.')
    : '';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    const split = (value: string) => value.split(',').map(x => x.trim()).filter(Boolean);
    try {
      const result = await institutionService.requestEnvironmentProfile({
        name: name.trim().toLowerCase(),
        display_name: displayName.trim(),
        docker_image: image.trim(),
        pip_packages: split(pipPackages),
        apt_packages: split(aptPackages),
      });
      setNotice(result.message || 'Request submitted.');
      setName('');
      setDisplayName('');
      setImage('');
      setPipPackages('');
      setAptPackages('');
      await queryClient.invalidateQueries({ queryKey: ['institution', 'environments'] });
    } catch (e) {
      setError((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not submit the request.');
    } finally {
      setSaving(false);
    }
  };

  const handleCancel = async (profile: EnvironmentProfile) => {
    const ok = await confirmDialog({
      title: 'Cancel environment request?',
      message: `Cancel the pending request for "${profile.display_name}"? This cannot be undone.`,
      confirmLabel: 'Cancel Request',
      variant: 'danger',
    });
    if (!ok) return;
    setCancellingId(profile.id);
    setError('');
    setNotice('');
    try {
      await institutionService.cancelEnvironment(profile.id);
      setNotice(`Pending environment request "${profile.display_name}" cancelled.`);
      await queryClient.invalidateQueries({ queryKey: ['institution', 'environments'] });
    } catch (e) {
      setError((e as { response?: { data?: { error?: string } } })?.response?.data?.error || 'Could not cancel environment request.');
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <InstitutionShell activePage="Environments" title="Environments" subtitle="Request custom runtime profiles for platform review">
      <div style={{ maxWidth: 1200, margin: '0 auto', paddingBottom: 40 }}>
        <style>{`@media (max-width: 640px) { .envSubmitBtn { max-width: 100% !important; } } .envForm input::placeholder { color: #94a3b8; font-weight: 400; opacity: 1; }`}</style>
        <div role="note" style={{ display: 'flex', gap: 9, alignItems: 'flex-start', background: '#fff7e6', border: '1px solid #f3ddb0', color: '#805c18', borderRadius: 11, padding: 13, marginBottom: 18, fontSize: 12.5, lineHeight: 1.5 }}>
          <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span><strong>Runtime limitation:</strong> requests can be reviewed and recorded, but this deployment has no image builder. Approved custom images are not built, selected, or run; execution uses the standard runtime.</span>
        </div>

        {error && <div role="alert" style={alertStyle}>{error}</div>}
        {notice && <div role="status" style={noticeStyle}>{notice}</div>}

        <form onSubmit={submit} style={cardStyle} className="envForm">
          <h2 style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 16, margin: '0 0 14px', color: '#302a41' }}>
            <PackagePlus size={18} color="#7c3aed" /> Request a profile
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 420px), 1fr))', width: '100%', gap: 12 }}>
            <label style={labelStyle}>
              Short name (lowercase slug) *
              <input value={name} maxLength={40} pattern="[a-z0-9][a-z0-9-]{1,39}" onChange={e => setName(e.target.value)} placeholder="e.g., data-science" style={inputStyle} required />
            </label>
            <label style={labelStyle}>
              Display name *
              <input value={displayName} maxLength={120} onChange={e => setDisplayName(e.target.value)} placeholder="e.g., Data Science Lab" style={inputStyle} required />
            </label>
            <label style={{ ...labelStyle, gridColumn: '1 / -1' }}>
              Image reference *
              <input value={image} maxLength={255} onChange={e => setImage(e.target.value)} placeholder="e.g., registry.example.org/team/image:tag" style={inputStyle} required />
            </label>
            <label style={labelStyle}>
              Python packages (optional, comma-separated)
              <input value={pipPackages} onChange={e => setPipPackages(e.target.value)} placeholder="e.g., numpy==1.26, pandas" style={inputStyle} />
            </label>
            <label style={labelStyle}>
              System packages (optional, comma-separated)
              <input value={aptPackages} onChange={e => setAptPackages(e.target.value)} placeholder="e.g., build-essential, libpq-dev" style={inputStyle} />
            </label>
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18, paddingTop: 14, borderTop: '1px solid #f1f5f9' }}>
            <button
              type="submit"
              disabled
              title="Custom image building is disabled in this deployment"
              style={{ ...primaryButton, width: '100%', maxWidth: 260, justifyContent: 'center', opacity: 0.55, cursor: 'not-allowed', background: '#64748b' }}
              className="envSubmitBtn"
            >
              <Send size={15} /> Image Builder Unavailable
            </button>
          </div>
        </form>

        <section style={{ marginTop: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 10, flexWrap: 'wrap' }}>
            <h2 style={{ fontSize: 17, margin: 0, color: '#302a41' }}>Profiles and requests</h2>
            <button type="button" onClick={() => void refetch()} disabled={isFetching} style={buttonStyle}>
              <RefreshCw size={14} className={isFetching ? 'animate-spin' : undefined} /> Refresh
            </button>
          </div>

          {loadErrorMessage && !loading && (
            <div style={{ marginBottom: 12 }}>
              <ErrorRetryBanner message={loadErrorMessage} onRetry={() => void refetch()} />
            </div>
          )}

          {loading ? (
            <div style={{ display: 'grid', gap: 12 }}>
              <SkeletonBlock width="42%" height="18px" />
              <SkeletonTable rows={4} cols={4} />
            </div>
          ) : profiles.length === 0 ? (
            <div style={{ ...cardStyle, textAlign: 'center', padding: '32px 20px', color: '#475569' }}>
              <div style={{ width: 42, height: 42, borderRadius: 12, background: '#f5f3ff', color: '#7c3aed', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', marginBottom: 10 }}>
                <PackagePlus size={20} />
              </div>
              <div style={{ fontWeight: 700, fontSize: 14.5, color: '#1e293b', marginBottom: 4 }}>
                No environment profiles yet
              </div>
              <div style={{ fontSize: 13, color: '#64748b', maxWidth: 420, margin: '0 auto', lineHeight: 1.5 }}>
                Submit a request above to propose a custom runtime image or package set for platform review.
              </div>
            </div>
          ) : (
            <div style={{ ...cardStyle, padding: 0, overflow: 'hidden' }}>
              <div style={{ display: 'grid', gap: 10, padding: 14 }}>
                {pagination.pageItems.map(profile => (
                  <article key={profile.id} style={{ ...cardStyle, background: '#ffffff' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                      <strong style={{ color: '#302a41', fontSize: 14.5 }}>{profile.display_name}</strong>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span style={{ fontSize: 11, fontWeight: 750, padding: '4px 10px', borderRadius: 999, ...statusBadgeStyle(profile.build_status) }}>
                          {profile.build_status.toUpperCase()}
                        </span>
                        {!profile.is_platform_default && profile.build_status === 'pending' && (
                          <button
                            type="button"
                            disabled={cancellingId === profile.id}
                            onClick={() => void handleCancel(profile)}
                            style={{ fontSize: 11.5, fontWeight: 700, color: '#dc2626', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 8, padding: '5px 10px', cursor: 'pointer' }}
                          >
                            {cancellingId === profile.id ? 'Cancelling…' : 'Cancel Request'}
                          </button>
                        )}
                      </div>
                    </div>
                    <div style={{ fontSize: 12, color: '#716b80', marginTop: 6, wordBreak: 'break-word' }}>
                      <code>{profile.name}</code> · {profile.is_platform_default ? 'Platform default' : 'Institution request'} · image: <code>{profile.docker_image}</code>
                    </div>
                    {(profile.pip_packages?.length > 0 || profile.apt_packages?.length > 0) && (
                      <div style={{ fontSize: 12, color: '#716b80', marginTop: 6 }}>
                        Packages: {[...(profile.pip_packages || []), ...(profile.apt_packages || [])].join(', ')}
                      </div>
                    )}
                    {profile.review_note && (
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 7, marginTop: 10, padding: '8px 11px', borderRadius: 9, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 12.5, color: '#334155' }}>
                        <MessageSquare size={14} style={{ flexShrink: 0, marginTop: 2, color: '#7c3aed' }} />
                        <div>
                          <strong>Platform Review Note:</strong> {profile.review_note}
                        </div>
                      </div>
                    )}
                  </article>
                ))}
              </div>
              <TablePagination
                page={pagination.page}
                totalItems={pagination.totalItems}
                pageSize={pagination.pageSize}
                onPageChange={pagination.setPage}
                onPageSizeChange={pagination.setPageSize}
                pageSizeOptions={[8, 16, 32]}
                itemLabel="profiles"
                hideIfSinglePage
              />
            </div>
          )}
        </section>
      </div>
    </InstitutionShell>
  );
}

const cardStyle: React.CSSProperties = { background: 'rgba(255,255,255,.92)', border: '1px solid #ece9f2', borderRadius: 14, padding: 18 };
const labelStyle: React.CSSProperties = { display: 'grid', gap: 7, color: '#514a60', fontWeight: 700, fontSize: 12, minWidth: 0 };
const inputStyle: React.CSSProperties = { width: '100%', boxSizing: 'border-box', border: '1px solid #ddd8e8', borderRadius: 9, padding: '10px 11px', font: 'inherit', fontSize: 13, color: '#302a41', background: '#fff' };
const buttonStyle: React.CSSProperties = {
  minHeight: 40, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '8px 11px', borderRadius: 9, border: '1px solid #ddd8e8', background: '#fff', color: '#433b55', cursor: 'pointer', fontWeight: 650, fontSize: 12 };
const primaryButton: React.CSSProperties = {
  minHeight: 40, ...buttonStyle, background: '#7c3aed', color: '#fff', borderColor: '#6d28d9' };
const alertStyle: React.CSSProperties = { background: '#fff0f0', border: '1px solid #f5c4c4', color: '#a4262c', borderRadius: 10, padding: 12, marginBottom: 12, fontSize: 13 };
const noticeStyle: React.CSSProperties = { background: '#effaf2', border: '1px solid #c8ead0', color: '#216e39', borderRadius: 10, padding: 12, marginBottom: 12, fontSize: 13 };
