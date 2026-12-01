'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import {
  Terminal,
  Copy,
  Check,
  ExternalLink,
  Code2,
  Calendar,
  User,
  ArrowRight,
  Share2,
  Play,
  Lock,
} from 'lucide-react';
import { practiceExtraService } from '@/services/practice-extra.service';
import CodeEditor from '@/components/editor/code-editor';

interface SharedSessionData {
  title: string;
  language: string;
  code: string;
  stdin_data?: string;
  author_name?: string;
  updated_at?: string;
}

const LANG_EXTENSIONS: Record<string, string> = {
  python: 'py',
  python3: 'py',
  javascript: 'js',
  js: 'js',
  typescript: 'ts',
  ts: 'ts',
  cpp: 'cpp',
  'c++': 'cpp',
  c: 'c',
  java: 'java',
  sql: 'sql',
  go: 'go',
  golang: 'go',
  rust: 'rs',
  csharp: 'cs',
  cs: 'cs',
  'c#': 'cs',
  kotlin: 'kt',
  ruby: 'rb',
  php: 'php',
  bash: 'sh',
  shell: 'sh',
  r: 'r',
  html: 'html',
  css: 'css',
};

function getFileExtension(language?: string): string {
  const key = (language || 'python').toLowerCase().trim();
  return LANG_EXTENSIONS[key] || 'txt';
}

function slugifyFilename(title?: string, language?: string): string {
  const ext = getFileExtension(language);
  const raw = (title || 'main').trim();
  // Strip any existing trailing extension if it matches
  const withoutExt = raw.replace(/\.[a-z0-9]{1,8}$/i, '');
  const slug = withoutExt
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60) || 'main';
  return `${slug}.${ext}`;
}

function getEditorMode(language?: string): string {
  const key = (language || 'python').toLowerCase().trim();
  if (key === 'python' || key === 'python3') return 'python';
  if (key === 'javascript' || key === 'js' || key === 'typescript' || key === 'ts') return 'javascript';
  if (key === 'sql') return 'sql';
  if (key === 'bash' || key === 'shell') return 'shell';
  if (key === 'ruby') return 'ruby';
  if (key === 'php') return 'php';
  if (key === 'r') return 'r';
  return 'clike';
}

