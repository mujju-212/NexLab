'use client';

import Link from 'next/link';
import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import styles from './docs.module.css';

interface ManualMarkdownProps {
  content: string;
}

interface MdAstNode {
  type?: string;
  depth?: number;
  value?: string;
  children?: MdAstNode[];
  data?: { hProperties?: Record<string, unknown> };
}

function extractAstText(node?: MdAstNode): string {
  if (!node) return '';
  if (typeof node.value === 'string') return node.value;
  if (Array.isArray(node.children)) return node.children.map(extractAstText).join('');
  return '';
}

function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[`*_~[\]()]/g, '')
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-');
}

function remarkHeadingIds() {
  return (tree: MdAstNode) => {
    const seen = new Map<string, number>();
    const walk = (node: MdAstNode) => {
      if (node.type === 'heading' && (node.depth === 2 || node.depth === 3)) {
        const base = slugify(extractAstText(node)) || 'section';
        const count = seen.get(base) ?? 0;
        seen.set(base, count + 1);
        const id = count === 0 ? base : `${base}-${count}`;
        node.data = node.data || {};
        node.data.hProperties = { ...(node.data.hProperties || {}), id };
      }
      if (Array.isArray(node.children)) {
        node.children.forEach(walk);
      }
    };
    walk(tree);
  };
}

const MARKDOWN_COMPONENTS = {
  table: ({ children }: { children?: React.ReactNode }) => (
    <div className={styles.tableWrap}>
      <table>{children}</table>
    </div>
  ),
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) => {
    if (!href) return <a>{children}</a>;
    if (href.startsWith('/')) {
      return <Link href={href}>{children}</Link>;
    }
    if (href.startsWith('#')) {
      return <a href={href}>{children}</a>;
    }
    return (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    );
  },
};

export function ManualMarkdown({ content }: ManualMarkdownProps) {
  const remarkPlugins = useMemo(() => [remarkGfm, remarkHeadingIds], []);

  return (
    <div className={styles.prose}>
      <ReactMarkdown remarkPlugins={remarkPlugins} components={MARKDOWN_COMPONENTS}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
