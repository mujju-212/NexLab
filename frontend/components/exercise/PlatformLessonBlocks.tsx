'use client';

import DOMPurify from 'dompurify';
import { renderMarkdown } from '@/lib/markdown';
import type { PlatformContentBlock } from '@/types/platform-content';

const str = (value: unknown) => typeof value === 'string' ? value : '';
const safeUrl = (value: string) => {
  const url = value.trim();
  if (url.startsWith('/') && !url.startsWith('//') && !url.split('/').includes('..')) return url;
  return /^https?:\/\//i.test(url) ? url : '';
};

export default function PlatformLessonBlocks({ blocks }: { blocks: PlatformContentBlock[] }) {
  if (!blocks?.length) return null;
  return <div style={{ display: 'grid', gap: 14, marginTop: 18 }}>
    {blocks.map((block, index) => {
      const raw = block as unknown as Record<string, unknown>;
      const simpleType = str(raw.type);
      const data = block.content_data || {};
      const key = block.id || `${block.module_type || simpleType || 'block'}-${index}`;

      if (simpleType === 'heading' || simpleType === 'paragraph' || simpleType === 'text' || simpleType === 'code') {
        const textContent = str(raw.text) || str(raw.content) || str(data.text) || str(data.content) || str(data.code);
        if (!textContent.trim()) return null;
        if (simpleType === 'heading') {
          return <h3 key={key} style={{ margin: '8px 0 2px', color: '#0f172a', fontSize: 17, fontWeight: 800, letterSpacing: '-0.01em' }}>{textContent}</h3>;
        }
        if (simpleType === 'code') {
          const language = str(raw.language) || str(data.language);
          return <div key={key}>
            {language && <span style={{ color: '#64748b', fontSize: 11, fontWeight: 700 }}>{language}</span>}
            <pre style={{ margin: language ? '6px 0 0' : '4px 0', padding: 14, overflowX: 'auto', borderRadius: 9, background: '#0f172a', color: '#e2e8f0', fontSize: 13, lineHeight: 1.55, whiteSpace: 'pre-wrap' }}><code>{textContent}</code></pre>
          </div>;
        }
        return <p key={key} style={{ margin: 0, lineHeight: 1.75, color: '#334155', fontSize: 14.5 }}>{textContent}</p>;
      }

      const title = str(block.title);
      const html = str(data.html);
      const md = str(data.md);
      const fallbackText = str(data.text) || str(data.content);
      const cleanHtml = typeof window === 'undefined' ? '' : DOMPurify.sanitize(html);
      const cleanMarkdown = typeof window === 'undefined' ? '' : DOMPurify.sanitize(renderMarkdown(md));
      const url = safeUrl(str(data.url));
      const hasBody = Boolean(
        (block.module_type === 'markdown' && md.trim()) ||
        (block.module_type === 'text' && (html.trim() || fallbackText.trim())) ||
        (block.module_type === 'code' && str(data.code).trim()) ||
        (block.module_type === 'html' && html.trim()) ||
        block.module_type === 'image' ||
        block.module_type === 'video' ||
        block.module_type === 'pdf' ||
        block.module_type === 'link'
      );
      if (!title && !hasBody) return null;

      return <section key={key} style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 12, padding: 16 }}>
        {title && <h3 style={{ margin: '0 0 10px', color: '#1f2937', fontSize: 15, fontWeight: 750 }}>{title}</h3>}
        {block.module_type === 'markdown' && <div style={{ lineHeight: 1.7, color: '#334155' }} dangerouslySetInnerHTML={{ __html: cleanMarkdown }} />}
        {block.module_type === 'text' && (cleanHtml
          ? <div style={{ lineHeight: 1.7, color: '#334155' }} dangerouslySetInnerHTML={{ __html: cleanHtml }} />
          : <p style={{ margin: 0, lineHeight: 1.75, color: '#334155', fontSize: 14.5 }}>{fallbackText}</p>)}
        {block.module_type === 'code' && <div>
          <span style={{ color: '#64748b', fontSize: 11, fontWeight: 700 }}>{str(data.language) || 'text'}</span>
          <pre style={{ margin: '7px 0 0', padding: 14, overflowX: 'auto', borderRadius: 9, background: '#0f172a', color: '#e2e8f0', fontSize: 13, lineHeight: 1.55, whiteSpace: 'pre-wrap' }}><code>{str(data.code)}</code></pre>
        </div>}
        {block.module_type === 'html' && <iframe title={title || 'Lesson content'} sandbox="allow-scripts" srcDoc={html} style={{ width: '100%', minHeight: 420, border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff' }} />}
        {block.module_type === 'image' && (url ? <figure style={{ margin: 0 }}><img src={url} alt={str(data.alt)} style={{ display: 'block', maxWidth: '100%', maxHeight: 620, objectFit: 'contain', margin: '0 auto', borderRadius: 8 }} />{data.caption ? <figcaption style={{ marginTop: 8, textAlign: 'center', color: '#64748b', fontSize: 12 }}>{str(data.caption)}</figcaption> : null}</figure> : <p>Image URL is unavailable.</p>)}
        {block.module_type === 'video' && (url ? <div><video controls src={url} style={{ width: '100%', maxHeight: 520, background: '#0f172a', borderRadius: 8 }} />{data.caption ? <p style={{ margin: '6px 0 0', color: '#64748b', fontSize: 12 }}>{str(data.caption)}</p> : null}</div> : <p>Video URL is unavailable.</p>)}
        {block.module_type === 'pdf' && (url ? <iframe title={title || 'Lesson PDF'} src={url} sandbox="allow-downloads" style={{ width: '100%', height: 620, border: '1px solid #e5e7eb', borderRadius: 8 }} /> : <p>PDF URL is unavailable.</p>)}
        {block.module_type === 'link' && (url ? <div><p style={{ margin: '0 0 9px', color: '#64748b', fontSize: 13 }}>{str(data.description)}</p><a href={url} target="_blank" rel="noopener noreferrer" style={{ color: '#5b21b6', fontWeight: 700 }}>{str(data.label) || url}</a></div> : <p>Link URL is unavailable.</p>)}
      </section>;
    })}
  </div>;
}
