'use client';

import { useState } from 'react';
import { Download, FileText, Film, Music, Paperclip, Image as ImageIcon, Eye, EyeOff } from 'lucide-react';

export const ACCEPTED_ANNOUNCEMENT_FILES =
  '.pdf,.png,.jpg,.jpeg,.gif,.webp,.mp4,.webm,.mp3,.wav,.doc,.docx,.ppt,.pptx,.txt,.csv,.xlsx,.zip';

export const MAX_ANNOUNCEMENT_FILE_MB = 15;

export const safeAnnouncementUrl = (value?: string | null): string => {
  const url = (value || '').trim();
  if (!url) return '';
  if (url.startsWith('/') && !url.startsWith('//') && !url.startsWith('/\\') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

function getExtension(name?: string | null, url?: string | null): string {
  const source = (name || url || '').split('?')[0].toLowerCase();
  const parts = source.split('.');
  return parts.length > 1 ? parts[parts.length - 1] : '';
}

interface AttachmentPreviewProps {
  name?: string | null;
  url?: string | null;
  size?: string | null;
  compact?: boolean;
}

export default function AttachmentPreview({ name, url, size, compact = false }: AttachmentPreviewProps) {
  const [showPdfInline, setShowPdfInline] = useState(false);
  const resolvedUrl = safeAnnouncementUrl(url);
  if (!name || !resolvedUrl) return null;

  const ext = getExtension(name, resolvedUrl);
  const isImage = ['png', 'jpg', 'jpeg', 'gif', 'webp'].includes(ext);
  const isVideo = ['mp4', 'webm'].includes(ext);
  const isAudio = ['mp3', 'wav'].includes(ext);
  const isPdf = ext === 'pdf';

  const Icon = isImage ? ImageIcon : isVideo ? Film : isAudio ? Music : isPdf ? FileText : Paperclip;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, width: '100%' }}>
      {isImage && (
        <a
          href={resolvedUrl}
          target="_blank"
          rel="noopener noreferrer"
          style={{
            display: 'block',
            borderRadius: 10,
            overflow: 'hidden',
            border: '1px solid #e5e7eb',
            background: '#f9fafb',
            maxWidth: compact ? 320 : 520,
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={resolvedUrl}
            alt={name}
            style={{
              display: 'block',
              width: '100%',
              maxHeight: compact ? 180 : 320,
              objectFit: 'contain',
              background: '#f9fafb',
            }}
          />
        </a>
      )}

      {isVideo && (
        <video
          controls
          preload="metadata"
          src={resolvedUrl}
          style={{
            width: '100%',
            maxWidth: compact ? 360 : 540,
            maxHeight: compact ? 200 : 320,
            borderRadius: 10,
            border: '1px solid #e5e7eb',
            background: '#0f172a',
          }}
        />
      )}

      {isAudio && (
        <audio
          controls
          preload="metadata"
          src={resolvedUrl}
          style={{ width: '100%', maxWidth: compact ? 360 : 480 }}
        />
      )}

      {isPdf && !compact && showPdfInline && (
        <iframe
          src={resolvedUrl}
          title={name}
          referrerPolicy="no-referrer"
          style={{
            width: '100%',
            height: 360,
            borderRadius: 10,
            border: '1px solid #e5e7eb',
            background: '#fff',
          }}
        />
      )}

      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <a
          href={resolvedUrl}
          target="_blank"
          rel="noopener noreferrer"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 8,
            background: '#f9fafb',
            border: '1px solid #e5e7eb',
            padding: '7px 12px',
            borderRadius: 9,
            fontSize: 12.5,
            fontWeight: 600,
            color: '#374151',
            textDecoration: 'none',
            maxWidth: '100%',
          }}
        >
          <Icon size={14} color="#7c3aed" style={{ flexShrink: 0 }} />
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 260, minWidth: 0 }}>
            {name}
          </span>
          {size && <span style={{ color: '#9ca3af', fontSize: 11, flexShrink: 0 }}>({size})</span>}
          <Download size={13} color="#6b7280" style={{ flexShrink: 0 }} />
        </a>

        {isPdf && !compact && (
          <button
            type="button"
            onClick={() => setShowPdfInline(v => !v)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 5,
              border: '1px solid #ddd6fe',
              background: '#faf5ff',
              color: '#6d28d9',
              padding: '7px 10px',
              borderRadius: 9,
              fontSize: 12,
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            {showPdfInline ? <EyeOff size={13} /> : <Eye size={13} />}
            {showPdfInline ? 'Hide PDF' : 'Preview PDF'}
          </button>
        )}
      </div>
    </div>
  );
}