export default function SharedPlaygroundPage() {
  const params = useParams<{ slug: string }>();
  const router = useRouter();
  const slug = params?.slug;

  const [session, setSession] = useState<SharedSessionData | null>(null);
  const [author, setAuthor] = useState<string>('NexLab Developer');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<boolean>(false);
  const [copiedCode, setCopiedCode] = useState<boolean>(false);
  const [copiedLink, setCopiedLink] = useState<boolean>(false);

  useEffect(() => {
    if (!slug) {
      setError(true);
      setLoading(false);
      return;
    }

    practiceExtraService
      .getSharedPlayground(slug)
      .then((res: any) => {
        if (res && res.session) {
          setSession(res.session);
          setAuthor(res.session.author_name || res.author || 'NexLab Developer');
          if (res.session.title) {
            document.title = `${res.session.title} | Shared Playground | NexLab`;
          }
        } else {
          setError(true);
        }
      })
      .catch(() => {
        setError(true);
      })
      .finally(() => {
        setLoading(false);
      });
  }, [slug]);

  const handleCopyCode = async () => {
    if (!session?.code) return;
    try {
      await navigator.clipboard.writeText(session.code);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 2000);
    } catch {}
  };

  const handleCopyLink = async () => {
    if (typeof window === 'undefined') return;
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    } catch {}
  };

  const handleForkInPlayground = () => {
    if (!session) return;
    try {
      const lang = session.language || 'python';
      localStorage.setItem(`nexlab.compiler.draft.${lang}`, session.code || '');
      if (session.stdin_data != null) {
        localStorage.setItem(`nexlab.compiler.stdin.${lang}`, session.stdin_data);
      }
      localStorage.setItem('nexlab.compiler.lang', lang);
    } catch {}
    router.push(slug ? `/practice/playground?fork=${encodeURIComponent(slug)}` : '/practice/playground');
  };

  if (loading) {
    return (
      <main
        style={{
          minHeight: '100vh',
          background: '#f8fafc',
          color: '#0f172a',
          fontFamily: "'Inter', -apple-system, sans-serif",
          display: 'flex',
          flexDirection: 'column',
        }}
        aria-busy="true"
        aria-label="Loading shared playground session"
      >
        <style>{`
          @keyframes nexlabShimmer {
            0% { background-position: -200% 0; }
            100% { background-position: 200% 0; }
          }
          .nexlab-skel {
            background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
            background-size: 200% 100%;
            animation: nexlabShimmer 1.4s ease-in-out infinite;
            border-radius: 10px;
          }
        `}</style>
        <header
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '14px 24px',
            borderBottom: '1px solid #e2e8f0',
            background: 'rgba(255, 255, 255, 0.94)',
          }}
        >
          <div className="nexlab-skel" style={{ width: 160, height: 28 }} />
          <div style={{ display: 'flex', gap: 10 }}>
            <div className="nexlab-skel" style={{ width: 108, height: 34 }} />
            <div className="nexlab-skel" style={{ width: 148, height: 34 }} />
          </div>
        </header>
        <div style={{ flex: 1, maxWidth: 1100, width: '100%', margin: '0 auto', padding: '28px 24px', boxSizing: 'border-box' }}>
          <div
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 16,
              padding: '20px 24px',
              marginBottom: 20,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="nexlab-skel" style={{ width: 240, height: 24 }} />
              <div className="nexlab-skel" style={{ width: 180, height: 14 }} />
            </div>
            <div className="nexlab-skel" style={{ width: 110, height: 34 }} />
          </div>
          <div
            style={{
              background: '#0d1117',
              border: '1px solid #e2e8f0',
              borderRadius: 16,
              overflow: 'hidden',
              padding: 20,
              display: 'flex',
              flexDirection: 'column',
              gap: 12,
            }}
          >
            <div className="nexlab-skel" style={{ width: '30%', height: 16, marginBottom: 8 }} />
            <div className="nexlab-skel" style={{ width: '65%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '52%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '78%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '44%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '70%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '38%', height: 14 }} />
            <div className="nexlab-skel" style={{ width: '60%', height: 14 }} />
          </div>
        </div>
      </main>
    );
  }

  if (error || !session) {
    return (
      <div
        style={{
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          background: '#f8fafc',
          color: '#0f172a',
          fontFamily: "'Inter', -apple-system, sans-serif",
        }}
      >
        <header
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '14px 24px',
            borderBottom: '1px solid #e2e8f0',
            background: 'rgba(255, 255, 255, 0.94)',
            backdropFilter: 'blur(12px)',
          }}
        >
          <Link
            href="/practice/playground"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 9,
              textDecoration: 'none',
              color: '#fff',
              fontWeight: 800,
              fontSize: '1rem',
              whiteSpace: 'nowrap',
            }}
          >
            <img src="/logo-full.png" alt="NexLab" style={{ height: 28, width: "auto", objectFit: "contain", display: "block" }} />
          </Link>
          <Link
            href="/practice/playground"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              minHeight: 40,
              padding: '7px 14px',
              borderRadius: 10,
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              color: '#334155',
              fontSize: '0.82rem',
              fontWeight: 600,
              textDecoration: 'none',
            }}
          >
            Open Playground
          </Link>
        </header>
        <main
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: 24,
            textAlign: 'center',
          }}
        >
          <div
            style={{
              maxWidth: 420,
              background: '#ffffff',
              backdropFilter: 'blur(16px)',
              border: '1px solid #e2e8f0',
              borderRadius: 24,
              padding: '2.5rem 2rem',
            }}
          >
            <div
              style={{
                width: 56,
                height: 56,
                borderRadius: '50%',
                background: 'rgba(239, 68, 68, 0.1)',
                color: '#ef4444',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                margin: '0 auto 1.25rem',
              }}
            >
              <Lock size={26} />
            </div>
            <h1 style={{ fontSize: '1.25rem', fontWeight: 800, margin: '0 0 0.5rem' }}>Session Not Found or Private</h1>
            <p style={{ fontSize: '0.875rem', color: '#94a3b8', lineHeight: 1.5, margin: '0 0 1.5rem' }}>
              This playground code session may have been deleted, unshared by the author, or never existed.
            </p>
            <Link
              href="/practice/playground"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                padding: '10px 20px',
                borderRadius: 12,
                background: '#7c3aed',
                color: '#fff',
                fontSize: '0.875rem',
                fontWeight: 700,
                textDecoration: 'none',
              }}
            >
              <Terminal size={15} /> Open NexLab Playground
            </Link>
          </div>
        </main>
      </div>
    );
  }

  const lines = (session.code || '').split('\n');

  return (
    <main
      style={{
        minHeight: '100vh',
        background: '#f8fafc',
        color: '#0f172a',
        fontFamily: "'Inter', -apple-system, sans-serif",
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <style>{`
        @media (max-width: 640px) {
          .pg-header {
            padding: 10px 12px !important;
            gap: 8px !important;
          }
          .pg-breadcrumb {
            display: none !important;
          }
          .pg-actions {
            gap: 6px !important;
            flex-shrink: 0 !important;
          }
          .pg-action-btn {
            min-height: 40px !important;
            padding: 0 10px !important;
            font-size: 0.78rem !important;
            white-space: nowrap !important;
          }
          .pg-main-container {
            padding: 16px 12px !important;
          }
          .pg-editor-header {
            padding: 10px 12px !important;
            gap: 8px !important;
          }
          .pg-preview-badge {
            font-size: 0.68rem !important;
          }
          .pg-meta-sep {
            display: none !important;
          }
        }
        @media (max-width: 440px) {
          .pg-header {
            padding: 10px 12px !important;
            gap: 12px !important;
          }
          .pg-brand-link {
            min-width: 40px !important;
            min-height: 40px !important;
            justify-content: center !important;
          }
          .pg-brand-text {
            display: inline !important;
            font-size: 0.92rem !important;
          }
          .pg-action-btn {
            padding: 0 9px !important;
            font-size: 0.74rem !important;
            gap: 5px !important;
          }
        }
        .pg-code-surface .cm-editor,
        .pg-code-surface .cm-editor.cm-focused {
          border: none !important;
          outline: none !important;
          box-shadow: none !important;
          background: #0d1117 !important;
        }
        .pg-code-surface .cm-gutters {
          background: #0d1117 !important;
          border-right: 1px solid #21262d !important;
          color: #6e7681 !important;
        }
        .pg-code-surface > div,
        .pg-code-surface > div [class*="wrap"] {
          border: none !important;
          border-radius: 0 !important;
          box-shadow: none !important;
          background: #0d1117 !important;
        }
        .pg-code-surface [class*="gutter"] {
          background: #0d1117 !important;
          border-right: 1px solid rgba(148, 163, 184, 0.14) !important;
          color: #6e7681 !important;
        }
      `}</style>
      {/* Top Navbar */}
      <header
        className="pg-header"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '14px 24px',
          borderBottom: '1px solid #e2e8f0',
          background: 'rgba(255, 255, 255, 0.94)',
          backdropFilter: 'blur(12px)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0 }}>
          <Link
            href="/practice/playground"
            className="pg-brand-link"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 9,
              textDecoration: 'none',
              color: '#fff',
              fontWeight: 800,
              fontSize: '1rem',
              whiteSpace: 'nowrap',
              flexShrink: 0,
            }}
          >
            <img src="/logo-full.png" alt="NexLab" style={{ height: 28, width: "auto", objectFit: "contain", display: "block" }} />
          </Link>
          <span className="pg-breadcrumb" style={{ color: '#cbd5e1', fontSize: '0.9rem' }}>/</span>
          <span className="pg-breadcrumb" style={{ color: '#64748b', fontSize: '0.875rem', fontWeight: 600 }}>Shared Playground</span>
        </div>

        <div className="pg-actions" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <button
            className="pg-action-btn"
            onClick={handleCopyLink}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              color: '#334155',
              padding: '7px 14px',
              borderRadius: 10,
              fontSize: '0.82rem',
              fontWeight: 600,
              whiteSpace: 'nowrap',
              cursor: 'pointer',
              transition: 'all 0.15s ease',
            }}
          >
            {copiedLink ? <Check size={14} color="#10b981" /> : <Share2 size={14} />}
            <span>{copiedLink ? 'Link Copied!' : 'Share Link'}</span>
          </button>

          <button
            className="pg-action-btn"
            onClick={handleForkInPlayground}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 7,
              background: 'linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%)',
              border: 'none',
              color: '#fff',
              padding: '7px 16px',
              borderRadius: 10,
              fontSize: '0.82rem',
              fontWeight: 700,
              whiteSpace: 'nowrap',
              cursor: 'pointer',
              boxShadow: '0 2px 10px rgba(124, 58, 237, 0.35)',
            }}
          >
            <Play size={13} fill="#fff" />
            <span>Fork in Playground</span>
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <div className="pg-main-container" style={{ flex: 1, maxWidth: 1100, width: '100%', margin: '0 auto', padding: '28px 24px' }}>
        {/* Session Metadata Card */}
        <div
          style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: 16,
            padding: '20px 24px',
            marginBottom: 20,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 16,
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6, flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '1.35rem', fontWeight: 800, margin: 0, color: '#0f172a' }}>
                {session.title || 'Untitled Session'}
              </h1>
              <span
                style={{
                  background: '#f5f3ff',
                  color: '#6d28d9',
                  border: '1px solid #ddd6fe',
                  padding: '3px 10px',
                  borderRadius: 20,
                  fontSize: '0.75rem',
                  fontWeight: 700,
                  textTransform: 'uppercase',
                }}
              >
                {session.language || 'python'}
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '8px 14px', fontSize: '0.82rem', color: '#64748b' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <User size={13} />
                Shared by <strong style={{ color: '#0f172a' }}>{author}</strong>
              </span>
              <span className="pg-meta-sep">•</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <Code2 size={13} />
                {lines.length} lines ({((session.code?.length || 0) / 1024).toFixed(1)} KB)
              </span>
              {session.updated_at && (() => {
                const d = new Date(session.updated_at.replace(/\+00:00Z$/i, 'Z'));
                if (Number.isNaN(d.getTime())) return null;
                return (
                  <>
                    <span className="pg-meta-sep">•</span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                      <Calendar size={13} />
                      Updated {d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
                    </span>
                  </>
                );
              })()}
            </div>
          </div>

          <button
            onClick={handleCopyCode}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              color: '#334155',
              padding: '8px 16px',
              borderRadius: 10,
              fontSize: '0.82rem',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            {copiedCode ? <Check size={14} color="#10b981" /> : <Copy size={14} />}
            <span>{copiedCode ? 'Copied Code!' : 'Copy Code'}</span>
          </button>
        </div>

        {/* Code Display Card */}
        <div
          style={{
            background: '#0d1117',
            border: '1px solid rgba(148, 163, 184, 0.18)',
            borderRadius: 16,
            overflow: 'hidden',
            boxShadow: '0 8px 32px rgba(0, 0, 0, 0.35)',
          }}
        >
          {/* Editor Header Bar */}
          <div
            className="pg-editor-header"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
              padding: '10px 18px',
              background: '#161b22',
              borderBottom: '1px solid #21262d',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, flex: 1 }}>
              <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#ff5f56' }} />
                <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#ffbd2e' }} />
                <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#27c93f' }} />
              </div>
              <span
                style={{
                  fontSize: '0.8rem',
                  color: '#a6adc8',
                  marginLeft: 8,
                  fontFamily: 'monospace',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                  minWidth: 0,
                }}
              >
                {slugifyFilename(session.title, session.language)}
              </span>
            </div>

            <span className="pg-preview-badge" style={{ fontSize: '0.75rem', color: '#8b949e', fontWeight: 600, whiteSpace: 'nowrap', flexShrink: 0 }}>READ-ONLY PREVIEW</span>
          </div>

          {/* Syntax-highlighted read-only code display */}
          <div
            className="pg-code-surface"
            style={{
              height: Math.max(120, Math.min(720, lines.length * 22 + 32)),
              width: '100%',
            }}
          >
            <CodeEditor
              value={session.code || ''}
              onChange={() => {}}
              mode={getEditorMode(session.language)}
              readOnly
              ariaLabel={`Read-only preview of ${slugifyFilename(session.title, session.language)}`}
            />
          </div>
        </div>

        {/* Stdin Data if Present */}
        {session.stdin_data && (
          <div
            style={{
              marginTop: 20,
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: 14,
              padding: 16,
            }}
          >
            <span style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>
              Standard Input (stdin)
            </span>
            <pre
              style={{
                margin: '8px 0 0',
                padding: '10px 14px',
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: 8,
                fontSize: '0.85rem',
                color: '#94a3b8',
                fontFamily: 'monospace',
              }}
            >
              {session.stdin_data}
            </pre>
          </div>
        )}
      </div>
    </main>
  );
}
